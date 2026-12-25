# -*- coding: utf-8 -*-
"""Layout dos textos estaticos do GoW 1 (FLP_HUD / FLP_Shell).

O FLP guarda cada linha com X absoluto, calculado para o texto em ingles. Ao traduzir:
  1. cada linha volta para o centro (ou borda) que tinha no original;
  2. icones e numeros que ficam nas lacunas ("Aperte [X] para") acompanham a lacuna;
  3. os prompts "[X] = Selecionar" de uma mesma linha sao reespacados para nao se sobrepor;
  4. os textos que o gow1.exe regrava em ingles pelo indice (g_hud_binds / g_shell_binds) ganham um
     registro novo no fim de p3 e o personagem (p0) passa a apontar para ele: o exe continua gravando
     no registro antigo, que ninguem mais desenha.
Registro de estilo (flash_text_update): bit 8 fonte+altura, 4 cor, 2 X, 1 Y.
"""
import re
import struct

import wad
from flp_tela import Flp

# Prompts "[botao] = Acao": texto preso a esquerda, conjunto recentralizado
PROMPTS = {'FLP_HUD': (0, 13, 28, 56, 141), 'FLP_Shell': (0, 13, 61, 65)}
# Rotulos seguidos de um valor / barra: preservam a borda direita
# (79/88 e 30/39: rotulos a esquerda do desenho do controle, crescem para fora)
DIREITA = {'FLP_HUD': (63, 67, 68, 69, 72, 73, 74, 195, 79, 88), 'FLP_Shell': (15, 17, 21, 22, 23, 26, 27, 30, 39)}
# Rotulos a direita do desenho do controle: preservam a borda esquerda
ESQUERDA = {'FLP_HUD': (82, 101), 'FLP_Shell': (33, 40)}
# Linhas do menu Opcoes: rotulo + valor (ou barra) centrados como um conjunto
OPCOES = {'FLP_HUD': (63, 67, 68, 69, 72, 73, 74), 'FLP_Shell': (15, 17, 21, 22, 23, 26, 27)}
# Linhas com um icone logo depois do fim do texto
FIM = {'FLP_HUD': (119, 120, 121, 184), 'FLP_Shell': ()}
# Rotulos pequenos (L1, R1, numeros...) e pedacos tratados a parte
SOLTOS = {'FLP_HUD': (171, 172, 173), 'FLP_Shell': ()}

# indice -> linhas PT-BR dos textos que o exe regrava; (x, y) como em FlpBind
_NAODESLIGUE = [('Não desligue o sistema', -1267), ('enquanto o indicador de', -755), ('acesso ao disco estiver aceso.', -243)]
BINDS = {
    'FLP_HUD': {
        29: ['Selecione um arquivo para carregar'], 30: ['Selecione um arquivo para salvar'],
        33: ['Erro ao salvar o arquivo.'], 35: ['Salvando dados.'], 37: _NAODESLIGUE,
        38: ['Criar dados salvos?'], 39: ['Sobrescrever dados salvos?'], 40: ['Não há dados salvos'],
        42: ['Erro ao carregar o arquivo.'], 43: ['Carregando... aguarde.'], 44: ['Carregar dados salvos?'],
        191: ['Conecte um controle'], 193: ['Conecte um controle'], 194: ['O controle foi desconectado.'],
        73: ['VSync:'], 72: ['Antisserrilhado:'], 69: ['Liberar FPS:'], 63: ['Resolução:'],
    },
    'FLP_Shell': {
        9: ['Conecte um controle'], 10: ['O controle foi desconectado.'], 11: ['Conecte um controle.'],
        63: ['Selecione um arquivo para carregar'], 68: ['Erro ao salvar o arquivo.'], 70: _NAODESLIGUE,
        73: ['Criar dados salvos?'], 74: ['Sobrescrever dados salvos?'], 75: ['Não há dados salvos.'],
        77: ['Erro ao carregar o arquivo.'], 78: ['Carregando... aguarde.'],
        27: ['VSync:'], 23: ['Antisserrilhado:'], 26: ['Liberar FPS:'], 17: ['Resolução:'],
    },
}
# Regravados pelo exe e mantidos no original (vazios ou valores de Resolution, que mudam em runtime)
INTACTOS = {'FLP_HUD': (31, 32, 36, 64, 65, 66), 'FLP_Shell': (62, 71, 72, 18, 19, 20)}

