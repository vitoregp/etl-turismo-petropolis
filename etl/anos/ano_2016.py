# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2016
# Mesmo modelo de 2015 (FCTP). As tabelas são texto; os gráficos estão em imagem, mas os dados
# deles aparecem nas tabelas - por isso extraímos só as tabelas.

# %%
import re
ANO = 2016
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1 - Visitação aos atrativos turísticos (mensal) - pág. 2

# %%
pg = pdf.pages[1]
t1 = U.tabela(pg, U.regiao(pg, r'^Visita[çc][ãa]o aos Atrativos Tur[íi]sticos$', fim=r'^(Pal[áa]cio Rio Negro fechado|Fonte)'),
              U.COLS_MESES_TOTAL + [r'^m[ée]dia'], U.MESES + ['total', 'media_mensal'])
t1 = U.numeriza(t1).rename(columns={'rotulo': 'atrativo'})
U.salva(U.meses_longo(t1, 'atrativo', 'visitantes', ANO), 'atrativos_visitacao_mensal', ANO, 2, 'T1')

# %% [markdown]
# ## T2 / T3 - Comparativos anuais - pág. 3

# %%
pg = pdf.pages[2]
t2 = U.tabela(pg, U.regiao(pg, r'^COMPARATIVO 2015', incluir_inicio=True), [r'^2015$', r'^2016$', r'^%$'],
              ['visitantes_2015', 'visitantes_2016', 'crescimento_pct'])
U.salva(U.numeriza(t2).rename(columns={'rotulo': 'atrativo'}), 'atrativos_comparativo_anual', ANO, 3, 'T2')
t3 = U.tabela(pg, U.regiao(pg, r'^Visita[çc][ãa]o ao ParNaSO', incluir_inicio=True), [r'^2015$', r'^2016$', r'^%$'],
              ['visitantes_2015', 'visitantes_2016', 'crescimento_pct'])
U.salva(U.numeriza(t3).rename(columns={'rotulo': 'parnaso'}), 'parnaso_comparativo_anual', ANO, 3, 'T3')

# %% [markdown]
# ## T4 - Turismo educativo - pág. 5

# %%
pg = pdf.pages[4]
t4 = U.tabela(pg, U.regiao(pg, r'^Participa[çc][ãa]o do Turismo Educativo'), [r'^%$'], ['pct_visitacao_escolar'])
U.salva(U.numeriza(t4).rename(columns={'rotulo': 'atrativo'}), 'turismo_pedagogico', ANO, 5, 'T4')

# %% [markdown]
# ## T5 / T6 / T7 - CITs - págs. 6-7

# %%
pg = pdf.pages[5]
t5 = U.tabela(pg, U.regiao(pg, r'^Centros de Informa[çc][ãa]o Tur[íi]stica - 2015'), [r'^2015$', r'^2016$', r'^%$'],
              ['v2015', 'v2016', 'crescimento_pct'])
U.salva(U.numeriza(t5).rename(columns={'rotulo': 'indicador'}), 'cits_totais', ANO, 6, 'T5')

bb = U.regiao(pg, r'^Centros de Informa[çc][ãa]o Tur[íi]stica – CITs – 2015', fim=r'^(\*|Fonte)')
e, d = U.lado_a_lado(pg, bb, r'^CIT$', n=1)
cols = [r'^2015$', r'^2016$', r'^crescimento']
a = U.numeriza(U.tabela(pg, e, cols, ['atend_2015', 'atend_2016', 'atend_cresc_pct']))
b = U.numeriza(U.tabela(pg, d, cols, ['turistas_2015', 'turistas_2016', 'turistas_cresc_pct']))
t6 = a.merge(b, on='rotulo', how='outer').rename(columns={'rotulo': 'cit'})
U.checa_total(t6[t6.cit != 'Total'], 'atend_2016', 16757, 'atendimentos 2016')
U.salva(t6, 'cits_por_posto', ANO, 6, 'T6')

# %% [markdown]
# ## T8 - Países emissores (ranking anual, 2 colunas) - pág. 8

# %%
pg = pdf.pages[7]
t8 = U.ranking(pg, U.regiao(pg, r'^Pa[íi]ses Emissores de Turistas'), ['turistas', 'pct'])
t8 = t8.rename(columns={'rotulo': 'pais'}).drop(columns='bloco')
U.checa_total(t8[t8.pais != 'Total'], 'turistas', 5675, 'turistas internacionais')
U.salva(t8, 'procedencia_paises', ANO, 8, 'T8')

# %% [markdown]
# ## T9 / T10 - Top 10 países e estados (2015 e 2016) - pág. 9

# %%
pg = pdf.pages[8]
for inicio, chave, nome, tid in [(r'^Principais pa[íi]ses emissores', 'pais', 'procedencia_paises_top10', 'T9'),
                                 (r'^Principais estados emissores', 'uf', 'procedencia_estados_top10', 'T10')]:
    bb = U.regiao(pg, inicio)
    e, d = U.lado_a_lado(pg, bb, r'^Total$|^TOTAL$', n=1)
    df = U.ranking(pg, bb, ['turistas', 'pct'], blocos=[e, d])
    df['ano_ref'] = df['bloco'].map({0: 2015, 1: 2016})
    U.salva(df.drop(columns='bloco').rename(columns={'rotulo': chave}), nome, ANO, 9, tid)

