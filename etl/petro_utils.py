"""
Funções de extração das tabelas dos relatórios "Desempenho do Turismo de Petrópolis".

A detecção automática de tabelas do pdfplumber confunde a grade dos gráficos com tabelas.
Por isso a leitura é feita pelas palavras e suas coordenadas: a região da tabela vai do
título (âncora) até a linha "Fonte", e cada número vai para a coluna cujo cabeçalho está
mais próximo no eixo x, o que também lida bem com células vazias.
"""
import os, re, unicodedata
import pandas as pd
import pdfplumber

MESES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
MESES_RE = [r'^(j|jan.*)$', r'^(f|fev.*)$', r'^mar', r'^abr', r'^mai', r'^jun', r'^jul', r'^ago', r'^set', r'^out', r'^nov', r'^dez']
NUM_RE = re.compile(r'^[-–]?\(?\d[\d.]*(,\d+)?%?\)?$|^[-–]$|^N\.?I\.?$')
FIM_PADRAO = r'^(Fonte|Observat[óo]rio Regional de Turismo/|\*?Fonte)'
OUT_DIR = 'datasets'

# números e textos
def num(s):
    """'1.234' -> 1234 ; '92,99' -> 92.99 ; '15%' -> 15.0 ; '-', 'N.I.', '' -> NaN"""
    if s is None: return float('nan')
    s = str(s).strip().replace('%', '').replace(' ', '')
    if s in ('', '-', '–', '—', 'N.I.', 'NI', 'N.I', '*', '**', '***'): return float('nan')
    neg = s.startswith(('-', '–', '(')) and len(s) > 1
    s = s.strip('-–()')
    if ',' in s: s = s.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'\d{1,3}(\.\d{3})+', s): s = s.replace('.', '')
    try:
        v = float(s)
    except ValueError:
        return float('nan')
    return -v if neg else v

def limpa(s):
    s = re.sub(r'[\*¹²³⁴]+', '', str(s))
    return re.sub(r'\s+', ' ', s).strip(' :;-–')

def sem_acento(s):
    return ''.join(c for c in unicodedata.normalize('NFD', str(s)) if unicodedata.category(c) != 'Mn').lower()

def eh_num(t):
    return bool(NUM_RE.match(t.strip()))

# leitura de palavras e linhas
def palavras(page, bbox=None):
    p = page.crop(bbox) if bbox else page
    ws = p.extract_words(keep_blank_chars=False, x_tolerance=1.5, y_tolerance=2)
    # junta dígitos que o PDF espaçou demais ('6 7' -> '67')
    ws = sorted(ws, key=lambda w: (round(w['top']), w['x0']))
    juntos = []
    for w in ws:
        p = juntos[-1] if juntos else None
        if (p and abs(p['top'] - w['top']) < 1.5 and -1 <= w['x0'] - p['x1'] < 1.0
                and re.fullmatch(r'[\d.,]+', p['text']) and re.fullmatch(r'[\d.,%]+', w['text'])):
            p['text'] += w['text']; p['x1'] = w['x1']
        else:
            juntos.append(dict(w))
    ws = juntos
    out = []
    for w in ws:
        t = w['text']
        # conserta números "misturados" a um cabeçalho sobreposto, ex.: 'ES1C5O,5L8AR' -> '15,58'
        if re.search(r'[A-Z][\d.,]+[A-Z].*[\d.,]', t) and not re.search(r'[a-zº°ª]', t):
            dig = re.sub(r'[^\d.,]', '', t); let = re.sub(r'[\d.,]', '', t)
            if len(let) >= 3 and NUM_RE.match(dig): t = dig
        out.append(dict(x0=w['x0'], x1=w['x1'], top=w['top'], bottom=w['bottom'], text=t))
    return out

def agrupa_linhas(ws, ytol=2.5):
    """Agrupa palavras em linhas pela coordenada vertical."""
    linhas = []
    for w in sorted(ws, key=lambda w: (round(w['top']), w['x0'])):
        cy = (w['top'] + w['bottom']) / 2
        for l in linhas:
            if abs(l['cy'] - cy) <= ytol:
                l['ws'].append(w); break
        else:
            linhas.append(dict(cy=cy, ws=[w]))
    for l in linhas:
        l['ws'].sort(key=lambda w: w['x0'])
        l['text'] = ' '.join(w['text'] for w in l['ws'])
        l['top'] = min(w['top'] for w in l['ws'])
    return sorted(linhas, key=lambda l: l['cy'])

def acha_y(page, padrao, n=0, depois=0):
    """y (topo) da n-ésima linha cujo texto casa com o regex `padrao`, abaixo de `depois`."""
    achados = [l for l in agrupa_linhas(palavras(page)) if l['top'] >= depois and re.search(padrao, l['text'], re.I)]
    if len(achados) <= n:
        raise ValueError(f'Âncora não encontrada: {padrao!r} (pág. {page.page_number})')
    return achados[n]['top']

def regiao(page, inicio, fim=FIM_PADRAO, n=0, x0=0, x1=None, incluir_inicio=False, y_fim=None):
    """Recorta a página entre a linha `inicio` (regex) e a próxima linha `fim` (regex)."""
    y0 = acha_y(page, inicio, n)
    if y_fim is None:
        try:
            y_fim = acha_y(page, fim, 0, depois=y0 + 3)
        except ValueError:
            y_fim = page.height
    y_ini = y0 - 1 if incluir_inicio else y0 + 1
    return (x0, y_ini, x1 or page.width, y_fim - 0.5)

