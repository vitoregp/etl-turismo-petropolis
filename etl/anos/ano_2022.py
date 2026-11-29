# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2022
# O relatório mais completo da série (60 págs.), com numeração própria (Tabelas 1-28, Quadros 1-8).
# Duas tabelas estão em imagem e são lidas por OCR célula a célula: Quadro 1 (pág. 4, indicadores
# mensais) e Tabela 27 (pág. 57, CAGED). Linhas cuja soma não fecha ficam com ocr_confere = False.
# A página impressa no PDF é a página do arquivo - 1; aqui vale a página do arquivo.

# %%
import re
ANO = 2022
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## Quadro 1 - Indicadores de turismo (OCR) - pág. 4
# Demora ~2 min. Blocos: atrativos histórico-culturais, entretenimento, atrativos naturais, CITs e Disque Turismo.

# %%
pg = pdf.pages[3]
q1 = U.ocr_tabela(pg, U.bbox_imagem(pg), U.MESES + ['total', 'media_mensal'], lang=OCR_LANG)
q1 = q1.rename(columns={'rotulo': 'indicador'})
U.salva(q1, 'indicadores_mensal_ocr', ANO, 4, 'Quadro 1')
U.salva(U.ocr_longo(q1, 'indicador', 'valor', ANO), 'indicadores_mensal_ocr_longo', ANO, 4, 'Quadro 1')

# %% [markdown]
# ## Tabela 1 - Atendimentos (A) e turistas (T) por CIT, mensal - pág. 9

# %%
pg = pdf.pages[8]
nomes = [f'{m}_{x}' for m in U.MESES + ['total', 'media'] for x in ('atend', 'turistas')]
t1 = U.tabela(pg, U.regiao(pg, r'^Indicadores de Atendimentos a Turistas/Visitantes nos CITs de Petr[óo]polis - ', fim=r'^Tabela 1'),
              [r'^a$', r'^t$'] * 14, nomes)
t1 = U.numeriza(t1).rename(columns={'rotulo': 'cit'})
U.checa_total(t1[t1.cit.str.upper() != 'TOTAL'], 'total_turistas', 10137, 'turistas nos CITs')
longo = t1.melt(id_vars='cit', value_vars=[c for c in nomes if c.split('_')[0] in U.MESES], var_name='var', value_name='valor')
longo[['mes', 'medida']] = longo['var'].str.split('_', expand=True)
longo = longo.pivot_table(index=['cit', 'mes'], columns='medida', values='valor', aggfunc='first').reset_index()
longo.insert(0, 'ano', ANO); longo['mes_num'] = longo['mes'].map({m: i + 1 for i, m in enumerate(U.MESES)})
U.salva(longo.sort_values(['cit', 'mes_num']), 'cits_mensal', ANO, 9, 'Tabela 1')

# %% [markdown]
# ## Tabelas 2-9 - Procedência dos visitantes nos CITs - págs. 10-20

# %%
U.salva(U.bloco(pdf, 10, r'^FLUXO de visitantes - CITs', ['turistas', 'pct'], fim=r'^Tabela 2', nome_rotulo='origem'),
        'nacionais_internacionais', ANO, 10, 'Tabela 2')
t3 = U.bloco(pdf, 12, r'^UF TOTAL', ['turistas', 'pct'], fim=r'^Tabela 3', nome_rotulo='uf')
U.checa_total(t3[t3.uf.str.upper() != 'TOTAL'], 'turistas', 9648, 'visitantes nacionais')
U.salva(t3, 'procedencia_estados', ANO, 12, 'Tabela 3')

pg = pdf.pages[13]
bb = U.regiao(pg, r'^CIDADES TOTAL', fim=r'^Tabela 4')
e, d = U.lado_a_lado(pg, bb, r'^Belford$|^Armação$', n=0)   # a 2ª coluna começa em 'Armação de Búzios'
t4 = U.ranking(pg, bb, ['turistas', 'pct'], blocos=[e, d]).drop(columns='bloco').rename(columns={'rotulo': 'municipio'})
U.salva(t4, 'procedencia_municipios', ANO, 14, 'Tabela 4')

U.salva(U.bloco(pdf, 17, r'^Munic[íi]pio UF', ['turistas', 'pct'], fim=r'^Tabela 5', nome_rotulo='municipio', uf=True),
        'procedencia_municipios_proximidade', ANO, 17, 'Tabela 5')
