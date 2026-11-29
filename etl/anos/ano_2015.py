# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2015
# Relatório de 19 páginas (FCTP). Todas as tabelas são texto, sem necessidade de OCR.
# Os IDs (T1, T2...) seguem o inventário. Saída em `datasets/2015/`.

# %%
import re
ANO = 2015
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1 - Visitação aos atrativos turísticos (mensal) - pág. 2

# %%
t1 = U.tabela_auto(pdf, 2, r'^Visita[çc][ãa]o aos Atrativos Tur[íi]sticos$', U.COLS_MESES_TOTAL + [r'^m[ée]dia'],
                   U.MESES + ['total', 'media_mensal'])
t1 = U.numeriza(t1).rename(columns={'rotulo': 'atrativo'})
U.checa_total(t1.assign(s=t1[U.MESES].sum(axis=1)), 's', t1['total'].sum(), 'meses x total')
U.salva(U.meses_longo(t1, 'atrativo', 'visitantes', ANO), 'atrativos_visitacao_mensal', ANO, 2, 'T1')

# %% [markdown]
# ## T2 / T3 - Comparativos anuais (atrativos histórico-culturais e ParNaSO) - págs. 2-3

# %%
t2 = U.tabela(pdf.pages[1], U.regiao(pdf.pages[1], r'^COMPARATIVO 2014', incluir_inicio=True), [r'^2014$', r'^2015$', r'^%$'],
              ['visitantes_2014', 'visitantes_2015', 'crescimento_pct'], header_n=0)
t2 = U.numeriza(t2).rename(columns={'rotulo': 'atrativo'})
U.salva(t2, 'atrativos_comparativo_anual', ANO, 2, 'T2')

t3 = U.tabela(pdf.pages[2], U.regiao(pdf.pages[2], r'^Visita[çc][ãa]o ao ParNaSO', incluir_inicio=True),
              [r'^2014$', r'^2015$', r'^%$'], ['visitantes_2014', 'visitantes_2015', 'crescimento_pct'])
U.salva(U.numeriza(t3).rename(columns={'rotulo': 'parnaso'}), 'parnaso_comparativo_anual', ANO, 3, 'T3')

# %% [markdown]
# ## G2 - ParNaSO: visitação mensal por sede (tabela de dados do gráfico) - pág. 3
# A linha de Guapimirim sai embaralhada com a legenda do gráfico; só Petrópolis e Teresópolis são confiáveis.

# %%
pg = pdf.pages[2]
g2 = U.tabela(pg, U.regiao(pg, r'^ParNaSO - Visita', fim=r'^Fonte'), U.MESES_RE, U.MESES)
g2 = U.numeriza(g2[g2['rotulo'].str.match(r'^(Petr|Teres)')]).rename(columns={'rotulo': 'sede'})
U.salva(U.meses_longo(g2, 'sede', 'visitantes', ANO), 'parnaso_sedes_mensal', ANO, 3, 'G2')

# %% [markdown]
# ## T4 - Turismo educativo: % da visitação escolar - pág. 5

# %%
pg = pdf.pages[4]
t4 = U.tabela(pg, U.regiao(pg, r'^Participa[çc][ãa]o do Turismo Educativo'), [r'^%$'], ['pct_visitacao_escolar'])
U.salva(U.numeriza(t4).rename(columns={'rotulo': 'atrativo'}), 'turismo_pedagogico', ANO, 5, 'T4')

# %% [markdown]
# ## T5 / T6 - Centros de Informação Turística (CITs) - pág. 6

# %%
pg = pdf.pages[5]
t5 = U.tabela(pg, U.regiao(pg, r'^Centros de Informa[çc][ãa]o Tur[íi]stica - 2014'), [r'^2014$', r'^2015$', r'^crescimento'],
              ['v2014', 'v2015', 'crescimento_pct'])
U.salva(U.numeriza(t5).rename(columns={'rotulo': 'indicador'}), 'cits_totais', ANO, 6, 'T5')

