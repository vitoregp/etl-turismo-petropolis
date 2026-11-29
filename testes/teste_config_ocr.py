"""
Teste das configurações de OCR contra um gabarito transcrito à mão.

O que faz
  1. Para cada tabela-imagem dos relatórios de 2022 e 2023, localiza a grade e recorta as células
     (mesma função do pipeline: petro_utils.ocr_grade).
  2. Lê cada célula numérica com cada configuração de OCR (a principal, OCR_NUM, e as alternativas,
     OCR_ALT), SEM a reconciliação pela soma, e compara com o gabarito (testes/gabarito_ocr.csv).
  3. Opcional (--datasets): compara também o valor final gravado pelo pipeline (camada bronze, depois
     da reconciliação) com o gabarito. É a taxa de erro do OCR no produto final.

Gabarito
  testes/gabarito_ocr.csv tem uma linha por célula: ano; pagina; tabela; linha; rotulo; coluna; valor.
  Os valores foram transcritos da imagem da página, sem usar a saída do OCR, e conferidos pelas
  somas impressas (meses = total; sedes = PARNASO geral; Tabela 27: colunas = linha ANO 2022 e
  saldo = admissões - desligamentos). Célula vazia no relatório = valor vazio.

Uso (na raiz do repositório, depois de gravar o código em /content/etl pela seção 2 do notebook):
  python testes/teste_config_ocr.py --pdfs /content/drive/MyDrive/UCP_turismo/pdfs \
         --datasets /content/drive/MyDrive/UCP_turismo/datasets --codigo /content/etl

Saídas (testes/resultados/):
  acuracia_por_configuracao.csv   acertos por configuração (com intervalo de confiança de 95%, Wilson)
  leituras_por_celula.csv          leitura de cada célula em cada configuração (arquivo grande, não versionado)
  leituras_onde_a_principal_erra.csv  as mesmas leituras, só das células em que a configuração principal erra
  acuracia_pipeline.csv            valor final do pipeline × gabarito, por tabela (com --datasets)
  erros_pipeline.csv               células em que o valor final difere do gabarito (com --datasets)
  ambiente.txt                     versões do Tesseract e das bibliotecas usadas no teste
"""
from __future__ import annotations

import argparse
import difflib
import math
import os
import platform
import subprocess
import sys
import time

import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))

# (ano, página do arquivo, índice da imagem na página, id da tabela, dataset largo do pipeline)
TABELAS = [
    (2022, 4, 0, "Quadro 1", "indicadores_mensal_ocr"),
    (2022, 57, 0, "Tabela 27", "caged_emprego_mensal_ocr"),
    (2023, 2, 0, "T1", "atrativos_visitacao_mensal_ocr_largo"),
    (2023, 3, 0, "T2", "entretenimento_mensal_ocr_largo"),
    (2023, 5, 0, "T3", "atrativos_naturais_mensal_ocr_largo"),
    (2023, 7, -1, "T4", "cits_mensal_ocr_largo"),
]
NOME_PDF = "Desempenho_do_Turismo_de_Petropolis_{ano}.pdf"


