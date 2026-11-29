# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2021
# Relatório ampliado (37 págs.): Disque Turismo por 0800 e WhatsApp, origem das ligações por município,
# perfil do visitante nos CITs, Estrada Real e emprego (CAGED). PDF nativo: tudo é texto.

# %%
import re
ANO = 2021
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1 - Atrativos histórico-culturais (mensal) - pág. 2

# %%
t1 = U.tabela_mensal(pdf.pages[1], r'^INDICADORES DE TURISMO DE PETR[ÓO]POLIS 2021', fim=r'^(\*|Fonte)').rename(columns={'rotulo': 'atrativo'})
U.salva(U.meses_longo(t1, 'atrativo', 'visitantes', ANO), 'atrativos_visitacao_mensal', ANO, 2, 'T1')

# %% [markdown]
# ## T3 / T4 / T5 - Entretenimento, atrativos naturais e serviços turísticos (mensal) - págs. 3-5

# %%
t3 = U.tabela_mensal(pdf.pages[2], r'^Casa de Petr[óo]polis Instituto de Cultura$', fim=r'^(N[úu]mero de Espectadores|Fonte)').rename(columns={'rotulo': 'atracao'})
U.salva(U.meses_longo(t3, 'atracao', 'espectadores', ANO), 'entretenimento_mensal', ANO, 3, 'T3')
t4 = U.tabela_mensal(pdf.pages[3], r'^FLUXO NOS ATRATIVOS NATURAIS', fim=r'^(\*|Fonte|Parque Nacional)').rename(columns={'rotulo': 'atrativo'})
U.salva(U.meses_longo(t4, 'atrativo', 'visitantes', ANO), 'atrativos_naturais_mensal', ANO, 4, 'T4')
t5 = U.tabela_mensal(pdf.pages[4], r'^SERVI[ÇC]OS TUR[ÍI]STICOS - 2021', fim=r'^(\*|Fonte)').rename(columns={'rotulo': 'indicador'})
U.salva(U.meses_longo(t5, 'indicador', 'quantidade', ANO), 'servicos_turisticos_mensal', ANO, 5, 'T5')

# %% [markdown]
# ## T6-T10 - Disque Turismo: origem e assuntos (0800 e WhatsApp, mensal) - págs. 7, 9, 11, 13, 15
# A origem (município + UF) vem em 2 páginas para o 0800 (tabelas 1 e 2).

# %%
COLS = U.MESES_RE + [r'^total$', r'^%$']
NOMES = U.MESES + ['total', 'pct']
def mensal(pag, inicio, fim=r'^(Fonte|Obs)'):
    pg = pdf.pages[pag - 1]
    return U.numeriza(U.tabela(pg, U.regiao(pg, inicio, fim), COLS, NOMES))

orig = pd.concat([mensal(7, r'^UF JAN'), mensal(9, r'^UF JAN')], ignore_index=True)
orig = U.separa_uf(orig[~orig.rotulo.str.upper().eq('TOTAL')]).rename(columns={'rotulo': 'municipio'})
U.checa_total(orig, 'total', 3928, 'ligações 0800')
U.salva(U.meses_longo(orig, 'municipio', 'ligacoes', ANO).merge(orig[['municipio', 'uf']].drop_duplicates(), on='municipio', how='left'),
        'disque_0800_origem_mensal', ANO, '7,9', 'T6/T7')

ass = mensal(11, r'^Solicita[çc][õo]es JAN')
ass = ass[~ass.rotulo.str.upper().eq('TOTAL')].rename(columns={'rotulo': 'assunto'})
U.salva(U.meses_longo(ass, 'assunto', 'ligacoes', ANO), 'disque_0800_assuntos_mensal', ANO, 11, 'T8')

wo = mensal(13, r'^CONTATOS UF')
wo = U.separa_uf(wo[~wo.rotulo.str.upper().eq('TOTAL')]).rename(columns={'rotulo': 'municipio'})
U.checa_total(wo, 'total', 2359, 'contatos WhatsApp')
U.salva(U.meses_longo(wo, 'municipio', 'contatos', ANO).merge(wo[['municipio', 'uf']].drop_duplicates(), on='municipio', how='left'),
        'disque_whatsapp_origem_mensal', ANO, 13, 'T9')

wa = mensal(15, r'^JAN FEV MAR', fim=r'^(Obs|Fonte)')
wa = wa[~wa.rotulo.str.upper().eq('TOTAL')].rename(columns={'rotulo': 'assunto'})
U.salva(U.meses_longo(wa, 'assunto', 'contatos', ANO), 'disque_whatsapp_assuntos_mensal', ANO, 15, 'T10')

# %% [markdown]
# ## T11-T16 - Turismo pedagógico e procedência nos CITs - págs. 16-22