bb = U.regiao(pg, r'^Centros de Informa[çc][ãa]o Tur[íi]stica – CITs – 2014', fim=r'^(\*|Fonte)')
esq, dir_ = U.lado_a_lado(pg, bb, r'^CIT$', n=1)
cols = [r'^2014$', r'^2015$', r'^crescimento']
a = U.numeriza(U.tabela(pg, esq, cols, ['atend_2014', 'atend_2015', 'atend_cresc_pct']))
b = U.numeriza(U.tabela(pg, dir_, cols, ['turistas_2014', 'turistas_2015', 'turistas_cresc_pct']))
t6 = a.merge(b, on='rotulo', how='outer').rename(columns={'rotulo': 'cit'})
U.checa_total(t6[t6.cit != 'Total'], 'atend_2015', 21821, 'atendimentos 2015')
U.salva(t6, 'cits_por_posto', ANO, 6, 'T6')

# %% [markdown]
# ## T8 - Países emissores (mensal) - pág. 8

# %%
pg = pdf.pages[7]
t8 = U.tabela(pg, U.regiao(pg, r'^Pa[íi]ses emissores', fim=r'^OBS'), U.COLS_MESES_TOTAL + [r'^%$'], U.MESES + ['total', 'pct'])
t8 = U.numeriza(t8).rename(columns={'rotulo': 'pais'})
U.checa_total(t8[t8.pais != 'Total'], 'total', 7134, 'turistas internacionais')
U.salva(t8, 'procedencia_paises_mensal', ANO, 8, 'T8')

# %% [markdown]
# ## T9 / T10 - Top 10 países e estados (2014 e 2015) - pág. 9

# %%
pg = pdf.pages[8]
# Nestas tabelas o cabeçalho das colunas numéricas é ambíguo; lemos linha a linha (rótulo + 2 números).
def top10_simples(inicio, chave, nome, tid):
    bb = U.regiao(pg, inicio)
    e, d = U.lado_a_lado(pg, bb, r'^Principais$', n=1)
    out = []
    for lado, ano_ref in ((e, 2014), (d, 2015)):
        linhas = U.agrupa_linhas(U.palavras(pg, lado))
        for l in linhas:
            nums = [w['text'] for w in l['ws'] if U.eh_num(w['text'])]
            rot = U.sem_rank(' '.join(w['text'] for w in l['ws'] if not U.eh_num(w['text'])))
            if len(nums) == 2 and rot and (re.match(r'^\s*\d+\s*º', l['text']) or rot.lower() in ('outros', 'total')):
                out.append({chave: rot, 'turistas': U.num(nums[0]), 'pct': U.num(nums[1]), 'ano_ref': ano_ref})
    return U.salva(pd.DataFrame(out), nome, ANO, 9, tid)

top10_simples(r'^Principais pa[íi]ses emissores', 'pais', 'procedencia_paises_top10', 'T9')
top10_simples(r'^Principais estados emissores', 'uf', 'procedencia_estados_top10', 'T10')

# %% [markdown]
# ## T11 / T12 - Internacionais x nacionais - págs. 9-10

# %%
pg = pdf.pages[8]
t11 = U.tabela(pg, U.regiao(pg, r'^COMPARATIVO Internacionais / Nacionais'), [r'^n', r'^porcentagem'], ['turistas', 'pct'])
U.salva(U.numeriza(t11).rename(columns={'rotulo': 'origem'}), 'nacionais_internacionais', ANO, 9, 'T11')
pg = pdf.pages[9]
t12 = U.tabela(pg, U.regiao(pg, r'^COMPARATIVO Internacionais/Nacionais'), [r'^2013$', r'^2014$', r'^2015$', r'^2014-2015', r'^2013-2015'],
               ['v2013', 'v2014', 'v2015', 'cresc_2014_2015', 'cresc_2013_2015'])
U.salva(U.numeriza(t12).rename(columns={'rotulo': 'origem'}), 'nacionais_internacionais_serie', ANO, 10, 'T12')

