# %% [markdown]
# # Consolidação 2015-2025: séries prontas para análise
# Junta os CSVs de cada ano (`datasets/<ano>/`) em séries únicas, padroniza nomes (atrativos, CITs,
# UFs, meses) e grava em `datasets/consolidado/` (CSVs e um Excel com uma aba por série).

# %%
import os, glob, re, unicodedata, difflib
import pandas as pd
BASE = SAIDA  # pasta datasets/ (uma subpasta por ano)
OUT = os.path.join(BASE, 'consolidado'); os.makedirs(OUT, exist_ok=True)
MESES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']

def ler(nome, anos=None):
    """Lê datasets/<ano>/<nome>.csv de todos os anos disponíveis."""
    dfs = []
    for arq in sorted(glob.glob(os.path.join(BASE, '20[0-9][0-9]', f'{nome}.csv'))):
        ano = int(os.path.basename(os.path.dirname(arq)))
        if anos and ano not in anos: continue
        d = pd.read_csv(arq, sep=';', decimal=',', encoding='utf-8-sig')
        d['ano_relatorio'] = ano
        dfs.append(d)
    return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()

def chave(s):
    s = unicodedata.normalize('NFD', str(s)); s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    s = re.sub(r'[\*¹²³’”"\'°ª]', '', s.lower())
    s = re.sub(r'\s*[-–]\s*', ' - ', s)
    return re.sub(r'\s+', ' ', s).strip(' .-')

# Nomes padronizados
ATRATIVOS = {
    'museu imperial': 'Museu Imperial', 'museu casa de santos dumont': 'Museu Casa de Santos Dumont',
    'museu casa do colono': 'Museu Casa do Colono', 'casa stefan zweig': 'Casa Stefan Zweig',
    'palacio rio negro': 'Palácio Rio Negro', 'som e luz': 'Som e Luz', 'um sarau imperial': 'Um Sarau Imperial',
    'cervejaria bohemia': 'Centro de Experiência Cervejeira Bohemia', 'cervejaria bohemia (tour interativo)': 'Centro de Experiência Cervejeira Bohemia',
    'centro de exp. cervejeiro bohemia': 'Centro de Experiência Cervejeira Bohemia',
    'centro cultural estacao nogueira': 'Centro Cultural Estação Nogueira', 'palacio amarelo (cmp)': 'Palácio Amarelo (Câmara Municipal)',
    'palacio amarelo (camara municipal)': 'Palácio Amarelo (Câmara Municipal)', 'igreja de confissao luterana': 'Igreja de Confissão Luterana',
    'casa de petropolis': 'Casa de Petrópolis – Instituto de Cultura', 'casa de petropolis inst. de cultura': 'Casa de Petrópolis – Instituto de Cultura',
    'casa de petropolis instituto de cultura': 'Casa de Petrópolis – Instituto de Cultura', 'museu dos brinquedos': 'Museu dos Brinquedos',
    'galeria expositiva princesa isabel (catedral)': 'Galeria Expositiva Princesa Isabel (Catedral)',
    'parnaso - geral': 'PARNASO – total das 3 sedes', 'parnaso - total das tres sedes': 'PARNASO – total das 3 sedes',
    'parnaso - sede petropolis': 'PARNASO – sede Petrópolis', 'parnaso - sede teresopolis': 'PARNASO – sede Teresópolis',
    'parnaso - sede guapimirim': 'PARNASO – sede Guapimirim', 'parnaso - sede teresdpolis': 'PARNASO – sede Teresópolis', 'parque cremerie': 'Parque Crèmerie',
    'parque natural municipal padre quinha': 'Parque Natural Municipal Padre Quinha',
    'concerto - casa de petropolis': 'Concertos/Recitais – Casa de Petrópolis',
    'concertos/recitais - casa de petropolis': 'Concertos/Recitais – Casa de Petrópolis',
}
def padroniza(s, mapa):
    """Nome padronizado. Tolera erros de OCR ('Teresdpolis', 'Estagcao'), mas não escolhe
    quando há mais de um candidato."""
    k = chave(s)
    if k in mapa: return mapa[k]
    parecidos = difflib.get_close_matches(k, list(mapa), n=2, cutoff=0.86)
    if len(parecidos) == 1 or (len(parecidos) == 2 and mapa[parecidos[0]] == mapa[parecidos[1]]):
        return mapa[parecidos[0]]
    if len(k) > 8:                      # prefixo igual, só se apontar para um único nome
        alvos = {v for kk, v in mapa.items() if k.startswith(kk[:12]) or kk.startswith(k[:12])}
        if len(alvos) == 1: return alvos.pop()
    return str(s).strip()

def grava(df, nome):
    df.to_csv(os.path.join(OUT, f'{nome}.csv'), index=False, sep=';', decimal=',', encoding='utf-8-sig')
    SERIES[nome] = df
    print(f'{nome:<40} {len(df):>6} linhas  anos: {sorted(df["ano"].dropna().unique().astype(int).tolist()) if "ano" in df else "-"}')