# tabela por colunas
def tabela(page, bbox, colunas, nomes=None, header_n=0, min_valores=1, rotulo_max_x=None,
           ws=None, juntar_rotulos=True, ytol=2.5):
    """
    Extrai uma tabela de uma região.
    - colunas: lista de regex que identificam o cabeçalho de cada coluna numérica
      (ex.: MESES_RE + [r'^total', r'^m[ée]dia']).
    - nomes: nomes finais das colunas (padrão = texto do cabeçalho).
    Retorna DataFrame com a coluna 'rotulo' + colunas numéricas (texto bruto).
    """
    ws = ws if ws is not None else palavras(page, bbox)
    linhas = agrupa_linhas(ws, ytol)
    # localizar o cabeçalho: testa cada candidato da 1ª coluna (da esquerda p/ direita) e
    # procura as demais colunas à direita, preferindo a mesma linha.
    todas = [(l, w) for l in linhas for w in l['ws']]
    def tenta(l0, w0):
        cs, us = [(w0['x0'] + w0['x1']) / 2], {id(w0)}
        for rx in colunas[1:]:
            c = [(l, w) for l, w in todas if re.search(rx, sem_acento(w['text']), re.I) and id(w) not in us
                 and abs(l['cy'] - l0['cy']) < 30 and (w['x0'] + w['x1']) / 2 > cs[-1] + 2]
            if not c: return None
            l, w = min(c, key=lambda lw: (round(abs(lw[0]['cy'] - l0['cy']) / 4), lw[1]['x0']))
            cs.append((w['x0'] + w['x1']) / 2); us.add(id(w))
        return cs, us
    cands0 = [(l, w) for l, w in todas if re.search(colunas[0], sem_acento(w['text']), re.I)]
    cands0.sort(key=lambda lw: (lw[0]['cy'], lw[1]['x0']))
    cands0 = cands0[header_n:]
    res = None
    if header_n:
        for l0, w0 in cands0:
            res = tenta(l0, w0)
            if res: break
    else:  # entre as tentativas bem-sucedidas, fica a mais "compacta" (menor maior-distância entre colunas)
        oks = [(r, l0) for r, l0 in ((tenta(l0, w0), l0) for l0, w0 in cands0) if r]
        nums = [((w['x0'] + w['x1']) / 2, l['cy']) for l, w in todas if eh_num(w['text'])]
        def score(r, l0):  # quantos números abaixo do cabeçalho caem alinhados às colunas
            cs = r[0]; g = min([b - a for a, b in zip(cs, cs[1:])] or [40])
            return sum(1 for x, y in nums if y > l0['cy'] + 2 and min(abs(x - c) for c in cs) <= max(g * 0.4, 6))
        if oks:
            res = max(oks, key=lambda rl: (score(*rl), -rl[0][0][0]))[0]
    if not res:
        raise ValueError(f'Cabeçalho não encontrado para as colunas {colunas!r}')
    centros, usados = res
    y_corte = max(l['cy'] for l in linhas if any(id(w) in usados for w in l['ws']))
    larg = min([b - a for a, b in zip(centros, centros[1:])] or [40])
    lim_rot = rotulo_max_x or (centros[0] - larg * 0.55)
    nomes = nomes or [f'c{i}' for i in range(len(colunas))]

    rows = []
    for l in linhas:
        if l['cy'] <= y_corte + 1 or re.match(FIM_PADRAO, l['text']): continue
        rot = [w['text'] for w in l['ws'] if w['x1'] <= lim_rot + 1 or (w['x0'] < lim_rot and not eh_num(w['text']))]
        vals = [w for w in l['ws'] if w['text'] not in rot or eh_num(w['text'])]
        vals = [w for w in vals if w['x0'] >= lim_rot - 1 and eh_num(w['text'])]
        cel = {}
        for w in vals:
            cx = (w['x0'] + w['x1']) / 2
            j = min(range(len(centros)), key=lambda k: abs(centros[k] - cx))
            if abs(centros[j] - cx) <= larg * 0.75:
                cel[nomes[j]] = (cel.get(nomes[j], '') + ' ' + w['text']).strip()
        rows.append(dict(rotulo=' '.join(rot), cy=l['cy'], n=len(cel), **cel))
    # juntar rótulos quebrados em várias linhas: uma linha só com texto, colada (< ~9 pt)
    # numa linha com números, é continuação do rótulo; se estiver longe, é uma linha própria (sem valores).
    out = []
    for i, r in enumerate(rows):
        if r['n'] == 0 and r['rotulo'] and juntar_rotulos:
            prox = next((x for x in rows[i + 1:] if x['n'] > 0), None)
            ant = out[-1] if out and out[-1]['n'] > 0 else None
            if prox and prox['cy'] - r['cy'] < 9 and not prox.get('_pre'):
                prox['rotulo'] = (r['rotulo'] + ' ' + prox['rotulo']).strip(); prox['_pre'] = True; continue
            if ant and r['cy'] - ant['cy'] < 9 and not ant.get('_pos'):
                ant['rotulo'] = (ant['rotulo'] + ' ' + r['rotulo']).strip(); ant['_pos'] = True; continue
        out.append(r)
    df = pd.DataFrame([r for r in out if r['n'] >= min_valores])
    if df.empty: return pd.DataFrame(columns=['rotulo'] + nomes)
    for c in nomes:
        if c not in df: df[c] = None
    df['rotulo'] = df['rotulo'].map(limpa)
    return df[['rotulo'] + nomes].reset_index(drop=True)

def tabela_auto(pdf, pag, inicio, colunas, nomes=None, fim=FIM_PADRAO, n=0, x0=0, x1=None, **kw):
    """Atalho: recorta por âncora e extrai."""
    page = pdf.pages[pag - 1]
    bb = regiao(page, inicio, fim, n=n, x0=x0, x1=x1)
    return tabela(page, bb, colunas, nomes, **kw)

def numeriza(df, cols=None):
    df = df.copy()
    for c in (cols or [c for c in df.columns if c != 'rotulo']):
        df[c] = df[c].map(num)
    return df

