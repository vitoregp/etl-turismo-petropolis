"""
Sorteia a amostra estratificada para a conferência manual da base (camada ouro) contra os PDFs.

População: todos os valores numéricos da camada ouro que foram copiados de um relatório (os valores
calculados pelo pipeline, como somas dos meses, percentuais derivados e "não escolar", ficam de fora,
porque são conferidos pelas regras de qualidade, não contra o PDF).

Estratos: ano do relatório × tabela da base × forma de leitura (texto ou OCR).
Tamanho: 10% de cada estrato, arredondado para cima (pelo menos 1 valor por estrato).
Semente fixa: a mesma amostra sai sempre que a base for a mesma.

Além disso, todos os valores da população lidos por OCR (2022–2023) são comparados com o gabarito transcrito
à mão (testes/gabarito_ocr.csv), ou seja, a forma "OCR" é conferida em 100%, não só na amostra.

Uso:
  python testes/amostra_conferencia.py --analitico <pasta datasets/analitico> [--saida testes/conferencia]
         [--codigo /content/etl]
Saídas: populacao.csv, amostra.csv (uma linha por valor sorteado, com página e tabela de origem e campos
para preencher), resumo_amostra.csv e ocr_ouro_x_gabarito.csv.
"""
from __future__ import annotations

import argparse
import math
import os

import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
SEMENTE = 20261128
FRACAO = 0.10

# tabela da base -> (colunas de identificação da linha, colunas de valor copiadas do PDF)
EXTRAIDOS = {
    "atrativos_mensal": (["atrativo", "mes"], ["visitantes"]),
    "atrativos_anual": (["atrativo"], ["visitantes"]),            # só os totais publicados (ver filtro)
    "ocupacao_mensal": (["mes"], ["distrito_1_pct", "distritos_2a5_pct", "taxa_media_pct"]),
    "capacidade_tipo": (["tipo"], ["mhs", "pct_mhs", "uhs", "pct_uhs", "leitos", "pct_leitos"]),
    "capacidade_regiao": (["regiao"], ["mhs", "pct_mhs", "uhs", "pct_uhs", "leitos", "pct_leitos"]),
    "cits_origem_anual": ([], ["nacionais", "internacionais", "total"]),
    "procedencia_estados": (["uf"], ["turistas", "pct"]),
    "procedencia_paises": (["pais"], ["turistas", "pct"]),
    "disque_turismo_mensal": (["canal", "mes"], ["atendimentos"]),
    "disque_turismo_anual": (["canal"], ["atendimentos"]),        # só os totais publicados
    "estrada_real_mensal": (["indicador", "mes"], ["quantidade"]),
    "turismo_pedagogico": (["atrativo"], ["visitacao_total", "visitacao_escolar", "pct_escolar"]),
}
NOME_PDF = "Desempenho_do_Turismo_de_Petropolis_{ano}.pdf"
# tabelas publicadas como imagem e lidas por OCR (relatório, tabela)
TABELAS_OCR = {(2022, "Quadro 1"), (2022, "Tabela 27"), (2023, "T1"), (2023, "T2"), (2023, "T3"), (2023, "T4")}


def populacao(analitico: str) -> pd.DataFrame:
    linhas = []
    for tabela, (ids, cols) in EXTRAIDOS.items():
        arq = os.path.join(analitico, f"{tabela}.csv")
        if not os.path.exists(arq):
            continue
        d = pd.read_csv(arq)
        if "origem_valor" in d:
            d = d[d["origem_valor"] != "soma dos meses"]
        for _, r in d.iterrows():
            ocr = (str(r.get("ocr_confere", "não se aplica")) != "não se aplica" or "OCR" in str(r.get("origem_valor", ""))
                   or (int(r.get("fonte_relatorio", r["ano"])), str(r.get("fonte_tabela", ""))) in TABELAS_OCR)
            for c in cols:
                if c not in d or pd.isna(r[c]):
                    continue
                linhas.append(dict(
                    tabela_base=tabela, ano=int(r["ano"]),
                    linha=" | ".join(str(r[i]) for i in ids) if ids else "total do ano",
                    coluna=c, valor_na_base=r[c], forma="OCR" if ocr else "texto",
                    relatorio=NOME_PDF.format(ano=int(r.get("fonte_relatorio", r["ano"]))),
                    pagina_pdf=str(r.get("fonte_pagina", "")), tabela_pdf=str(r.get("fonte_tabela", "")),
                ))
    return pd.DataFrame(linhas)


