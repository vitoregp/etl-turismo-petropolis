# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2023
# As 4 tabelas-resumo "Indicadores de Turismo" (págs. 2, 3, 5 e 7) estão em imagem: OCR célula a célula,
# conferindo soma dos meses = total (linhas que não fecham ficam com ocr_confere = False). As células trocadas
# pela reconciliação ficam marcadas (ocr_ajustado) e guardam a leitura original (valor_lido_ocr).
# O restante é texto. A página impressa no PDF é a página do arquivo - 1; aqui vale a do arquivo.

# %%
import re
ANO = 2023
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1-T4 - Indicadores de turismo (OCR): atrativos, entretenimento, atrativos naturais e CITs - págs. 2, 3, 5, 7
# Leva alguns minutos.

# %%
blocos_ocr = [(2, 0, 'atrativos_visitacao_mensal_ocr', 'T1'), (3, 0, 'entretenimento_mensal_ocr', 'T2'),
              (5, 0, 'atrativos_naturais_mensal_ocr', 'T3'), (7, -1, 'cits_mensal_ocr', 'T4')]
for pag, n_img, nome, tid in blocos_ocr:
    pg = pdf.pages[pag - 1]
    df = U.ocr_tabela(pg, U.bbox_imagem(pg, n=n_img), U.MESES + ['total', 'media_mensal'], lang=OCR_LANG)
    df = df.rename(columns={'rotulo': 'indicador'})
    U.salva(df, f'{nome}_largo', ANO, pag, tid)   # tabela como impressa (com total e média), para auditoria do OCR
    U.salva(U.ocr_longo(df, 'indicador', 'valor', ANO), nome, ANO, pag, tid)

# %% [markdown]
# ## G1 - Totais anuais por atrativo (rótulos do gráfico, texto) - pág. 3
# Serve para conferir o OCR da T1.

# %%
U.salva(U.bloco(pdf, 3, r'^Fluxo tur[íi]stico em 2023', ['visitantes'], fim=r'^(0 |Fonte)', nome_rotulo='atrativo'),
        'atrativos_total_anual', ANO, 3, 'G1')

# %% [markdown]
# ## T5 - Atendimentos (A) e turistas (T) por CIT, mensal - pág. 9

# %%
pg = pdf.pages[8]
nomes = [f'{m}_{x}' for m in U.MESES + ['total', 'media'] for x in ('atend', 'turistas')]
t5 = U.numeriza(U.tabela(pg, U.regiao(pg, r'^Indicadores de Atendimentos a Turistas/Visitantes nos CITs de Petr[óo]polis - ', fim=r'^Nota'),
                         [r'^a$', r'^t$'] * 14, nomes)).rename(columns={'rotulo': 'cit'})
U.checa_total(t5[t5.cit.str.upper() != 'TOTAL'], 'total_turistas', 25893, 'turistas nos CITs')
longo = t5.melt(id_vars='cit', value_vars=[c for c in nomes if c.split('_')[0] in U.MESES], var_name='var', value_name='valor')
longo[['mes', 'medida']] = longo['var'].str.split('_', expand=True)
longo = longo.pivot_table(index=['cit', 'mes'], columns='medida', values='valor', aggfunc='first').reset_index()
longo.insert(0, 'ano', ANO); longo['mes_num'] = longo['mes'].map({m: i + 1 for i, m in enumerate(U.MESES)})
U.salva(longo.sort_values(['cit', 'mes_num']), 'cits_mensal', ANO, 9, 'T5')

# %% [markdown]
# ## T6-T10 - Procedência dos visitantes nos CITs - págs. 11-20

# %%
U.salva(U.bloco(pdf, 11, r'^FLUXO de visitantes - CITs', ['turistas', 'pct'], fim=r'^(Fluxo de visitantes - CITs|Fonte)', nome_rotulo='origem'),
        'nacionais_internacionais', ANO, 11, 'T6')
t7 = U.bloco(pdf, 12, r'^UF TOTAL', ['turistas', 'pct'], nome_rotulo='uf')
U.checa_total(t7[t7.uf.str.upper() != 'TOTAL'], 'turistas', 24842, 'visitantes nacionais')
U.salva(t7, 'procedencia_estados', ANO, 12, 'T7')

pg = pdf.pages[13]
bb = U.regiao(pg, r'^MUNIC[ÍI]PIOS UF TOTAL')
e, d = U.lado_a_lado(pg, bb, r'^MUNIC', n=1)
t8 = U.ranking(pg, bb, ['turistas', 'pct'], blocos=[e, d], uf=True).drop(columns='bloco').rename(columns={'rotulo': 'municipio'})
t8 = t8[~t8.municipio.str.match(r'(?i)^(subtotal|total)')]
U.checa_total(t8, 'turistas', 24842, 'visitantes nacionais por município')
U.salva(t8, 'procedencia_municipios', ANO, 14, 'T8')

