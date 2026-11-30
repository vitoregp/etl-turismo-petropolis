# ETL — Desempenho do Turismo de Petrópolis (2015–2025)

Código do processo de extração, transformação e carga (ETL) que converte os 11 relatórios anuais em PDF
*Desempenho do Turismo de Petrópolis*, do Observatório Regional do Turismo de Petrópolis, em uma base de dados
estruturada e rastreável. A base gerada alimenta o painel público
[painel-turismo-petropolis](https://github.com/vitoregp/painel-turismo-petropolis).

Projeto de Conclusão de Curso — Tecnólogo em Ciência de Dados e Business Intelligence, Universidade Católica de
Petrópolis (UCP), 2026. Autor: Vitor Emanoel Gonçalves Pereira.

## Conteúdo

| Caminho | O que é |
|---|---|
| `ETL_Turismo_Petropolis.ipynb` | Notebook do Google Colab com o processo completo (é a versão que roda). |
| `etl/` | Os mesmos módulos que o notebook grava em `/content/etl/`, em arquivos `.py` para leitura e testes. |
| `pdfs/fontes.csv` | Os 11 relatórios de entrada: nome do arquivo, páginas, tamanho, hash SHA-256 e link direto do PDF no site da prefeitura. |
| `testes/` | Teste das configurações de OCR, gabarito, sorteio da amostra de conferência, reaplicação das regras de qualidade à base publicada e resultados. |
| `.gitignore` | Arquivos grandes regeneráveis pelos scripts de testes/ (leituras por célula, população da amostra, comparação OCR × gabarito). |
| `ferramentas/sincronizar_notebook.py` | Copia os módulos de `etl/` para as células `%%writefile` do notebook. |
| `requirements.txt` | Bibliotecas e versões usadas na execução de referência. |

## Como executar

1. Baixe os relatórios no site do Observatório (<https://www.petropolis.rj.gov.br/turispetro/observatorio>; o link
   direto de cada PDF está em `pdfs/fontes.csv`) e salve-os no Google Drive em `MyDrive/UCP_turismo/pdfs/` com o nome
   `Desempenho_do_Turismo_de_Petropolis_<ano>.pdf`. Confira o hash de cada arquivo com `pdfs/fontes.csv`
   (o pipeline também registra o SHA-256 de cada PDF em `etl/manifesto.json`).
2. Abra `ETL_Turismo_Petropolis.ipynb` no Google Colab e execute *Ambiente de execução → Executar tudo*.
   A seção 1 instala as dependências (inclusive o Tesseract); a seção 2 grava o código em `/content/etl/`.
3. As saídas ficam em `MyDrive/UCP_turismo/`:

| Pasta | Camada | Conteúdo |
|---|---|---|
| `datasets/<ano>/` | bronze | tabelas extraídas de cada PDF, como estão no relatório |
| `datasets/consolidado/` | prata | séries 2015–2025 com nomes padronizados |
| `datasets/analitico/` | ouro | base limpa usada no painel (mesmos CSVs da pasta `data/` do painel) |
| `qualidade/` | — | relatório de regras, linhas de OCR a revisar e células trocadas pela reconciliação |
| `banco/` | carga | SQLite e Parquet da base |

Toda linha da base guarda `fonte_relatorio`, `fonte_pagina` (página do arquivo PDF) e `fonte_tabela`, para que
qualquer número possa ser conferido no relatório. Em valores agregados (ex.: soma dos meses), a página e a tabela
listam todas as origens, separadas por `; `.

## OCR e conferência

Os relatórios de 2022 e 2023 trazem quadros em imagem, lidos por OCR (Tesseract) célula a célula. Quando a soma
dos meses não fecha com o total impresso, o pipeline relê as células com configurações alternativas e procura a
menor troca de células que fecha a conta (até 3 células; entre trocas do mesmo tamanho fica a mais votada pelas
configurações; em caso de empate, a linha vai para revisão). Cada célula trocada fica marcada
(`ocr_ajustado`) com a leitura original (`valor_lido_ocr`), e a lista completa sai em
`qualidade/ocr_ajustes.csv`. Os negativos, impressos em vermelho, recebem o sinal pela cor da célula.

A acurácia do OCR é medida em `testes/` contra um gabarito transcrito à mão das páginas-imagem
(`testes/gabarito_ocr.csv`, 658 células, conferido pelas somas impressas). Resultados da execução de referência
(`testes/resultados/`):

| Medida | Resultado |
|---|---|
| Configuração principal, célula a célula, sem reconciliação | 611 de 658 células (92,9%; IC 95%: 90,6–94,6) |
| Pelo menos uma das 14 configurações acerta | 658 de 658 (100%) |
| Valor final gravado pelo pipeline (bronze) | 654 de 658 (99,4%); os 4 erros estão em colunas da Tabela 27 de 2022 (CAGED) sem conferência por linha, que não entram no painel e ficam com aviso no log |
| Valores da camada ouro lidos por OCR | 415 de 415 conferem com o gabarito |

A conferência da base (camada ouro) contra os PDFs usa uma amostra aleatória estratificada (ano × tabela × forma de
leitura, 10% de cada estrato arredondado para cima): 507 de 4.582 valores, sorteados por
`testes/amostra_conferencia.py` com semente fixa (`testes/conferencia/`). A conferência foi dividida: o autor
conferiu os valores de 2015, 2020 e 2025; os demais foram conferidos com apoio de IA (Claude), pela imagem de cada
página (`testes/conferencia/conferencia_claude.csv`) ou, para os valores lidos por OCR, pelo gabarito; a parte do autor
está em `testes/conferencia/conferencia_autor.csv`. Resultado (`testes/conferencia/resultado_conferencia.csv`): nenhuma
divergência nos 507 valores, taxa de erro de 0% (IC 95% de Wilson: 0–0,75%), abaixo do limite de 1% da hipótese do trabalho.

Além da amostra, o autor conferiu no PDF as 43 células trocadas pela reconciliação do OCR (`qualidade/ocr_ajustes.csv`),
19 delas na base do painel: todas conferem (`testes/conferencia/conferencia_ocr_ajustes_autor.csv`). Duas anotações da
primeira leitura tinham erro de digitação e foram corrigidas na segunda; a coluna `primeira_leitura` registra os dois casos.

```bash
# teste das configurações de OCR (≈ 15 min no Colab) e do valor final do pipeline
python testes/teste_config_ocr.py --pdfs /content/drive/MyDrive/UCP_turismo/pdfs \
       --datasets /content/drive/MyDrive/UCP_turismo/datasets --codigo /content/etl
# sorteio da amostra de conferência
python testes/amostra_conferencia.py --analitico /content/drive/MyDrive/UCP_turismo/datasets/analitico
# regras de qualidade reaplicadas à base publicada no painel (resultado em testes/resultados/regras_base_publicada.csv)
python testes/regras_base_publicada.py --codigo /content/etl \
       --dados https://raw.githubusercontent.com/vitoregp/painel-turismo-petropolis/main/data
```

## Licenças

- Código: MIT (arquivo `LICENSE`).
- Dados derivados (CSVs, SQLite, Parquet e planilhas gerados pelo pipeline): Creative Commons Atribuição 4.0
  Internacional (CC BY 4.0), arquivo `LICENSE-DADOS.md`. Cite como: PEREIRA, V. E. G. *Base de dados do turismo de
  Petrópolis 2015–2025*, a partir dos relatórios do Observatório Regional do Turismo de Petrópolis.
- Os relatórios originais em PDF são publicados pela Prefeitura de Petrópolis e não são redistribuídos aqui.

## Uso de inteligência artificial

O código, os testes e a documentação foram desenvolvidos com apoio do Claude (Anthropic), sob orientação e revisão
do autor, como declarado no trabalho escrito.