# %%
U.salva(U.bloco(pdf, 16, r'^Turismo Pedag[óo]gico 2021', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'], nome_rotulo='atrativo'),
        'turismo_pedagogico', ANO, 16, 'T11')
U.salva(U.bloco(pdf, 17, r'^FLUXO de visitantes nos CITs', ['turistas', 'pct'], fim=r'^(Fluxo de visitantes - CITs|Fonte)', nome_rotulo='origem'),
        'nacionais_internacionais', ANO, 17, 'T12')
t14 = U.bloco(pdf, 19, r'^ESTADOS TOTAL', ['turistas', 'pct'], nome_rotulo='uf')
U.checa_total(t14[t14.uf.str.upper() != 'TOTAL'], 'turistas', 9030, 'visitantes nacionais')
U.salva(t14, 'procedencia_estados', ANO, 19, 'T14')
t16 = U.bloco(pdf, 22, r'^PA[ÍI]SES TOTAL', ['turistas', 'pct'], nome_rotulo='pais')
U.checa_total(t16[t16.pais.str.upper() != 'TOTAL'], 'turistas', 117, 'visitantes internacionais')
U.salva(t16, 'procedencia_paises', ANO, 22, 'T16')

# %% [markdown]
# ## T17 - Taxa média de ocupação hoteleira - pág. 24

# %%
pg = pdf.pages[23]
t17 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^(Taxa M[ée]dia de Ocupa|Fonte)'),
               [r'^1', r'^2', r'^tx'], ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t17), ANO), 'ocupacao_hoteleira_mensal', ANO, 24, 'T17')

# %% [markdown]
# ## T18-T21 - Bauernfest em Casa e Natal Imperial - págs. 25-28

# %%
U.salva(U.bloco(pdf, 25, r'^FINAIS DE SEMANA E FERIADOS - BAUERNFEST', ['distrito_1', 'distritos_2a5', 'taxa_media'],
                fim=r'^(32|Fonte)', nome_rotulo='periodo', rank=False), 'bauernfest_ocupacao', ANO, 25, 'T18')
n = U.numeros_abaixo(pdf.pages[25], r'^Via 0800 WhatsApp TOTAL', 3)
U.salva(pd.DataFrame([{'evento': '32ª Bauernfest (em Casa)', 'via_0800': n[-3], 'whatsapp': n[-2], 'total': n[-1]}]),
        'bauernfest_disque_turismo', ANO, 26, 'T19')

U.salva(U.bloco(pdf, 27, r'^\(03/12/2021', ['distrito_1', 'distritos_2a5', 'taxa_media'], nome_rotulo='periodo'),
        'natal_imperial_ocupacao', ANO, 27, 'T20')
pg = pdf.pages[27]
t21 = []
for padrao, ref in ((r'^DEZ \d', 'dez/2021'), (r'^\(02 a 09', '02 a 09/jan/2022')):
    n = U.numeros_da_linha(pg, padrao)
    t21.append({'periodo': ref, 'via_0800': n[-3], 'whatsapp': n[-2], 'total': n[-1]})
U.salva(pd.DataFrame(t21), 'natal_imperial_disque_turismo', ANO, 28, 'T21')

# %% [markdown]
# ## T22-T24 - Capacidade de hospedagem - págs. 30-31

# %%
pg = pdf.pages[29]
t22 = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CAPACIDADE DE HOSPEDAGEM$', fim=r'^MHs = '), [r'^mhs$', r'^uhs$', r'^leitos$'], ['mhs', 'uhs', 'leitos']))
U.salva(t22.drop(columns='rotulo').assign(ano_ref=ANO), 'capacidade_hospedagem_total', ANO, 30, 'T22')
t23 = U.tabela(pg, U.regiao(pg, r'^Quantidade de MHs/UHs/Leitos por tipo'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t23).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 30, 'T23')
pg = pdf.pages[30]
t24 = U.tabela(pg, U.regiao(pg, r'^MHs/UHs/Leitos por Regi', fim=r'^(1ª Regi[ãa]o:|Fonte)'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t24).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 31, 'T24')

# %% [markdown]
# ## T25 / T26 - Perfil do visitante nos CITs (mai-dez/2021) - págs. 32-33

# %%
pg33 = pdf.pages[32]
perfil = pd.concat([U.perfil_cits(pdf.pages[31]),
                    U.perfil_cits(pg33, y1=U.acha_y(pg33, r'^INDICADORES DA ESTRADA REAL'))], ignore_index=True)
U.salva(perfil, 'perfil_visitante_cits', ANO, '32-33', 'T25/T26')

# %% [markdown]
# ## T27 - Passaporte Estrada Real (mensal) - pág. 33

# %%
pg = pdf.pages[32]
er = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CIT Pra[çc]a da Liberdade/Secretaria'), U.COLS_MESES_TOTAL, U.MESES + ['total']))
U.salva(U.meses_longo(er.rename(columns={'rotulo': 'indicador'}), 'indicador', 'quantidade', ANO), 'estrada_real_mensal', ANO, 33, 'T27')

# %% [markdown]
# ## T28 - Emprego em alojamento e alimentação (Novo CAGED) - pág. 35

# %%
cag = U.bloco(pdf, 35, r'^Admiss[õo]es Desligamentos', ['admissoes', 'desligamentos', 'saldo_aloj_alim', 'saldo_servicos',
              'saldo_total_petropolis', 'saldo_aloj_alim_rj', 'saldo_total_rj'], fim=r'^(Fonte|https)', nome_rotulo='periodo')
U.salva(cag, 'caged_emprego_mensal', ANO, 35, 'T28')

# %%
U.resumo()