pg = pdf.pages[16]
bb = U.regiao(pg, r'^PA[ÍI]SES TOTAL')
e, d = U.lado_a_lado(pg, bb, r'^PA[ÍI]SES$', n=1)
t9 = U.ranking(pg, bb, ['turistas', 'pct'], blocos=[e, d], para_no_total=False).drop(columns='bloco').rename(columns={'rotulo': 'pais'})
t9 = t9[~t9.pais.str.match(r'(?i)^(subtotal|total)')]
U.checa_total(t9, 'turistas', 1051, 'visitantes internacionais')
U.salva(t9, 'procedencia_paises', ANO, 17, 'T9')
U.salva(U.bloco(pdf, 20, r'^Origem dos visitantes %', ['turistas', 'pct'], nome_rotulo='pais'), 'procedencia_america_latina', ANO, 20, 'T10')

# %% [markdown]
# ## T11-T15 - Disque Turismo (0800 e WhatsApp) - págs. 21-28

# %%
pg = pdf.pages[20]
t11 = U.tabela_mensal(pg, r'^JANEIRO - DEZEMBRO DE 2023', fim=r'^(Telefonemas e contatos|Fonte)').rename(columns={'rotulo': 'canal'})
U.confere_meses(t11, 'Disque Turismo mensal')
U.salva(U.meses_longo(t11, 'canal', 'atendimentos', ANO), 'disque_turismo_mensal', ANO, 21, 'T11')
t12 = U.bloco(pdf, 22, r'^Solicita[çc][õo]es TOTAL', ['ligacoes', 'pct'], nome_rotulo='assunto')
U.checa_total(t12[t12.assunto.str.upper() != 'TOTAL'], 'ligacoes', 1601, 'ligações 0800 (assuntos)')
U.salva(t12, 'disque_0800_assuntos', ANO, 22, 'T12')
t13 = U.bloco(pdf, 24, r'^MUNIC[ÍI]PIOS UF', ['ligacoes', 'pct'], nome_rotulo='municipio', uf=True)
U.checa_total(t13[t13.municipio.str.upper() != 'TOTAL'], 'ligacoes', 1603, 'ligações 0800 (origem)')
U.salva(t13, 'disque_0800_origem', ANO, 24, 'T13')

pg = pdf.pages[25]
bb = U.regiao(pg, r'^TOTAL % RKG TOTAL', fim=r'^Fonte')
# 2 colunas lado a lado; cada linha é lida como sequências 'rótulo número % ranking'
t14 = U.ranking(pg, bb, ['contatos', 'pct'], para_no_total=False).drop(columns='bloco').rename(columns={'rotulo': 'assunto'})
t14 = t14[~t14.assunto.str.match(r'(?i)^(subtotal|total)') & t14.ranking.notna()]
U.checa_total(t14, 'contatos', 2806, 'contatos WhatsApp (assuntos)')
U.salva(t14, 'disque_whatsapp_assuntos', ANO, 26, 'T14')

pg = pdf.pages[27]
bb = U.regiao(pg, r'^UF TOTAL % RKG UF')
e, d = U.lado_a_lado(pg, bb, r'^UF$', n=1)
x = d[0] - 110
e, d = (e[0], e[1], x, e[3]), (x, d[1], d[2], d[3])
t15 = U.ranking(pg, bb, ['contatos', 'pct'], blocos=[e, d], uf=True, para_no_total=False).drop(columns='bloco').rename(columns={'rotulo': 'municipio'})
t15 = t15[~t15.municipio.str.match(r'(?i)^total')]
U.checa_total(t15, 'contatos', 2806, 'contatos WhatsApp (origem)')
U.salva(t15, 'disque_whatsapp_origem', ANO, 28, 'T15')

# %% [markdown]
# ## T16-T18 - Ocupação hoteleira e capacidade - págs. 30-32

# %%
pg = pdf.pages[29]
t16 = U.tabela(pg, U.regiao(pg, r'^JANEIRO - DEZEMBRO 2023', fim=r'^(Taxa M[ée]dia de Ocupa|Fonte)'), [r'^1', r'^2', r'^tx'],
               ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t16), ANO), 'ocupacao_hoteleira_mensal', ANO, 30, 'T16')
pg = pdf.pages[30]
t17 = U.tabela(pg, U.regiao(pg, r'^MHs/UHs/Leitos por Regi', fim=r'^(Capacidade hoteleira por|Fonte)'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t17).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 31, 'T17')
pg = pdf.pages[31]
t18 = U.tabela(pg, U.regiao(pg, r'^Quantidade de MHs/UHs/Leitos por tipo', fim=r'^(Capacidade Hoteleira por|Fonte)'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t18).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 32, 'T18')

# %% [markdown]
# ## T19 / T20 - Turismo pedagógico e Estrada Real - págs. 33-34

# %%
U.salva(U.bloco(pdf, 33, r'^Turismo Pedag[óo]gico - 2023', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'],
                fim=r'^(Turismo Pedag|Fonte)', nome_rotulo='atrativo'), 'turismo_pedagogico', ANO, 33, 'T19')
pg = pdf.pages[33]
er = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CIT Pra[çc]a da Liberdade/Secretaria', fim=r'^(Fonte|Nota)'), U.COLS_MESES_TOTAL, U.MESES + ['total']))
U.salva(U.meses_longo(er.rename(columns={'rotulo': 'indicador'}), 'indicador', 'quantidade', ANO), 'estrada_real_mensal', ANO, 34, 'T20')

# %%
U.resumo()
