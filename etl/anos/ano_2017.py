# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2017
# Modelo TurisPetro (o mesmo de 2018-2020). PDF nativo: tudo é texto, sem OCR.
# Obs.: Disque Turismo não funcionou em fev/2017 e só 9,5 dias em jan/2017.

# %%
import re
ANO = 2017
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
t2 = U.bloco(pdf, 3, r'^ParNaSO - \d{4}', ['visitantes'], nome_rotulo='sede')
U.salva(t2, 'parnaso_sedes_anual', ANO, 3, 'T2')
t3 = U.bloco(pdf, 3, r'^Turismo Pedag[óo]gico - \d{4}', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'], nome_rotulo='atrativo')
U.salva(t3, 'turismo_pedagogico', ANO, 3, 'T3')

# %% [markdown]
# ## T4 - Indicadores de atendimento nos CITs - pág. 4

# %%
t4 = U.bloco(pdf, 4, r'^Indicadores de Atendimentos a Turistas', ['atendimentos', 'turistas', 'atend_media_mensal', 'turistas_media_mensal'],
             fim=r'^(Observa|Fonte)', nome_rotulo='cit')
U.checa_total(t4[t4.cit.str.upper() != 'TOTAL'], 'turistas', 35441, 'turistas nos CITs')
U.salva(t4, 'cits_por_posto', ANO, 4, 'T4')

# %% [markdown]
# ## T5-T7 - Procedência dos visitantes nos CITs - págs. 6, 7, 9

# %%
t5 = U.bloco(pdf, 6, r'^Fluxo Turistas/Visitantes CITs', ['turistas', 'pct'], fim=r'^(Fluxo de Turistas e|Fonte)', nome_rotulo='origem')
U.salva(t5, 'nacionais_internacionais', ANO, 6, 'T5')
t6 = U.bloco(pdf, 7, r'^Estados Emissores - CITs', ['turistas', 'pct'], nome_rotulo='uf')
U.checa_total(t6[t6.uf != 'Total'], 'turistas', 32238, 'turistas nacionais')
U.salva(t6, 'procedencia_estados', ANO, 7, 'T6')
t7 = U.bloco(pdf, 9, r'^Pa[íi]ses Emissores - CITs', ['turistas', 'pct'], nome_rotulo='pais')
t7 = t7[~t7.pais.isin(['Subtotal'])]
U.checa_total(t7[t7.pais != 'Total'], 'turistas', 3201, 'turistas internacionais')
U.salva(t7, 'procedencia_paises', ANO, 9, 'T7')

# %% [markdown]
# ## T8 - Disque Turismo: telefonemas por mês - pág. 11

# %%
t8 = U.bloco(pdf, 11, r'^Disque Turismo$', ['telefonemas'], fim=r'^(Obs|Fonte)', nome_rotulo='mes')
t8 = t8[t8.mes.str.lower().str[:3].isin(U.MESES)].assign(mes=lambda d: d.mes.str.lower().str[:3])
t8.insert(0, 'ano', ANO); t8['canal'] = '0800'
U.salva(t8, 'disque_turismo_mensal', ANO, 11, 'T8')

# %% [markdown]
# ## T9 - Taxa média de ocupação hoteleira - pág. 12

# %%
pg = pdf.pages[11]
t9 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^(Taxa M[ée]dia de Ocupa|Fonte)'), [r'^1', r'^2', r'^tx'],
              ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t9), ANO), 'ocupacao_hoteleira_mensal', ANO, 12, 'T9')

# %% [markdown]
# ## T10-T12 - Capacidade de hospedagem - págs. 13-14

# %%
pg = pdf.pages[12]
t10 = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CAPACIDADE DE HOSPEDAGEM$', fim=r'^Obs'), [r'^mhs$', r'^uhs$', r'^leitos$'], ['mhs', 'uhs', 'leitos']))
t10 = t10.drop(columns='rotulo').assign(ano_ref=ANO)
U.salva(t10, 'capacidade_hospedagem_total', ANO, 13, 'T10')
pg = pdf.pages[12]
t11 = U.tabela(pg, U.regiao(pg, r'^MHs/UHs/Leitos por Regi'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t11).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 13, 'T11')
pg = pdf.pages[13]
t12 = U.tabela(pg, U.regiao(pg, r'^Quantidade de MHs/UHs/Leitos por tipo'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t12).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 14, 'T12')

# %% [markdown]
# ## T13-T18 - 28ª Bauernfest - págs. 14-18

# %%
t13 = U.bloco(pdf, 14, r'^BAUERNFEST 2', ['distrito_1', 'distritos_2a5', 'taxa_media'], nome_rotulo='periodo', rank=False)
U.salva(t13, 'bauernfest_ocupacao', ANO, 14, 'T13')

pg = pdf.pages[14]
dias = ['23', '24', '25', '26', '27', '28', '29', '30', '01', '02']
t14 = U.tabela(pg, U.regiao(pg, r'^Planilha Detalhada Liga'), [rf'^{d}$' for d in dias] + [r'^total$', r'^15%$', r'^%$'],
               [f'dia_{d}' for d in dias] + ['total_dias', 'total_15_dias', 'pct'])
U.salva(U.numeriza(t14).rename(columns={'rotulo': 'assunto'}), 'bauernfest_disque_turismo_diario', ANO, 15, 'T14')

t15 = pd.DataFrame([{'evento': '28ª Bauernfest', 'telefonemas': U.numero_abaixo(pdf.pages[15], r'^Telefonemas recebidos durante')}])
U.salva(t15, 'bauernfest_disque_turismo_total', ANO, 16, 'T15')

t16 = U.bloco(pdf, 16, r'^ATRATIVOS N', ['visitantes'], fim=r'^(\*|Fonte)', nome_rotulo='atrativo')
U.salva(t16, 'bauernfest_atrativos', ANO, 16, 'T16')
t17 = U.bloco(pdf, 17, r'^CITs N', ['turistas'], nome_rotulo='cit')
U.salva(t17, 'bauernfest_cits', ANO, 17, 'T17')
t18 = U.bloco(pdf, 18, r'^durante a 28', ['quantidade'], nome_rotulo='indicador')
U.salva(t18, 'bauernfest_grupos_guiados', ANO, 18, 'T18')

# %% [markdown]
# ## T19-T21 - Natal Imperial - págs. 18-19

# %%
t19 = U.bloco(pdf, 18, r'^Per[íi]odo 1', ['distrito_1', 'distritos_2a5', 'taxa_media'], fim=r'^(Obs|Fonte)', nome_rotulo='periodo')
U.salva(t19, 'natal_imperial_ocupacao', ANO, 18, 'T19')
t20 = U.bloco(pdf, 18, r'^DEZ/2017', ['visitantes'], nome_rotulo='atrativo')
U.salva(t20, 'natal_imperial_atrativos', ANO, 18, 'T20')
t21 = U.bloco(pdf, 19, r'^DEZ/2017', ['atendimentos', 'turistas'], nome_rotulo='cit')
U.salva(t21, 'natal_imperial_cits', ANO, 19, 'T21')

# %%
U.resumo()
