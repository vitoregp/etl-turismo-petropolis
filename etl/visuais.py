"""
Recursos visuais da apresentação do ETL "Desempenho do Turismo de Petrópolis".

Este módulo SÓ LÊ o que o pipeline já gravou (PDFs, camadas bronze/prata/ouro, relatório de
qualidade e banco) e desenha cartões, gráficos e o mapa. Ele não grava nem altera nenhum dado,
então pode ser removido sem afetar o ETL.

Uso no notebook:
    import visuais as V
    V.etapa("extract")                      # faixa "você está aqui" do pipeline
    V.do_pdf_ao_dataset(cam, 2019, "atrativos_visitacao_mensal", pdfs)
    V.placar_qualidade(qualidade, ocr_revisar)
    V.mapa_atrativos(cam, ano=2025)
"""
from __future__ import annotations

import base64
import glob
import html
import io
import math
import os
import re
import unicodedata

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import HTML, display

# ---------------------------------------------------------------------------------------------
# Paleta (validada para daltonismo nas posições adjacentes) e tinta
# ---------------------------------------------------------------------------------------------
AZUL, LARANJA, AQUA, AMARELO = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
MAGENTA, VERDE, VIOLETA, VERMELHO = "#e87ba4", "#008300", "#6250d6", "#e34948"
SEQ_AZUL = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5",
            "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]
OK, ATENCAO, FALHA = "#0ca30c", "#fab219", "#d03b3b"
TINTA, TINTA2, MUDO = "#0b0b0b", "#52514e", "#898781"
GRADE, BASE, SUPERFICIE, PLANO = "#e1e0d9", "#c3c2b7", "#fcfcfb", "#f9f9f7"
BRONZE, PRATA, OURO = "#a8683a", "#8c96a0", "#c9971c"
CATEGORIA_COR = {"Histórico-cultural": AZUL, "Natural": VERDE, "Entretenimento cultural": VIOLETA}

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _ocr_trocas(qualidade: pd.DataFrame) -> tuple[str, str]:
    """Células de OCR trocadas pela reconciliação, lidas do relatório de qualidade desta execução."""
    r = qualidade[qualidade["regra"].astype(str).str.startswith("células de OCR trocadas")]
    m = re.match(r"(\d+) de (\d+)", str(r["detalhe"].iloc[0])) if len(r) else None
    if not m:
        return "—", "sem tabelas lidas por OCR nesta execução"
    return f"{_n(int(m[1]))} de {_n(int(m[2]))}", "células de OCR trocadas pela reconciliação (lista em qualidade/)"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10.5, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.edgecolor": BASE, "axes.labelcolor": TINTA2,
    "xtick.color": TINTA2, "ytick.color": TINTA2, "axes.facecolor": SUPERFICIE,
    "figure.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE, "axes.grid": False,
})


# ---------------------------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------------------------
def _n(v, casas: int = 0) -> str:
    """Número no padrão brasileiro: 12.345 / 66,5."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    s = f"{v:,.{casas}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def _sem_acento(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def _tempo(seg: float) -> str:
    if seg < 1:
        return "&lt; 1 s"
    return f"{_n(seg)} s" if seg < 90 else f"{_n(seg / 60, 1)} min"


def _esc(s) -> str:
    return html.escape(str(s))


CSS = f"""
<style>
.vz{{font-family:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;color:{TINTA};
  background:{SUPERFICIE};border:1px solid rgba(11,11,11,.10);border-radius:14px;padding:18px 22px;
  max-width:1120px;box-sizing:border-box;margin:6px 0;line-height:1.4}}
