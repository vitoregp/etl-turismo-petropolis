"""
Orquestra o ETL dos relatórios "Desempenho do Turismo de Petrópolis".

Camadas:
  bronze  datasets/<ano>/        tabelas extraídas de cada PDF, como estão no relatório
  prata   datasets/consolidado/  séries 2015-2025 com nomes padronizados
  ouro    datasets/analitico/    base limpa para análise e para o painel (+ SQLite e Parquet)

Cada função executa uma etapa e devolve um DataFrame-resumo.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import glob
import hashlib
import importlib
import io
import json
import os
import re
import runpy
import shutil
import sqlite3
import subprocess
import tempfile
import time
import traceback
import unicodedata
import zipfile

import pandas as pd

VERSAO = "1.1"
NOME_PDF = "Desempenho_do_Turismo_de_Petropolis_{ano}.pdf"
CODIGO = os.path.dirname(os.path.abspath(__file__))


# Caminhos
class Caminhos:
    """Estrutura de pastas do projeto (no Drive ou em /content)."""

    def __init__(self, raiz: str, pdfs: str | None = None):
        self.raiz = raiz
        self.pdfs = pdfs or os.path.join(raiz, "pdfs")
        self.datasets = os.path.join(raiz, "datasets")                 # bronze
        self.consolidado = os.path.join(self.datasets, "consolidado")  # prata
        self.analitico = os.path.join(self.datasets, "analitico")      # ouro
        self.qualidade = os.path.join(raiz, "qualidade")
        self.banco = os.path.join(raiz, "banco")
        self.etl = os.path.join(raiz, "etl")
        self.logs = os.path.join(self.etl, "logs")
        self.manifesto = os.path.join(self.etl, "manifesto.json")

    def criar(self) -> "Caminhos":
        for p in (self.pdfs, self.datasets, self.consolidado, self.analitico, self.qualidade,
                  self.banco, self.logs):
            os.makedirs(p, exist_ok=True)
        return self

    def __repr__(self) -> str:
        return "\n".join(f"{k:<12} {v}" for k, v in vars(self).items())


# Util
def _sem_acento(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def sha256(caminho: str) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _sha_textos(*caminhos: str) -> str:
    h = hashlib.sha256()
    for c in caminhos:
        with open(c, "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:16]


def interpretar_anos(texto: str) -> list[int]:
    """'2015-2025' -> [2015, ..., 2025]; '2015, 2022-2023' -> [2015, 2022, 2023]."""
    anos: set[int] = set()
    for parte in re.split(r"[,;\s]+", str(texto).strip()):
        if not parte:
            continue
        m = re.fullmatch(r"(\d{4})\s*[-–a]\s*(\d{4})", parte)
        if m:
            a, b = sorted((int(m.group(1)), int(m.group(2))))
            anos.update(range(a, b + 1))
        elif re.fullmatch(r"\d{4}", parte):
            anos.add(int(parte))
        else:
            raise ValueError(f"Ano inválido: {parte!r}")
    return sorted(anos)


def anos_disponiveis() -> list[int]:
    """Anos que têm script de extração."""
    return sorted(int(re.search(r"(\d{4})", f).group(1))
                  for f in glob.glob(os.path.join(CODIGO, "anos", "ano_*.py")))


def _ler_manifesto(cam: Caminhos) -> dict:
    try:
        with open(cam.manifesto, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _gravar_manifesto(cam: Caminhos, man: dict) -> None:
    with open(cam.manifesto, "w", encoding="utf-8") as f:
        json.dump(man, f, ensure_ascii=False, indent=1)


def _contar_linhas_csv(arq: str) -> int:
    with open(arq, encoding="utf-8-sig") as f:
        return max(sum(1 for _ in f) - 1, 0)


# EXTRACT
def localizar_pdfs(cam: Caminhos, anos: list[int]) -> pd.DataFrame:
    """Procura o PDF de cada ano na pasta de PDFs (inclusive subpastas).

    Aceita o nome original (Desempenho_do_Turismo_de_Petropolis_2017.pdf) ou qualquer PDF cujo nome
    contenha 'turismo' e o ano.
    """
    import pdfplumber

    todos = glob.glob(os.path.join(cam.pdfs, "**", "*.pdf"), recursive=True) + \
        glob.glob(os.path.join(cam.pdfs, "**", "*.PDF"), recursive=True)
    linhas = []
    for ano in anos:
        exato = [p for p in todos if os.path.basename(p) == NOME_PDF.format(ano=ano)]
        parecidos = [p for p in todos if str(ano) in os.path.basename(p)
                     and "turismo" in _sem_acento(os.path.basename(p))
                     and "inventario" not in _sem_acento(os.path.basename(p))]
        achado = (exato or sorted(parecidos, key=len) or [None])[0]
        linha = dict(ano=ano, arquivo=None, paginas=None, tamanho_kb=None, sha256=None, status="não encontrado")
        if achado:
            try:
                with pdfplumber.open(achado) as pdf:
                    linha["paginas"] = len(pdf.pages)
                linha.update(arquivo=os.path.relpath(achado, cam.pdfs), tamanho_kb=round(os.path.getsize(achado) / 1024),
                             sha256=sha256(achado), status="ok")
                linha["_caminho"] = achado
            except Exception as e:  # PDF corrompido ou protegido
                linha.update(arquivo=os.path.relpath(achado, cam.pdfs), status=f"erro ao abrir: {e}")
        linhas.append(linha)
    return pd.DataFrame(linhas)


def _extrair_um_ano(ano: int, pdf_caminho: str, staging: str, ocr_lang: str, log: io.StringIO) -> dict:
    """Roda o script do ano. Os CSVs vão para uma pasta temporária (staging)."""
    import pdfplumber
    import petro_utils as U

    importlib.reload(U)
    U.OUT_DIR = staging
    U.REGISTRO.clear()
    abertos = []

    def abrir_pdf(_ano):
        pdf = pdfplumber.open(pdf_caminho)
        abertos.append(pdf)
        return pdf

    script = os.path.join(CODIGO, "anos", f"ano_{ano}.py")
    globais = dict(U=U, pd=pd, re=re, abrir_pdf=abrir_pdf, OCR_LANG=ocr_lang)
    try:
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            runpy.run_path(script, init_globals=globais, run_name="__main__")
    finally:
        for p in abertos:
            with contextlib.suppress(Exception):
                p.close()
        getattr(U, "_CACHE_IMG", {}).clear()
    return dict(datasets=len(U.REGISTRO), linhas=int(sum(r["linhas"] for r in U.REGISTRO)))


def extrair(cam: Caminhos, pdfs: pd.DataFrame, forcar: bool = False, ocr_lang: str = "por",
            mostrar_progresso: bool = True) -> pd.DataFrame:
    """EXTRACT: PDF -> CSVs da camada bronze (datasets/<ano>/).

    Reaproveita os anos cujo PDF e código não mudaram desde a última execução (manifesto), a menos
    que forcar=True. Cada ano é gravado numa pasta temporária e só substitui datasets/<ano>/ se
    terminar sem erro.
    """
    man = _ler_manifesto(cam)
    utils = os.path.join(CODIGO, "petro_utils.py")
    resumo = []
    for _, r in pdfs.iterrows():
        ano = int(r["ano"])
        destino = os.path.join(cam.datasets, str(ano))
        base = dict(ano=ano, status="", datasets=0, linhas=0, avisos=0, segundos=0.0, detalhe="")
        if r["status"] != "ok":
            resumo.append({**base, "status": "sem PDF", "detalhe": r["status"]})
            continue
        script = os.path.join(CODIGO, "anos", f"ano_{ano}.py")
        if not os.path.exists(script):
            resumo.append({**base, "status": "sem script", "detalhe": "não há extrator para este ano"})
            continue
        assinatura = dict(pdf=r["sha256"], codigo=_sha_textos(utils, script))
        anterior = man.get(str(ano), {})
        if (not forcar and anterior.get("pdf") == assinatura["pdf"] and anterior.get("codigo") == assinatura["codigo"]
                and glob.glob(os.path.join(destino, "*.csv"))):
            resumo.append({**base, "status": "reaproveitado", "datasets": anterior.get("datasets", 0),
                           "linhas": anterior.get("linhas", 0), "avisos": anterior.get("avisos", 0),
                           "detalhe": f"extraído em {anterior.get('quando', '?')}"})
            if mostrar_progresso:
                print(f"{ano}  reaproveitado (PDF e código sem mudança)")
            continue

        if mostrar_progresso:
            print(f"{ano}  extraindo...{' (com OCR, 1 a 3 min)' if ano in (2022, 2023) else ''}", end="", flush=True)
        log = io.StringIO()
        t0 = time.time()
        staging = tempfile.mkdtemp(prefix=f"etl_{ano}_")
        try:
            info = _extrair_um_ano(ano, r["_caminho"], staging, ocr_lang, log)
            gerados = os.path.join(staging, str(ano))
            if os.path.isdir(destino):
                shutil.rmtree(destino)
            shutil.copytree(gerados, destino)
            avisos = [l for l in log.getvalue().splitlines() if "AVISO" in l or "revisar" in l.lower()]
            seg = round(time.time() - t0, 1)
            item = {**base, "status": "ok", **info, "avisos": len(avisos), "segundos": seg,
                    "detalhe": " | ".join(a.strip()[:90] for a in avisos[:3])}
            man[str(ano)] = {**assinatura, **info, "avisos": len(avisos),
                             "quando": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
            _gravar_manifesto(cam, man)
            if mostrar_progresso:
                print(f"\r{ano}  ok: {info['datasets']} tabelas, {info['linhas']} linhas em {seg:.0f} s"
                      + (f"  ({len(avisos)} aviso(s), ver log)" if avisos else ""))
        except Exception as e:
            log.write("\n" + traceback.format_exc())
            item = {**base, "status": "erro", "segundos": round(time.time() - t0, 1),
                    "detalhe": f"{type(e).__name__}: {e}"[:200]}
            if mostrar_progresso:
                print(f"\r{ano}  erro: {item['detalhe']}  (a extração anterior, se houver, foi mantida)")
        finally:
            shutil.rmtree(staging, ignore_errors=True)
            with open(os.path.join(cam.logs, f"extracao_{ano}.log"), "w", encoding="utf-8") as f:
                f.write(log.getvalue())
        resumo.append(item)
    return pd.DataFrame(resumo)


# TRANSFORM
def consolidar(cam: Caminhos) -> pd.DataFrame:
    """TRANSFORM 1 (bronze -> prata): junta os anos em séries com nomes padronizados."""
    if not glob.glob(os.path.join(cam.datasets, "20[0-9][0-9]", "*.csv")):
        raise RuntimeError(f"Nenhum dado extraído em {cam.datasets}. Confira se os PDFs estão em {cam.pdfs} "
                           "e rode de novo a etapa Extract.")
    for velho in glob.glob(os.path.join(cam.consolidado, "*.*")):   # a camada prata é refeita inteira
        os.remove(velho)
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        runpy.run_path(os.path.join(CODIGO, "consolidacao.py"), init_globals=dict(SAIDA=cam.datasets),
                       run_name="__main__")
    with open(os.path.join(cam.logs, "consolidacao.log"), "w", encoding="utf-8") as f:
        f.write(log.getvalue())
    return _listar(cam.consolidado)


def gerar_analitico(cam: Caminhos) -> pd.DataFrame:
    """TRANSFORM 2 (prata -> ouro): base limpa usada no painel e nas análises."""
    import preparar_dados as P

    importlib.reload(P)
    for velho in glob.glob(os.path.join(cam.analitico, "*.csv")):   # a camada ouro é refeita inteira
        os.remove(velho)
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        P.executar(cam.datasets, cam.analitico)
    with open(os.path.join(cam.logs, "analitico.log"), "w", encoding="utf-8") as f:
        f.write(log.getvalue())
    return _listar(cam.analitico)


def _listar(pasta: str) -> pd.DataFrame:
    linhas = []
    for arq in sorted(glob.glob(os.path.join(pasta, "*"))):
        if os.path.isdir(arq):
            continue
        linhas.append(dict(arquivo=os.path.basename(arq),
                           linhas=_contar_linhas_csv(arq) if arq.endswith(".csv") else None,
                           tamanho_kb=round(os.path.getsize(arq) / 1024, 1)))
    return pd.DataFrame(linhas)


def _ler_ouro(cam: Caminhos, nome: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(cam.analitico, f"{nome}.csv"))


# Qualidade
CHAVES = {
    "atrativos_mensal": ["ano", "mes_num", "atrativo"],
    "atrativos_anual": ["ano", "atrativo"],
    "ocupacao_mensal": ["ano", "mes_num"],
    "capacidade_tipo": ["ano", "tipo"],
    "capacidade_regiao": ["ano", "regiao"],
    "cits_origem_anual": ["ano"],
    "procedencia_estados": ["ano", "uf"],
    "procedencia_paises": ["ano", "pais"],
    "disque_turismo_mensal": ["ano", "mes_num", "canal"],
    "disque_turismo_anual": ["ano", "canal"],
    "estrada_real_mensal": ["ano", "mes_num", "indicador"],
    "turismo_pedagogico": ["ano", "atrativo"],
}
# Atrativos presentes em todos os relatórios (mesma lista de preparar_dados.ANCORAS)
ANCORAS_PAINEL = [
    "Museu Imperial", "Museu Casa de Santos Dumont", "Centro de Experiência Cervejeira Bohemia",
    "Museu Casa do Colono", "Centro Cultural Estação Nogueira", "Casa Stefan Zweig",
]
FAIXAS = [  # (tabela, coluna, mínimo, máximo)
    ("atrativos_mensal", "visitantes", 0, None), ("atrativos_anual", "visitantes", 0, None),
    ("ocupacao_mensal", "taxa_media_pct", 0, 100), ("ocupacao_mensal", "distrito_1_pct", 0, 100),
    ("ocupacao_mensal", "distritos_2a5_pct", 0, 100), ("procedencia_estados", "pct", 0, 100),
    ("procedencia_paises", "pct", 0, 100), ("cits_origem_anual", "total", 0, None),
    ("capacidade_tipo", "leitos", 0, None), ("disque_turismo_mensal", "atendimentos", 0, None),
    ("turismo_pedagogico", "pct_escolar", 0, 100),
]


def checar_qualidade(cam: Caminhos, resumo_extracao: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Regras de qualidade da camada ouro e lista de valores de OCR a conferir no PDF.

    Devolve (relatorio, ocr_para_revisar) e grava ambos em qualidade/.
    """
    regras = []

    def add(etapa, regra, ok, detalhe="", nivel="atenção", tolerancia=""):
        if isinstance(ok, str) and not detalhe:
            detalhe = "nenhum caso"
        regras.append(dict(etapa=etapa, regra=regra, tolerancia=tolerancia,
                           resultado=ok if isinstance(ok, str) else ("ok" if ok else nivel), detalhe=detalhe))

    # 1. extração
    if resumo_extracao is not None and len(resumo_extracao):
        erros = resumo_extracao[resumo_extracao["status"].isin(["erro", "sem PDF", "sem script"])]
        add("extração", "todos os anos pedidos foram extraídos", erros.empty,
            ", ".join(f"{a}: {s}" for a, s in zip(erros["ano"], erros["status"])), nivel="falha")

    # 2. arquivos da camada ouro
    tabelas = {}
    for nome in CHAVES:
        arq = os.path.join(cam.analitico, f"{nome}.csv")
        if os.path.exists(arq):
            tabelas[nome] = pd.read_csv(arq)
    faltando = sorted(set(CHAVES) - set(tabelas))
    add("ouro", "todas as tabelas analíticas foram geradas", not faltando,
        ("sem dados de origem para: " + ", ".join(faltando)) if faltando else "")

    # 3. chaves únicas
    for nome, chave in CHAVES.items():
        if nome in tabelas:
            dup = int(tabelas[nome].duplicated(chave).sum())
            add("ouro", f"{nome}: sem duplicatas em ({', '.join(chave)})", dup == 0, f"{dup} linha(s) duplicada(s)" if dup else "")

    # 4. faixas válidas
    for nome, col, lo, hi in FAIXAS:
        if nome in tabelas and col in tabelas[nome]:
            v = pd.to_numeric(tabelas[nome][col], errors="coerce").dropna()
            fora = v[(v < lo) | ((v > hi) if hi is not None else False)]
            faixa = f"[{lo}, {hi}]" if hi is not None else f"≥ {lo}"
            add("ouro", f"{nome}.{col} dentro de {faixa}", fora.empty, f"{len(fora)} valor(es) fora" if len(fora) else "")

    # 5. consistência entre colunas e tabelas
    if "cits_origem_anual" in tabelas:
        c = tabelas["cits_origem_anual"]
        dif = (c["nacionais"] + c["internacionais"] - c["total"]).abs()
        add("ouro", "CITs: nacionais + internacionais = total impresso", bool((dif == 0).all()),
            ", ".join(f"{a}: dif. {d:.0f}" for a, d in zip(c["ano"], dif) if d), tolerancia="0")
    if "procedencia_estados" in tabelas:
        e = tabelas["procedencia_estados"]
        e = e[e["cobertura"] == "todos os estados"]
        soma = e.groupby("ano")["pct"].sum()
        ruins = soma[(soma - 100).abs() > 1]
        add("ouro", "Estados: percentuais somam ~100% por ano", ruins.empty,
            ", ".join(f"{a}: {v:.1f}%" for a, v in ruins.items()), tolerancia="±1 p.p. (arredondamento)")
    if {"atrativos_mensal", "atrativos_anual"} <= set(tabelas):
        m = tabelas["atrativos_mensal"].dropna(subset=["visitantes"])
        cheios = m.groupby(["ano", "atrativo"]).agg(soma=("visitantes", "sum"), n=("visitantes", "count")).reset_index()
        cheios = cheios[cheios["n"] == 12]
        a = tabelas["atrativos_anual"]
        a = a[a["origem_valor"] != "soma dos meses"].merge(cheios, on=["ano", "atrativo"])
        a["dif_pct"] = 100 * (a["soma"] - a["visitantes"]).abs() / a["visitantes"].where(a["visitantes"] > 0)
        div = a[a["dif_pct"] > 1]
        add("ouro", "Atrativos: soma dos 12 meses ≈ total publicado", div.empty,
            "; ".join(f"{r.atrativo} {r.ano} ({r.dif_pct:.0f}%)" for r in div.itertuples()), tolerancia="±1%")
        dif = a[(a["soma"] - a["visitantes"]).abs() > 0.6]
        add("ouro", "Atrativos: casos em que a soma dos 12 meses difere do total publicado",
            "informativo", "; ".join(f"{r.atrativo} {r.ano}: soma {r.soma:.0f} × total {r.visitantes:.0f}"
                                     for r in dif.itertuples()), tolerancia="0 (lista as diferenças dentro de ±1%)")
    if "atrativos_mensal" in tabelas:
        pq = tabelas["atrativos_mensal"]
        pq = pq[pq["atrativo"].str.startswith("PARNASO")].pivot_table(index=["ano", "mes_num"], columns="atrativo",
                                                                      values="visitantes", aggfunc="first")
        sedes = [c for c in pq.columns if "– sede " in c]
        if len(sedes) == 3 and "PARNASO – total das 3 sedes" in pq:
            cc = pq.dropna()
            ruins = cc[(cc[sedes].sum(axis=1) - cc["PARNASO – total das 3 sedes"]).abs() > 0.6]
            add("ouro", "PARNASO: total das 3 sedes = soma das sedes (mês a mês)", ruins.empty,
                ", ".join(f"{m:02d}/{a}" for a, m in ruins.index), tolerancia="0")
    if {"atrativos_anual", "turismo_pedagogico"} <= set(tabelas):   # o mesmo número aparece em duas tabelas
        a = tabelas["atrativos_anual"][["ano", "atrativo", "visitantes"]]
        t = tabelas["turismo_pedagogico"][["ano", "atrativo", "visitacao_total"]].dropna()
        m = a.merge(t, on=["ano", "atrativo"])
        dif = m[(m["visitantes"] - m["visitacao_total"]).abs() > 0.6]
        add("ouro", f"Visitação do atrativo × visitação total no turismo pedagógico ({len(m)} pares ano-atrativo)",
            "informativo", "; ".join(f"{r.atrativo} {r.ano}: {r.visitantes:.0f} × {r.visitacao_total:.0f}"
                                     for r in dif.itertuples()),
            tolerancia="0 (as diferenças estão impressas nos relatórios e são mantidas)")
    if "ocupacao_mensal" in tabelas:
        n = tabelas["ocupacao_mensal"].groupby("ano").size()
        add("ouro", "Ocupação: 12 meses em todos os anos", bool((n == 12).all()),
            ", ".join(f"{a}: {k} meses" for a, k in n[n != 12].items()), tolerancia="0")
    if "atrativos_mensal" in tabelas:   # completude dos atrativos-âncora (informativo: o relatório pode não ter o mês)
        m = tabelas["atrativos_mensal"].dropna(subset=["visitantes"])
        m = m[m["atrativo"].isin(ANCORAS_PAINEL)]
        n = m.groupby(["atrativo", "ano"]).size()
        add("ouro", "Atrativos-âncora: meses com dado por ano (anos com série mensal)", "informativo",
            "; ".join(f"{t} {a}: {k} meses" for (t, a), k in n[n < 12].items()), tolerancia="12 meses")

    # 6. OCR a revisar (bronze: linhas com ocr_confere = False)
    revisar = []
    for arq in sorted(glob.glob(os.path.join(cam.datasets, "20[0-9][0-9]", "*.csv"))):
        d = pd.read_csv(arq, sep=";", decimal=",", encoding="utf-8-sig")
        if "ocr_confere" not in d:
            continue
        ruins = d[d["ocr_confere"].astype(str).str.lower().isin(["false", "0"])]
        if ruins.empty:
            continue
        rot = next((c for c in ("indicador", "rotulo", "atrativo", "periodo", "nome") if c in ruins), ruins.columns[0])
        cols_mes = [c for c in ruins.columns if c in ("mes", "mes_num")]
        for _, r in ruins.iterrows():
            revisar.append(dict(ano=int(os.path.basename(os.path.dirname(arq))), dataset=os.path.basename(arq)[:-4],
                                linha=str(r[rot]), mes=r[cols_mes[0]] if cols_mes else None,
                                pagina=r.get("fonte_pagina"), tabela=r.get("fonte_tabela")))
    ocr = pd.DataFrame(revisar, columns=["ano", "dataset", "linha", "mes", "pagina", "tabela"])
    ocr_linhas = ocr.drop_duplicates(["ano", "dataset", "linha"]) if len(ocr) else ocr
    add("bronze", "linhas lidas por OCR fecham a conferência (soma dos meses = total; CAGED: saldo = admissões − desligamentos)",
        ocr.empty, f"{len(ocr_linhas)} linha(s) de tabela para revisar no PDF (ver qualidade/ocr_para_revisar.csv)"
        if len(ocr_linhas) else "", tolerancia="0,6 (arredondamento)")

    # 7. células de OCR trocadas pela reconciliação (diferem da leitura da configuração principal)
    ajustes, n_celulas = [], 0
    for arq in sorted(glob.glob(os.path.join(cam.datasets, "20[0-9][0-9]", "*.csv"))):
        d = pd.read_csv(arq, sep=";", decimal=",", encoding="utf-8-sig", dtype={"ocr_celulas_ajustadas": str})
        if "ocr_celulas_ajustadas" not in d:   # só as tabelas em formato largo (como impressas)
            continue
        rot = next((c for c in ("indicador", "rotulo", "periodo") if c in d), d.columns[0])
        num_cols = [c for c in d.columns if c not in (rot, "ocr_confere", "ocr_ajustado", "ocr_celulas_ajustadas",
                                                      "ocr_leitura_original", "fonte_relatorio", "fonte_pagina", "fonte_tabela")]
        n_celulas += int(d[num_cols].notna().sum().sum())
        for _, r in d[d["ocr_celulas_ajustadas"].fillna("") != ""].iterrows():
            lidos = dict(x.split("=", 1) for x in str(r["ocr_leitura_original"]).split("; ") if "=" in x)
            for col in str(r["ocr_celulas_ajustadas"]).split(", "):
                ajustes.append(dict(ano=int(os.path.basename(os.path.dirname(arq))), dataset=os.path.basename(arq)[:-4],
                                    linha=str(r[rot]), coluna=col, valor_lido=lidos.get(col, ""), valor_final=r.get(col),
                                    linha_fecha=r.get("ocr_confere"), pagina=r.get("fonte_pagina"), tabela=r.get("fonte_tabela")))
    aj = pd.DataFrame(ajustes, columns=["ano", "dataset", "linha", "coluna", "valor_lido", "valor_final",
                                        "linha_fecha", "pagina", "tabela"])
    add("bronze", "células de OCR trocadas pela reconciliação (conferir 100% no PDF)", "informativo",
        f"{len(aj)} de {n_celulas} células numéricas lidas por OCR, em {aj.groupby(['dataset', 'linha']).ngroups if len(aj) else 0} "
        "linha(s) (ver qualidade/ocr_ajustes.csv)")
    aj.to_csv(os.path.join(cam.qualidade, "ocr_ajustes.csv"), index=False, sep=";", encoding="utf-8-sig")

    rel = pd.DataFrame(regras)
    rel.to_csv(os.path.join(cam.qualidade, "relatorio_qualidade.csv"), index=False, sep=";", encoding="utf-8-sig")
    ocr_linhas.to_csv(os.path.join(cam.qualidade, "ocr_para_revisar.csv"), index=False, sep=";", encoding="utf-8-sig")
    return rel, ocr_linhas