def meses_longo(df, id_col='rotulo', valor='valor', ano=None):
    """Tabela larga (jan..dez) -> formato longo (ano, mes, rotulo, valor)."""
    m = df.melt(id_vars=[id_col], value_vars=[c for c in MESES if c in df.columns], var_name='mes', value_name=valor)
    m['mes_num'] = m['mes'].map({k: i + 1 for i, k in enumerate(MESES)})
    if ano: m.insert(0, 'ano', int(ano))
    return m

def divide_em_colunas(page, bbox, x_meio):
    """Para tabelas 'lado a lado' (ex.: ranking em 2 blocos): devolve os 2 bboxes."""
    x0, y0, x1, y1 = bbox
    return (x0, y0, x_meio, y1), (x_meio, y0, x1, y1)

def x_da_palavra(page, padrao, n=1, bbox=None):
    ws = [w for w in palavras(page, bbox) if re.search(padrao, w['text'], re.I)]
    return ws[n]['x0']

# OCR (tabelas que estão como imagem)
def palavras_ocr(page, bbox, resolucao=300, lang='por', psm=6):
    """OCR com Tesseract de uma região; devolve palavras em coordenadas do PDF."""
    import pytesseract
    escala = resolucao / 72
    img = page.crop(bbox).to_image(resolution=resolucao).original
    try:
        d = pytesseract.image_to_data(img, lang=lang, config=f'--psm {psm}', output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError:
        d = pytesseract.image_to_data(img, lang='eng', config=f'--psm {psm}', output_type=pytesseract.Output.DICT)
    ws = []
    for i, t in enumerate(d['text']):
        t = t.strip().strip('|')
        if not t or float(d['conf'][i]) < 0: continue
        x0 = bbox[0] + d['left'][i] / escala; top = bbox[1] + d['top'][i] / escala
        ws.append(dict(x0=x0, x1=x0 + d['width'][i] / escala, top=top, bottom=top + d['height'][i] / escala, text=t))
    return ws

def bbox_imagem(page, n=0, area_min=0.03):
    """bbox da n-ésima imagem grande da página (tabelas coladas como imagem)."""
    ims = [im for im in page.images if (im['x1'] - im['x0']) * (im['bottom'] - im['top']) > area_min * page.width * page.height
           and im['top'] > page.height * 0.12]
    ims.sort(key=lambda im: im['top'])
    im = ims[n]
    return (im['x0'], im['top'], im['x1'], im['bottom'])

# saída
REGISTRO = []

def salva(df, nome, ano, pagina, tabela_id, out_dir=None):
    """Grava CSV (UTF-8 com BOM, separador ';', abre direto no Excel) com colunas de proveniência."""
    out_dir = out_dir or OUT_DIR
    d = df.drop(columns=[c for c in df.columns if str(c).startswith('_')]).copy()
    for c in d.columns:  # números inteiros ficam sem ',0'
        if d[c].dtype == float and d[c].dropna().apply(float.is_integer).all() and not c.startswith(('pct', 'taxa', 'distrit')):
            d[c] = d[c].astype('Int64')
    d['fonte_relatorio'] = int(ano); d['fonte_pagina'] = str(pagina); d['fonte_tabela'] = tabela_id
    pasta = os.path.join(out_dir, str(ano)); os.makedirs(pasta, exist_ok=True)
    arq = os.path.join(pasta, f'{nome}.csv')
    d.to_csv(arq, index=False, sep=';', encoding='utf-8-sig', decimal=',')
    REGISTRO.append(dict(ano=ano, dataset=nome, linhas=len(d), pagina=pagina, tabela=tabela_id, arquivo=arq))
    print(f'{nome:<40} {len(d):>4} linhas  (pág. {pagina}, {tabela_id})')
    return d

def resumo():
    return pd.DataFrame(REGISTRO)

def checa_total(df, col, total_esperado, nome='', tol=0.6):
    s = pd.to_numeric(df[col], errors='coerce').sum()
    ok = abs(s - total_esperado) <= tol
    print(f'{"ok" if ok else "AVISO"}: conferência {nome}: soma={s:,.2f} esperado={total_esperado:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.'))
    return ok

def lado_a_lado(page, bbox, padrao, n=1, flags=0):
    """Divide uma região com tabelas lado a lado no x da n-ésima palavra (na mesma linha) que casa com `padrao`."""
    for l in agrupa_linhas(palavras(page, bbox)):
        ws = [w for w in l['ws'] if re.search(padrao, w['text'], flags)]
        if len(ws) > n:
            xm = ws[n]['x0'] - 3
            x0, y0, x1, y1 = bbox
            todas = [w for w in palavras(page, bbox) if w['top'] >= l['top'] - 1]
            for _ in range(20):  # não cortar palavras ao meio
                corta = [w for w in todas if w['x0'] < xm < w['x1']]
                if not corta: break
                xm = min(w['x0'] for w in corta) - 1
            return (x0, y0, xm, y1), (xm, y0, x1, y1)
    raise ValueError(f'Não achei {n+1} ocorrências de {padrao!r} numa mesma linha')

def sem_rank(s):
    """Remove '1º', '10º' etc. do início do rótulo."""
    return re.sub(r'\s+', ' ', re.sub(r'(^|\s)\d+\s*[ºª°]', ' ', str(s))).strip()

def tabela_grade(page, bbox=None, cabecalho=True):
    """Tabelas com bordas (grade desenhada): usa a detecção por linhas do pdfplumber."""
    p = page.crop(bbox) if bbox else page
    t = p.extract_table({'vertical_strategy': 'lines', 'horizontal_strategy': 'lines'})
    if not t: return pd.DataFrame()
    t = [[limpa(c) if c else '' for c in r] for r in t if any(c for c in r)]
    return pd.DataFrame(t[1:], columns=t[0]) if cabecalho else pd.DataFrame(t)

