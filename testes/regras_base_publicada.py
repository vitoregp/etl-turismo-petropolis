"""
Reaplica as regras de qualidade da camada ouro à base publicada no repositório do painel.

A base publicada (pasta data/ do repositório painel-turismo-petropolis) tem os mesmos 12 CSVs da camada ouro.
Este script copia esses CSVs para uma pasta temporária com a estrutura do pipeline (datasets/analitico/) e chama
a mesma função de qualidade do ETL (pipeline.checar_qualidade). Só entram no resultado as regras da camada ouro;
as regras de extração e de OCR dependem da camada bronze, que não é publicada.

Uso:
  python testes/regras_base_publicada.py --dados <pasta data/ do painel ou URL raw do GitHub> [--codigo etl]
         [--saida testes/resultados/regras_base_publicada.csv]
Exemplo (Colab, sem clonar o painel):
  python testes/regras_base_publicada.py --codigo /content/etl \
         --dados https://raw.githubusercontent.com/vitoregp/painel-turismo-petropolis/main/data
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQUIVOS = ["atrativos_mensal", "atrativos_anual", "ocupacao_mensal", "capacidade_tipo", "capacidade_regiao",
            "cits_origem_anual", "procedencia_estados", "procedencia_paises", "disque_turismo_mensal",
            "disque_turismo_anual", "estrada_real_mensal", "turismo_pedagogico"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dados", required=True, help="pasta local ou URL (raw) com os 12 CSVs publicados")
    ap.add_argument("--codigo", default=os.path.join(os.path.dirname(AQUI), "etl"), help="pasta com pipeline.py")
    ap.add_argument("--saida", default=os.path.join(AQUI, "resultados", "regras_base_publicada.csv"))
    a = ap.parse_args()
    sys.path.insert(0, a.codigo)
    import pipeline as P

    with tempfile.TemporaryDirectory() as tmp:
        cam = P.Caminhos(tmp).criar()
        for nome in ARQUIVOS:
            destino = os.path.join(cam.analitico, f"{nome}.csv")
            origem = f"{a.dados.rstrip('/')}/{nome}.csv"
            if origem.startswith(("http://", "https://")):
                with urllib.request.urlopen(origem, timeout=60) as r, open(destino, "wb") as f:
                    f.write(r.read())
            else:
                shutil.copyfile(origem, destino)
        rel, _ = P.checar_qualidade(cam)
    rel = rel[rel["etapa"] == "ouro"].reset_index(drop=True)
    os.makedirs(os.path.dirname(os.path.abspath(a.saida)), exist_ok=True)
    rel.to_csv(a.saida, index=False, sep=";", encoding="utf-8-sig")
    verif = rel[rel["resultado"] != "informativo"]
    print(f"Regras verificáveis: {(verif['resultado'] == 'ok').sum()} de {len(verif)} ok; "
          f"regras informativas: {(rel['resultado'] == 'informativo').sum()}")
    print(rel[["regra", "resultado"]].to_string(index=False))
    print("Resultado gravado em", a.saida)


if __name__ == "__main__":
    main()