# LOAD
VIEWS = {
    "vw_visitacao_ancoras_anual": """
        SELECT ano, SUM(visitantes) AS visitantes, COUNT(*) AS atrativos
        FROM atrativos_anual WHERE ancora = 1 GROUP BY ano HAVING COUNT(*) = 6 ORDER BY ano""",
    "vw_ocupacao_anual": """
        SELECT ano, ROUND(AVG(taxa_media_pct), 2) AS taxa_media_pct,
               ROUND(AVG(distrito_1_pct), 2) AS distrito_1_pct, ROUND(AVG(distritos_2a5_pct), 2) AS distritos_2a5_pct
        FROM ocupacao_mensal GROUP BY ano ORDER BY ano""",
    "vw_capacidade_total": """
        SELECT ano, SUM(mhs) AS mhs, SUM(uhs) AS uhs, SUM(leitos) AS leitos
        FROM capacidade_tipo GROUP BY ano ORDER BY ano""",
}


def carregar_sqlite(cam: Caminhos, execucao: dict | None = None) -> pd.DataFrame:
    """LOAD: grava as camadas ouro (tabelas com o nome do CSV) e prata (prefixo `prata_`) num banco SQLite."""
    caminho = os.path.join(cam.banco, "turismo_petropolis.db")
    tmp = caminho + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    catalogo = []
    try:
        for camada, pasta, prefixo, leitura in [
            ("ouro", cam.analitico, "", dict()),
            ("prata", cam.consolidado, "prata_", dict(sep=";", decimal=",", encoding="utf-8-sig")),
        ]:
            for arq in sorted(glob.glob(os.path.join(pasta, "*.csv"))):
                nome = prefixo + os.path.basename(arq)[:-4]
                d = pd.read_csv(arq, **leitura)
                d.to_sql(nome, con, index=False)
                if "ano" in d:
                    con.execute(f'CREATE INDEX "ix_{nome}_ano" ON "{nome}" (ano)')
                catalogo.append(dict(tabela=nome, camada=camada, linhas=len(d), colunas=", ".join(d.columns)))
        for nome, sql in VIEWS.items():
            with contextlib.suppress(sqlite3.Error):
                con.execute(f"CREATE VIEW {nome} AS {sql}")
                catalogo.append(dict(tabela=nome, camada="visão", linhas=None, colunas=""))
        pd.DataFrame(catalogo).to_sql("_catalogo", con, index=False)
        if execucao:
            pd.DataFrame([{k: json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, (dict, list)) else v
                           for k, v in execucao.items()}]).to_sql("_execucao", con, index=False)
        con.commit()
    finally:
        con.close()
    os.replace(tmp, caminho)
    return pd.DataFrame(catalogo)