COLS_MESES_TOTAL = MESES_RE + [r'^total']
COLS_MHS = [r'^mhs?$', r'^%', r'^uhs$', r'^(%|uhs)', r'^leitos$', r'^(%|leitos)$']
NOMES_MHS = ['mhs', 'pct_mhs', 'uhs', 'pct_uhs', 'leitos', 'pct_leitos']

def ocupacao_tidy(df, ano):
    """Tabela de taxa média de ocupação: separa linhas mensais das médias (semestre/ano)."""
    d = df.copy()
    nomes = ['janeiro','fevereiro','marco','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro']
    def mes(r):
        r = sem_acento(r)
        for i, n in enumerate(nomes):
            if re.search(r'\b' + n + r'\b', r) or re.search(r'\b' + n[:3] + r'\b', r): return i + 1
        return None
    d['mes_num'] = d['rotulo'].map(mes)
    d['tipo_linha'] = d['mes_num'].map(lambda m: 'mensal' if m == m and m is not None else 'resumo')
    d.loc[d['tipo_linha'] == 'resumo', 'mes_num'] = None
    d.insert(0, 'ano', int(ano))
    return d.rename(columns={'rotulo': 'periodo'})

RANK_RE = re.compile(r'^\d+\s*[ºª°]$')
UF_RE = re.compile(r'^(AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO|EUA|ARG)$')

def ranking(page, bbox, colunas=('total', 'pct'), blocos=None, uf=False, ytol=2.5, rank=True, para_no_total=True):
    """
    Tabelas do tipo '1º Argentina 988 17,41' (com 1 ou mais blocos lado a lado).
    Não depende do cabeçalho: cada linha é lida como [rank] rótulo números [rank].
    - blocos: lista de bboxes (use lado_a_lado) quando as colunas do PDF se desalinham.
    - uf=True separa a sigla da UF que vem logo depois do nome do município.
    """
    regs = []
    for bi, bb in enumerate(blocos or [bbox]):
        pend = ''; fim_bloco = False
        for l in agrupa_linhas(palavras(page, bb), ytol):
            if re.match(FIM_PADRAO, l['text']): break
            ents, cur = [], None
            antes = rank and bool(l['ws']) and bool(RANK_RE.match(l['ws'][0]['text']))  # rank antes ou depois do nome
            for w in l['ws']:
                t = w['text']
                if rank and RANK_RE.match(t):
                    if cur and cur['nums'] and not antes: cur['rank'] = t
                    else:
                        cur = dict(rank=t, rot=[], nums=[]); ents.append(cur)
                elif eh_num(t) and not (uf and UF_RE.match(t)) and not (re.fullmatch(r'[-–]', t) and not (cur and cur['nums'])):
                    if cur is None: cur = dict(rank=None, rot=[], nums=[]); ents.append(cur)
                    cur['nums'].append(t)
                else:
                    if cur is None or cur['nums']:
                        cur = dict(rank=None, rot=[], nums=[]); ents.append(cur)
                    cur['rot'].append(t)
            for e in ents:
                rot = ' '.join(e['rot']).strip()
                if not e['nums']:
                    pend = (pend + ' ' + rot).strip(); continue
                if not rot and pend: rot = pend
                if not rot and len(e['nums']) > len(colunas): rot = e['nums'].pop(0)  # ex.: linha '2017 114 2.327 6.365'
                while len(e['nums']) > len(colunas):  # números que fazem parte do rótulo (ex.: 'BR 040')
                    rot = (rot + ' ' + e['nums'].pop(0)).strip()
                pend = ''
                sig = None
                if uf and rot.split() and UF_RE.match(rot.split()[-1]):
                    sig = rot.split()[-1]; rot = ' '.join(rot.split()[:-1])
                if not rot: continue
                d = dict(_ni=any(re.match(r'N\.?I', v) for v in e['nums']), rotulo=limpa(rot), bloco=bi, ranking=num(re.sub(r'\D', '', e['rank'])) if e['rank'] else float('nan'))
                if uf: d['uf'] = sig
                for c, v in zip(colunas, e['nums']): d[c] = num(v)
                regs.append(d)
                if para_no_total and re.fullmatch(r'total', limpa(rot), re.I): fim_bloco = True
            if fim_bloco: break
    df = pd.DataFrame(regs)
    if not df.empty:
        df = df[~df['rotulo'].str.match(r'^(%|procedência.*|pa[íi]ses|estados|cidades|munic[íi]pios.*|uf|origem.*|total \(?[ab]\)?)$', case=False)]
        vals = [c for c in colunas if c in df]
        df = df[df[vals].notna().any(axis=1) | df['_ni']]
        c0 = colunas[0]
        if c0 in df: df = df[~(df[c0].between(2010, 2030) & df.drop(columns=['rotulo', 'bloco', 'ranking', c0, 'uf', '_ni'], errors='ignore').isna().all(axis=1))]
    return df.drop(columns="_ni", errors="ignore").reset_index(drop=True)