SERIES = {}

# %% [markdown]
# ## 1. Visitação mensal por atrativo (2015-2024)
# 2022 e 2023 vêm de OCR: `ocr_confere` diz se a linha fecha a soma (meses = total impresso) e `ocr_ajustado`
# marca as células trocadas pela reconciliação (a leitura original fica em `valor_lido_ocr`).
# 2025 só tem total anual (fica em outra série).

# %%
partes = []
a = ler('atrativos_visitacao_mensal')
if not a.empty: partes.append(a.rename(columns={'atrativo': 'nome', 'visitantes': 'valor'}))
for nome in ['indicadores_mensal_ocr_longo', 'atrativos_visitacao_mensal_ocr', 'atrativos_naturais_mensal_ocr', 'indicadores_mensal',
             'atrativos_naturais_mensal', 'entretenimento_mensal', 'entretenimento_mensal_ocr']:
    d = ler(nome)
    if d.empty: continue
    col = 'indicador' if 'indicador' in d else ('atrativo' if 'atrativo' in d else 'atracao')
    vcol = 'valor' if 'valor' in d else ('visitantes' if 'visitantes' in d else 'espectadores')
    partes.append(d.rename(columns={col: 'nome', vcol: 'valor'}))
vis = pd.concat(partes, ignore_index=True)
vis = vis[~vis['nome'].astype(str).str.match(r'(?i)^(cits|n[ºo°2] de|disque|total)')]
vis['atrativo'] = vis['nome'].map(lambda s: padroniza(s, ATRATIVOS))
vis = vis[vis['atrativo'].str.contains('[a-zà-ú]')]   # descarta cabeçalhos lidos pelo OCR (só maiúsculas)
vis['ano'] = vis['ano'].fillna(vis['ano_relatorio']).astype(int)
for c in ('ocr_confere', 'ocr_ajustado', 'valor_lido_ocr'):
    if c not in vis: vis[c] = None
vis = (vis.sort_values('ocr_confere', na_position='first')
          .drop_duplicates(['ano', 'mes', 'atrativo'], keep='first'))
vis = vis[['ano', 'mes', 'mes_num', 'atrativo', 'valor', 'ocr_confere', 'ocr_ajustado', 'valor_lido_ocr',
           'fonte_relatorio', 'fonte_pagina', 'fonte_tabela']].sort_values(['atrativo', 'ano', 'mes_num'])
grava(vis.rename(columns={'valor': 'visitantes'}), 'visitacao_atrativos_mensal')

# %% [markdown]
# ## 2. Taxa média de ocupação hoteleira - fins de semana e feriados (2015-2025, mensal)

# %%
oc = ler('ocupacao_hoteleira_mensal')
oc = oc[oc['tipo_linha'] == 'mensal'].copy()
oc['mes'] = oc['mes_num'].astype(int).map(lambda m: MESES[m - 1])
grava(oc[['ano', 'mes', 'mes_num', 'distrito_1', 'distritos_2a5', 'taxa_media', 'fonte_relatorio', 'fonte_pagina', 'fonte_tabela']]
      .sort_values(['ano', 'mes_num']), 'ocupacao_hoteleira_mensal')

# %% [markdown]
# ## 3. Procedência dos visitantes nos CITs (anual): estados e países

# %%
UFS = {'rj': 'Rio de Janeiro', 'sp': 'São Paulo', 'mg': 'Minas Gerais', 'es': 'Espírito Santo', 'rs': 'Rio Grande do Sul', 'sc': 'Santa Catarina',
       'pr': 'Paraná', 'ba': 'Bahia', 'pe': 'Pernambuco', 'ce': 'Ceará', 'df': 'Distrito Federal', 'go': 'Goiás', 'pa': 'Pará', 'am': 'Amazonas',
       'rn': 'Rio Grande do Norte', 'pb': 'Paraíba', 'ms': 'Mato Grosso do Sul', 'mt': 'Mato Grosso', 'ma': 'Maranhão', 'al': 'Alagoas', 'pi': 'Piauí',
       'se': 'Sergipe', 'to': 'Tocantins', 'ac': 'Acre', 'ro': 'Rondônia', 'ap': 'Amapá', 'rr': 'Roraima', 'brasilia': 'Distrito Federal', 'parana': 'Paraná'}
def uf_nome(s):
    k = chave(s); return UFS.get(k, str(s).strip())
for nome, col, saida in [('procedencia_estados', 'uf', 'procedencia_estados_anual'), ('procedencia_paises', 'pais', 'procedencia_paises_anual')]:
    d = ler(nome)
    if d.empty: continue
    d = d[~d[col].astype(str).str.match(r'(?i)^(total|subtotal|outros)')].copy()
    if col == 'uf': d[col] = d[col].map(uf_nome)
    else: d[col] = d[col].astype(str).str.strip().replace({'Twain': 'Taiwan', 'Russia': 'Rússia', 'Colombia': 'Colômbia'})
    d['ano'] = d['ano_relatorio']
    grava(d[['ano', col, 'turistas', 'pct', 'fonte_relatorio', 'fonte_pagina', 'fonte_tabela']].sort_values(['ano', 'turistas'], ascending=[True, False]), saida)