# %% [markdown]
# ## T11 / T12 - Internacionais x nacionais - pág. 10

# %%
pg = pdf.pages[9]
t11 = U.tabela(pg, U.regiao(pg, r'^COMPARATIVO Internacionais / Nacionais'), [r'^n', r'^porcentagem'], ['turistas', 'pct'])
U.salva(U.numeriza(t11).rename(columns={'rotulo': 'origem'}), 'nacionais_internacionais', ANO, 10, 'T11')
t12 = U.tabela(pg, U.regiao(pg, r'^COMPARATIVO Internacionais/Nacionais'), [r'^2013$', r'^2014$', r'^2015$', r'^2016$', r'^2015-2016', r'^2013-2016'],
               ['v2013', 'v2014', 'v2015', 'v2016', 'cresc_2015_2016', 'cresc_2013_2016'])
U.salva(U.numeriza(t12).rename(columns={'rotulo': 'origem'}), 'nacionais_internacionais_serie', ANO, 10, 'T12')

# %% [markdown]
# ## T13-T15 - Disque Turismo - págs. 12-13
# Nesta tabela o rótulo fica ~3 pt abaixo dos números, por isso `ytol=3.5`.

# %%
pg = pdf.pages[11]
t13 = U.tabela(pg, U.regiao(pg, r'^Liga[çc][õo]es atendidas pelo Disque'), [r'^2015$', r'^2016$', r'^%$'], ['v2015', 'v2016', 'variacao_pct'])
U.salva(U.numeriza(t13), 'disque_turismo_total', ANO, 12, 'T13')
t14 = U.tabela(pg, U.regiao(pg, r'^Disque Turismo - Informa[çc][õo]es Detalhadas', fim=r'^\* Informa'),
               U.COLS_MESES_TOTAL + [r'^%$'], U.MESES + ['total', 'pct'], ytol=3.5)
t14 = U.numeriza(t14).rename(columns={'rotulo': 'assunto'})
U.checa_total(t14[t14.assunto != 'Total'], 'total', 10695, 'ligações')
U.salva(U.meses_longo(t14[t14.assunto != 'Total'], 'assunto', 'ligacoes', ANO), 'disque_turismo_assuntos_mensal', ANO, 12, 'T14')

pg = pdf.pages[12]
t15 = U.tabela(pg, U.regiao(pg, r'^Disque Turismo - Hot[ée]is e Pousadas'), U.COLS_MESES_TOTAL + [r'^%$'], U.MESES + ['total', 'pct'], ytol=3.5)
t15 = U.numeriza(t15).rename(columns={'rotulo': 'assunto'})
U.checa_total(t15[t15.assunto != 'Total'], 'total', 3221, 'ligações hospedagem')
U.salva(U.meses_longo(t15[t15.assunto != 'Total'], 'assunto', 'ligacoes', ANO), 'disque_turismo_hospedagem_mensal', ANO, 13, 'T15')

# %% [markdown]
# ## T16-T18 - Meios de hospedagem - págs. 14-16

# %%
pg = pdf.pages[13]
t16 = U.tabela(pg, U.regiao(pg, r'^Evolu[çc][ãa]o Dos Meios'), [r'^2013$', r'^2014$', r'^2015$', r'^2016$'], ['2013', '2014', '2015', '2016'])
t16 = U.numeriza(t16).melt(id_vars='rotulo', var_name='ano_ref', value_name='quantidade').rename(columns={'rotulo': 'indicador'})
U.salva(t16, 'capacidade_hospedagem_serie', ANO, 14, 'T16')

pg = pdf.pages[14]
bb = U.regiao(pg, r'^MHs/UHs/Leitos por Regi')
e, d = U.lado_a_lado(pg, bb, r'^TIPO$', n=0)
U.salva(U.numeriza(U.tabela(pg, e, U.COLS_MHS, U.NOMES_MHS)).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 15, 'T17')
U.salva(U.numeriza(U.tabela(pg, d, U.COLS_MHS, U.NOMES_MHS)).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 15, 'T17')

t18 = pd.concat([U.capacidade_regioes(pdf.pages[14]), U.capacidade_regioes(pdf.pages[15])], ignore_index=True)
U.salva(t18, 'capacidade_regiao_x_tipo', ANO, '15-16', 'T18')

# %% [markdown]
# ## T19 - Taxa média de ocupação hoteleira - pág. 17

# %%
pg = pdf.pages[16]
t19 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS'), [r'^1', r'^2', r'^tx'],
               ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t19), ANO), 'ocupacao_hoteleira_mensal', ANO, 17, 'T19')

# %% [markdown]
# ## T20 - Eventos realizados (tabela com grade em 3 páginas) - págs. 18-20
# Obs.: o título no PDF diz "2015", mas as datas são de 2016.

# %%
ev = []
for p in (17, 18, 19):
    df = U.tabela_grade(pdf.pages[p])
    if not df.empty:
        df.columns = ['data', 'evento', 'local'][:len(df.columns)]
        ev.append(df[df['data'].str.upper() != 'DATA'])
U.salva(pd.concat(ev, ignore_index=True), 'eventos', ANO, '18-20', 'T20')

# %%
U.resumo()
