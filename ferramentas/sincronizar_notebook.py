"""
Mantém o notebook e a pasta etl/ iguais.

O notebook grava o código em /content/etl/ com células `%%writefile /content/etl/<arquivo>`
(os arquivos de testes/ vão para /content/etl/testes/ e, no repositório, ficam em testes/). Este script:
  --para-notebook  copia etl/<arquivo> para a célula %%writefile correspondente do notebook;
  --para-pasta     faz o caminho inverso (extrai as células %%writefile para etl/);
  --conferir       só compara e lista o que está diferente (código de saída 1 se houver diferença).

Uso: python ferramentas/sincronizar_notebook.py --conferir
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTEBOOK = os.path.join(RAIZ, "ETL_Turismo_Petropolis.ipynb")
PASTA = os.path.join(RAIZ, "etl")
PADRAO = re.compile(r"^%%writefile\s+/content/etl/(\S+)\s*\n")


def celulas_codigo(nb: dict) -> dict[str, int]:
    out = {}
    for i, c in enumerate(nb["cells"]):
        src = "".join(c["source"]) if isinstance(c["source"], list) else c["source"]
        m = PADRAO.match(src)
        if c["cell_type"] == "code" and m:
            out[m.group(1)] = i
    return out


def caminho_repo(arq: str) -> str:
    return os.path.join(RAIZ, arq) if arq.startswith("testes/") else os.path.join(PASTA, arq)


def texto(c: dict) -> str:
    return "".join(c["source"]) if isinstance(c["source"], list) else c["source"]


def linhas(s: str) -> list[str]:
    ls = s.splitlines(keepends=True)
    return ls


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--para-notebook", action="store_true")
    g.add_argument("--para-pasta", action="store_true")
    g.add_argument("--conferir", action="store_true")
    ap.add_argument("--notebook", default=NOTEBOOK)
    a = ap.parse_args()

    nb = json.load(open(a.notebook, encoding="utf-8"))
    cel = celulas_codigo(nb)
    diferentes = []
    for arq, i in sorted(cel.items()):
        caminho = caminho_repo(arq)
        corpo_nb = PADRAO.sub("", texto(nb["cells"][i]), count=1)
        corpo_pasta = open(caminho, encoding="utf-8").read() if os.path.exists(caminho) else None
        if corpo_pasta is not None and corpo_pasta.rstrip("\n") == corpo_nb.rstrip("\n"):
            continue
        diferentes.append(arq)
        if a.para_notebook and corpo_pasta is not None:
            nb["cells"][i]["source"] = linhas(f"%%writefile /content/etl/{arq}\n" + corpo_pasta.rstrip("\n") + "\n")
            nb["cells"][i]["outputs"] = []
            nb["cells"][i]["execution_count"] = None
        elif a.para_pasta:
            os.makedirs(os.path.dirname(caminho), exist_ok=True)
            open(caminho, "w", encoding="utf-8").write(corpo_nb.rstrip("\n") + "\n")
    faltam = sorted(set(os.path.relpath(os.path.join(r, f), PASTA).replace(os.sep, "/")
                        for r, _, fs in os.walk(PASTA) for f in fs if f.endswith(".py")) - set(cel))
    if a.para_notebook:
        json.dump(nb, open(a.notebook, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        open(a.notebook, "a", encoding="utf-8").write("\n")
    print("diferentes:", diferentes or "nenhum")
    if faltam:
        print("em etl/ mas sem célula no notebook:", faltam)
    if a.conferir and (diferentes or faltam):
        sys.exit(1)


if __name__ == "__main__":
    main()