MODELO = {'FLP_HUD': '~MD_HUD', 'FLP_Shell': '~MD_Shell'}


# ---------------------------------------------------------------- registros DefineText
def ler(raw):
    """[(estilo dict, [(glifo, avanco)...])...]"""
    p, out, st = 0, [], None
    while p < len(raw):
        b = raw[p]
        p += 1
        if st is None and b & 0x80:
            st = {'f': b}
            if b & 8:
                st['font'], st['h'] = struct.unpack_from('<HH', raw, p)
                p += 4
            if b & 4:
                st['cor'] = raw[p:p + 4]
                p += 4
            if b & 2:
                st['x'] = struct.unpack_from('<h', raw, p)[0]
                p += 2
            if b & 1:
                st['y'] = struct.unpack_from('<h', raw, p)[0]
                p += 2
            continue
        gl = [struct.unpack_from('<HH', raw, p + 4 * i) for i in range(b)]
        p += 4 * b
        out.append((st or {'f': 0x80}, gl))
        st = None
    return out


def gravar(runs):
    o = bytearray()
    for st, gl in runs:
        b = 0x80 | (8 if 'font' in st else 0) | (4 if 'cor' in st else 0) | (2 if 'x' in st else 0) | (1 if 'y' in st else 0)
        o.append(b)
        if b & 8:
            o += struct.pack('<HH', st['font'], st['h'])
        if b & 4:
            o += st['cor']
        if b & 2:
            o += struct.pack('<h', st['x'])
        if b & 1:
            o += struct.pack('<h', st['y'])
        if len(gl) > 127:
            raise ValueError('linha com mais de 127 letras')
        o.append(len(gl))
        for g, a in gl:
            o += struct.pack('<HH', g, a)
    return bytes(o)


class Fonte:
    def __init__(self, f):
        self.adv, self.cod = f['adv'], f['codes']
        self.let = {g: chr(c) for c, g in enumerate(self.cod) if g != 0xffff}

    def glifos(self, s, h):
        r = []
        for c in s:
            g = self.cod[ord(c)] if ord(c) < 256 else 0xffff
            if g == 0xffff:
                raise ValueError('sem glifo para %r em %r' % (c, s))
            r.append((g, int(round(self.adv[g] * h / 1024.0))))
        return r

    def texto(self, gl):
        return ''.join(self.let.get(g, '?') for g, _ in gl)


def linhas(raw, fonte):
    """Linhas com posicao resolvida: dict(txt, x, y, h, gl)."""
    x = y = h = 0
    r = []
    for st, gl in ler(raw):
        x, y, h = st.get('x', x), st.get('y', y), st.get('h', h)
        r.append({'txt': fonte.texto(gl), 'x': x, 'y': y, 'h': h, 'gl': gl})
        x += sum(a for _, a in gl)
    return r


def visivel(txt, gl):
    """(inicio, fim) sem os espacos das pontas, relativo ao X da linha."""
    a = sum(v for _, v in gl[:len(txt) - len(txt.lstrip(' '))])
    b = sum(v for _, v in gl[:len(txt.rstrip(' '))])
    return a, b


def lacunas(txt, gl):
    """[(inicio, fim)] das lacunas internas (3+ espacos) relativo ao X da linha."""
    r = []
    for m in re.finditer(r'(?<=\S) {3,}(?=\S)', txt):
        r.append((sum(v for _, v in gl[:m.start()]), sum(v for _, v in gl[:m.end()])))
    return r