def exportar_parquet(cam: Caminhos) -> pd.DataFrame:
    """LOAD: cópia da camada ouro em Parquet (leitura rápida e tipos preservados)."""
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        print("pyarrow não está instalado; Parquet ignorado.")
        return pd.DataFrame()
    destino = os.path.join(cam.banco, "parquet")
    os.makedirs(destino, exist_ok=True)
    linhas = []
    for arq in sorted(glob.glob(os.path.join(cam.analitico, "*.csv"))):
        d = pd.read_csv(arq)
        saida = os.path.join(destino, os.path.basename(arq)[:-4] + ".parquet")
        d.to_parquet(saida, index=False)
        linhas.append(dict(arquivo=os.path.basename(saida), linhas=len(d), tamanho_kb=round(os.path.getsize(saida) / 1024, 1)))
    return pd.DataFrame(linhas)


def empacotar(cam: Caminhos, destino_dir: str = "/content") -> str:
    """Zip com tudo o que o ETL produziu (sem os PDFs)."""
    nome = f"turismo_petropolis_ETL_{dt.datetime.now():%Y-%m-%d}.zip"
    caminho = os.path.join(destino_dir, nome)
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        for pasta in (cam.datasets, cam.qualidade, cam.banco, cam.etl):
            for raiz, _, arquivos in os.walk(pasta):
                for a in arquivos:
                    if a.endswith(".tmp"):
                        continue
                    p = os.path.join(raiz, a)
                    z.write(p, os.path.relpath(p, cam.raiz))
    return caminho