for n, (ini, tid) in enumerate([(r'^FLUXO de visitantes - CITs 1', 'Tabela 6'), (r'^FLUXO de visitantes - CITs 2', 'Tabela 7')]):
    df = U.bloco(pdf, 18, ini, ['turistas', 'pct'], fim=r'^Tabela', nome_rotulo='origem'); df['semestre'] = n + 1
    U.salva(df, f'nacionais_internacionais_semestre{n + 1}', ANO, 18, tid)
U.salva(U.bloco(pdf, 19, r'^Procedência Turistas/Visitantes %', ['turistas', 'pct'], fim=r'^Tabela 8', nome_rotulo='pais'),
        'procedencia_america_latina', ANO, 19, 'Tabela 8')
t9 = U.bloco(pdf, 20, r'^PA[ÍI]SES TOTAL', ['turistas', 'pct'], fim=r'^Tabela 9', nome_rotulo='pais')
U.checa_total(t9[t9.pais.str.upper() != 'TOTAL'], 'turistas', 489, 'visitantes internacionais')
U.salva(t9, 'procedencia_paises', ANO, 20, 'Tabela 9')

# %% [markdown]
# ## Tabelas 10-13 - Disque Turismo (0800 e WhatsApp): assuntos e origem - págs. 23-30
# Os totais mensais de 0800 e WhatsApp estão no Quadro 1 (OCR).

# %%
t10 = U.bloco(pdf, 23, r'^Solicita[çc][õo]es TOTAL', ['ligacoes', 'pct'], fim=r'^Tabela 10', nome_rotulo='assunto')
U.checa_total(t10[t10.assunto.str.upper() != 'TOTAL'], 'ligacoes', 2509, 'ligações 0800')
U.salva(t10, 'disque_0800_assuntos', ANO, 23, 'Tabela 10')
t11 = U.bloco(pdf, 25, r'^CIDADES UF', ['ligacoes', 'pct'], fim=r'^Tabela 11', nome_rotulo='municipio', uf=True)
U.checa_total(t11[t11.municipio.str.upper() != 'TOTAL'], 'ligacoes', 2509, 'ligações 0800 (origem)')
U.salva(t11, 'disque_0800_origem', ANO, 25, 'Tabela 11')
t12 = U.bloco(pdf, 28, r'^Solicita[çc][õo]es TOTAL', ['contatos', 'pct'], fim=r'^Tabela 12', nome_rotulo='assunto')
U.checa_total(t12[t12.assunto.str.upper() != 'TOTAL'], 'contatos', 2120, 'contatos WhatsApp')
U.salva(t12, 'disque_whatsapp_assuntos', ANO, 28, 'Tabela 12')
t13 = U.bloco(pdf, 30, r'^ORIGEM DOS CONTATOS', ['contatos', 'pct'], fim=r'^Tabela 13', nome_rotulo='municipio', uf=True)
U.checa_total(t13[t13.municipio.str.upper() != 'TOTAL'], 'contatos', 2120, 'contatos WhatsApp (origem)')
U.salva(t13, 'disque_whatsapp_origem', ANO, 30, 'Tabela 13')

# %% [markdown]
# ## Tabela 14 - Taxa média de ocupação hoteleira - pág. 32

# %%
pg = pdf.pages[31]
t14 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^(Tabela 14|Fonte)'),
               [r'^1', r'^2', r'^tx'], ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t14), ANO), 'ocupacao_hoteleira_mensal', ANO, 32, 'Tabela 14')

# %% [markdown]
# ## Tabela 15 - Turismo pedagógico - pág. 33

