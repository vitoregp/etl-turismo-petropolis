# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2024
# Relatório enxuto (16 págs.): uma tabela-resumo mensal na pág. 1 + tabelas por tema. Tudo é texto (sem OCR).
# Obs.: Parque Crèmerie tem dados só até 30/11 no gráfico da pág. 4, mas a tabela da pág. 1 inclui dezembro (20 a 31/12).

# %%
import re
ANO = 2024
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1 - Indicadores de turismo (mensal): atrativos, entretenimento, atrativos naturais, CITs, Disque Turismo - pág. 1

# %%
t1 = U.tabela_mensal(pdf.pages[0], r'^JANEIRO - DEZEMBRO DE 2024$', n=1, fim=r'^(\*Fonte|Nota|Fonte)').rename(columns={'rotulo': 'indicador'})
U.confere_meses(t1, 'Indicadores 2024')
blocos = {'atrativos_historico_culturais': r'^(Museu|Centro|Galeria|Casa|Igreja)',
          'entretenimento': r'^(Som|Um Sarau|Concerto)', 'atrativos_naturais': r'^(PARNASO|Parque)',
          'cits': r'^N[ºo°] de', 'disque_turismo': r'^(Disque|Total de Atend)'}
t1['bloco'] = None
for b, rx in blocos.items(): t1.loc[t1.indicador.str.match(rx), 'bloco'] = b
longo = U.meses_longo(t1, 'indicador', 'valor', ANO).merge(t1[['indicador', 'bloco']], on='indicador')
U.salva(longo, 'indicadores_mensal', ANO, 1, 'T1')

# %% [markdown]
# ## T2-T4 - Procedência nos CITs - págs. 5, 6, 9
# Na pág. 9 as 2 colunas do PDF se desalinham; por isso cada coluna é lida separadamente.

# %%
U.salva(U.bloco(pdf, 5, r'^FLUXO de visitantes/turistas', ['turistas', 'pct'], fim=r'^(Fluxo de visitantes - CITs|Observat)', nome_rotulo='origem'),
        'nacionais_internacionais', ANO, 5, 'T2')
pg = pdf.pages[5]
bb = U.regiao(pg, r'^PA[ÍI]SES TOTAL', fim=r'^Observat')
e, d = U.lado_a_lado(pg, bb, r'^PA[ÍI]SES$', n=1)
t3 = U.ranking(pg, bb, ['turistas', 'pct'], blocos=[e, d], para_no_total=False).drop(columns='bloco').rename(columns={'rotulo': 'pais'})
t3 = t3[t3.ranking.notna()]
t3['pais'] = t3['pais'].replace({'Twain': 'Taiwan'})
U.checa_total(t3, 'turistas', 2853, 'visitantes internacionais')
U.salva(t3, 'procedencia_paises', ANO, 6, 'T3')

pg = pdf.pages[8]
bb = U.regiao(pg, r'^Origem dos visitantes nacionais', fim=r'^Observat')
e, d = U.lado_a_lado(pg, bb, r'^Origem$', n=1)
t4 = U.ranking(pg, bb, ['turistas', 'pct'], blocos=[e, d], para_no_total=False).drop(columns='bloco').rename(columns={'rotulo': 'municipio'})
t4 = t4[~t4.municipio.str.match(r'(?i)^total')]
U.checa_total(t4, 'turistas', 58335, 'visitantes nacionais por município')
U.salva(t4, 'procedencia_municipios', ANO, 9, 'T4')

# %% [markdown]
# ## T5-T9 - Ocupação, capacidade, turismo pedagógico e Estrada Real - págs. 12-16

# %%
pg = pdf.pages[11]
t5 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^Observat'), [r'^1', r'^2', r'^tx'],
              ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t5), ANO), 'ocupacao_hoteleira_mensal', ANO, 12, 'T5')
pg = pdf.pages[12]
t6 = U.tabela(pg, U.regiao(pg, r'^MHs/UHs/Leitos por Regi', fim=r'^MHs = '), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t6).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 13, 'T6')
pg = pdf.pages[13]
t7 = U.tabela(pg, U.regiao(pg, r'^Quantidade de MHs/UHs/Leitos por tipo', fim=r'^Capacidade Hoteleira por'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t7).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 14, 'T7')
U.salva(U.bloco(pdf, 15, r'^Turismo Pedag[óo]gico - JAN', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'], fim=r'^Turismo Pedag', nome_rotulo='atrativo'),
        'turismo_pedagogico', ANO, 15, 'T8')
pg = pdf.pages[15]
er = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CIT Pra[çc]a da Liberdade/Secretaria', fim=r'^Passaporte Estrada'), U.COLS_MESES_TOTAL, U.MESES + ['total']))
U.salva(U.meses_longo(er.rename(columns={'rotulo': 'indicador'}), 'indicador', 'quantidade', ANO), 'estrada_real_mensal', ANO, 16, 'T9')

# %%
U.resumo()