def capacidade_regioes(page, y_fim=None):
    """Blocos 'Nª REGIÃO' (2015-2016): uma mini-tabela por região, até 2 lado a lado."""
    linhas = agrupa_linhas(palavras(page))
    heads = [l for l in linhas if re.search(r'\dª\s*REGI', l['text'])]
    out = []
    for i, h in enumerate(heads):
        fim = y_fim or next((l['top'] for l in linhas if l['top'] > h['top'] and re.match(FIM_PADRAO, l['text'])), page.height)
        y1 = min(heads[i + 1]['top'] - 1, fim) if i + 1 < len(heads) else fim
        bb = (0, h['top'] - 1, page.width, y1)
        nomes = re.findall(r'(\dª)\s*REGI', h['text'])
        try:
            lados = lado_a_lado(page, bb, r'^HOTEL$', n=1) if len(nomes) > 1 else (bb,)
        except ValueError:
            lados = (bb,)
        for lado, nome in zip(lados, nomes):
            df = numeriza(tabela(page, lado, COLS_MHS, NOMES_MHS, min_valores=0))
            df = df[df['rotulo'].str.match(r'^(HOTEL|POUSADA|RESORT|SPA|HOSTEL|FLAT|CAMA|TOTAL)', case=False)]
            df.insert(0, 'regiao', f'{nome} Região')
            out.append(df.rename(columns={'rotulo': 'tipo'}))
    return pd.concat(out, ignore_index=True)

# `linhas` é o mesmo leitor de `ranking`, útil para qualquer tabela "rótulo + números" sem cabeçalho confiável
linhas = ranking

def bloco(pdf, pag, inicio, colunas, fim=FIM_PADRAO, n=0, nome_rotulo='rotulo', **kw):
    """Atalho: recorta a região (âncora até Fonte) e lê como 'rótulo + números'."""
    page = pdf.pages[pag - 1]
    df = ranking(page, regiao(page, inicio, fim, n=n), colunas, **kw)
    df = df.drop(columns=['bloco'] + (['ranking'] if df.get('ranking') is not None and df['ranking'].isna().all() else []), errors='ignore')
    return df.rename(columns={'rotulo': nome_rotulo})

def numeros_da_linha(page, padrao, n=0):
    """Números (convertidos) da n-ésima linha cujo texto casa com `padrao`."""
    ls = [l for l in agrupa_linhas(palavras(page)) if re.search(padrao, l['text'], re.I)]
    return [num(w['text']) for w in ls[n]['ws'] if eh_num(w['text'])]

def numero_abaixo(page, padrao, ignorar_anos=True, max_dist=60):
    """Primeiro número que aparece logo abaixo de um título (ex.: 'Telefonemas recebidos durante…')."""
    y = acha_y(page, padrao)
    for l in agrupa_linhas(palavras(page)):
        if y < l['top'] <= y + max_dist:
            for w in l['ws']:
                if eh_num(w['text']):
                    v = num(w['text'])
                    if not (ignorar_anos and 2000 <= v <= 2030 and '.' not in w['text']): return v
    return float('nan')

def tabela_mensal(page, inicio, fim=r'^(\*|Obs|Fonte|Nota)', n=0, com_media=True, **kw):
    """Tabelas 'rótulo x Jan..Dez + Total (+ Média mensal)', formato padrão dos 'Indicadores'."""
    cols = COLS_MESES_TOTAL + ([r'^(m[ée]dia|mensal)$'] if com_media else [])
    nomes = MESES + ['total'] + (['media_mensal'] if com_media else [])
    return numeriza(tabela(page, regiao(page, inicio, fim, n=n), cols, nomes, **kw))

def perfil_cits(page, y0=0, y1=None):
    """
    Tabelas de 'Perfil do visitante' por CIT (2021-2022): vários sub-quadros cujo cabeçalho é
    'Categoria  CIT1 %  CIT2 % ...  Total % CIT % Total'. Devolve formato longo.
    """
    regs, cat, cits = [], None, []
    for l in agrupa_linhas(palavras(page, (0, y0, page.width, y1 or page.height))):
        t = l['text']
        if re.search(r'Quitandinha', t) and '%' in t or re.search(r'Quitandinha\s+%?\s*Itaipava', t):
            cat = t.split('Quitandinha')[0].strip()
            resto = 'Quitandinha' + t.split('Quitandinha', 1)[1]
            cits = [c.strip() for c in re.split(r'\s+%\s*', resto.split(' Total')[0]) if c.strip()]
            continue
        if cat is None or re.match(FIM_PADRAO, t): continue
        rot = ' '.join(w['text'] for w in l['ws'] if not eh_num(w['text']))
        nums = [num(w['text']) for w in l['ws'] if eh_num(w['text'])]
        if not rot or len(nums) < 2 * len(cits): continue
        tem_pct = len(nums) >= 2 * len(cits) + 1 and cat != 'Descritivo'
        for i, c in enumerate(cits):
            regs.append(dict(categoria=cat, resposta=limpa(rot), cit=c, quantidade=nums[2 * i],
                             pct_no_cit=nums[2 * i + 1] if cat != 'Descritivo' else None,
                             pct_cits=None if cat != 'Descritivo' else nums[2 * i + 1]))
        resto_n = nums[2 * len(cits):]
        if resto_n:
            regs.append(dict(categoria=cat, resposta=limpa(rot), cit='Total', quantidade=resto_n[0],
                             pct_no_cit=resto_n[1] if len(resto_n) > 1 else None,
                             pct_cits=resto_n[2] if len(resto_n) > 2 else None))
    return pd.DataFrame(regs)

def separa_uf(df, col='rotulo'):
    """'Rio de Janeiro RJ' -> rotulo='Rio de Janeiro', uf='RJ'."""
    d = df.copy()
    m = d[col].str.extract(r'^(.*?)\s+([A-Z]{2,3})$')
    ok = m[1].fillna('').str.match(UF_RE)
    d.loc[ok, 'uf'] = m.loc[ok, 1]; d.loc[ok, col] = m.loc[ok, 0]
    return d

def numeros_abaixo(page, padrao, minimo=2, n=0, max_dist=80):
    """Números da primeira linha (abaixo da âncora) que tenha pelo menos `minimo` números."""
    y = acha_y(page, padrao, n)
    for l in agrupa_linhas(palavras(page)):
        if y < l['top'] <= y + max_dist:
            ns = [num(w['text']) for w in l['ws'] if eh_num(w['text'])]
            if len(ns) >= minimo: return ns
    return []