.vz *{{box-sizing:border-box}}
.vz h3{{margin:0 0 2px;font-size:19px;font-weight:700;letter-spacing:-.01em;color:{TINTA}}}
.vz .sub{{color:{TINTA2};font-size:13.5px;margin:0 0 14px}}
.vz .eyebrow{{font-size:11.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:{AZUL};margin-bottom:4px}}
.vz .tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:4px 0 14px}}
.vz .tile{{background:#fff;border:1px solid rgba(11,11,11,.08);border-radius:12px;padding:12px 14px}}
.vz .tile .k{{font-size:12px;color:{TINTA2};margin-bottom:2px}}
.vz .tile .v{{font-size:26px;font-weight:700;letter-spacing:-.02em;color:{TINTA};line-height:1.15}}
.vz .tile .d{{font-size:12px;color:{MUDO};margin-top:2px}}
.vz .pill{{display:inline-flex;align-items:center;gap:5px;border-radius:999px;padding:2px 9px;font-size:12px;
  font-weight:600;white-space:nowrap}}
.vz table.t{{border-collapse:collapse;width:100%;font-size:12.5px;background:#fff;border-radius:10px;overflow:hidden}}
.vz table.t th{{text-align:left;font-weight:600;color:{TINTA2};background:{PLANO};padding:6px 9px;
  border-bottom:1px solid {GRADE};white-space:nowrap}}
.vz table.t td{{padding:5px 9px;border-bottom:1px solid {GRADE};color:{TINTA}}}
.vz table.t td.num{{text-align:right;font-variant-numeric:tabular-nums}}
.vz table.t tr:last-child td{{border-bottom:none}}
.vz .muted{{color:{MUDO}}}
.vz .note{{font-size:12px;color:{TINTA2};margin-top:10px}}
.vz img.chart{{width:100%;height:auto;display:block;border-radius:8px}}
.vz details summary{{cursor:pointer;color:{AZUL};font-size:13px;font-weight:600;margin:8px 0}}
.vz .grid2{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}}
.vz .arrow{{font-size:26px;color:{BASE};display:flex;align-items:center;justify-content:center}}
</style>
"""


def _mostrar(corpo: str) -> None:
    display(HTML(CSS + f'<div class="vz">{corpo}</div>'))


def _cabecalho(titulo: str, subtitulo: str = "", eyebrow: str = "") -> str:
    h = f'<div class="eyebrow">{_esc(eyebrow)}</div>' if eyebrow else ""
    h += f"<h3>{_esc(titulo)}</h3>"
    if subtitulo:
        h += f'<p class="sub">{subtitulo}</p>'
    return h


def _tile(rotulo: str, valor: str, detalhe: str = "", cor: str | None = None) -> str:
    barra = f"border-top:4px solid {cor};" if cor else ""
    d = f'<div class="d">{detalhe}</div>' if detalhe else ""
    return f'<div class="tile" style="{barra}"><div class="k">{_esc(rotulo)}</div><div class="v">{valor}</div>{d}</div>'


def _status(resultado: str) -> str:
    cfg = {"ok": (OK, "✔", "ok", "#fff"), "atenção": (ATENCAO, "⚠", "atenção", TINTA),
           "falha": (FALHA, "✖", "falha", "#fff"), "reaproveitado": ("#e7f0fb", "↺", "reaproveitado", AZUL),
           "erro": (FALHA, "✖", "erro", "#fff")}
    cor, icone, rotulo, tinta = cfg.get(resultado, ("#ecebe7", "•", resultado, TINTA2))
    return f'<span class="pill" style="background:{cor};color:{tinta}">{icone} {_esc(rotulo)}</span>'


def _img_png(fig, largura_max: int | None = None) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=144, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    estilo = f"max-width:{largura_max}px" if largura_max else ""
    return f'<img class="chart" style="{estilo}" src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'


def _img_pil(img, largura_max: int | None = None, borda: bool = True) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    estilo = (f"max-width:{largura_max}px;" if largura_max else "") + \
        (f"border:1px solid {GRADE};" if borda else "")
    return f'<img class="chart" style="{estilo}" src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'


def _eixo_limpo(ax, grade_y: bool = True) -> None:
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    ax.tick_params(length=0)
    if grade_y:
        ax.yaxis.grid(True, color=GRADE, linewidth=0.8)
        ax.set_axisbelow(True)


def _fmt_milhar(ax, eixo: str = "y") -> None:
    f = matplotlib.ticker.FuncFormatter(lambda v, _: _n(v))
    (ax.yaxis if eixo == "y" else ax.xaxis).set_major_formatter(f)


def _tabela_html(df: pd.DataFrame, max_linhas: int = 10, destaques: dict | None = None) -> str:
    """DataFrame -> tabela HTML enxuta (números à direita, padrão brasileiro, NaN como —)."""
    d = df.head(max_linhas)
    def _num(c):
        return pd.api.types.is_numeric_dtype(d[c]) and c not in ("ano", "fonte_relatorio") and not (destaques and c in destaques)
    cab = "".join(f'<th style="text-align:{"right" if _num(c) else "left"}">{_esc(c)}</th>' for c in d.columns)
    linhas = []
    for _, r in d.iterrows():
        tds = []
        for c in d.columns:
            v = r[c]
            if destaques and c in destaques:
                tds.append(f"<td>{destaques[c](v)}</td>")
            elif isinstance(v, (int, np.integer)) and not isinstance(v, bool) and c not in ("ano", "fonte_relatorio"):
                tds.append(f'<td class="num">{_n(v)}</td>')
            elif isinstance(v, (float, np.floating)):
                casas = 0 if (not math.isnan(v) and float(v).is_integer()) else 2
                tds.append(f'<td class="num">{_n(v, casas)}</td>')
            else:
                tds.append(f"<td>{_esc(v)}</td>")
        linhas.append("<tr>" + "".join(tds) + "</tr>")
    resto = (f'<div class="note">… e mais {_n(len(df) - max_linhas)} linhas</div>'
             if len(df) > max_linhas else "")
    return f'<table class="t"><thead><tr>{cab}</tr></thead><tbody>{"".join(linhas)}</tbody></table>{resto}'


def _ler_ouro(cam, nome: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(cam.analitico, f"{nome}.csv"))


def _ler_bronze(cam, ano: int, dataset: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(cam.datasets, str(ano), f"{dataset}.csv"), sep=";", decimal=",",
                       encoding="utf-8-sig")


# ---------------------------------------------------------------------------------------------
# 1. Mapa do pipeline e faixa "você está aqui"
# ---------------------------------------------------------------------------------------------
ETAPAS = [
    # chave, nome, detalhe, cor da camada
    ("pdfs", "PDFs", "11 relatórios", None),
    ("extract", "Extract", "pdfplumber + OCR", BRONZE),
    ("prata", "Transform 1", "consolidação", PRATA),
    ("ouro", "Transform 2", "base analítica", OURO),
    ("qualidade", "Qualidade", "regras automáticas", None),
    ("load", "Load", "SQLite · Parquet", None),
    ("resultados", "Resultados", "gráficos · mapa", None),
]
TEXTO_ETAPA = {
    "pdfs": ("Entrada: os relatórios em PDF",
             "Os relatórios <i>Desempenho do Turismo de Petrópolis</i> (2015–2025), publicados pelo Observatório "
             "Regional do Turismo, são localizados na pasta do Drive e identificados pelo ano.",
             "pdfs/"),
    "extract": ("Extract: PDF → camada bronze",
                "Cada relatório tem um extrator próprio. As tabelas em texto são lidas com <b>pdfplumber</b> pelas "
                "coordenadas das palavras; as tabelas em imagem (2022 e 2023) passam por <b>OCR com Tesseract</b>, "
                "célula a célula, com conferência de somas.",
                "datasets/&lt;ano&gt;/  (um CSV por tabela)"),
    "prata": ("Transform 1: bronze → prata",
              "Junta os anos em séries contínuas e padroniza os nomes de atrativos, estados e países. "
              "Cada linha mantém a origem (relatório, página e tabela).",
              "datasets/consolidado/  (+ Excel)"),
    "ouro": ("Transform 2: prata → ouro",
             "Escolhe o valor oficial de cada ano, corrige leituras impossíveis e monta a base analítica, "
             "a mesma usada no painel.",
             "datasets/analitico/"),
    "qualidade": ("Qualidade dos dados",
                  "Regras automáticas: chaves sem duplicatas, valores dentro de faixas válidas, somas que precisam "
                  "fechar e lista dos valores de OCR que devem ser conferidos no PDF.",
                  "qualidade/"),
    "load": ("Load: banco e arquivos finais",
             "Grava as camadas ouro e prata num banco <b>SQLite</b> com visões prontas, exporta <b>Parquet</b>, "
             "empacota tudo num .zip e, se ativado, envia a base ao GitHub do painel.",
             "banco/"),
    "resultados": ("Resultados",
                   "A camada ouro vira análise: recuperação pós-pandemia, sazonalidade, hospedagem, procedência "
                   "dos visitantes e o mapa dos atrativos.",
                   "gráficos e painel"),
}


def _faixa_pipeline(atual: str | None) -> str:
    chaves = [e[0] for e in ETAPAS]
    i_atual = chaves.index(atual) if atual in chaves else None
    nos = []
    for i, (chave, nome, det, cor_camada) in enumerate(ETAPAS):
        if i_atual is None:
            estado = "todos"
        elif i < i_atual:
            estado = "feito"
        elif i == i_atual:
            estado = "atual"
        else:
            estado = "depois"
        if estado == "atual":
            fundo, borda, tinta, tinta2, sombra = AZUL, AZUL, "#fff", "#e3eefc", "0 4px 14px rgba(42,120,214,.35)"
        elif estado == "feito":
            fundo, borda, tinta, tinta2, sombra = "#eef4fc", "#b7d3f6", TINTA, TINTA2, "none"
        elif estado == "depois":
            fundo, borda, tinta, tinta2, sombra = PLANO, GRADE, MUDO, MUDO, "none"
        else:
            fundo, borda, tinta, tinta2, sombra = "#fff", "#cfcec7", TINTA, TINTA2, "none"
        marca = "✓" if estado == "feito" else str(i + 1)
        cor_marca = AZUL if estado in ("feito", "todos") else ("#fff" if estado == "atual" else MUDO)
        camada = (f'<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:{cor_camada};'
                  f'margin-right:5px;vertical-align:1px;box-shadow:0 0 0 2px {fundo}"></span>' if cor_camada else "")
        nos.append(
            f'<div style="flex:1;min-width:0;background:{fundo};border:1.5px solid {borda};border-radius:12px;'
            f'padding:10px 10px 9px;box-shadow:{sombra};text-align:center">'
            f'<div style="font-size:11.5px;font-weight:700;color:{cor_marca};margin-bottom:2px">{marca}</div>'
            f'<div style="font-size:14px;font-weight:700;color:{tinta};white-space:nowrap;overflow:hidden;'
            f'text-overflow:ellipsis">{camada}{_esc(nome)}</div>'
            f'<div style="font-size:11.5px;color:{tinta2};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'
            f'{_esc(det)}</div></div>')
        if i < len(ETAPAS) - 1:
            nos.append(f'<div style="flex:0 0 14px;align-self:center;text-align:center;color:{BASE};font-size:16px">›</div>')
    legenda = (f'<div style="display:flex;gap:16px;justify-content:flex-end;font-size:11.5px;color:{TINTA2};margin-top:8px">'
               + "".join(f'<span><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:{c};'
                         f'margin-right:5px"></span>{t}</span>'
                         for c, t in [(BRONZE, "bronze: como está no PDF"), (PRATA, "prata: séries padronizadas"),
                                      (OURO, "ouro: base analítica")]) + "</div>")
    return f'<div style="display:flex;gap:6px;align-items:stretch">{"".join(nos)}</div>{legenda}'


def mapa_pipeline() -> None:
    """Visão geral do pipeline (sem etapa destacada)."""
    _mostrar(_cabecalho("Arquitetura do ETL",
                        "Do PDF publicado pela prefeitura até a base analítica que alimenta o painel. "
                        "Cada etapa grava sua saída e pode ser refeita sozinha.", "Visão geral")
             + _faixa_pipeline(None))


def etapa(chave: str) -> None:
    """Faixa do pipeline com a etapa atual destacada + o que ela faz e onde grava."""
    titulo, texto, saida = TEXTO_ETAPA[chave]
    n = [e[0] for e in ETAPAS].index(chave) + 1
    corpo = (_cabecalho(titulo, "", f"Etapa {n} de {len(ETAPAS)}")
             + f'<p class="sub" style="margin-top:4px">{texto}</p>'
             + _faixa_pipeline(chave)
             + f'<div class="note">Saída: <code>{saida}</code></div>')
    _mostrar(corpo)


# ---------------------------------------------------------------------------------------------
# 2. Entrada: inventário dos PDFs
# ---------------------------------------------------------------------------------------------
FAMILIAS = [((2013, 2014), "2013–2014"), ((2015, 2016), "2015–2016"), ((2017, 2020), "2017–2020"),
            ((2021, 2023), "2021–2023"), ((2024, 2030), "2024 em diante")]
ANOS_OCR = {2022, 2023}


def _familia(ano: int) -> str:
    for (a, b), nome in FAMILIAS:
        if a <= ano <= b:
            return nome
    return "outro"


def inventario_pdfs(pdfs: pd.DataFrame) -> None:
    """Cartões e gráfico de páginas por relatório, colorido pela família de layout."""
    ok = pdfs[pdfs["status"] == "ok"].copy()
    ok["ano"] = ok["ano"].astype(int)
    ok["familia"] = ok["ano"].map(_familia)
    tiles = (_tile("Relatórios encontrados", _n(len(ok)), f"de {len(pdfs)} pedidos")
             + _tile("Páginas lidas", _n(ok["paginas"].sum()), f"{_n(ok['paginas'].min())} a {_n(ok['paginas'].max())} por relatório")
             + _tile("Tamanho total", f"{_n(ok['tamanho_kb'].sum() / 1024, 1)} MB", "PDFs nativos digitais")
             + _tile("Anos com OCR", _n(len(ANOS_OCR & set(ok['ano']))), "tabelas em imagem: 2022 e 2023"))

    familias = [f for _, f in FAMILIAS if f in set(ok["familia"])]
    cores = dict(zip(familias, [AZUL, LARANJA, AQUA, AMARELO, MAGENTA]))
    fig, ax = plt.subplots(figsize=(10.5, 3.3))
    ax.bar(ok["ano"].astype(str), ok["paginas"], color=[cores[f] for f in ok["familia"]], width=0.62,
           edgecolor=SUPERFICIE, linewidth=2)
    for _, r in ok.iterrows():
        if r["ano"] in ANOS_OCR:
            ax.annotate("OCR", (str(r["ano"]), r["paginas"]), xytext=(0, 4), textcoords="offset points",
                        ha="center", fontsize=9, fontweight="bold", color=TINTA2)
    _eixo_limpo(ax)
    ax.set_ylabel("páginas")
    ax.set_title("Páginas por relatório, por família de layout", color=TINTA, pad=28)
    alcas = [matplotlib.patches.Patch(color=cores[f], label=f) for f in familias]
    ax.legend(handles=alcas, frameon=False, ncol=len(familias), loc="lower left", bbox_to_anchor=(0, 1.0),
              fontsize=9.5, borderaxespad=0.3)
    ax.set_ylim(0, ok["paginas"].max() * 1.15)
    corpo = (_cabecalho("Os PDFs de entrada", "Cada família de layout exige um extrator diferente; "
                        "os anos marcados com OCR têm tabelas publicadas como imagem.", "Inventário")
             + f'<div class="tiles">{tiles}</div>' + _img_png(fig))
    _mostrar(corpo)


# ---------------------------------------------------------------------------------------------
# 3. Resultado da extração
# ---------------------------------------------------------------------------------------------
def resumo_extracao(extracao: pd.DataFrame) -> None:
    e = extracao.copy()
    e["ano"] = e["ano"].astype(int)
    bons = e[e["status"].isin(["ok", "reaproveitado"])]
    tiles = (_tile("Anos extraídos", f"{_n(len(bons))}/{_n(len(e))}", "sem erro", OK if len(bons) == len(e) else ATENCAO)
             + _tile("Tabelas na camada bronze", _n(int(e["datasets"].sum())), "um CSV por tabela do PDF")
             + _tile("Linhas extraídas", _n(int(e["linhas"].sum())), "com página e tabela de origem")
             + _tile("Tempo desta extração", _tempo(e["segundos"].sum()),
                     "todos os anos reaproveitados: nada mudou" if (e["status"] == "reaproveitado").all()
                     else "anos sem mudança são reaproveitados"))

    fig, ax = plt.subplots(figsize=(10.5, 3.2))
    cores = [LARANJA if a in ANOS_OCR else AZUL for a in e["ano"]]
    ax.bar(e["ano"].astype(str), e["datasets"], color=cores, width=0.62, edgecolor=SUPERFICIE, linewidth=2)
    _eixo_limpo(ax)
    ax.set_ylabel("tabelas")
    ax.set_title("Tabelas extraídas por relatório", color=TINTA, pad=28)
    ax.legend(handles=[matplotlib.patches.Patch(color=AZUL, label="texto (pdfplumber)"),
                       matplotlib.patches.Patch(color=LARANJA, label="texto + OCR (Tesseract)")],
              frameon=False, ncol=2, loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=9.5, borderaxespad=0.3)
    ax.set_ylim(0, e["datasets"].max() * 1.15)
    i_max = e["datasets"].idxmax()
    ax.annotate(f"{int(e.loc[i_max, 'datasets'])}", (str(e.loc[i_max, "ano"]), e.loc[i_max, "datasets"]),
                xytext=(0, 4), textcoords="offset points", ha="center", fontsize=9.5, color=TINTA2)

    pills = "".join(f'<span style="display:inline-flex;align-items:center;gap:5px;margin:0 14px 6px 0;white-space:nowrap">'
                    f'<span style="font-size:12px;color:{TINTA2}">{a}</span>{_status(s)}</span>'
                    for a, s in zip(e["ano"], e["status"]))
    corpo = (_cabecalho("Resultado da extração", "Cada ano é extraído numa pasta temporária; a pasta definitiva "
                        "só é trocada quando o ano termina sem erro.", "Extract")
             + f'<div class="tiles">{tiles}</div>' + _img_png(fig)
             + f'<div class="note" style="display:flex;flex-wrap:wrap">{pills}</div>')
    _mostrar(corpo)


# ---------------------------------------------------------------------------------------------
# 4. Do PDF ao dataset
# ---------------------------------------------------------------------------------------------
def _achar_pdf(cam, ano: int, pdfs: pd.DataFrame | None = None) -> str | None:
    if pdfs is not None and "_caminho" in pdfs:
        linha = pdfs[(pdfs["ano"].astype(int) == ano) & pdfs["_caminho"].notna()]
        if len(linha):
            return linha["_caminho"].iloc[0]
    candidatos = [p for p in glob.glob(os.path.join(cam.pdfs, "**", "*.pdf"), recursive=True)
                  if str(ano) in os.path.basename(p) and "turismo" in _sem_acento(os.path.basename(p))
                  and "inventario" not in _sem_acento(os.path.basename(p))]
    return sorted(candidatos, key=len)[0] if candidatos else None


def _coluna_rotulo(d: pd.DataFrame) -> str:
    for c in ("indicador", "atrativo", "rotulo", "periodo", "sede", "cit", "uf", "pais", "canal", "tipo", "regiao", "nome"):
        if c in d:
            return c
    texto = [c for c in d.columns if d[c].dtype == object and not c.startswith("fonte")]
    return texto[0] if texto else d.columns[0]


def _regiao_tabela(page, d: pd.DataFrame, ocr: bool):
    """Retângulo (x0, top, x1, bottom) da tabela de onde o dataset saiu."""
    if ocr and page.images:
        im = max(page.images, key=lambda i: (i["x1"] - i["x0"]) * (i["bottom"] - i["top"]))
        return im["x0"], im["top"], im["x1"], im["bottom"]
    rot = _coluna_rotulo(d)
    tokens = {t for v in d[rot].dropna().astype(str) for t in re.findall(r"\w{4,}", _sem_acento(v))}
    palavras = page.extract_words()
    batem = [w for w in palavras if _sem_acento(w["text"]).strip(".,:;*()") in tokens]
    try:
        tabelas = page.find_tables()
    except Exception:
        tabelas = []
    if tabelas:
        def pontos(t):
            x0, t0, x1, b1 = t.bbox
            return sum(1 for w in batem if x0 <= w["x0"] <= x1 and t0 <= w["top"] <= b1)
        melhor = max(tabelas, key=pontos)
        if pontos(melhor) > 0:
            return melhor.bbox
    if batem:
        top = min(w["top"] for w in batem) - 14
        bottom = max(w["bottom"] for w in batem) + 6
        return 30, top, page.width - 30, bottom
    return None


def do_pdf_ao_dataset(cam, ano: int, dataset: str, pdfs: pd.DataFrame | None = None,
                      colunas: list[str] | None = None, n_linhas: int = 8, titulo: str | None = None) -> None:
    """Mostra a página do PDF (com a tabela destacada), o recorte ampliado e as linhas do CSV bronze."""
    import pdfplumber
    from PIL import ImageDraw

    if not os.path.exists(os.path.join(cam.datasets, str(ano), f"{dataset}.csv")):
        _mostrar(_cabecalho(f"Dataset {dataset} ({ano}) não encontrado",
                            "Este exemplo precisa que o ano tenha sido extraído na etapa Extract."))
        return
    d = _ler_bronze(cam, ano, dataset)
    pagina = int(d["fonte_pagina"].mode().iloc[0]) if "fonte_pagina" in d else 1
    tabela = str(d["fonte_tabela"].mode().iloc[0]) if "fonte_tabela" in d else ""
    ocr = "ocr_confere" in d or dataset.endswith("_ocr")
    caminho = _achar_pdf(cam, ano, pdfs)
    if not caminho:
        _mostrar(_cabecalho(f"PDF de {ano} não encontrado", "Confira a pasta de PDFs."))
        return

    with pdfplumber.open(caminho) as pdf:
        page = pdf.pages[pagina - 1]
        regiao = _regiao_tabela(page, d, ocr)
        res_mini = 60
        mini = page.to_image(resolution=res_mini).original.convert("RGB")
        if regiao:
            esc = res_mini / 72
            x0, t0, x1, b1 = regiao
            desenho = ImageDraw.Draw(mini, "RGBA")
            desenho.rectangle([x0 * esc - 3, t0 * esc - 3, x1 * esc + 3, b1 * esc + 3],
                              outline=(235, 104, 52, 255), width=3, fill=(235, 104, 52, 40))
            margem = 6
            recorte_bbox = (max(0, x0 - margem), max(0, t0 - margem),
                            min(page.width, x1 + margem), min(page.height, b1 + margem))
            recorte = page.crop(recorte_bbox).to_image(resolution=150).original.convert("RGB")
        else:
            recorte = page.to_image(resolution=110).original.convert("RGB")

    if colunas is None:
        rot = _coluna_rotulo(d)
        base = [c for c in ("ano", rot) if c in d]
        if "mes" in d and "mes" not in base:
            base.append("mes")
        valores = [c for c in d.columns if c not in base and not c.startswith("fonte")
                   and c not in ("mes_num", "ocr_confere", "tipo_linha") and pd.api.types.is_numeric_dtype(d[c])]
        colunas = base + valores[:7] + [c for c in ("fonte_pagina", "fonte_tabela") if c in d]
    vis = d[colunas].copy()

    checagem = ""
    if {"total", "media_mensal"} <= set(d.columns) and all(m in d for m in MESES):
        meses = d[MESES].apply(pd.to_numeric, errors="coerce")
        soma = meses.sum(axis=1, min_count=1)
        n = meses.notna().sum(axis=1).replace(0, np.nan)
        total = pd.to_numeric(d["total"], errors="coerce")
        media = pd.to_numeric(d["media_mensal"], errors="coerce")
        fecha_soma = (soma - total).abs() <= 1
        fecha_media = ((total / n).round() - media).abs() <= 1
        vis = d[[_coluna_rotulo(d), "jan", "fev", "mar", "jul", "dez", "total", "media_mensal"]].copy()
        vis["Σ meses = total"] = np.where(fecha_soma, "✔", "✖")
        vis["total ÷ meses = média"] = np.where(fecha_media, "✔", "✖")
        n_ok = int((fecha_soma & fecha_media).sum())
        checagem = (f'<div class="note">Conferência automática de cada linha lida por OCR: '
                    f'<b>{n_ok} de {len(d)}</b> linhas fecham nas duas contas (soma dos meses = total impresso '
                    f'e total ÷ meses = média impressa). Quando uma conta não fecha, o pipeline testa outras '
                    f'leituras do OCR e, se nada fechar, a linha vai para a lista de revisão.</div>')

    def marca(v):
        cor = OK if v == "✔" else FALHA
        return f'<span style="color:{cor};font-weight:700">{v}</span>'

    destaques = {c: marca for c in ("Σ meses = total", "total ÷ meses = média") if c in vis}
    metodo = ("OCR (Tesseract) na imagem da tabela" if ocr else "texto do PDF lido com pdfplumber")
    titulo = titulo or f"Do PDF ao dataset: {ano}, pág. {pagina}{(' · ' + tabela) if tabela else ''}"
    corpo = (_cabecalho(titulo, f"Método: <b>{metodo}</b> → <code>datasets/{ano}/{dataset}.csv</code> "
                        f"({_n(len(d))} linhas × {_n(d.shape[1])} colunas)", "Do PDF ao dataset")
             + '<div style="display:grid;grid-template-columns:minmax(0,190px) 28px minmax(0,1fr);gap:12px;align-items:start">'
             + f'<div><div class="note" style="margin:0 0 4px">Página {pagina} inteira</div>{_img_pil(mini)}</div>'
             + '<div class="arrow" style="height:100%">›</div>'
             + f'<div><div class="note" style="margin:0 0 4px">Tabela destacada, ampliada</div>{_img_pil(recorte)}</div>'
             + "</div>"
             + f'<div style="margin:14px 0 6px;font-size:13px;font-weight:700;color:{TINTA}">'
               f'↓ vira este dataset (camada bronze)</div>'
             + _tabela_html(vis, n_linhas, destaques) + checagem)
    _mostrar(corpo)


# ---------------------------------------------------------------------------------------------
# 5. Camadas bronze -> prata -> ouro e cobertura dos temas
# ---------------------------------------------------------------------------------------------
def _contar_csv(pasta: str, recursivo: bool = False):
    padrao = os.path.join(pasta, "20[0-9][0-9]", "*.csv") if recursivo else os.path.join(pasta, "*.csv")
    arqs = glob.glob(padrao)
    linhas = 0
    for a in arqs:
        with open(a, encoding="utf-8-sig") as f:
            linhas += max(sum(1 for _ in f) - 1, 0)
    return len(arqs), linhas


def _exemplos_padronizacao(cam, max_ex: int = 6) -> pd.DataFrame:
    """Nomes como saíram do PDF (bronze, inclusive ruído de OCR) e o nome padronizado na camada ouro."""
    ouro = _ler_ouro(cam, "atrativos_mensal")
    pares = []
    for arq in sorted(glob.glob(os.path.join(cam.datasets, "20[0-9][0-9]", "*visitacao*mensal*.csv")) +
                      glob.glob(os.path.join(cam.datasets, "20[0-9][0-9]", "indicadores_mensal_ocr_longo.csv"))):
        ano = int(os.path.basename(os.path.dirname(arq)))
        b = pd.read_csv(arq, sep=";", decimal=",", encoding="utf-8-sig")
        rot = "atrativo" if "atrativo" in b else ("indicador" if "indicador" in b else None)
        val = "visitantes" if "visitantes" in b else ("valor" if "valor" in b else None)
        if not rot or not val or "mes_num" not in b:
            continue
        o = ouro[ouro["ano"] == ano][["mes_num", "atrativo", "visitantes"]]
        bb = b[[rot, "mes_num", val]].rename(columns={rot: "bruto", val: "valor"}).dropna()
        m = bb.merge(o.dropna(), left_on=["mes_num", "valor"], right_on=["mes_num", "visitantes"])
        m = m[m["valor"] > 50]
        for (bruto, limpo), g in m.groupby(["bruto", "atrativo"]):
            if len(g) >= 3 and str(bruto).strip() != str(limpo).strip():
                pares.append((ano, str(bruto), str(limpo), len(g)))
    if not pares:
        return pd.DataFrame(columns=["ano", "como está no PDF (bronze)", "nome padronizado (ouro)"])
    df = pd.DataFrame(pares, columns=["ano", "bruto", "limpo", "n"]).sort_values("n", ascending=False)
    df = df.drop_duplicates("bruto").drop_duplicates("limpo")
    # privilegia exemplos variados: ruído de OCR, abreviações e nomes antigos
    df["ocr"] = df["bruto"].str.contains(r"[”“!?’]")
    df = pd.concat([df[df["ocr"]].head(max_ex // 2), df[~df["ocr"]].head(max_ex)]).head(max_ex)
    return df.rename(columns={"bruto": "como está no PDF (bronze)", "limpo": "nome padronizado (ouro)"})[
        ["ano", "como está no PDF (bronze)", "nome padronizado (ouro)"]]


def camadas(cam) -> None:
    """Bronze -> prata -> ouro em números, com exemplos reais de padronização de nomes."""
    nb, lb = _contar_csv(cam.datasets, recursivo=True)
    np_, lp = _contar_csv(cam.consolidado)
    no, lo = _contar_csv(cam.analitico)

    def bloco(cor, nome, arquivos, linhas, texto):
        return (f'<div style="flex:1;background:#fff;border:1px solid rgba(11,11,11,.08);border-top:5px solid {cor};'
                f'border-radius:12px;padding:12px 14px">'
                f'<div style="font-size:13px;font-weight:700;color:{TINTA}">{nome}</div>'
                f'<div style="font-size:26px;font-weight:700;letter-spacing:-.02em">{_n(arquivos)} '
                f'<span style="font-size:13px;font-weight:500;color:{TINTA2}">tabelas</span></div>'
                f'<div style="font-size:12.5px;color:{TINTA2}">{_n(linhas)} linhas</div>'
                f'<div style="font-size:12px;color:{MUDO};margin-top:6px">{texto}</div></div>')

    seta = f'<div style="flex:0 0 22px;align-self:center;text-align:center;color:{BASE};font-size:22px">›</div>'
    faixa = (f'<div style="display:flex;gap:8px">'
             + bloco(BRONZE, "Bronze · datasets/&lt;ano&gt;/", nb, lb, "Uma tabela por quadro do PDF, como foi publicada.")
             + seta + bloco(PRATA, "Prata · consolidado/", np_, lp, "Séries 2015–2025 por tema, nomes padronizados.")
             + seta + bloco(OURO, "Ouro · analitico/", no, lo, "Valor oficial por ano, correções e categorias.")
             + "</div>")
    ex = _exemplos_padronizacao(cam)
    exemplos = ""
    if len(ex):
        exemplos = (f'<div style="margin:16px 0 6px;font-size:13px;font-weight:700">Exemplos reais de padronização '
                    f'de nomes (encontrados casando mês e valor entre bronze e ouro)</div>' + _tabela_html(ex, 6))
    _mostrar(_cabecalho("As três camadas", "Cada camada é refeita a partir da anterior; nada é editado à mão.",
                        "Transform") + faixa + exemplos)


def cobertura(cam) -> None:
    """Quais temas existem em cada ano e com que detalhe (mensal ou anual)."""
    temas = [
        ("Visitação aos atrativos", "atrativos_mensal", "atrativos_anual"),
        ("Ocupação hoteleira", "ocupacao_mensal", None),
        ("Disque Turismo", "disque_turismo_mensal", "disque_turismo_anual"),
        ("Estrada Real", "estrada_real_mensal", None),
        ("Capacidade hoteleira", None, "capacidade_tipo"),
        ("Atendimentos nos CITs", None, "cits_origem_anual"),
        ("Procedência: estados", None, "procedencia_estados"),
        ("Procedência: países", None, "procedencia_paises"),
        ("Turismo pedagógico", None, "turismo_pedagogico"),
    ]
    anos = set()
    tabelas = {}
    for _, m, a in temas:
        for nome in (m, a):
            if nome and os.path.exists(os.path.join(cam.analitico, f"{nome}.csv")):
                tabelas[nome] = _ler_ouro(cam, nome)
                anos |= set(tabelas[nome]["ano"].dropna().astype(int))
    anos = sorted(anos)
    matriz = np.zeros((len(temas), len(anos)))
    for i, (_, m, a) in enumerate(temas):
        for j, ano in enumerate(anos):
            if m in tabelas and (tabelas[m]["ano"] == ano).any():
                matriz[i, j] = 2
            elif a in tabelas and (tabelas[a]["ano"] == ano).any():
                matriz[i, j] = 1
    cmap = matplotlib.colors.ListedColormap([PLANO, "#86b6ef", "#1c5cab"])
    fig, ax = plt.subplots(figsize=(10.5, 0.42 * len(temas) + 0.9))
    ax.imshow(matriz, cmap=cmap, vmin=0, vmax=2, aspect="auto")
    for i in range(len(temas)):
        for j in range(len(anos)):
            txt = {2: "M", 1: "A", 0: "–"}[int(matriz[i, j])]
            ax.text(j, i, txt, ha="center", va="center", fontsize=9.5, fontweight="bold",
                    color="#fff" if matriz[i, j] == 2 else (TINTA if matriz[i, j] == 1 else BASE))
    ax.set_xticks(range(len(anos)), [str(a) for a in anos])
    ax.set_yticks(range(len(temas)), [t[0] for t in temas])
    ax.set_xticks(np.arange(-.5, len(anos)), minor=True)
    ax.set_yticks(np.arange(-.5, len(temas)), minor=True)
    ax.grid(which="minor", color=SUPERFICIE, linewidth=2.5)
    ax.tick_params(which="both", length=0)
    ax.xaxis.tick_top()
    for s in ax.spines.values():
        s.set_visible(False)
    ax.legend(handles=[matplotlib.patches.Patch(color="#1c5cab", label="M = mensal"),
                       matplotlib.patches.Patch(color="#86b6ef", label="A = só total anual"),
                       matplotlib.patches.Patch(facecolor=PLANO, edgecolor=GRADE, label="– = ausente no relatório")],
              frameon=False, ncol=3, loc="upper left", bbox_to_anchor=(0, -0.02), fontsize=9.5)
    _mostrar(_cabecalho("Cobertura da base analítica", "Os relatórios mudam de conteúdo ao longo dos anos; "
                        "a base registra o que existe e com que detalhe.", "Camada ouro") + _img_png(fig))


# ---------------------------------------------------------------------------------------------
# 6. Placar de qualidade
# ---------------------------------------------------------------------------------------------
def _grupo_regra(regra: str) -> str:
    if "sem duplicatas" in regra:
        return "Chave única (sem linhas duplicadas)"
    if "dentro de" in regra:
        return "Valores dentro de faixas válidas"
    if "OCR" in regra:
        return "Valores lidos por OCR conferidos"
    if "extraídos" in regra or "geradas" in regra:
        return "Completude (anos e tabelas)"
    return "Consistência entre colunas e tabelas"


def placar_qualidade(qualidade: pd.DataFrame, ocr_revisar: pd.DataFrame | None = None, cam=None,
                     pdfs: pd.DataFrame | None = None) -> None:
    q = qualidade.copy()
    cont = {r: int((q["resultado"] == r).sum()) for r in ("ok", "atenção", "falha")}
    total = sum(cont.values())          # regras informativas (só listam casos) não entram na contagem
    trocas, trocas_det = _ocr_trocas(q)
    tiles = (_tile("Regras atendidas", f'<span style="color:{OK}">✔</span> {_n(cont["ok"])}', f"de {_n(total)} regras", OK)
             + _tile("Atenção", f'<span style="color:#c98500">⚠</span> {_n(cont["atenção"])}',
                     "conferir no PDF; não impede o uso", ATENCAO)
             + _tile("Falhas", f'<span style="color:{FALHA}">✖</span> {_n(cont["falha"])}', "impediriam o uso dos dados", FALHA)
             + _tile("OCR: células ajustadas", trocas, trocas_det, AZUL))

    # barra empilhada ok / atenção / falha
    barra = '<div style="display:flex;height:12px;border-radius:6px;overflow:hidden;gap:2px;margin:0 0 16px">'
    for r, cor in (("ok", OK), ("atenção", ATENCAO), ("falha", FALHA)):
        if cont[r]:
            barra += f'<div title="{r}: {cont[r]}" style="flex:{cont[r]};background:{cor}"></div>'
    barra += "</div>"

    q["grupo"] = q["regra"].map(_grupo_regra)
    ordem = ["Completude (anos e tabelas)", "Chave única (sem linhas duplicadas)", "Valores dentro de faixas válidas",
             "Consistência entre colunas e tabelas", "Valores lidos por OCR conferidos"]
    linhas = []
    for g in ordem:
        sub = q[q["grupo"] == g]
        if sub.empty:
            continue
        pior = "falha" if (sub["resultado"] == "falha").any() else ("atenção" if (sub["resultado"] == "atenção").any() else "ok")
        n_ok = int((sub["resultado"] == "ok").sum())
        n_regras = int(sub["resultado"].isin(["ok", "atenção", "falha"]).sum())
        itens = "".join(f'<li style="margin:2px 0">{_status(r.resultado)} <span style="margin-left:4px">{_esc(r.regra)}</span>'
                        + (f' <span class="muted">({_esc(r.detalhe)})</span>' if str(r.detalhe).strip() not in ("", "nan") else "")
                        + "</li>" for r in sub.itertuples())
        linhas.append(
            f'<div style="background:#fff;border:1px solid rgba(11,11,11,.08);border-radius:10px;padding:9px 12px;margin-bottom:8px">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:10px">'
            f'<div style="font-weight:600;font-size:13.5px">{_esc(g)}</div>'
            f'<div style="display:flex;gap:8px;align-items:center"><span class="muted" style="font-size:12px">'
            f'{n_ok}/{n_regras} ok</span>{_status(pior)}</div></div>'
            f'<details{" open" if pior != "ok" else ""}><summary>ver regras</summary><ul style="list-style:none;padding:0;margin:4px 0 0;font-size:12.5px">'
            f'{itens}</ul></details></div>')

    revisar = ""
    if ocr_revisar is not None and len(ocr_revisar):
        revisar = (f'<div style="margin:14px 0 6px;font-size:13px;font-weight:700">Linhas de OCR para conferir no PDF '
                   f'({_n(len(ocr_revisar))})</div>'
                   + _tabela_html(ocr_revisar.dropna(axis=1, how="all")
                                  .rename(columns={"linha": "linha da tabela", "pagina": "página"}), 10))
        if cam is not None:
            try:
                r0 = ocr_revisar.iloc[0]
                revisar += _miniatura_regiao(cam, int(r0["ano"]), int(r0["pagina"]), pdfs,
                                             f"{int(r0['ano'])}, pág. {int(r0['pagina'])} · {r0['tabela']}")
            except Exception:
                pass
    _mostrar(_cabecalho("Placar de qualidade dos dados", "Regras rodadas automaticamente sobre a camada ouro "
                        "e sobre os valores lidos por OCR.", "Qualidade")
             + f'<div class="tiles">{tiles}</div>' + barra + "".join(linhas) + revisar)


def _miniatura_regiao(cam, ano: int, pagina: int, pdfs, legenda: str) -> str:
    import pdfplumber
    caminho = _achar_pdf(cam, ano, pdfs)
    with pdfplumber.open(caminho) as pdf:
        page = pdf.pages[pagina - 1]
        if page.images:
            im = max(page.images, key=lambda i: (i["x1"] - i["x0"]) * (i["bottom"] - i["top"]))
            bbox = (max(0, im["x0"]), max(0, im["top"]), min(page.width, im["x1"]), min(page.height, im["bottom"]))
            img = page.crop(bbox).to_image(resolution=110).original.convert("RGB")
        else:
            img = page.to_image(resolution=80).original.convert("RGB")
    return (f'<div class="note" style="margin-top:12px">Onde conferir: {_esc(legenda)}</div>'
            f'<div style="max-width:620px">{_img_pil(img)}</div>')


# ---------------------------------------------------------------------------------------------
# 7. Load: banco SQLite
# ---------------------------------------------------------------------------------------------
def banco(catalogo: pd.DataFrame, cam) -> None:
    c = catalogo.copy()
    db = os.path.join(cam.banco, "turismo_petropolis.db")
    tam = os.path.getsize(db) / 1e6 if os.path.exists(db) else float("nan")
    pq = glob.glob(os.path.join(cam.banco, "parquet", "*.parquet"))
    tiles = (_tile("Tabelas da camada ouro", _n(int((c["camada"] == "ouro").sum())), "nome igual ao CSV", OURO)
             + _tile("Tabelas da camada prata", _n(int((c["camada"] == "prata").sum())), "prefixo prata_", PRATA)
             + _tile("Visões prontas", _n(int((c["camada"] == "visão").sum())), "vw_… para consultas rápidas", AZUL)
             + _tile("Tamanho do banco", f"{_n(tam, 1)} MB", f"{_n(len(pq))} arquivos Parquet" if pq else "SQLite"))
    t = c[c["camada"].isin(["ouro", "prata"])].sort_values("linhas")
    fig, ax = plt.subplots(figsize=(10.5, 0.27 * len(t) + 0.8))
    ax.barh(t["tabela"], t["linhas"], color=[OURO if k == "ouro" else PRATA for k in t["camada"]], height=0.68,
            edgecolor=SUPERFICIE, linewidth=1.5)
    _eixo_limpo(ax, grade_y=False)
    ax.xaxis.grid(True, color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)
    _fmt_milhar(ax, "x")
    ax.set_xlabel("linhas")
    ax.tick_params(axis="y", labelsize=9)
    ax.legend(handles=[matplotlib.patches.Patch(color=OURO, label="ouro"),
                       matplotlib.patches.Patch(color=PRATA, label="prata")],
              frameon=False, loc="lower right", fontsize=9.5)
    _mostrar(_cabecalho("Banco SQLite gerado", f"<code>{_esc(os.path.relpath(db, cam.raiz))}</code> com as camadas, "
                        "visões e um catálogo (<code>_catalogo</code>) que descreve cada tabela.", "Load")
             + f'<div class="tiles">{tiles}</div>' + _img_png(fig))


# ---------------------------------------------------------------------------------------------
# 8. Resultados
# ---------------------------------------------------------------------------------------------
def recuperacao(cam) -> None:
    """Visitação dos 6 atrativos-âncora: queda na pandemia e recuperação, com 2019 como referência."""
    a = _ler_ouro(cam, "atrativos_anual")
    anc = a[a["ancora"].astype(str).str.lower().isin(["true", "1"])]
    serie = anc.groupby("ano")["visitantes"].sum()
    n_por_ano = anc.groupby("ano")["atrativo"].nunique()
    serie = serie[n_por_ano == n_por_ano.max()]
    ref = serie.get(2019, np.nan)
    ult = int(serie.index.max())
    vale = int(serie.idxmin())

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(11, 3.9), gridspec_kw={"width_ratios": [1.45, 1]})
    x = serie.index.astype(int)
    ax.plot(x, serie.values / 1000, color=AZUL, linewidth=2.2, marker="o", markersize=6,
            markeredgecolor=SUPERFICIE, markeredgewidth=1.5, zorder=3)
    ax.axhline(ref / 1000, color=BASE, linewidth=1.2, linestyle=(0, (4, 3)), zorder=1)
    ax.text((vale + ult) / 2, ref / 1000, "nível de 2019", va="bottom", ha="center", fontsize=9, color=TINTA2)
    ax.annotate(f"{_n(ref / 1000)} mil", (2019, ref / 1000), xytext=(0, 9), textcoords="offset points",
                ha="center", fontsize=9, color=TINTA)
    ax.annotate(f"{_n(serie[vale] / 1000)} mil ({_n(100 * serie[vale] / ref)}% de 2019)", (vale, serie[vale] / 1000),
                xytext=(9, -2), textcoords="offset points", ha="left", va="center", fontsize=9, color=TINTA)
    ax.annotate(f"{_n(serie[ult] / 1000)} mil\n({_n(100 * serie[ult] / ref)}% de 2019)", (ult, serie[ult] / 1000),
                xytext=(0, -30), textcoords="offset points", ha="center", va="center", fontsize=9, color=TINTA,
                fontweight="bold")
    _eixo_limpo(ax)
    ax.set_ylim(0, serie.max() / 1000 * 1.28)
    ax.set_xticks(list(x))
    ax.set_ylabel("visitantes (mil)")
    ax.set_title("Visitantes nos 6 atrativos-âncora", color=TINTA)

    ult_a = anc[anc["ano"] == ult].set_index("atrativo")["visitantes"]
    ref_a = anc[anc["ano"] == 2019].set_index("atrativo")["visitantes"]
    pct = (100 * ult_a / ref_a).dropna().sort_values()
    nomes = [re.sub(r"^(Museu Casa de |Museu Casa do |Centro de Experiência Cervejeira |Centro Cultural )", "", s) for s in pct.index]
    ax2.barh(nomes, pct.values, color=AZUL, height=0.6, edgecolor=SUPERFICIE)
    ax2.axvline(100, color=TINTA2, linewidth=1.1, linestyle=(0, (4, 3)))
    ax2.text(100, -0.75, "2019 = 100%", fontsize=8.5, color=TINTA2, va="center", ha="center")
    ax2.set_ylim(-1.1, len(pct) - 0.4)
    for i, v in enumerate(pct.values):
        ax2.text(v + 2, i, f"{_n(v)}%", va="center", fontsize=9, color=TINTA)
    _eixo_limpo(ax2, grade_y=False)
    ax2.set_xlim(0, max(110, pct.max() * 1.22))
    ax2.set_xticks([])
    ax2.spines["bottom"].set_visible(False)
    ax2.set_title(f"{ult} em % de 2019, por atrativo", color=TINTA)
    fig.tight_layout(w_pad=3)
    destaque = (f"Em {ult}, os atrativos-âncora receberam <b>{_n(serie[ult])}</b> visitantes, "
                f"<b>{_n(100 * serie[ult] / ref)}% do nível de 2019</b>. O ponto mais baixo foi {vale}, "
                f"com {_n(100 * serie[vale] / ref)}% de 2019.")
    _mostrar(_cabecalho("Recuperação pós-pandemia", destaque, "Resultado 1") + _img_png(fig)
             + '<div class="note">Atrativos-âncora: Museu Imperial, Casa de Santos Dumont, Bohemia, Casa do Colono, '
               'Estação Nogueira e Casa Stefan Zweig, os únicos presentes em todos os anos (série comparável).</div>')


def sazonalidade(cam, atrativo: str = "Museu Imperial") -> None:
    """Mapa de calor mês × ano e o perfil médio de cada mês (índice: 1 = mês médio do ano)."""
    m = _ler_ouro(cam, "atrativos_mensal")
    m = m[m["atrativo"] == atrativo]
    piv = m.pivot_table(index="mes_num", columns="ano", values="visitantes", aggfunc="sum").reindex(range(1, 13))
    piv = piv.loc[:, piv.notna().sum() >= 10]
    anos_normais = [a for a in piv.columns if a not in (2020, 2021)]
    indice = (piv[anos_normais] / piv[anos_normais].mean()).mean(axis=1)
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(11, 4.1), gridspec_kw={"width_ratios": [1.7, 1]})
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("seq", SEQ_AZUL)
    im = ax.imshow(piv.values / 1000, cmap=cmap, aspect="auto")
    ax.set_xticks(range(len(piv.columns)), [str(a) for a in piv.columns], fontsize=9)
    ax.set_yticks(range(12), MESES)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks(np.arange(-.5, len(piv.columns)), minor=True)
    ax.set_yticks(np.arange(-.5, 12), minor=True)
    ax.grid(which="minor", color=SUPERFICIE, linewidth=2)
    ax.tick_params(which="minor", length=0)
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=0, labelsize=8.5, colors=TINTA2)
    cb.set_label("visitantes (mil)", color=TINTA2, fontsize=9)
    ax.set_title(f"{atrativo}: visitantes por mês", color=TINTA)

    pico = int(indice.idxmax())
    ax2.barh(MESES[::-1], indice.values[::-1], color=[AZUL if i + 1 == pico else "#9ec5f4" for i in range(12)][::-1],
             height=0.68, edgecolor=SUPERFICIE)
    ax2.axvline(1, color=TINTA2, linewidth=1.1, linestyle=(0, (4, 3)))
    ax2.text(indice.max() + 0.04, 12 - pico, f"{_n(indice.max(), 1)}×", va="center", fontsize=9.5, fontweight="bold")
    _eixo_limpo(ax2, grade_y=False)
    ax2.set_xticks([0, 1])
    ax2.set_xticklabels(["0", "média"])
    ax2.set_xlim(0, indice.max() * 1.22)
    ax2.set_title("Mês em relação à média do ano", color=TINTA)
    fig.tight_layout(w_pad=2.5)
    outros = indice.drop(pico).mean()
    nome_mes = {1: "Janeiro", 7: "Julho"}.get(pico, MESES[pico - 1].capitalize())
    texto = (f"{nome_mes} é o pico: <b>{_n(indice[pico], 1)}× um mês médio do ano</b> "
             f"({_n(indice[pico] / outros, 1)}× a média dos outros 11 meses). "
             f"Anos usados na média: {', '.join(str(a) for a in anos_normais)}; 2020 e 2021 ficaram de fora "
             f"por causa da pandemia, e {int(_ler_ouro(cam, 'atrativos_anual')['ano'].max())} só tem total anual.")
    _mostrar(_cabecalho("Sazonalidade", texto, "Resultado 2") + _img_png(fig))


def hospedagem(cam) -> None:
    """Taxa média anual de ocupação e o perfil mensal de 2019 contra o último ano."""
    o = _ler_ouro(cam, "ocupacao_mensal")
    anual = o.groupby("ano")["taxa_media_pct"].mean()
    ult = int(anual.index.max())
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(11, 3.7), gridspec_kw={"width_ratios": [1.1, 1]})
    cores = [AZUL if a == ult else (LARANJA if a == 2019 else "#b7d3f6") for a in anual.index]
    ax.bar(anual.index.astype(str), anual.values, color=cores, width=0.62, edgecolor=SUPERFICIE, linewidth=2)
    for a in sorted({a for a in (2019, int(anual.idxmin()), ult) if a in anual.index}):
        ax.annotate(f"{_n(anual[a], 1)}%", (str(a), anual[a]), xytext=(0, 4), textcoords="offset points",
                    ha="center", fontsize=9, color=TINTA)
    _eixo_limpo(ax)
    ax.set_ylim(0, 100)
    ax.set_ylabel("% de ocupação")
    ax.tick_params(axis="x", labelsize=8.5)
    ax.set_title("Taxa média anual de ocupação hoteleira", color=TINTA)

    for ano_, cor, estilo in ((2019, LARANJA, "-"), (ult, AZUL, "-")):
        s = o[o["ano"] == ano_].set_index("mes_num")["taxa_media_pct"].reindex(range(1, 13))
        ax2.plot(range(1, 13), s.values, color=cor, linewidth=2, marker="o", markersize=4.5,
                 markeredgecolor=SUPERFICIE, label=str(ano_))
        ax2.annotate(str(ano_), (12, s.values[-1]), xytext=(6, 0), textcoords="offset points", va="center",
                     fontsize=9.5, color=TINTA, fontweight="bold")
    _eixo_limpo(ax2)
    ax2.set_xticks(range(1, 13), MESES, fontsize=8.5)
    ax2.set_ylim(0, 100)
    ax2.set_xlim(0.6, 13)
    ax2.legend(frameon=False, loc="lower left", fontsize=9.5, ncol=2)
    ax2.set_title("Mês a mês", color=TINTA)
    fig.tight_layout(w_pad=3)
    texto = (f"Ocupação média de <b>{_n(anual[ult], 1)}%</b> em {ult}, contra {_n(anual.get(2019, np.nan), 1)}% em 2019; "
             f"o menor nível foi {int(anual.idxmin())} ({_n(anual.min(), 1)}%).")
    _mostrar(_cabecalho("Hospedagem", texto, "Resultado 3") + _img_png(fig))


def procedencia(cam) -> None:
    """De onde vêm os visitantes: estados (último ano com todos os estados) e países (último ano)."""
    e = _ler_ouro(cam, "procedencia_estados")
    p = _ler_ouro(cam, "procedencia_paises")
    ano_e = int(e["ano"].max())
    ano_p = int(p["ano"].max())
    te = e[e["ano"] == ano_e].sort_values("turistas", ascending=False).head(8)[::-1]
    tp = p[p["ano"] == ano_p].sort_values("turistas", ascending=False).head(8)[::-1]
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(11, 3.9))
    for eixo, t, rot, cor, tit in ((ax, te, "uf", AZUL, f"Brasileiros por estado ({ano_e})"),
                                   (ax2, tp, "pais", AQUA, f"Estrangeiros por país ({ano_p})")):
        eixo.barh(t[rot], t["turistas"], color=cor, height=0.62, edgecolor=SUPERFICIE)
        for i, (v, pc) in enumerate(zip(t["turistas"], t["pct"])):
            eixo.text(v, i, f"  {_n(pc, 1)}%", va="center", fontsize=9, color=TINTA)
        _eixo_limpo(eixo, grade_y=False)
        eixo.set_xticks([])
        eixo.spines["bottom"].set_visible(False)
        eixo.set_xlim(0, t["turistas"].max() * 1.22)
        eixo.set_title(tit, color=TINTA)
    fig.tight_layout(w_pad=3)
    rj = e[(e["ano"] == ano_e) & (e["sigla"] == "RJ")]["pct"]
    texto = (f"Atendimentos nos Centros de Informação Turística (CITs). "
             + (f"Em {ano_e}, o próprio estado do Rio respondeu por <b>{_n(rj.iloc[0], 0)}%</b> dos brasileiros." if len(rj) else ""))
    _mostrar(_cabecalho("Procedência dos visitantes", texto, "Resultado 4") + _img_png(fig)
             + '<div class="note">Percentual sobre os atendimentos do ano; os relatórios publicam os principais estados e países.</div>')


# ---------------------------------------------------------------------------------------------
# 9. Mapa dos atrativos (folium)
# ---------------------------------------------------------------------------------------------
# (lat, lon, endereço, posição) - "exata" = coordenada publicada (Wikipédia/ICMBio);
# "aproximada" = estimada pelo endereço. O link do Google Maps usa nome + endereço, então sempre
# abre o lugar certo. Ajuste aqui se quiser refinar algum ponto.
COORDENADAS = {
    "Museu Imperial": (-22.50814, -43.17522, "Rua da Imperatriz, 220 – Centro", "exata"),
    "Museu Casa de Santos Dumont": (-22.51037, -43.18424, "Rua do Encanto, 22 – Centro", "exata"),
    "Palácio Rio Negro": (-22.50861, -43.18111, "Av. Koeler, 255 – Centro", "exata"),
    "Galeria Expositiva Princesa Isabel (Catedral)": (-22.50556, -43.17917, "Rua São Pedro de Alcântara, 60 – Centro", "exata"),
    "Casa Stefan Zweig": (-22.52050, -43.18873, "Rua Gonçalves Dias, 34 – Valparaíso", "exata"),
    "PARNASO – sede Petrópolis": (-22.46283, -43.09401, "Bonfim – Corrêas, Petrópolis", "exata"),
    "Centro de Experiência Cervejeira Bohemia": (-22.50300, -43.17800, "Rua Alfredo Pachá, 166 – Centro", "aproximada"),
    "Palácio Amarelo (Câmara Municipal)": (-22.50680, -43.17680, "Praça Visconde de Mauá – Centro", "aproximada"),
    "Igreja de Confissão Luterana": (-22.50450, -43.17680, "Av. Ipiranga, 346 – Centro", "aproximada"),
    "Casa de Petrópolis – Instituto de Cultura": (-22.50360, -43.17350, "Av. Ipiranga, 716 – Centro", "aproximada"),
    "Parque Natural Municipal Padre Quinha": (-22.50300, -43.17220, "Av. Ipiranga, 853 – Centro", "aproximada"),
    "Museu dos Brinquedos": (-22.50980, -43.18300, "Av. Barão do Amazonas, 25 – Centro", "aproximada"),
    "Museu Casa do Colono": (-22.49300, -43.20000, "Rua Cristóvão Colombo, 1034 – Castelânea", "aproximada"),
    "Parque Crèmerie": (-22.52300, -43.20500, "Estrada da Independência – Quitandinha", "aproximada"),
    "Centro Cultural Estação Nogueira": (-22.42900, -43.13950, "Av. Leopoldina, 317 – Nogueira", "aproximada"),
    "PARNASO – sede Teresópolis": (-22.44850, -42.98550, "Av. Rotariana, s/nº – Teresópolis", "aproximada"),
    "PARNASO – sede Guapimirim": (-22.48950, -42.99700, "BR-116, km 98,5 – Guapimirim", "aproximada"),
}


def _link_maps(nome: str, endereco: str) -> str:
    from urllib.parse import quote
    return "https://www.google.com/maps/search/?api=1&query=" + quote(f"{nome}, {endereco}, RJ")


def _mini_serie(serie: pd.Series, ano: int, cor: str) -> str:
    fig, ax = plt.subplots(figsize=(2.9, 1.05))
    ax.bar(serie.index.astype(int), serie.values, color=[cor if a == ano else "#c7c6bf" for a in serie.index],
           width=0.7)
    ax.set_xticks([int(serie.index.min()), int(serie.index.max())])
    ax.tick_params(labelsize=7, length=0)
    ax.set_yticks([])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    return f'<img src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}" style="width:100%">'


def _tabela_mapa(cam, ano: int) -> pd.DataFrame:
    a = _ler_ouro(cam, "atrativos_anual")
    linhas = []
    for nome, (lat, lon, end, pos) in COORDENADAS.items():
        s = a[a["atrativo"] == nome].set_index("ano")["visitantes"].sort_index()
        cat = a.loc[a["atrativo"] == nome, "categoria"]
        linhas.append(dict(atrativo=nome, lat=lat, lon=lon, endereco=end, posicao=pos,
                           categoria=cat.iloc[0] if len(cat) else "Histórico-cultural",
                           visitantes=s.get(ano, np.nan), v2019=s.get(2019, np.nan), serie=s.dropna()))
    return pd.DataFrame(linhas)


def mapa_atrativos(cam, ano: int | None = None, foco: str = "regiao", altura: int = 560):
    """Mapa interativo: círculo proporcional aos visitantes do ano, cor pela categoria e,
    ao clicar, a série histórica e o link para abrir o local no Google Maps.
    foco="regiao" mostra todos os pontos (inclui as sedes do PARNASO); foco="centro" aproxima no Centro Histórico."""
    a = _ler_ouro(cam, "atrativos_anual")
    ano = int(ano or a["ano"].max())
    t = _tabela_mapa(cam, ano)
    vmax = t["visitantes"].max()
    try:
        import folium
    except ImportError:
        try:
            import subprocess, sys
            subprocess.run([sys.executable, "-m", "pip", "-q", "install", "folium"], check=True)
            import folium
        except Exception:
            return _mapa_estatico(t, ano)

    figura = folium.Figure(height=altura)
    centro = foco == "centro"
    m = folium.Map(location=[-22.5068, -43.1790] if centro else [-22.48, -43.12], zoom_start=15 if centro else 11,
                   tiles=None, control_scale=True)
    m.add_to(figura)
    folium.TileLayer("cartodbpositron", name="Mapa claro").add_to(m)
    folium.TileLayer("openstreetmap", name="OpenStreetMap").add_to(m)
    folium.TileLayer(tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                     attr="Esri World Imagery", name="Satélite").add_to(m)
    grupos = {}
    for cat in t["categoria"].unique():
        grupos[cat] = folium.FeatureGroup(name=f"{cat}").add_to(m)
    for r in t.sort_values("visitantes", ascending=False, na_position="first").itertuples():
        cor = CATEGORIA_COR.get(r.categoria, AZUL)
        tem = not (isinstance(r.visitantes, float) and math.isnan(r.visitantes))
        raio = 6 + 24 * math.sqrt(r.visitantes / vmax) if tem else 6
        var = ""
        if tem and not math.isnan(r.v2019) and r.v2019 > 0:
            p = 100 * (r.visitantes / r.v2019 - 1)
            sinal = "+" if p >= 0 else "−"
            var = f'<div style="font-size:12px;color:{TINTA2}">{sinal}{_n(abs(p))}% em relação a 2019</div>'
        aviso = ('<div style="font-size:11px;color:#898781;margin-top:4px">📍 posição aproximada (pelo endereço)</div>'
                 if r.posicao == "aproximada" else "")
        mini = _mini_serie(r.serie, ano, cor) if len(r.serie) > 1 else ""
        popup = (f'<div style="font-family:system-ui,Segoe UI,Arial,sans-serif;width:260px">'
                 f'<div style="font-size:14px;font-weight:700;color:{TINTA}">{_esc(r.atrativo)}</div>'
                 f'<div style="font-size:11.5px;color:{TINTA2};margin-bottom:6px">{_esc(r.categoria)} · {_esc(r.endereco)}</div>'
                 f'<div style="font-size:20px;font-weight:700">{_n(r.visitantes) if tem else "sem dado"}'
                 f' <span style="font-size:12px;font-weight:500;color:{TINTA2}">visitantes em {ano}</span></div>'
                 f'{var}{mini}{aviso}'
                 f'<a href="{_link_maps(r.atrativo, r.endereco)}" target="_blank" rel="noopener" '
                 f'style="display:inline-block;margin-top:6px;font-size:12.5px;font-weight:600;color:{AZUL}">'
                 f'Abrir no Google Maps ↗</a></div>')
        folium.CircleMarker(
            location=[r.lat, r.lon], radius=raio, color="#ffffff", weight=2, fill=True,
            fill_color=cor if tem else "#ffffff", fill_opacity=0.82 if tem else 1.0,
            tooltip=f"{r.atrativo}: {_n(r.visitantes) if tem else 'sem dado'} ({ano})",
            popup=folium.Popup(popup, max_width=300),
        ).add_to(grupos[r.categoria])
        if not tem:
            folium.CircleMarker(location=[r.lat, r.lon], radius=6, color=cor, weight=2, fill=False).add_to(grupos[r.categoria])
    legenda = (f'<div style="position:absolute;bottom:22px;left:12px;z-index:9999;background:rgba(252,252,251,.95);'
               f'border:1px solid rgba(11,11,11,.12);border-radius:10px;padding:9px 12px;font-family:system-ui,Segoe UI,'
               f'Arial,sans-serif;font-size:12px;color:{TINTA}">'
               f'<div style="font-weight:700;margin-bottom:4px">Atrativos · {ano}</div>'
               + "".join(f'<div><span style="display:inline-block;width:11px;height:11px;border-radius:50%;'
                         f'background:{CATEGORIA_COR.get(c, AZUL)};margin-right:6px;vertical-align:-1px"></span>{_esc(c)}</div>'
                         for c in t["categoria"].unique())
               + f'<div style="color:{TINTA2};margin-top:4px">tamanho = visitantes no ano<br>'
               f'○ vazio = sem dado em {ano}<br>clique num círculo para detalhes</div></div>')
    m.get_root().html.add_child(folium.Element(legenda))
    folium.LayerControl(collapsed=True).add_to(m)
    try:
        from folium.plugins import Fullscreen
        Fullscreen(position="topleft", title="Tela cheia", title_cancel="Sair da tela cheia").add_to(m)
    except Exception:
        pass
    if not centro:
        m.fit_bounds([[t["lat"].min() - 0.01, t["lon"].min() - 0.01], [t["lat"].max() + 0.01, t["lon"].max() + 0.01]])

    if centro:
        _mostrar(_cabecalho(f"Zoom no Centro Histórico ({ano})", "Museus, palácios e igrejas ficam a poucos "
                            "quarteirões uns dos outros; use a roda do mouse para afastar.", "Resultado 5"))
        display(m)
        return m
    com = t.dropna(subset=["visitantes"]).sort_values("visitantes", ascending=False)
    top = com.head(3)
    texto = (f"{_n(len(t))} atrativos com endereço fixo; {_n(len(com))} com visitação publicada em {ano}. "
             "Mais visitados: " + ", ".join(f"<b>{_esc(r.atrativo)}</b> ({_n(r.visitantes)})" for r in top.itertuples())
             + ". Eventos (Som e Luz, saraus e concertos) acontecem nesses espaços e ficam fora do mapa.")
    _mostrar(_cabecalho(f"Mapa dos atrativos ({ano})", texto, "Resultado 5"))
    display(m)
    return m


def _mapa_estatico(t: pd.DataFrame, ano: int) -> None:
    """Alternativa sem internet/folium: posição relativa dos atrativos (sem fundo de mapa)."""
    fig, ax = plt.subplots(figsize=(10, 6))
    vmax = t["visitantes"].max()
    for r in t.itertuples():
        tem = not math.isnan(r.visitantes)
        cor = CATEGORIA_COR.get(r.categoria, AZUL)
        ax.scatter(r.lon, r.lat, s=(40 + 1600 * r.visitantes / vmax) if tem else 40, color=cor if tem else "white",
                   edgecolor=cor if not tem else "white", linewidth=1.5, alpha=0.85, zorder=3)
        ax.annotate(r.atrativo, (r.lon, r.lat), xytext=(5, 4), textcoords="offset points", fontsize=7.5, color=TINTA2)
    ax.set_aspect(1 / math.cos(math.radians(22.5)))
    _eixo_limpo(ax, grade_y=False)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines["bottom"].set_visible(False)
    _mostrar(_cabecalho(f"Atrativos ({ano}): posição relativa", "O folium não está disponível nesta sessão; "
                        "este é um esquema sem fundo de mapa.", "Resultado 5") + _img_png(fig))


# ---------------------------------------------------------------------------------------------
# 10. O projeto em números
# ---------------------------------------------------------------------------------------------
def painel_final(cam, pdfs: pd.DataFrame, extracao: pd.DataFrame, qualidade: pd.DataFrame,
                 duracao_s: float | None = None) -> None:
    a = _ler_ouro(cam, "atrativos_anual")
    anc = a[a["ancora"].astype(str).str.lower().isin(["true", "1"])].groupby("ano")["visitantes"].sum()
    o = _ler_ouro(cam, "ocupacao_mensal").groupby("ano")["taxa_media_pct"].mean()
    ult = int(anc.index.max())
    _, lo = _contar_csv(cam.analitico)
    ok_q = int((qualidade["resultado"] == "ok").sum())
    n_q = int(qualidade["resultado"].isin(["ok", "atenção", "falha"]).sum())
    trocas, _ = _ocr_trocas(qualidade)
    t1 = (_tile("Relatórios processados", _n(int((pdfs['status'] == 'ok').sum())),
                f"{_n(pdfs['paginas'].sum())} páginas")
          + _tile("Tabelas extraídas", _n(int(extracao["datasets"].sum())), "camada bronze")
          + _tile("Linhas na base analítica", _n(lo), f"camada ouro, {_n(_contar_csv(cam.analitico)[0])} tabelas")
          + _tile("Regras de qualidade ok", f"{ok_q}/{n_q}", "0 falhas" if not (qualidade['resultado'] == 'falha').any() else "há falhas",
                  OK if not (qualidade['resultado'] == 'falha').any() else FALHA))
    t2 = (_tile(f"Visitantes nos atrativos-âncora ({ult})", _n(anc[ult]),
                f"{_n(100 * anc[ult] / anc.get(2019, np.nan))}% de 2019", AZUL)
          + _tile(f"Ocupação hoteleira média ({int(o.index.max())})", f"{_n(o.iloc[-1], 1)}%",
                  f"2019: {_n(o.get(2019, np.nan), 1)}%", AZUL)
          + _tile("OCR: células ajustadas", trocas, "trocadas pela reconciliação", AZUL)
          + (_tile("Tempo total desta execução", f"{_n(duracao_s / 60, 1)} min", "reexecução sem mudanças ≈ segundos")
             if duracao_s is not None else ""))
    _mostrar(_cabecalho("O projeto em números", "Resumo desta execução do pipeline.", "Encerramento")
             + f'<div class="tiles">{t1}</div><div class="tiles">{t2}</div>' + _faixa_pipeline(None))
