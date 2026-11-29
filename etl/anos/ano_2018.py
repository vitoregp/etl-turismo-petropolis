# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2018
# Mesmo modelo de 2017 (TurisPetro). PDF nativo: tudo é texto.

# %%
import re
ANO = 2018
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1 - Indicadores de turismo: visitação mensal por atrativo - pág. 2

# %%
pg = pdf.pages[1]
t1 = U.tabela(pg, U.regiao(pg, r'^Indicadores de Turismo de Petr[óo]polis - \d{4}', fim=r'^(Obs|\*|Fonte)'),
              U.COLS_MESES_TOTAL + [r'^m[ée]dia'], U.MESES + ['total', 'media_mensal'])
t1 = U.numeriza(t1).rename(columns={'rotulo': 'atrativo'})
U.salva(U.meses_longo(t1, 'atrativo', 'visitantes', ANO), 'atrativos_visitacao_mensal', ANO, 2, 'T1')

# %% [markdown]
# ## T2 / T3 - ParNaSO por sede e turismo pedagógico - pág. 3

# %%
U.salva(U.bloco(pdf, 3, r'^ParNaSO - \d{4}', ['visitantes'], nome_rotulo='sede'), 'parnaso_sedes_anual', ANO, 3, 'T2')
U.salva(U.bloco(pdf, 3, r'^TURISMO PEDAG', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'], nome_rotulo='atrativo'),
        'turismo_pedagogico', ANO, 3, 'T3')

# %% [markdown]
# ## T4 - Atendimento nos CITs - pág. 4

# %%
t4 = U.bloco(pdf, 4, r'^Indicadores de Atendimentos a Turistas', ['atendimentos', 'turistas', 'atend_media_mensal', 'turistas_media_mensal'],
             fim=r'^(CIT |Observa|Fonte)', nome_rotulo='cit')
U.checa_total(t4[t4.cit.str.upper() != 'TOTAL'], 'turistas', 61819, 'turistas nos CITs')
U.salva(t4, 'cits_por_posto', ANO, 4, 'T4')

# %% [markdown]
# ## T5-T7 - Procedência dos visitantes nos CITs - págs. 6, 7, 9

# %%
U.salva(U.bloco(pdf, 6, r'^FLUXO Turistas', ['turistas', 'pct'], fim=r'^(Fluxo de Turistas e|Fonte)', nome_rotulo='origem'),
        'nacionais_internacionais', ANO, 6, 'T5')
t6 = U.bloco(pdf, 7, r'^Estados Emissores - CITs', ['turistas', 'pct'], nome_rotulo='uf')
U.checa_total(t6[t6.uf.str.upper() != 'TOTAL'], 'turistas', 58442, 'turistas nacionais')
U.salva(t6, 'procedencia_estados', ANO, 7, 'T6')
t7 = U.bloco(pdf, 9, r'^Pa[íi]ses Emissores - CITs', ['turistas', 'pct'], nome_rotulo='pais')
t7 = t7[~t7.pais.isin(['Subtotal'])]
U.checa_total(t7[t7.pais != 'Total'], 'turistas', 3368, 'turistas internacionais')
U.salva(t7, 'procedencia_paises', ANO, 9, 'T7')

# %% [markdown]
# ## T8 - Disque Turismo: telefonemas por mês - pág. 11

# %%
t8 = U.bloco(pdf, 11, r'^Disque Turismo$', ['telefonemas'], fim=r'^(Telefonemas recebidos em|Fonte)', nome_rotulo='mes')
t8 = t8[t8.mes.str.lower().str[:3].isin(U.MESES)].assign(mes=lambda d: d.mes.str.lower().str[:3])
t8.insert(0, 'ano', ANO); t8['canal'] = '0800'
U.salva(t8, 'disque_turismo_mensal', ANO, 11, 'T8')

# %% [markdown]
# ## T9 - Taxa média de ocupação hoteleira - pág. 12

# %%
pg = pdf.pages[11]
t9 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^(Taxa M[ée]dia de Ocupa|Fonte)'),
              [r'^1', r'^2', r'^tx'], ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t9), ANO), 'ocupacao_hoteleira_mensal', ANO, 12, 'T9')

# %% [markdown]
# ## T10-T12 - Capacidade de hospedagem - págs. 13-14

# %%
pg = pdf.pages[12]
t10 = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CAPACIDADE DE HOSPEDAGEM$', fim=r'^Obs'), [r'^mhs$', r'^uhs$', r'^leitos$'], ['mhs', 'uhs', 'leitos']))
U.salva(t10.drop(columns='rotulo').assign(ano_ref=ANO), 'capacidade_hospedagem_total', ANO, 13, 'T10')
t11 = U.tabela(pg, U.regiao(pg, r'^MHs/UHs/Leitos por Regi'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t11).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 13, 'T11')
pg = pdf.pages[13]
t12 = U.tabela(pg, U.regiao(pg, r'^Quantidade de MHs/UHs/Leitos por tipo'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t12).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 14, 'T12')

# %% [markdown]
# ## T13-T18 - 29ª Bauernfest - págs. 14-18

# %%
U.salva(U.bloco(pdf, 14, r'^BAUERNFEST 2', ['distrito_1', 'distritos_2a5', 'taxa_media'], nome_rotulo='periodo', rank=False),
        'bauernfest_ocupacao', ANO, 14, 'T13')
t14 = pd.DataFrame([{'evento': '29ª Bauernfest', 'telefonemas': U.numero_abaixo(pdf.pages[14], r'^Telefonemas recebidos durante')}])
U.salva(t14, 'bauernfest_disque_turismo_total', ANO, 15, 'T14')
U.salva(U.bloco(pdf, 16, r'^ATRATIVOS N', ['visitantes'], fim=r'^(N\.I\.:|Fonte)', nome_rotulo='atrativo'), 'bauernfest_atrativos', ANO, 16, 'T15')
U.salva(U.bloco(pdf, 17, r'^CITs TURISTAS', ['turistas'], nome_rotulo='cit'), 'bauernfest_cits', ANO, 17, 'T16')
U.salva(U.bloco(pdf, 18, r'^Grupos guiados', ['quantidade'], fim=r'^Ve[íi]culos de turismo', nome_rotulo='indicador'),
        'bauernfest_grupos_guiados', ANO, 18, 'T17')
v = U.numeros_da_linha(pdf.pages[17], r'FDS')
U.salva(pd.DataFrame([{'periodo': '1º e 2º FDS', 'veiculos_turismo': v[0], 'turistas_passageiros': v[1]}]),
        'bauernfest_veiculos_quitandinha', ANO, 18, 'T18')

# %% [markdown]
# ## T19-T21 - Natal Imperial - págs. 18-20

# %%
U.salva(U.bloco(pdf, 18, r'^Per[íi]odo 1', ['distrito_1', 'distritos_2a5', 'taxa_media'], fim=r'^(Obs|Fonte)', nome_rotulo='periodo'),
        'natal_imperial_ocupacao', ANO, 18, 'T19')
U.salva(U.bloco(pdf, 19, r'^DEZ/2018', ['visitantes'], nome_rotulo='atrativo'), 'natal_imperial_atrativos', ANO, 19, 'T20')
U.salva(U.bloco(pdf, 20, r'^DEZ/2018', ['atendimentos', 'turistas'], nome_rotulo='cit'), 'natal_imperial_cits', ANO, 20, 'T21')

# %%
U.resumo()