def sortear(pop: pd.DataFrame) -> pd.DataFrame:
    partes = []
    for (ano, tab, forma), g in pop.groupby(["ano", "tabela_base", "forma"], sort=True):
        n = max(1, math.ceil(FRACAO * len(g)))
        partes.append(g.sample(n=n, random_state=SEMENTE).assign(estrato_tamanho=len(g), estrato_amostra=n))
    a = pd.concat(partes)
    a["_pag"] = a["pagina_pdf"].str.extract(r"(\d+)", expand=False).astype(float)
    a = a.sort_values(["ano", "_pag", "tabela_base", "linha", "coluna"]).drop(columns="_pag")
    a.insert(0, "id", range(1, len(a) + 1))
    a["valor_no_pdf"] = ""
    a["confere"] = ""
    a["observacao"] = ""
    return a


def ocr_x_gabarito(pop: pd.DataFrame, gabarito: str, codigo: str) -> pd.DataFrame:
    """Compara cada valor da população lido por OCR com o gabarito (mesmos nomes canônicos do pipeline)."""
    import sys
    sys.path.insert(0, codigo)
    import preparar_dados as P
    gab = pd.read_csv(gabarito, sep=";", dtype={"valor": str})
    gab["valor"] = pd.to_numeric(gab["valor"], errors="coerce")
    gab["atrativo"] = gab["rotulo"].map(P.canon_atrativo)
    linhas = []
    for r in pop[pop["forma"] == "OCR"].itertuples():
        g = gab[(gab["ano"] == r.ano) & (gab["tabela"] == r.tabela_pdf)]
        if r.tabela_base == "atrativos_mensal":
            atr, mes = r.linha.split(" | ")
            h = g[(g["atrativo"] == atr) & (g["coluna"] == mes)]
        elif r.tabela_base == "atrativos_anual":
            h = g[(g["atrativo"] == r.linha) & (g["coluna"] == "total")]
        elif r.tabela_base == "disque_turismo_mensal":
            canal, mes = r.linha.split(" | ")
            h = g[g["rotulo"].str.lower().str.contains("0800" if "0800" in canal else "whats") & (g["coluna"] == mes)]
        else:
            h = g.iloc[0:0]
        ref = h["valor"].iloc[0] if len(h) == 1 else None
        linhas.append(dict(ano=r.ano, tabela_base=r.tabela_base, linha=r.linha, coluna=r.coluna,
                           valor_na_base=r.valor_na_base, gabarito=ref, tabela_pdf=r.tabela_pdf, pagina_pdf=r.pagina_pdf,
                           resultado="sem par no gabarito" if ref is None else
                           ("confere" if abs(ref - r.valor_na_base) < 1e-6 else "não confere")))
    return pd.DataFrame(linhas)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--analitico", required=True)
    ap.add_argument("--saida", default=os.path.join(AQUI, "conferencia"))
    ap.add_argument("--gabarito", default=os.path.join(AQUI, "gabarito_ocr.csv"))
    ap.add_argument("--codigo", default="/content/etl", help="pasta com preparar_dados.py (nomes canônicos)")
    a = ap.parse_args()
    os.makedirs(a.saida, exist_ok=True)
    pop = populacao(a.analitico)
    am = sortear(pop)
    resumo = (pop.groupby(["ano", "forma"]).size().rename("populacao").to_frame()
              .join(am.groupby(["ano", "forma"]).size().rename("amostra")).fillna(0).astype(int).reset_index())
    pop.to_csv(os.path.join(a.saida, "populacao.csv"), index=False, sep=";", encoding="utf-8-sig")
    am.to_csv(os.path.join(a.saida, "amostra.csv"), index=False, sep=";", encoding="utf-8-sig")
    resumo.to_csv(os.path.join(a.saida, "resumo_amostra.csv"), index=False, sep=";", encoding="utf-8-sig")
    print(f"População: {len(pop)} valores | amostra: {len(am)} ({100 * len(am) / len(pop):.1f}%) "
          f"em {am.groupby(['ano', 'tabela_base', 'forma']).ngroups} estratos")
    print(resumo.to_string(index=False))
    if os.path.exists(a.gabarito):
        og = ocr_x_gabarito(pop, a.gabarito, a.codigo)
        og.to_csv(os.path.join(a.saida, "ocr_ouro_x_gabarito.csv"), index=False, sep=";", encoding="utf-8-sig")
        print("\nValores da camada ouro lidos por OCR × gabarito:", og["resultado"].value_counts().to_dict())


if __name__ == "__main__":
    main()