# %%
U.salva(U.bloco(pdf, 33, r'^Turismo Pedag[óo]gico - 2022', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'], fim=r'^(Tabela 15|Obs)', nome_rotulo='atrativo'),
        'turismo_pedagogico', ANO, 33, 'Tabela 15')

# %% [markdown]
# ## Tabelas 16-17 e Quadros 2-4 - 33ª Bauernfest - págs. 35-38

# %%
U.salva(U.bloco(pdf, 35, r'^33ª BAUERNFEST$', ['distrito_1', 'distritos_2a5', 'taxa_media'], fim=r'^(Tabela 16|33ª Bauernfest -)', nome_rotulo='periodo', rank=False),
        'bauernfest_ocupacao', ANO, 35, 'Tabela 16')
n = U.numeros_da_linha(pdf.pages[35], r'^\(12 a 28/08')
U.salva(pd.DataFrame([{'periodo': '12 a 28/08/2022', 'via_0800': n[-3], 'whatsapp': n[-2], 'total': n[-1]}]), 'bauernfest_disque_turismo', ANO, 36, 'Tabela 17')

# Quadro 2: os rótulos ocupam 2 linhas e ficam desencontrados dos números, por isso usamos a ordem do quadro
pg = pdf.pages[36]
v = [x for x in U.numeros_abaixo(pg, r'^SOLICITA[ÇC][ÕO]ES TOTAL', 1, max_dist=10)]  # (checagem)
bb = U.regiao(pg, r'^SOLICITA[ÇC][ÕO]ES TOTAL', fim=r'^Quadro 2')
nums = [U.num(w['text']) for w in U.palavras(pg, bb) if U.eh_num(w['text'])]
rot = ['Informações sobre a Bauernfest (data do evento/taxa de entrada na cidade)', 'Estacionamento e adesivos para veículos de turismo',
       'Programação do evento', 'Como trabalhar na Bauernfest', 'TOTAL']
U.salva(pd.DataFrame({'assunto': rot, 'solicitacoes': nums[:5]}), 'bauernfest_disque_assuntos', ANO, 37, 'Quadro 2')
n = U.numeros_abaixo(pg, r'^Micro[ôo]nibus', 3)
U.salva(pd.DataFrame([{'onibus_microonibus': n[0], 'vans': n[1], 'total_veiculos': n[2]}]), 'bauernfest_veiculos_adesivados', ANO, 37, 'Quadro 3')
q4 = []
for l in U.agrupa_linhas(U.palavras(pdf.pages[37], U.regiao(pdf.pages[37], r'^PRODUTO QUANTIDADE', fim=r'^Quadro 4'))):
    m = re.match(r'^(.*?)\s*[¹²³]?\s*([\d.]+)\s*(Kg|l)$', l['text'])
    if m: q4.append({'produto': m.group(1).strip(), 'quantidade': U.num(m.group(2)), 'unidade': m.group(3)})
U.salva(pd.DataFrame(q4), 'bauernfest_consumo', ANO, 38, 'Quadro 4')

# %% [markdown]
# ## Tabela 18 e Quadro 5 - Natal Imperial - págs. 38-39

# %%
U.salva(U.bloco(pdf, 38, r'^Per[íi]odo 1', ['distrito_1', 'distritos_2a5', 'taxa_media'], fim=r'^Tabela 18', nome_rotulo='periodo'),
        'natal_imperial_ocupacao', ANO, 38, 'Tabela 18')
pg = pdf.pages[38]
q5 = []
for padrao, ref in ((r'^\(01/12 a 31/12\)', '01 a 31/12/2022'), (r'^\(02 a 09/01\)', '02 a 09/01/2023')):
    n = U.numeros_da_linha(pg, padrao); q5.append({'periodo': ref, 'via_0800': n[-3], 'whatsapp': n[-2], 'total': n[-1]})
U.salva(pd.DataFrame(q5), 'natal_imperial_disque_turismo', ANO, 39, 'Quadro 5')

# %% [markdown]
# ## Tabelas 19-22 - Capacidade hoteleira e Estrada Real - págs. 41-44

# %%
pg = pdf.pages[40]
t19 = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CAPACIDADE HOTELEIRA$', fim=r'^MHs = '), [r'^mhs$', r'^uhs$', r'^leitos$'], ['mhs', 'uhs', 'leitos']))
U.salva(t19.dropna(subset=['mhs']).drop(columns='rotulo').assign(ano_ref=ANO), 'capacidade_hospedagem_total', ANO, 41, 'Tabela 19')
pg = pdf.pages[41]
t20 = U.tabela(pg, U.regiao(pg, r'^Quantidade de MHs/UHs/Leitos por tipo', fim=r'^Tabela 20'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t20).rename(columns={'rotulo': 'tipo'}), 'capacidade_por_tipo', ANO, 42, 'Tabela 20')
pg = pdf.pages[42]
t21 = U.tabela(pg, U.regiao(pg, r'^MHs/UHs/Leitos por Regi', fim=r'^Tabela 21'), U.COLS_MHS, U.NOMES_MHS)
U.salva(U.numeriza(t21).rename(columns={'rotulo': 'regiao'}), 'capacidade_por_regiao', ANO, 43, 'Tabela 21')
pg = pdf.pages[43]
er = U.numeriza(U.tabela(pg, U.regiao(pg, r'^CIT Pra[çc]a da Liberdade/Secretaria', fim=r'^(Tabela 22|Observa)'), U.COLS_MESES_TOTAL, U.MESES + ['total']))
U.salva(U.meses_longo(er.rename(columns={'rotulo': 'indicador'}), 'indicador', 'quantidade', ANO), 'estrada_real_mensal', ANO, 44, 'Tabela 22')

# %% [markdown]
# ## Tabelas 23-26 - Perfil do visitante nos CITs (atendimentos e turistas) - págs. 49, 50, 54, 55

# %%
pa = pd.concat([U.perfil_cits(pdf.pages[48]), U.perfil_cits(pdf.pages[49])]).assign(base='atendimentos')
pt = pd.concat([U.perfil_cits(pdf.pages[53]), U.perfil_cits(pdf.pages[54])]).assign(base='turistas')
U.salva(pd.concat([pa, pt], ignore_index=True), 'perfil_visitante_cits', ANO, '49-55', 'Tabelas 23-26')

# %% [markdown]
# ## Quadros 6-8 - Hospedados: por tipo, famílias e casais - págs. 56-57

# %%
U.salva(U.bloco(pdf, 56, r'^Total de Hospedados por tipo', ['visitantes'], fim=r'^Quadro 6', nome_rotulo='tipo_hospedagem'),
        'hospedados_por_tipo', ANO, 56, 'Quadro 6')
cits5 = [r'^quitandinha', r'^itaipava', r'^(p[çc]|p\.)', r'^bingen', r'^rua', r'^total']
nomes5 = ['quitandinha', 'itaipava', 'praca_liberdade', 'bingen', 'rua_teresa', 'total']
for pag, ini, fim, nome, qid in [(56, r'^Fam[íi]lias Hospedadas', r'^Quadro 7', 'familias_hospedadas_mensal', 'Quadro 7'),
                                 (57, r'^Casais Hospedados', r'^Quadro 8', 'casais_hospedados_mensal', 'Quadro 8')]:
    pg = pdf.pages[pag - 1]
    df = U.numeriza(U.tabela(pg, U.regiao(pg, ini, fim=fim), cits5, nomes5)).rename(columns={'rotulo': 'periodo'})
    U.salva(df, nome, ANO, pag, qid)

# %% [markdown]
# ## Tabela 27 - Emprego em alojamento e alimentação (CAGED, OCR) - pág. 57
# Conferência automática: saldo = admissões - desligamentos.

# %%
pg = pdf.pages[56]
cols27 = ['saldo_aloj_alim', 'admissoes', 'desligamentos', 'saldo_servicos', 'saldo_total_petropolis', 'saldo_aloj_alim_rj', 'saldo_total_rj']
t27 = U.ocr_tabela(pg, U.bbox_imagem(pg), cols27, lang=OCR_LANG, verbose=False)
# os negativos vêm impressos em vermelho: o sinal é dado pela cor da célula (U.celula_vermelha).
# Reserva: se o saldo só fecha com o sinal trocado, troca o sinal.
dif = t27['admissoes'] - t27['desligamentos']
t27.loc[(dif + t27['saldo_aloj_alim']).abs() < 0.6, 'saldo_aloj_alim'] *= -1
# relê as células das linhas que não fecham (saldo = admissões - desligamentos)
t27 = U.ocr_reconcilia(t27, pg, ['saldo_aloj_alim', 'admissoes', 'desligamentos'],
                       lambda r: abs(r.admissoes - r.desligamentos - r.saldo_aloj_alim) < 0.6, lang=OCR_LANG)
if len(t27) == 14:  # o OCR erra os rótulos de mês ('janf/22'); como a ordem é fixa, reescrevemos
    t27['rotulo'] = ['ANO 2021'] + [f'{m}/22' for m in U.MESES] + ['ANO 2022']
    # as demais colunas não têm conferência por linha: confere a soma dos 12 meses com a linha ANO 2022
    for c in cols27:
        U.checa_total(t27.iloc[1:13], c, float(t27.iloc[13][c]), f'Tabela 27, coluna {c} (meses × ANO 2022)')
print('Linhas que não fecham (revisar):', t27.loc[~t27.ocr_confere, 'rotulo'].tolist())
U.salva(t27.rename(columns={'rotulo': 'periodo'}), 'caged_emprego_mensal_ocr', ANO, 57, 'Tabela 27')

# %% [markdown]
# ## Tabela 28 - Postos de trabalho no turismo (mensal) - pág. 59

# %%
U.salva(U.bloco(pdf, 59, r'^Ano 2022 Hospedagem', ['hospedagem', 'alimentacao'], fim=r'^Tabela 28', nome_rotulo='mes'),
        'postos_trabalho_mensal', ANO, 59, 'Tabela 28')

# %%
U.resumo()
