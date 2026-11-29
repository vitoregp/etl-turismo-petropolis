# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2020
# Ano da pandemia: muitas células vazias (atrativos fechados), que ficam como NaN.
# Bauernfest foi virtual e não houve Natal Imperial (o relatório traz a ocupação das semanas de Natal/Réveillon).

# %%
import re
ANO = 2020
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1 - Indicadores de turismo: visitação mensal por atrativo - pág. 2

# %%
pg = pdf.pages[1]
t1 = U.tabela(pg, U.regiao(pg, r'^Indicadores de Turismo de Petr[óo]polis - \d{4}', fim=r'^(\*|Obs|Fonte)'),
              U.COLS_MESES_TOTAL + [r'^m[ée]dia'], U.MESES + ['total', 'media_mensal'])
t1 = U.numeriza(t1).rename(columns={'rotulo': 'atrativo'})
U.salva(U.meses_longo(t1, 'atrativo', 'visitantes', ANO), 'atrativos_visitacao_mensal', ANO, 2, 'T1')

# %% [markdown]
# ## T2 / T3 - ParNaSO por sede e turismo pedagógico - pág. 3

# %%
U.salva(U.bloco(pdf, 3, r'^ParNaSO - \d{4}', ['visitantes'], nome_rotulo='sede'), 'parnaso_sedes_anual', ANO, 3, 'T2')
U.salva(U.bloco(pdf, 3, r'^Turismo Pedag[óo]gico 2020', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'], nome_rotulo='atrativo'),
        'turismo_pedagogico', ANO, 3, 'T3')

# %% [markdown]
# ## T4 / T5 - CITs - págs. 4 e 6

# %%
t4 = U.bloco(pdf, 4, r'^Indicadores de Atendimentos a Turistas', ['atendimentos', 'turistas', 'atend_media_mensal', 'turistas_media_mensal'],
             fim=r'^(CIT |Observa|Fonte)', nome_rotulo='cit')
U.checa_total(t4[t4.cit.str.upper() != 'TOTAL'], 'turistas', 2979, 'turistas nos CITs')
U.salva(t4, 'cits_por_posto', ANO, 4, 'T4')
U.salva(U.bloco(pdf, 6, r'^Fluxo Internacional/Nacional CITs', ['turistas', 'pct'], fim=r'^(Fluxo de Turistas|Fonte)', nome_rotulo='origem'),
        'nacionais_internacionais', ANO, 6, 'T5')

# %% [markdown]
# ## T6 / T7 - Estados e países emissores - págs. 7 e 9

# %%
t6 = U.bloco(pdf, 7, r'^Estados Emissores - CITs', ['turistas', 'pct'], fim=r'^(Obs|Fonte)', nome_rotulo='uf')
U.checa_total(t6[t6.uf.str.upper() != 'TOTAL'], 'turistas', 2738, 'turistas nacionais')
U.salva(t6, 'procedencia_estados', ANO, 7, 'T6')
t7 = U.bloco(pdf, 9, r'^Total Pa[íi]ses Emissores', ['turistas', 'pct'], nome_rotulo='pais')
U.checa_total(t7[t7.pais.str.upper() != 'TOTAL'], 'turistas', 241, 'turistas internacionais')
U.salva(t7, 'procedencia_paises', ANO, 9, 'T7')

# %% [markdown]
# ## T8 - Disque Turismo: telefonemas por mês - pág. 11

# %%
t8 = U.bloco(pdf, 11, r'^Telefonemas$', ['telefonemas'], fim=r'^(Telefonemas recebidos em|Fonte)', nome_rotulo='mes')
t8 = t8[t8.mes.str.lower().str[:3].isin(U.MESES)].assign(mes=lambda d: d.mes.str.lower().str[:3])
t8.insert(0, 'ano', ANO); t8['canal'] = '0800'
U.salva(t8, 'disque_turismo_mensal', ANO, 11, 'T8')

# %% [markdown]
# ## T9 - Taxa média de ocupação hoteleira - pág. 12

# %%
pg = pdf.pages[11]
t9 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^(Obs|Taxa M[ée]dia de Ocupa|Fonte)'),
              [r'^1', r'^2', r'^tx'], ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t9), ANO), 'ocupacao_hoteleira_mensal', ANO, 12, 'T9')

# %% [markdown]
# ## T10-T12 - Capacidade de hospedagem - págs. 13-14

# %%
pg = pdf.pages[12]
t10 = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CAPACIDADE DE HOSPEDAGEM$', fim=r'^Obs'), [r'^mhs$', r'^uhs$', r'^leitos$'], ['mhs', 'uhs', 'leitos']))
U.salva(t10.drop(columns='rotulo').assign(ano_ref=ANO), 'capacidade_hospedagem_total', ANO, 13, 'T10')
t11 = U.tabela(pg, U.regiao(pg, r'^Quantidade de MHs/UHs/Leitos por tipo'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t11).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 13, 'T11')
pg = pdf.pages[13]
t12 = U.tabela(pg, U.regiao(pg, r'^MHs/UHs/Leitos por Regi', fim=r'^(1ª Regi[ãa]o:|Fonte)'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t12).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 14, 'T12')

# %% [markdown]
# ## T13 / T14 - Bauernfest em Casa - págs. 15-16

# %%
U.salva(U.bloco(pdf, 15, r'^FINAIS DE SEMANA E FERIADOS - BAUERNFEST', ['distrito_1', 'distritos_2a5', 'taxa_media'],
                fim=r'^(¹|Fonte)', nome_rotulo='periodo', rank=False), 'bauernfest_ocupacao', ANO, 15, 'T13')
t14 = pd.DataFrame([{'evento': '31ª Bauernfest (em Casa)', 'telefonemas': U.numero_abaixo(pdf.pages[15], r'^Telefonemas recebidos durante a 31.{1,3}Bauernfest$', max_dist=120)}])
U.salva(t14, 'bauernfest_disque_turismo_total', ANO, 16, 'T14')

# %% [markdown]
# ## T15-T17 - Natal/Réveillon e dezembro de 2020 - págs. 16-18

# %%
U.salva(U.bloco(pdf, 16, r'^Per[íi]odo 1', ['distrito_1', 'distritos_2a5', 'taxa_media'], fim=r'^(Obs|Fonte)', nome_rotulo='periodo'),
        'natal_reveillon_ocupacao', ANO, 16, 'T15')
U.salva(U.bloco(pdf, 17, r'^Atrativos Hist[óo]ricos-Culturais DEZ', ['visitantes'], fim=r'^(\*|Fonte)', nome_rotulo='atrativo'),
        'dezembro_atrativos_abertos', ANO, 17, 'T16')
U.salva(U.bloco(pdf, 18, r'^Centros de Informa[çc][ãa]o Tur[íi]stica$', ['quantidade'], nome_rotulo='indicador'),
        'dezembro_cits', ANO, 18, 'T17')

# %%
U.resumo()