def confere_meses(df, nome=''):
    """Avisa quando a soma Jan..Dez difere da coluna 'total' (erro de extração OU do próprio relatório)."""
    if 'total' not in df: return
    s = df[[m for m in MESES if m in df]].sum(axis=1, min_count=1)
    dif = df[(s - df['total']).abs() > 0.6]
    if len(dif):
        print(f'AVISO: {nome}: {len(dif)} linha(s) com soma dos meses diferente do total:', list(dif.iloc[:, 0])[:6])
    else:
        print(f'ok: {nome}: soma dos meses = total em todas as linhas')

# OCR por células (tabelas em imagem com grade)
def _segmentos(mask_1d, min_gap=2):
    idx = [i for i, v in enumerate(mask_1d) if v]
    segs, ini = [], None
    for a, b in zip(idx, idx[1:] + [None]):
        ini = a if ini is None else ini
        if b is None or b - a > min_gap:
            segs.append((ini + a) // 2); ini = None
    return segs

_CACHE_IMG = {}
# Configurações de OCR das células numéricas: (resolução dpi, ampliação, limiar de binarização, idioma).
# OCR_NUM é a leitura principal de cada célula; OCR_ALT são as releituras usadas só pela reconciliação
# (quando a linha não fecha a soma). A acurácia de cada configuração é medida contra um gabarito
# transcrito à mão das páginas-imagem: ver testes/teste_config_ocr.py e testes/resultados/.
OCR_NUM = (150, 2, None, 'eng')
OCR_ALT = [(150, 1, None, 'eng'), (150, 3, None, 'eng'), (150, 4, 170, 'eng'), (150, 4, None, 'eng'),
           (150, 2, 170, 'eng'), (150, 5, None, 'eng'), (150, 6, None, 'eng'), (200, 1, None, 'eng'),
           (150, 1, None, 'por'), (150, 2, None, 'por'), (150, 4, None, 'por'), (150, 6, None, 'por'),
           (200, 4, 180, 'por')]

def _render(page, bbox, resolucao):
    k = (id(page), tuple(round(v, 2) for v in bbox), resolucao)
    if k not in _CACHE_IMG:
        _CACHE_IMG[k] = page.crop(bbox).to_image(resolution=resolucao).original.convert('L')
    return _CACHE_IMG[k]

def celula_vermelha(page, box, bbox_tab=None, resolucao=150):
    """
    True se a tinta da célula é vermelha. Nas tabelas-imagem os negativos vêm em vermelho e o sinal
    '-' quase nunca é lido pelo OCR; a cor é um indício mais seguro do que o traço.
    """
    import numpy as np
    bt = bbox_tab or box
    k = ('rgb', id(page), tuple(round(v, 2) for v in bt), resolucao)
    if k not in _CACHE_IMG:
        _CACHE_IMG[k] = page.crop(bt).to_image(resolution=resolucao).original.convert('RGB')
    f = resolucao / 72
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    x0, x1, y0, y1 = x0 + 0.05 * w, x1 - 0.05 * w, y0 + 0.2 * h, y1 - 0.2 * h   # miolo: sem as linhas da grade
    a = np.asarray(_CACHE_IMG[k].crop((int((x0 - bt[0]) * f), int((y0 - bt[1]) * f),
                                       int((x1 - bt[0]) * f), int((y1 - bt[1]) * f)))).astype(int)
    if a.size == 0:
        return False
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    tinta = a.min(axis=2) < 140                       # pixels de texto (preto ou vermelho), não o fundo
    verm = (r > 150) & (r - np.maximum(g, b) > 90)
    return bool(tinta.sum() >= 8 and verm.sum() > 0.5 * tinta.sum())


def _com_sinal(v, negativo):
    return -abs(v) if negativo and v == v else v


def _ocr_celula(page, box, resolucao, escala, limiar, texto, lang, bbox_tab=None):
    import pytesseract
    from PIL import Image, ImageOps
    bt = bbox_tab or box
    img = _render(page, bt, resolucao); f = resolucao / 72
    c = img.crop((int((box[0] - bt[0]) * f), int((box[1] - bt[1]) * f), int((box[2] - bt[0]) * f), int((box[3] - bt[1]) * f)))
    c = c.resize((max(1, c.width * escala), max(1, c.height * escala)), Image.BICUBIC)
    if limiar: c = c.point(lambda p: 255 if p > limiar else 0)
    c = ImageOps.expand(c, 20, fill=255)
    cfg = '--psm 7' + ('' if texto else ' -c tessedit_char_whitelist=0123456789.,-')
    try:
        t = pytesseract.image_to_string(c, lang=lang, config=cfg)
    except pytesseract.TesseractError:
        t = pytesseract.image_to_string(c, lang='eng', config=cfg)
    return t.strip().replace('\n', ' ')

def ocr_grade(page, bbox, resolucao=150, lang='por', frac_linha=0.55, frac_coluna=0.75, escala=6, limiar=None):
    """
    OCR de uma tabela-imagem com grade: localiza as linhas da grade, recorta cada célula e
    faz OCR célula a célula (mais preciso do que o OCR da imagem inteira).
    1ª coluna = texto; demais = só dígitos, ponto, vírgula e sinal.
    Devolve uma lista de linhas; cada célula = {'texto': ..., 'box': (x0, y0, x1, y1) em coordenadas do PDF}.
    """
    import numpy as np
    img = _render(page, bbox, resolucao)
    a = np.array(img); escuro = a < 140; H, W = escuro.shape
    f = 72 / resolucao
    ys = _segmentos(escuro.mean(axis=1) > frac_linha)
    if not ys or ys[0] > 6: ys = [0] + ys
    if ys[-1] < H - 6: ys = ys + [H - 1]      # última linha sem traço inferior dentro da imagem
    linhas = []
    for y0, y1 in zip(ys, ys[1:]):
        if y1 - y0 < 4: continue
        xs = _segmentos(escuro[y0 + 2:y1 - 1].mean(axis=0) > frac_coluna)
        if not xs or xs[0] > 6: xs = [0] + xs
        if xs[-1] < W - 6: xs = xs + [W - 1]
        cel = []
        for j, (x0, x1) in enumerate(zip(xs, xs[1:])):
            if x1 - x0 < 4: continue
            box = (bbox[0] + (x0 + 2) * f, bbox[1] + (y0 + 2) * f, bbox[0] + (x1 - 1) * f, bbox[1] + (y1 - 1) * f)
            if j == 0:   # rótulo (texto)
                t = _ocr_celula(page, box, resolucao, escala, limiar, True, lang, bbox)
            else:        # número
                r_, e_, l_, lg_ = OCR_NUM
                t = _ocr_celula(page, box, r_, e_, l_, False, lg_, bbox)
            cel.append(dict(texto=t, box=box, neg=j > 0 and celula_vermelha(page, box, bbox)))
        if any(c['texto'] for c in cel): linhas.append(cel)
    return linhas

def _limpa_num(v, decimal):
    v = (v or '').strip('.,- ')
    return v if decimal else v.replace(',', '.')

def _busca_trocas(d, votos, colunas, condicao, kmax=3):
    """
    Procura a menor troca de células (1, depois 2, ... até `kmax`) que faz `condicao(d)` valer, usando as
    leituras alternativas de cada célula (`votos[coluna]` = Counter leitura -> nº de configurações que a leram).
    Havendo mais de uma troca possível com o mesmo nº de células, fica a que reúne mais votos; se houver
    empate, nenhuma é escolhida (a linha vai para revisão). Devolve (dicionário trocado ou None, nº de soluções).
    """
    from itertools import combinations, product
    for k in range(1, kmax + 1):
        achadas = []
        for cols in combinations(colunas, k):
            opcoes = [[v for v in votos[c] if not _mesmo(v, d.get(c))] for c in cols]
            for vals in product(*opcoes):
                t = dict(d); t.update(zip(cols, vals))
                try:
                    if condicao(t):
                        achadas.append((cols, vals))
                except Exception:
                    pass
        if achadas:
            placar = [sum(votos[c][v] for c, v in zip(cols, vals)) for cols, vals in achadas]
            melhor = max(placar)
            if placar.count(melhor) > 1:
                return None, len(achadas)
            cols, vals = achadas[placar.index(melhor)]
            t = dict(d); t.update(zip(cols, vals))
            return t, len(achadas)
    return None, 0


def ocr_tabela(page, bbox, nomes, decimal_cols=(), lang='por', reconciliar=True, verbose=True):
    """
    OCR completo de uma tabela-imagem com grade -> DataFrame.
    Se houver coluna 'total' e meses, cada linha é conferida (soma dos meses = total e, havendo
    'media_mensal', total ÷ meses ≈ média). Linhas que não conferem são relidas com as configurações
    alternativas (OCR_ALT) e o pipeline procura a menor troca de células (até 3) que fecha a conta; entre
    trocas do mesmo tamanho fica a mais votada pelas configurações e, havendo empate, nenhuma.
    Linhas que continuarem sem fechar ficam com ocr_confere=False. Toda célula trocada fica marcada
    (ocr_ajustado) com a leitura original guardada, para conferência no PDF.
    """
    from collections import Counter
    linhas = ocr_grade(page, bbox, lang=lang)
    regs = []
    meses = [m for m in MESES if m in nomes]
    for r in linhas:
        rot = limpa(r[0]['texto'])
        nums = r[1:]
        if not rot or sum(bool(re.search(r'\d', c['texto'])) for c in nums) < 3: continue
        d = {'rotulo': rot}
        for n, c in zip(nomes, nums): d[n] = _com_sinal(num(_limpa_num(c['texto'], n in decimal_cols)), c['neg'])
        negs = {n: c['neg'] for n, c in zip(nomes, nums)}
        d['_lido'] = {n: d[n] for n in nomes if n in d}   # leitura da configuração principal (OCR_NUM)
        ok = None
        if 'total' in nomes and meses:
            soma = lambda dd: sum(v for k, v in dd.items() if k in meses and v == v)
            caixas = {n: c['box'] for n, c in zip(nomes, nums)}
            medias = [d['media_mensal']] if d.get('media_mensal') == d.get('media_mensal') and 'media_mensal' in d else []

            def fecha(dd, medias):
                # 1) soma dos meses = total;  2) total / nº de meses ≈ média mensal impressa (pega total mal lido)
                if dd.get('total') != dd.get('total') or abs(soma(dd) - dd['total']) >= 0.6:
                    return False
                n = sum(1 for k in meses if dd.get(k) == dd.get(k))
                if not medias or n == 0:
                    return True
                return any(abs(dd['total'] / q - mv) <= 1.0 for mv in medias for q in {n, len(meses)})

            def votos(n):
                lidos = [d[n]] + [_com_sinal(num(_limpa_num(_ocr_celula(page, caixas[n], res, esc, lim, False, lg, bbox), False)), negs[n])
                                  for res, esc, lim, lg in OCR_ALT]
                return Counter(v for v in lidos if v == v)

            ok = fecha(d, medias)
            if reconciliar and 'media_mensal' in caixas and (not ok or not medias):
                medias = [v for v, _ in votos('media_mensal').most_common()]   # média ilegível ou incoerente
            if not ok and reconciliar:
                ok = fecha(d, medias)
                if not ok:
                    cols = [n for n in caixas if n in meses + ['total']]
                    vt = {n: votos(n) for n in cols}
                    novo, _ = _busca_trocas(d, vt, cols, lambda t: fecha(t, medias), kmax=3)
                    if novo is not None:
                        d, ok = novo, True
            if ok and medias and 'media_mensal' in d:   # guarda a média impressa coerente com o total
                n = sum(1 for k in meses if d.get(k) == d.get(k)) or len(meses)
                boas = [mv for mv in medias if any(abs(d['total'] / q - mv) <= 1.0 for q in {n, len(meses)})]
                if boas:
                    d['media_mensal'] = boas[0]
        d['ocr_confere'] = ok
        d['_boxes'] = {n: c['box'] for n, c in zip(nomes, nums)}
        d['_neg'] = negs
        regs.append(d)
    df = marca_ajustes(pd.DataFrame(regs))
    df.attrs['bbox'] = bbox
    if verbose and 'ocr_confere' in df:
        ruins = df[df['ocr_confere'] == False]['rotulo'].tolist()
        n_aj = int(df['ocr_celulas_ajustadas'].str.len().gt(0).sum())
        print(f'OCR: {len(df)} linhas; {n_aj} com célula trocada pela reconciliação; '
              f'{len(ruins)} sem fechar a soma -> revisar: {ruins}')
    return df


def _mesmo(a, b):
    return (a != a and b != b) or a == b      # NaN == NaN conta como igual


def marca_ajustes(df):
    """
    Compara cada célula com a leitura da configuração principal (coluna interna `_lido`) e marca:
      ocr_ajustado          = True se alguma célula da linha foi trocada depois da leitura principal
                              (reconciliação pela soma, releitura ou correção de sinal);
      ocr_celulas_ajustadas = colunas trocadas, separadas por vírgula;
      ocr_leitura_original  = 'coluna=valor lido' das células trocadas (para conferir no PDF).
    """
    if '_lido' not in df:
        return df
    aj = [[n for n, v in (lido or {}).items() if not _mesmo(v, r.get(n))] for lido, (_, r) in zip(df['_lido'], df.iterrows())]
    fmt = lambda v: '' if v != v else (str(int(v)) if float(v).is_integer() else str(v))
    df = df.copy()
    df['ocr_ajustado'] = [bool(a) for a in aj]
    df['ocr_celulas_ajustadas'] = [', '.join(a) for a in aj]
    df['ocr_leitura_original'] = ['; '.join(f'{n}={fmt(l[n])}' for n in a) for a, l in zip(aj, df['_lido'])]
    return df


def ocr_longo(df, id_col='rotulo', valor='valor', ano=None):
    """
    Formato longo (ano, mes, id, valor) de uma tabela lida por OCR, com a marcação por célula:
      ocr_confere      = a linha fecha a conferência (soma dos meses = total impresso);
      ocr_ajustado     = esta célula foi trocada pela reconciliação (difere da leitura principal);
      valor_lido_ocr   = o que a configuração principal leu nesta célula.
    """
    regs = []
    for _, r in df.iterrows():
        lido = r.get('_lido') if isinstance(r.get('_lido'), dict) else {}
        for i, m in enumerate(MESES):
            if m not in df.columns: continue
            v = r[m]; l = lido.get(m, v)
            regs.append({id_col: r[id_col], 'mes': m, valor: v, 'mes_num': i + 1,
                         'ocr_confere': r.get('ocr_confere'), 'ocr_ajustado': not _mesmo(l, v), 'valor_lido_ocr': l})
    out = pd.DataFrame(regs)
    if ano: out.insert(0, 'ano', int(ano))
    return out


def ocr_reconcilia(df, page, colunas, condicao, lang='por', max_trocas=3):
    """
    Para cada linha em que `condicao(linha)` é falsa, relê as células de `colunas` com as configurações
    alternativas e procura a menor troca (até `max_trocas` células) que faz a condição valer, com o
    mesmo critério de ocr_tabela (mais votada; empate = sem troca, linha para revisão).
    Ex.: condicao = lambda r: abs(r.admissoes - r.desligamentos - r.saldo) < 0.6
    """
    from collections import Counter
    bbox = df.attrs.get('bbox')
    df = df.copy(); ok_col = []
    for i, r in df.iterrows():
        try: ok = bool(condicao(r))
        except Exception: ok = False
        if not ok and isinstance(r.get('_boxes'), dict):
            vt = {}
            for c in colunas:
                neg = (r.get('_neg') or {}).get(c, False)
                lidos = [r[c]] + [_com_sinal(num(_limpa_num(_ocr_celula(page, r['_boxes'][c], res, esc, lim, False, lg, bbox), False)), neg)
                                  for res, esc, lim, lg in OCR_ALT]
                vt[c] = Counter(v for v in lidos if v == v)
            novo, _ = _busca_trocas(r.to_dict(), vt, colunas, lambda t: bool(condicao(pd.Series(t))), kmax=max_trocas)
            if novo is not None:
                ok = True
                for c in colunas: df.at[i, c] = novo[c]
        ok_col.append(ok)
    df['ocr_confere'] = ok_col
    return marca_ajustes(df)


def ocr_para_df(linhas, nomes, decimal_cols=()):
    """Converte a saída de `ocr_grade` em DataFrame (rótulo + colunas numéricas) e corrige vírgulas/pontos."""
    regs = []
    for r in linhas:
        if len(r) < 2 or not r[0] or re.match(r'^(JAN|ATRATIVOS|SERVI|ENTRET|DISQUE)', r[0], re.I) and not any(re.search(r'\d', x) for x in r[1:]):
            continue
        d = {'rotulo': limpa(r[0])}
        for n, v in zip(nomes, r[1:]):
            v = v.strip('.,- ')
            if n not in decimal_cols: v = v.replace(',', '.')
            d[n] = v
        regs.append(d)
    return numeriza(pd.DataFrame(regs))