# %% [markdown]
# ## T13-T15 - Disque Turismo - págs. 12-13

# %%
pg = pdf.pages[11]
t13 = U.tabela(pg, U.regiao(pg, r'^Liga[çc][õo]es atendidas pelo Disque'), [r'^2014$', r'^2015$', r'^%$'], ['v2014', 'v2015', 'variacao_pct'])
U.salva(U.numeriza(t13), 'disque_turismo_total', ANO, 12, 'T13')
t14 = U.tabela(pg, U.regiao(pg, r'^DISQUE TURISMO - Informa[çc][õo]es Detalhadas', fim=r'^\* Informa'), U.COLS_MESES_TOTAL + [r'^%$'], U.MESES + ['total', 'pct'])
t14 = U.numeriza(t14).rename(columns={'rotulo': 'assunto'})
U.checa_total(t14[t14.assunto != 'Total'], 'total', 13781, 'ligações')
U.salva(U.meses_longo(t14[t14.assunto != 'Total'], 'assunto', 'ligacoes', ANO), 'disque_turismo_assuntos_mensal', ANO, 12, 'T14')

pg = pdf.pages[12]
t15 = U.tabela(pg, U.regiao(pg, r'^DISQUE TURISMO - Hot[ée]is e Pousadas'), U.COLS_MESES_TOTAL + [r'^%$'], U.MESES + ['total', 'pct'])
t15 = U.numeriza(t15).rename(columns={'rotulo': 'assunto'})
U.salva(U.meses_longo(t15[t15.assunto != 'Total'], 'assunto', 'ligacoes', ANO), 'disque_turismo_hospedagem_mensal', ANO, 13, 'T15')

# %% [markdown]
# ## T16-T18 - Meios de hospedagem - págs. 14-15

# %%
pg = pdf.pages[13]
t16 = U.tabela(pg, U.regiao(pg, r'^EVOLU[ÇC][ÃA]O DOS MEIOS'), [r'^2012$', r'^2013$', r'^2014$', r'^2015$'], ['2012', '2013', '2014', '2015'])
t16 = U.numeriza(t16).melt(id_vars='rotulo', var_name='ano_ref', value_name='quantidade').rename(columns={'rotulo': 'indicador'})
U.salva(t16, 'capacidade_hospedagem_serie', ANO, 14, 'T16')

bb = U.regiao(pg, r'^MHs/UHs/Leitos por Regi', y_fim=pg.height - 40)
e, d = U.lado_a_lado(pg, bb, r'^TIPO$', n=0)
reg = U.numeriza(U.tabela(pg, e, U.COLS_MHS, U.NOMES_MHS)).rename(columns={'rotulo': 'regiao'})
tip = U.numeriza(U.tabela(pg, d, U.COLS_MHS, U.NOMES_MHS)).rename(columns={'rotulo': 'tipo'})
U.salva(reg, 'capacidade_por_regiao', ANO, 14, 'T17')
U.salva(tip, 'capacidade_por_tipo', ANO, 14, 'T17')

t18 = U.capacidade_regioes(pdf.pages[14])
U.salva(t18, 'capacidade_regiao_x_tipo', ANO, 15, 'T18')

# %% [markdown]
# ## T19 - Taxa média de ocupação hoteleira (fins de semana e feriados) - pág. 16

# %%
pg = pdf.pages[15]
t19 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^Fonte'),
               [r'^1', r'^2', r'^tx'], ['distrito_1', 'distritos_2a5', 'taxa_media'])
t19 = U.numeriza(t19)
U.salva(U.ocupacao_tidy(t19, ANO), 'ocupacao_hoteleira_mensal', ANO, 16, 'T19')

# %% [markdown]
# ## T20 - Eventos realizados em 2015 - pág. 17

# %%
pg = pdf.pages[16]
t20 = U.tabela_grade(pg)
U.salva(t20, 'eventos', ANO, 17, 'T20')

# %%
U.resumo()
