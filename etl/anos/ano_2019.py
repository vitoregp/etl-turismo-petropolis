# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2019
# Modelo TurisPetro (como 2017-2018). PDF nativo; só o gráfico de turismo pedagógico é imagem
# (os dados dele estão na tabela da pág. 3).
# Obs.: na tabela de CITs do Natal Imperial (pág. 16) o total impresso não bate com a soma das linhas.

# %%
import re
ANO = 2019
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1 - Indicadores de turismo: visitação mensal por atrativo - pág. 2

# %%
pg = pdf.pages[1]
t1 = U.tabela(pg, U.regiao(pg, r'^Indicadores de Turismo de Petr[óo]polis - \d{4}', fim=r'^(\*|Obs|Fonte|Dis que)'),
              U.COLS_MESES_TOTAL + [r'^m[ée]dia'], U.MESES + ['total', 'media_mensal'])
t1 = U.numeriza(t1).rename(columns={'rotulo': 'atrativo'})
U.salva(U.meses_longo(t1, 'atrativo', 'visitantes', ANO), 'atrativos_visitacao_mensal', ANO, 2, 'T1')

# %% [markdown]
# ## T2 / T3 - ParNaSO por sede e turismo pedagógico - pág. 3

# %%
U.salva(U.bloco(pdf, 3, r'^ATRATIVO NATURAL', ['visitantes'], fim=r'^(Fonte|Atrativo Natural)', nome_rotulo='sede'), 'parnaso_sedes_anual', ANO, 3, 'T2')
U.salva(U.bloco(pdf, 3, r'^TURISMO PEDAG', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'], fim=r'^(\*|Fonte)', nome_rotulo='atrativo'),
        'turismo_pedagogico', ANO, 3, 'T3')

# %% [markdown]
# ## T4 / T5 - CITs - págs. 4-5

# %%
t4 = U.bloco(pdf, 4, r'^Indicadores de Atendimentos a Turistas', ['atendimentos', 'turistas', 'atend_media_mensal', 'turistas_media_mensal'],
             fim=r'^(CIT |Observa|Fonte)', nome_rotulo='cit')
U.checa_total(t4[t4.cit.str.upper() != 'TOTAL'], 'turistas', 48783, 'turistas nos CITs')
U.salva(t4, 'cits_por_posto', ANO, 4, 'T4')
U.salva(U.bloco(pdf, 5, r'^Fluxo Turistas/Visitantes CITs', ['turistas', 'pct'], fim=r'^(Fluxo Internacional|Fonte)', nome_rotulo='origem'),
        'nacionais_internacionais', ANO, 5, 'T5')

# %% [markdown]
# ## T6-T9 - Procedência (estados e países) - págs. 6-9
# Os top 10 (T6, T8) repetem as tabelas completas (T7, T9); salvamos as completas.

# %%
pg = pdf.pages[6]
bb = U.regiao(pg, r'^Estados com maior emiss')
e, d = U.lado_a_lado(pg, bb, r'^ESTADOS$', n=1)
t7 = U.ranking(pg, bb, ['turistas', 'pct'], blocos=[e, d]).drop(columns='bloco').rename(columns={'rotulo': 'uf'})
U.checa_total(t7[t7.uf.str.upper() != 'TOTAL'], 'turistas', 46198, 'turistas nacionais')
U.salva(t7, 'procedencia_estados', ANO, 7, 'T7')

pg = pdf.pages[8]
bb = U.regiao(pg, r'^Pa[íi]ses com maior emiss')
e, d = U.lado_a_lado(pg, bb, r'^PA[ÍI]SES$', n=1)
t9 = U.ranking(pg, bb, ['turistas', 'pct'], blocos=[e, d]).drop(columns='bloco').rename(columns={'rotulo': 'pais'})
U.checa_total(t9[t9.pais.str.upper() != 'TOTAL'], 'turistas', 2585, 'turistas internacionais')
U.salva(t9, 'procedencia_paises', ANO, 9, 'T9')

# %% [markdown]
# ## T10 - Disque Turismo: telefonemas por mês - pág. 10

# %%
t10 = U.bloco(pdf, 10, r'^N.{0,2} de Telefonemas', ['telefonemas'], fim=r'^(Desempenho|Fonte)', nome_rotulo='mes')
t10 = t10[t10.mes.str.lower().str[:3].isin(U.MESES)].assign(mes=lambda d: d.mes.str.lower().str[:3])
t10.insert(0, 'ano', ANO); t10['canal'] = '0800'
U.salva(t10, 'disque_turismo_mensal', ANO, 10, 'T10')

# %% [markdown]
# ## T11 - Taxa média de ocupação hoteleira - pág. 11

# %%
pg = pdf.pages[10]
t11 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^(Taxa M[ée]dia de Ocupa|Fonte)'),
               [r'^1', r'^2', r'^tx'], ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t11), ANO), 'ocupacao_hoteleira_mensal', ANO, 11, 'T11')