def wilson(acertos: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = acertos / n
    den = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / den
    meio = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return 100 * (centro - meio), 100 * (centro + meio)


def igual(a, b) -> bool:
    va, vb = (a != a or a is None), (b != b or b is None)      # vazio / NaN
    if va or vb:
        return va and vb
    return abs(float(a) - float(b)) < 1e-9


def _sem_acento(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def alinhar(rotulos_lidos: list[str], rotulos_gab: list[str], corte: float = 0.5) -> dict[int, int]:
    """Casa, na ordem, as linhas da grade com as linhas do gabarito pelo rótulo (ignora cabeçalhos)."""
    par, j = {}, 0
    for i, r in enumerate(rotulos_lidos):
        if j >= len(rotulos_gab):
            break
        sim = difflib.SequenceMatcher(None, _sem_acento(r), _sem_acento(rotulos_gab[j])).ratio()
        if sim >= corte:
            par[i] = j
            j += 1
    return par


def config_txt(cfg) -> str:
    res, esc, lim, lang = cfg
    return f"{res} dpi, ampliação ×{esc}, " + (f"limiar {lim}, " if lim else "sem limiar, ") + f"modelo '{lang}'"


def ambiente(U) -> str:
    import pdfplumber
    import pytesseract
    import PIL
    try:
        tess = subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    except Exception:
        tess = "?"
    return "\n".join([
        f"data: {time.strftime('%Y-%m-%d %H:%M')}",
        f"python: {platform.python_version()} ({platform.system()})",
        f"tesseract: {tess}",
        f"pytesseract: {pytesseract.__version__}",
        f"pdfplumber: {pdfplumber.__version__}",
        f"Pillow: {PIL.__version__}",
        f"pandas: {pd.__version__}",
        f"configuração principal (OCR_NUM): {config_txt(U.OCR_NUM)}",
    ])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdfs", required=True, help="pasta com Desempenho_do_Turismo_de_Petropolis_<ano>.pdf")
    ap.add_argument("--codigo", default="/content/etl", help="pasta com petro_utils.py (código do pipeline)")
    ap.add_argument("--datasets", help="pasta datasets/ do pipeline, para avaliar o valor final (opcional)")
    ap.add_argument("--gabarito", default=os.path.join(AQUI, "gabarito_ocr.csv"))
    ap.add_argument("--saida", default=os.path.join(AQUI, "resultados"))
    ap.add_argument("--so-pipeline", action="store_true", help="pula a releitura por configuração")
    a = ap.parse_args()

    sys.path.insert(0, a.codigo)
    import pdfplumber
    import petro_utils as U

    os.makedirs(a.saida, exist_ok=True)
    gab = pd.read_csv(a.gabarito, sep=";", dtype={"valor": str})
    gab["valor"] = pd.to_numeric(gab["valor"], errors="coerce")
    configs = [("principal", U.OCR_NUM)] + [(f"alt{i + 1:02d}", c) for i, c in enumerate(U.OCR_ALT)]

    leituras = []
    if not a.so_pipeline:
        for ano, pag, n_img, tab, _ in TABELAS:
            g = gab[(gab["ano"] == ano) & (gab["tabela"] == tab)]
            colunas = list(dict.fromkeys(g["coluna"]))
            rot_gab = list(dict.fromkeys(g["rotulo"]))
            pdf = pdfplumber.open(os.path.join(a.pdfs, NOME_PDF.format(ano=ano)))
            page = pdf.pages[pag - 1]
            bbox = U.bbox_imagem(page, n=n_img)
            t0 = time.time()
            grade = U.ocr_grade(page, bbox)
            par = alinhar([r[0]["texto"] for r in grade], rot_gab)
            faltam = [rot_gab[j] for j in range(len(rot_gab)) if j not in par.values()]
            print(f"{ano} {tab}: {len(par)}/{len(rot_gab)} linhas do gabarito localizadas na grade"
                  + (f" (faltam: {faltam})" if faltam else ""))
            for i, j in par.items():
                celulas = grade[i][1:]
                for k, col in enumerate(colunas):
                    ref = g[(g["rotulo"] == rot_gab[j]) & (g["coluna"] == col)]["valor"].iloc[0]
                    if k >= len(celulas):
                        for nome, cfg in configs:
                            leituras.append(dict(ano=ano, tabela=tab, linha=j + 1, rotulo=rot_gab[j], coluna=col,
                                                 gabarito=ref, config=nome, texto="(célula não encontrada)",
                                                 valor=float("nan"), acerto=False))
                        continue
                    c = celulas[k]
                    for nome, (res, esc, lim, lang) in configs:
                        txt = c["texto"] if nome == "principal" else \
                            U._ocr_celula(page, c["box"], res, esc, lim, False, lang, bbox)
                        v = U._com_sinal(U.num(U._limpa_num(txt, False)), c.get("neg", False))
                        leituras.append(dict(ano=ano, tabela=tab, linha=j + 1, rotulo=rot_gab[j], coluna=col,
                                             gabarito=ref, config=nome, texto=txt, valor=v, acerto=igual(v, ref)))
            print(f"   {len(par) * len(colunas)} células × {len(configs)} configurações em {time.time() - t0:.0f} s")
            pdf.close()

        lei = pd.DataFrame(leituras)
        lei.to_csv(os.path.join(a.saida, "leituras_por_celula.csv"), index=False, sep=";", encoding="utf-8-sig")
        chave = ["ano", "tabela", "linha", "coluna"]
        erradas = lei[(lei["config"] == "principal") & ~lei["acerto"]][chave]
        lei.merge(erradas, on=chave).to_csv(os.path.join(a.saida, "leituras_onde_a_principal_erra.csv"),
                                             index=False, sep=";", encoding="utf-8-sig")
        n_gab = len(gab)
        linhas = []
        for nome, cfg in configs:
            s = lei[lei["config"] == nome]
            ac = int(s["acerto"].sum())
            lo, hi = wilson(ac, n_gab)
            linhas.append(dict(config=nome, descricao=config_txt(cfg), celulas_gabarito=n_gab,
                               celulas_lidas=len(s), acertos=ac, acuracia_pct=round(100 * ac / n_gab, 2),
                               ic95_inf=round(lo, 2), ic95_sup=round(hi, 2)))
        alguma = lei.groupby(["ano", "tabela", "linha", "coluna"])["acerto"].any()
        ac = int(alguma.sum())
        lo, hi = wilson(ac, n_gab)
        linhas.append(dict(config="qualquer uma", descricao="pelo menos uma das configurações acerta",
                           celulas_gabarito=n_gab, celulas_lidas=len(alguma), acertos=ac,
                           acuracia_pct=round(100 * ac / n_gab, 2), ic95_inf=round(lo, 2), ic95_sup=round(hi, 2)))
        res = pd.DataFrame(linhas)
        res.to_csv(os.path.join(a.saida, "acuracia_por_configuracao.csv"), index=False, sep=";", encoding="utf-8-sig")
        print(res.to_string(index=False))

    if a.datasets:
        avaliar_pipeline(a, gab)

    with open(os.path.join(a.saida, "ambiente.txt"), "w", encoding="utf-8") as f:
        f.write(ambiente(U) + "\n")


def avaliar_pipeline(a, gab: pd.DataFrame) -> None:
    """Valor final gravado pelo pipeline (bronze, tabela larga) × gabarito."""
    linhas, erros = [], []
    for ano, pag, _, tab, dataset in TABELAS:
        g = gab[(gab["ano"] == ano) & (gab["tabela"] == tab)]
        colunas = list(dict.fromkeys(g["coluna"]))
        rot_gab = list(dict.fromkeys(g["rotulo"]))
        arq = os.path.join(a.datasets, str(ano), f"{dataset}.csv")
        if not os.path.exists(arq):
            print(f"{ano} {tab}: {arq} não encontrado")
            continue
        d = pd.read_csv(arq, sep=";", decimal=",", encoding="utf-8-sig")
        rot = next(c for c in ("indicador", "periodo", "rotulo") if c in d)
        par = alinhar(d[rot].astype(str).tolist(), rot_gab, corte=0.4)
        ok = n = 0
        for j, r in enumerate(rot_gab):
            i = next((i for i, jj in par.items() if jj == j), None)
            for col in colunas:
                ref = g[(g["rotulo"] == r) & (g["coluna"] == col)]["valor"].iloc[0]
                n += 1
                v = d.iloc[i][col] if i is not None and col in d else float("nan")
                v = pd.to_numeric(v, errors="coerce")
                if i is None:
                    erros.append(dict(ano=ano, tabela=tab, pagina=pag, rotulo=r, coluna=col, gabarito=ref,
                                      pipeline="(linha não extraída)", tipo="linha ausente"))
                elif igual(v, ref):
                    ok += 1
                else:
                    trocada = col in str(d.iloc[i].get("ocr_celulas_ajustadas", "")).split(", ")
                    erros.append(dict(ano=ano, tabela=tab, pagina=pag, rotulo=r, coluna=col, gabarito=ref, pipeline=v,
                                      tipo="trocada pela reconciliação" if trocada else "leitura principal"))
        aus = sum(1 for e in erros if e["ano"] == ano and e["tabela"] == tab and e["tipo"] == "linha ausente")
        lo, hi = wilson(ok, n)
        linhas.append(dict(ano=ano, tabela=tab, pagina=pag, dataset=dataset, celulas=n, corretas=ok,
                           erradas=n - ok - aus, celulas_de_linhas_ausentes=aus,
                           acuracia_pct=round(100 * ok / n, 2), ic95_inf=round(lo, 2), ic95_sup=round(hi, 2)))
    t = pd.DataFrame(linhas)
    if len(t):
        tot = dict(ano="", tabela="todas", pagina="", dataset="", celulas=int(t["celulas"].sum()),
                   corretas=int(t["corretas"].sum()), erradas=int(t["erradas"].sum()),
                   celulas_de_linhas_ausentes=int(t["celulas_de_linhas_ausentes"].sum()))
        lo, hi = wilson(tot["corretas"], tot["celulas"])
        tot.update(acuracia_pct=round(100 * tot["corretas"] / tot["celulas"], 2), ic95_inf=round(lo, 2), ic95_sup=round(hi, 2))
        t = pd.concat([t, pd.DataFrame([tot])], ignore_index=True)
    t.to_csv(os.path.join(a.saida, "acuracia_pipeline.csv"), index=False, sep=";", encoding="utf-8-sig")
    pd.DataFrame(erros, columns=["ano", "tabela", "pagina", "rotulo", "coluna", "gabarito", "pipeline", "tipo"]) \
        .to_csv(os.path.join(a.saida, "erros_pipeline.csv"), index=False, sep=";", encoding="utf-8-sig")
    print("\nValor final do pipeline × gabarito")
    print(t.to_string(index=False))
    if erros:
        print(pd.DataFrame(erros).to_string(index=False))


if __name__ == "__main__":
    main()