def atualizar_github(cam: Caminhos, repo: str, token: str, branch: str = "main", pasta_repo: str = "data",
                     url_base: str = "https://github.com") -> str:
    """Envia a camada ouro para a pasta `data/` do repositório do painel (o Streamlit Cloud republica sozinho)."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        raise ValueError("Informe o repositório como usuario/nome-do-repo")
    url = f"{url_base}/{repo}.git"
    if token and url.startswith("https://"):
        url = url.replace("https://", f"https://x-access-token:{token}@", 1)
    trabalho = tempfile.mkdtemp(prefix="repo_painel_")

    def git(*args):
        r = subprocess.run(["git", *args], cwd=trabalho, capture_output=True, text=True)
        if r.returncode != 0:
            msg = (r.stderr or r.stdout).replace(token, "***") if token else (r.stderr or r.stdout)
            raise RuntimeError(f"git {args[0]} falhou: {msg.strip()[:400]}")
        return r.stdout

    try:
        git("clone", "--depth", "1", "--branch", branch, url, ".")
        destino = os.path.join(trabalho, pasta_repo)
        os.makedirs(destino, exist_ok=True)
        for arq in glob.glob(os.path.join(cam.analitico, "*.csv")):
            shutil.copy2(arq, destino)
        git("add", pasta_repo)
        if not git("status", "--porcelain").strip():
            return "Nenhuma mudança: o repositório já tinha estes dados."
        git("-c", "user.name=ETL Colab", "-c", "user.email=etl@colab.local",
            "commit", "-m", f"Atualiza dados do painel (ETL {dt.datetime.now():%Y-%m-%d %H:%M})")
        git("push", "origin", branch)
        return f"Dados enviados para {repo} ({branch}/{pasta_repo})."
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)


def registrar_execucao(cam: Caminhos, info: dict) -> str:
    caminho = os.path.join(cam.logs, f"execucao_{dt.datetime.now():%Y%m%d_%H%M%S}.json")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=1, default=str)
    return caminho
