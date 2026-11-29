# %% [markdown]
# # Extração - Desempenho do Turismo de Petrópolis 2025
# Versão resumida (3 págs.): só totais anuais e média mensal (exceto ocupação hoteleira, que é mensal).
# Obs.: Padre Quinha aparece com 0, mas não informou os dados (tratado como NaN).
# Obs.: Museu Casa do Colono tem 16.294 na pág. 1 e 16.234 na pág. 3 (divergência do próprio relatório).

# %%
import re, numpy as np
ANO = 2025
pdf = abrir_pdf(ANO)

# %% [markdown]
# ## T1 - Indicadores de turismo (total anual e média mensal) - pág. 1

# %%
pg = pdf.pages[0]
t1 = U.ranking(pg, U.regiao(pg, rf'^JANEIRO - DEZEMBRO DE {ANO}$', n=1, fim=r'^(\*Fonte|Nota)'), ['total_anual', 'media_mensal'],
               para_no_total=False).drop(columns=['bloco', 'ranking']).rename(columns={'rotulo': 'indicador'})
t1.loc[t1.indicador.str.contains('Padre Quinha'), ['total_anual', 'media_mensal']] = np.nan
U.salva(t1, 'indicadores_anual', ANO, 1, 'T1')

# %% [markdown]
# ## T2 / T3 - Fluxo nos CITs e taxa média de ocupação hoteleira - pág. 2

# %%
U.salva(U.bloco(pdf, 2, r'^Nacionalidade N', ['turistas', 'pct'], fim=r'^(Observat|Fonte)', nome_rotulo='origem'),
        'nacionais_internacionais', ANO, 2, 'T2')
pg = pdf.pages[1]
t3 = U.tabela(pg, U.regiao(pg, r'^TAXA M[ÉE]DIA DE OCUPA[ÇC][ÃA]O HOTELEIRA - FINAIS', fim=r'^Observat'), [r'^1', r'^2', r'^tx'],
              ['distrito_1', 'distritos_2a5', 'taxa_media'])
U.salva(U.ocupacao_tidy(U.numeriza(t3), ANO), 'ocupacao_hoteleira_mensal', ANO, 2, 'T3')

# %% [markdown]
# ## T4 - Turismo pedagógico - pág. 3

# %%
U.salva(U.bloco(pdf, 3, r'^Turismo Pedag[óo]gico - JAN', ['visitacao_total', 'visitacao_escolar', 'pct_escolar'], fim=r'^Turismo Pedag', nome_rotulo='atrativo'),
        'turismo_pedagogico', ANO, 3, 'T4')

# %%
U.resumo()