# ---------------------------------------------------------------- caixas dos objetos
class Caixas:
    def __init__(self, flp, chunks, nome):
        self.f = flp
        g = chunks[wad.find_chunk_index(chunks, MODELO[nome])].payload[4:]
        n = struct.unpack_from('>I', g, 16)[0]
        self.part = []
        for r in struct.unpack_from('>%dI' % n, g, 24):
            if g[r:r + 4] != b'MODL':
                self.part.append(None)
                continue
            po, sz = struct.unpack_from('>II', g, r + 0x18)
            v = [struct.unpack_from('>2f', g, r + po + 12 + 16 * k) for k in range(sz // 16)]
            self.part.append((min(q[0] for q in v) * 16, min(q[1] for q in v) * 16,
                              max(q[0] for q in v) * 16, max(q[1] for q in v) * 16))
        self.fonte = Fonte(flp.fonts[0])

    def chr(self, c, nivel=0):
        k, i = self.f.chars[c]
        if k == 1:
            return self.part[self.f.shapes[i]['part']]
        if k == 4:
            t = self.f.texts[i]
            b = None
            for l in linhas(t['data'], self.fonte):
                a, z = visivel(l['txt'], l['gl'])
                b = une(b, (t['m'][4] + l['x'] + a, t['m'][5] + l['y'] - l['h'] * .62, t['m'][4] + l['x'] + z, t['m'][5] + l['y']))
            return b
        if k == 5:
            e = self.f.edits[i]
            x0 = e['x0'] + e['x1'] + e['x2']
            return (x0, 0, x0 + e['width'], e['height'])
        if k == 7 and nivel < 6:
            b = None
            for t in self.f.sprites[i]['tracks']:
                if t['places'] and t['places'][0]['chr']:
                    b = une(b, self.lugar(t['places'][0], nivel + 1))
            return b
        return None

    def lugar(self, p, nivel=0):
        b = self.chr(p['chr'], nivel)
        if not b:
            return None
        a, _, _, d, x, y = self.f.mats[p['mx']] if p['mx'] else (65536, 0, 0, 65536, 0, 0)
        a, d = a / 65536.0, d / 65536.0
        xs = sorted((b[0] * a + x, b[2] * a + x))
        ys = sorted((b[1] * d + y, b[3] * d + y))
        return xs[0], ys[0], xs[1], ys[1]


def une(a, b):
    if not a or not b:
        return a or b
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def ativo(trilha, quadro):
    r = None
    for p in trilha['places']:
        if p['frame'] > quadro:
            break
        r = p
    return r if r and r['chr'] else None


# ---------------------------------------------------------------- aplicacao
class Layout:
    def __init__(self, payload, chunks, nome):
        self.nome, self.f = nome, Flp(payload)
        self.fonte = Fonte(self.f.fonts[0])
        self.cx = Caixas(self.f, chunks, nome)
        self.dados = [t['data'] for t in self.f.texts]
        self.extra = []       # (cabecalho, dados) no fim de p3
        self.p0 = {}          # personagem -> novo indice em p3
        self.novas = []       # matrizes novas
        self.mxs = {}         # offset do FlashPlace -> matriz
        self.desl = {}        # offset do FlashPlace -> dx acumulado
        self.anim = [('raiz', self.f.root)] + list(enumerate(self.f.sprites)) + \
                    [('b%d' % i, b['sprite']) for i, b in enumerate(self.f.buttons)]

    # -- linhas
    def montar(self, k, novas, escala=1.0):
        """Novo registro do texto k; devolve (dados, info das linhas) mantendo centro/borda do original."""
        t = self.f.texts[k]
        orig = linhas(t['data'], self.fonte)
        crus = ler(t['data'])
        if len(novas) != len(orig):
            raise ValueError('%s ST%d: %d linhas != %d' % (self.nome, k, len(novas), len(orig)))
        runs, info = [], []
        for (st, gl), o, txt in zip(crus, orig, novas):
            st = dict(st)
            h = int(round(o['h'] * escala))
            if 'h' in st:
                st['h'] = h
            elif escala != 1.0:
                raise ValueError('ST%d sem altura propria' % k)
            ng = gl if (txt == o['txt'] and escala == 1.0) else self.fonte.glifos(txt, h)
            oa, ob = visivel(o['txt'], o['gl'])
            na, nb = visivel(txt, ng)
            if k in PROMPTS[self.nome] or k in SOLTOS[self.nome] or k in ESQUERDA[self.nome]:
                x = o['x'] + oa - na
            elif k in DIREITA[self.nome]:
                x = o['x'] + ob - nb
            else:
                x = int(round(o['x'] + (oa + ob) / 2.0 - (na + nb) / 2.0))
            if x != o['x'] or 'x' in st:
                st['x'] = x
            runs.append((st, ng))
            info.append({'o': o, 'x': x, 'gl': ng, 'txt': txt, 'dfim': (x + nb) - (o['x'] + ob), 'dw': (nb - na) - (ob - oa)})
        return gravar(runs), info

    def mover(self, p, dx):
        self.desl[p['off']] = (p, self.desl.get(p['off'], (p, 0))[1] + dx)

    def usos(self, k):
        """(sprite, trilha, colocacao) de todos os lugares do texto k."""
        alvo = {i for i, c in enumerate(self.f.chars) if c == (4, k)}
        for sid, sp in self.anim:
            for t in sp['tracks']:
                for p in t['places']:
                    if p['chr'] in alvo:
                        yield sid, sp, t, p

    def acompanhar(self, k, info):
        """Icones / numeros nas lacunas (e logo apos o fim, para FIM) seguem o texto."""
        tx, ty = self.f.texts[k]['m'][4:]
        feitos = set()
        for sid, sp, trilha, pt in list(self.usos(k)):
            ini = pt['frame']
            fim = min([q['frame'] for q in trilha['places'] if q['frame'] > ini] or [sp['frames']])
            a, _, _, d, mx, my = self.f.mats[pt['mx']] if pt['mx'] else (65536, 0, 0, 65536, 0, 0)
            a, d = a / 65536.0, d / 65536.0
            for t in sp['tracks']:
                if t is trilha:
                    continue
                vistos = {id(q): q for q in [ativo(t, ini)] + [q for q in t['places'] if ini <= q['frame'] < fim] if q and q['chr']}
                for q in vistos.values():
                    if q['off'] in feitos:
                        continue
                    b = self.cx.lugar(q)
                    if not b or (b[2] - b[0]) > 1700 * a:
                        continue
                    cx = ((b[0] + b[2]) / 2 - mx) / a - tx
                    y0, y1 = (b[1] - my) / d - ty, (b[3] - my) / d - ty
                    for l in info:
                        o = l['o']
                        base = o['y']
                        if not (y0 < base and y1 > base - o['h'] * .62):
                            continue
                        dx = None
                        for (g0, g1), (n0, n1) in zip(lacunas(o['txt'], o['gl']), lacunas(l['txt'], l['gl'])):
                            if o['x'] + g0 - 120 <= cx <= o['x'] + g1 + 120:
                                dx = (l['x'] + (n0 + n1) / 2) - (o['x'] + (g0 + g1) / 2)
                        fimo = o['x'] + visivel(o['txt'], o['gl'])[1]
                        if dx is None and k in FIM[self.nome] and fimo - 250 < cx < fimo + 1100:
                            dx = l['dfim']
                        if dx is not None:
                            self.mover(q, dx * a)
                            feitos.add(q['off'])
                            break
        return feitos

    def centrar_opcao(self, k, dw):
        """O rotulo k cresceu dw para a esquerda (borda direita fixa): a linha inteira volta ao centro."""
        for sid in {u[0] for u in self.usos(k)}:
            filhos = [p for t in self.f.sprites[sid]['tracks'] for p in t['places'] if p['chr']]
            if len(self.f.sprites[sid]['tracks']) == 1:      # rotulo num sprite so dele: a linha e o pai
                alvo = {i for i, c in enumerate(self.f.chars) if c == (7, sid)}
                pai = next(s for s, sp in self.anim if any(p['chr'] in alvo for t in sp['tracks'] for p in t['places']))
                filhos = [p for t in self.f.sprites[pai]['tracks'] for p in t['places'] if p['chr']]
            for p in filhos:
                self.mover(p, dw / 2.0)

    # -- prompts
    def prompts(self, dw):
        """dw: indice do texto -> aumento de largura. Centraliza cada prompt e separa os vizinhos."""
        f = self.f
        cont = {}     # sprite do prompt -> aumento
        for k, w in dw.items():
            for sid, sp, t, p in list(self.usos(k)):
                if sid == 'raiz' or str(sid).startswith('b'):
                    continue
                so_texto = len([1 for z in sp['tracks'] if any(q['chr'] for q in z['places'])]) == 1
                if so_texto:   # texto dentro de um sprite proprio: o grupo e o pai
                    alvo = {i for i, c in enumerate(f.chars) if c == (7, sid)}
                    for s2, sp2, in self.anim:
                        if any(q['chr'] in alvo for z in sp2['tracks'] for q in z['places']) and len(sp2['tracks']) <= 4 and s2 != 'raiz':
                            cont[s2] = w
                else:
                    cont[sid] = w
        caixa0 = {}
        for sid, w in cont.items():
            c = next(i for i, c in enumerate(f.chars) if c == (7, sid))
            caixa0[sid] = self.cx.chr(c)
            for t in f.sprites[sid]['tracks']:
                for p in t['places']:
                    if p['chr']:
                        self.mover(p, -w / 2.0)
        # linhas com dois ou mais prompts
        porchr = {i: c[1] for i, c in enumerate(f.chars) if c[0] == 7 and c[1] in cont}
        rel = []
        for sid, sp in self.anim:
            grupos = {}
            for t in sp['tracks']:
                for p in t['places']:
                    if p['chr'] in porchr:
                        grupos.setdefault(p['frame'], [])
            for quadro in sorted(grupos):
                itens = []
                for t in sp['tracks']:
                    p = ativo(t, quadro)
                    if p and p['chr'] in porchr:
                        itens.append(p)
                linhas_ = {}
                for p in itens:
                    y = f.mats[p['mx']][5]
                    ch = next((z for z in linhas_ if abs(z - y) < 260), y)
                    linhas_.setdefault(ch, []).append(p)
                for y, ps in linhas_.items():
                    if len(ps) < 2:
                        continue
                    cx = []
                    for p in ps:
                        m = f.mats[p['mx']]
                        s = m[0] / 65536.0
                        b0 = caixa0[porchr[p['chr']]]
                        w = cont[porchr[p['chr']]]
                        cx.append([b0[0] * s + m[4], b0[2] * s + m[4], (b0[0] - w / 2.0) * s + m[4], (b0[2] + w / 2.0) * s + m[4], p])
                    cx.sort(key=lambda z: z[0])
                    e0, d0 = cx[0][0], cx[-1][1]
                    vao0 = [cx[i + 1][0] - cx[i][1] for i in range(len(cx) - 1)]
                    larg = [z[3] - z[2] for z in cx]
                    vao = [max(380.0, min(v, 700.0)) if v > 0 else 380.0 for v in vao0]
                    tot = sum(larg) + sum(vao)
                    x = (e0 + d0) / 2.0 - tot / 2.0
                    for i, z in enumerate(cx):
                        if z[4]['off'] not in self.desl:
                            self.mover(z[4], x - z[2])
                        x += larg[i] + (vao[i] if i < len(vao) else 0)
                    rel.append((sid, quadro, y, round(e0 / 20), round(d0 / 20), round(tot / 20)))
        return rel

    def pecas_orbes(self, info):
        """HUD 171-173: 'Precisa de [n] (orbe) orbes / para melhorar o item.'"""
        sid, sp, _, p171 = next(self.usos(171))
        d1, d2, d3 = (info[k][0]['dw'] for k in (171, 172, 173))
        desloc = (d1 - d2) / 2.0
        alvo = {i: c for i, c in enumerate(self.f.chars)}
        for t in sp['tracks']:
            for p in t['places']:
                if not p['chr']:
                    continue
                if alvo[p['chr']] == (4, 173):
                    self.mover(p, -d3 / 2.0)
                elif alvo[p['chr']] == (4, 171):
                    self.mover(p, desloc - d1)
                else:
                    self.mover(p, desloc)

    def aplicar(self, trad, ajustes):
        """trad: {st: [linhas]}; ajustes: {st: escala}. Devolve o payload novo."""
        f, nome = self.f, self.nome
        binds = BINDS[nome]
        infos, dw = {}, {}
        for k, t in enumerate(f.texts):
            if k in binds or k in INTACTOS[nome]:
                continue
            orig = [l['txt'] for l in linhas(t['data'], self.fonte)]
            novas = trad.get(k, orig)
            esc = ajustes.get(k, 1.0)
            if novas == orig and esc == 1.0:
                continue
            self.dados[k], info = self.montar(k, novas, esc)
            infos[k] = info
            if k in PROMPTS[nome]:
                dw[k] = info[0]['dw']
            elif k in OPCOES[nome]:
                self.centrar_opcao(k, info[0]['dw'])
            elif k not in SOLTOS[nome]:
                self.acompanhar(k, info)
        self.linhas_prompt = self.prompts(dw)
        if nome == 'FLP_HUD':
            self.pecas_orbes(infos)
        for k, ls in binds.items():
            self.redirecionar(k, ls, ajustes.get(k, 1.0))
        self.infos = infos
        return self.payload()

    def redirecionar(self, k, ls, escala):
        t = self.f.texts[k]
        orig = linhas(t['data'], self.fonte)
        st0 = ler(t['data'])[0][0]
        h = int(round(orig[0]['h'] * escala))
        a, b = visivel(orig[0]['txt'], orig[0]['gl'])
        centro = 1440 - t['m'][4]
        runs = []
        for i, l in enumerate(ls):
            txt, y = l if isinstance(l, tuple) else (l, orig[0]['y'])
            gl = self.fonte.glifos(txt, h)
            w = sum(v for _, v in gl)
            x = orig[0]['x'] + b - w if k in DIREITA[self.nome] else int(round(centro - w / 2.0))
            st = {'x': x, 'y': y}
            if i == 0:
                st.update({z: st0[z] for z in ('font', 'cor') if z in st0}, h=h)
            runs.append((st, gl))
        if k in OPCOES[self.nome]:
            self.centrar_opcao(k, w - (b - a))
        dados = gravar(runs)
        novo = len(self.f.texts) + len(self.extra)
        self.extra.append((bytearray(self.f.d[t['off']:t['off'] + 0x24]), dados))
        for i, c in enumerate(self.f.chars):
            if c == (4, k):
                self.p0[i] = novo

    def payload(self):
        f = self.f
        d = bytearray(f.d)
        # colocacoes movidas: matriz nova (as originais podem ser compartilhadas)
        cache, novas = {}, bytearray()
        for off, (p, dx) in sorted(self.desl.items()):
            dx = int(round(dx))
            if not dx:
                continue
            ch = (p['mx'], dx)
            if ch not in cache:
                m = list(f.mats[p['mx']]) if p['mx'] else [65536, 0, 0, 65536, 0, 0]
                m[4] += dx
                cache[ch] = f.n[8] + len(cache)
                novas += struct.pack('<4i2h', *m)
            struct.pack_into('<H', d, off + 4, cache[ch])
        for i, novo in self.p0.items():
            struct.pack_into('<H', d, f.p0_off + 4 * i + 2, novo)
        # p3
        cab, dat = bytearray(), bytearray()
        for t, dados in zip(f.texts, self.dados):
            c = bytearray(f.d[t['off']:t['off'] + 0x24])
            struct.pack_into('<I', c, 0x14, len(dados))
            cab += c
            dat += dados + b'\0' * (-len(dados) & 3)
        for c, dados in self.extra:
            struct.pack_into('<I', c, 0x14, len(dados))
            cab += c
            dat += dados + b'\0' * (-len(dados) & 3)
        struct.pack_into('<I', d, 12 + 8 * 3, len(f.texts) + len(self.extra))
        fim_p3 = (f.p3_end + 3) & ~3
        # p8: matrizes novas no fim do array
        p8_fim = self._fim_p8()
        if f.n[8] + len(cache) > 0xffff:
            raise ValueError('matrizes demais')
        struct.pack_into('<H', d, 72, f.n[8] + len(cache))
        out = d[:f.p3_off] + cab + dat + d[fim_p3:p8_fim] + novas + d[p8_fim:]
        g = Flp(bytes(out))   # tem que ser lido inteiro de novo
        if g.end != len(out) or g.strings != f.strings or len(g.mats) != f.n[8] + len(cache):
            raise ValueError('FLP reconstruido nao confere')
        return bytes(out)

    def _fim_p8(self):
        f = self.f
        # do fim: strings, p9 (8 bytes cada), alinhados a 4
        p10 = f.end - f.n[10]
        return p10 - 8 * f.n[9]


def aplicar(payload, chunks, nome, mapa_tsv, ajustes=None):
    """mapa_tsv: {(st, run): texto} no formato dos TSVs (run impar = linha)."""
    lay = Layout(payload, chunks, nome)
    trad = {}
    for k, t in enumerate(lay.f.texts):
        ls = [l['txt'] for l in linhas(t['data'], lay.fonte)]
        for i in range(len(ls)):
            ls[i] = mapa_tsv.get((k, 2 * i + 1), ls[i])
        trad[k] = ls
    return lay.aplicar(trad, ajustes or {}), lay