# %% [markdown]
# ## 4. Capacidade de hospedagem (por região e por tipo) e turismo pedagógico

# %%
for nome, col in [('capacidade_por_regiao', 'regiao'), ('capacidade_por_tipo', 'tipo')]:
    d = ler(nome)
    if d.empty: continue
    d[col] = d[col].astype(str).str.strip().str.upper().str.replace('REGIÃO', 'Região')
    d = d[~d[col].eq('TOTAL')]
    d['ano'] = d['ano_relatorio']
    grava(d[['ano', col] + [c for c in ['mhs', 'pct_mhs', 'uhs', 'pct_uhs', 'leitos', 'pct_leitos'] if c in d] + ['fonte_relatorio', 'fonte_pagina', 'fonte_tabela']], nome + '_anual')
p = ler('turismo_pedagogico')
if not p.empty:
    p['atrativo'] = p['atrativo'].map(lambda s: padroniza(s, ATRATIVOS)); p['ano'] = p['ano_relatorio']
    grava(p[['ano', 'atrativo'] + [c for c in ['visitacao_total', 'visitacao_escolar', 'pct_escolar', 'pct_visitacao_escolar'] if c in p]
            + ['fonte_relatorio', 'fonte_pagina', 'fonte_tabela']], 'turismo_pedagogico_anual')

# %% [markdown]
# ## 5. Disque Turismo (mensal) e Passaporte Estrada Real (mensal)

# %%
partes = []
d = ler('disque_turismo_mensal')
if not d.empty:
    d['canal'] = d['canal'].astype(str)
    d['valor'] = d['telefonemas'] if 'telefonemas' in d else d['atendimentos']
    if 'atendimentos' in d and 'telefonemas' in d: d['valor'] = d['telefonemas'].fillna(d['atendimentos'])
    d = d.drop(columns=[c for c in ['telefonemas', 'atendimentos'] if c in d])
    partes.append(d)
for nome in ['servicos_turisticos_mensal', 'indicadores_mensal', 'indicadores_mensal_ocr_longo']:
    x = ler(nome)
    if x.empty: continue
    col = 'indicador'; vcol = 'quantidade' if 'quantidade' in x else 'valor'
    x = x[x[col].astype(str).str.contains('(?i)disque')].rename(columns={col: 'canal', vcol: 'valor'})
    partes.append(x)
if partes:
    dt = pd.concat(partes, ignore_index=True)
    dt['canal'] = dt['canal'].map(lambda s: 'WhatsApp' if re.search('(?i)whats', str(s)) else ('Total' if re.search('(?i)total', str(s)) else '0800'))
    dt['ano'] = dt['ano'].fillna(dt['ano_relatorio']).astype(int)
    if 'mes_num' not in dt or dt['mes_num'].isna().any():
        dt['mes_num'] = dt['mes'].map({m: i + 1 for i, m in enumerate(MESES)})
    dt = dt.drop_duplicates(['ano', 'mes', 'canal'])
    for c in ('ocr_confere', 'ocr_ajustado', 'valor_lido_ocr'):   # 2022 vem de OCR (Quadro 1 do relatório)
        if c not in dt: dt[c] = None
    grava(dt[['ano', 'mes', 'mes_num', 'canal', 'valor', 'ocr_confere', 'ocr_ajustado', 'valor_lido_ocr',
              'fonte_relatorio', 'fonte_pagina', 'fonte_tabela']].sort_values(['canal', 'ano', 'mes_num']), 'disque_turismo_mensal')
er = ler('estrada_real_mensal')
if not er.empty:
    grava(er[['ano', 'mes', 'mes_num', 'indicador', 'quantidade', 'fonte_relatorio', 'fonte_pagina', 'fonte_tabela']], 'estrada_real_mensal')

# %% [markdown]
# ## 6. Excel com todas as séries + inventário dos arquivos

# %%
with pd.ExcelWriter(os.path.join(OUT, 'series_turismo_petropolis.xlsx')) as xw:
    for nome, df in SERIES.items():
        df.to_excel(xw, sheet_name=nome[:31], index=False)
inv = [{'ano': os.path.basename(os.path.dirname(a)), 'arquivo': os.path.basename(a), 'linhas': sum(1 for _ in open(a, encoding='utf-8-sig')) - 1}
       for a in sorted(glob.glob(os.path.join(BASE, '20[0-9][0-9]', '*.csv')))]
pd.DataFrame(inv).to_csv(os.path.join(OUT, 'inventario_datasets.csv'), index=False, sep=';', encoding='utf-8-sig')
print('Arquivos em', OUT)