# %% [markdown]
# ## T12-T14 - Capacidade de hospedagem - págs. 12-13

# %%
pg = pdf.pages[11]
t12 = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CAPACIDADE DE HOSPEDAGEM$', fim=r'^Obs'), [r'^mhs$', r'^uhs$', r'^leitos$'], ['mhs', 'uhs', 'leitos']))
U.salva(t12.drop(columns='rotulo').assign(ano_ref=ANO), 'capacidade_hospedagem_total', ANO, 12, 'T12')
t13 = U.tabela(pg, U.regiao(pg, r'^MHs/UHs/Leitos por Regi'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t13).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 12, 'T13')
pg = pdf.pages[12]
t14 = U.tabela(pg, U.regiao(pg, r'^Quantidade de MHs/UHs/Leitos por tipo'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t14).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 13, 'T14')

# %% [markdown]
# ## T15-T18 - 30ª Bauernfest - págs. 13-15

# %%
U.salva(U.bloco(pdf, 13, r'^TAXA M[ÉE]DIA DE OCUPA', ['distrito_1', 'distritos_2a5', 'taxa_media'], fim=r'^(\*|Fonte)', nome_rotulo='periodo', rank=False),
        'bauernfest_ocupacao', ANO, 13, 'T15')
U.salva(U.bloco(pdf, 14, r'^Atrativos N', ['visitantes'], fim=r'^(N\.I\.|Fonte)', nome_rotulo='atrativo'), 'bauernfest_atrativos', ANO, 14, 'T16')
t17 = U.bloco(pdf, 14, r'^CITs ATENDIMENTOS', ['atendimentos', 'turistas'], nome_rotulo='cit')
U.checa_total(t17[t17.cit != 'Total'], 'turistas', 4535, 'turistas CITs Bauernfest')
U.salva(t17, 'bauernfest_cits', ANO, 14, 'T17')
v = U.numeros_da_linha(pdf.pages[14], r'^14 a 30/06')
U.salva(pd.DataFrame([{'periodo': '14 a 30/06/2019', 'onibus_microonibus': v[-3], 'vans': v[-2], 'total': v[-1]}]),
        'bauernfest_veiculos_portais', ANO, 15, 'T18')

# %% [markdown]
# ## T19-T21 - Natal Imperial - págs. 15-16

# %%
U.salva(U.bloco(pdf, 15, r'^Per[íi]odo 1', ['distrito_1', 'distritos_2a5', 'taxa_media'], fim=r'^(Obs|Fonte)', nome_rotulo='periodo'),
        'natal_imperial_ocupacao', ANO, 15, 'T19')
U.salva(U.bloco(pdf, 15, r'^ATRATIVOS$', ['visitantes'], nome_rotulo='atrativo'), 'natal_imperial_atrativos', ANO, 15, 'T20')
t21 = U.bloco(pdf, 16, r'^ATENDIMENTOS TURISTAS', ['atendimentos', 'turistas'], nome_rotulo='cit')
U.checa_total(t21[t21.cit != 'Total'], 'turistas', 2033, 'turistas CITs Natal (total impresso)')
U.salva(t21, 'natal_imperial_cits', ANO, 16, 'T21')

# %%
U.resumo()
