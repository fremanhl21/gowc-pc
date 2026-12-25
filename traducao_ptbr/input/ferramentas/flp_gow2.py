# -*- coding: utf-8 -*-
"""Leitor dos FLP do GoW 2 (FLP_HUDA / FLP_ShellA) e ajuste da altura da letra dos textos dinamicos.

Segue flp_parse2() do gow2.exe: os mesmos arrays do GoW 1, mas cada registro tem os ponteiros antes
das contagens. Todo texto de menu do GoW 2 e' um texto dinamico (p4) que mostra uma variavel; a letra tem
tamanho altura/1024 e a linha de base fica em altura*em, entao mudar a altura reduz o texto no mesmo lugar.
"""
import os
import struct

import flp_tela as T
import wad


def _lista_h(c):
    c.ptr()
    return {'part': c.u16(), 'n': c.u16()}


def _quadros_h(c):
    c.ptr()
    return {'depth': c.u16(), 'n': c.u16()}


def _bytes_h(c):
    c.ptr()
    return {'n': c.u32()}


def _acao_h(c):
    c.ptr()
    return {'frame': c.u16(), 'n': c.u16(), 'label': c.u16()}


def _acao_b(c, o):
    o['list'] = T._arr(c, o['n'], _bytes_h, T._d8d8_b)


def _clip_h(c):
    c.ptr()
    c.ptr()
    v = [c.u16() for _ in range(7)]
    return {'frames': v[0], 'depths': v[1], 'labels': v[2], 'v': v}


def _clip_b(c, o):
    o['tracks'] = T._arr(c, o['depths'], _quadros_h, T._dd34_b)
    o['actions'] = T._arr(c, o['labels'], _acao_h, _acao_b)


def _cond_h(c):
    c.ptr()
    return {'n': c.u32(), 'mask': c.u32(), 'flags': c.u16()}


def _botao_h(c):
    c.ptr()
    c.ptr()
    return {'n': c.u16()}


def _botao_b(c, o):
    c.al()
    o['sprite'] = _clip_h(c)
    _clip_b(c, o['sprite'])
    o['conds'] = T._arr(c, o['n'], _cond_h, T._d8d8_b)


def _texto_h(c):
    c.ptr()
    off = c.p
    m = struct.unpack_from('<4i2h', c.d, c.p)
    c.p += 20
    return {'off': off, 'm': m, 'n': c.u32()}


def _fonte_h(c):
    for _ in range(4):
        c.ptr()
    n = c.u32()
    c.u32()
    v = [c.u16() for _ in range(5)]
    return {'n': n, 'v': v, 'flags': v[4]}


def _fonte_b(c, o):
    if o['flags'] & 2:
        o['big'] = T._arr(c, o['n'], _lista_h, T._eddc_b)
    if o['flags'] & 4:
        o['small'] = T._arr(c, o['n'], _lista_h, T._eddc_b)
    c.al()
    o['adv'] = list(struct.unpack('<%dh' % o['n'], c.take(2 * o['n'])))
    c.al()
    k = 256 if o['flags'] & 1 else o['n']
    o['codes'] = list(struct.unpack('<%dH' % k, c.take(2 * k)))


class Flp2(T.Flp):
    def __init__(self, d):
        self.d = d
        c = T.Cur(d)
        c.u32()
        for _ in range(11):
            c.ptr()
        self.head = [c.u16() for _ in range(4)]
        n = [c.u32() for _ in range(7)] + [1]
        self.n8_off = c.p
        n += [c.u16() for _ in range(3)]
        self.n = n
        self.chars = T._arr(c, n[0], lambda c: (c.u16(), c.u16()), T._none)
        self.shapes = T._arr(c, n[1], _lista_h, T._eddc_b)
        self.fonts = T._arr(c, n[2], _fonte_h, _fonte_b)
        self.texts = T._arr(c, n[3], _texto_h, T._text_b)
        self.edits = T._arr(c, n[4], T._cb1c_h, T._none)
        self.buttons = T._arr(c, n[5], _botao_h, _botao_b)
        self.sprites = T._arr(c, n[6], _clip_h, _clip_b)
        c.al()
        self.root = _clip_h(c)
        _clip_b(c, self.root)

        def mx(c):
            v = struct.unpack_from('<4i2h', c.d, c.p)
            c.p += 20
            return v
        self.mats = T._arr(c, n[8], mx, T._none)
        self.mats_fim = c.p
        self.cxs = T._arr(c, n[9], lambda c: struct.unpack('<4h', c.take(8)), T._none)
        self.strings = T._bytes(c, n[10])
        self.end = c.p
        for i, s in enumerate(self.sprites):
            s['id'] = i
        self.root['id'] = 'root'

    def largura(self, texto, edit, altura=None):
        """Largura (unidades da tela 640x448) de uma linha no campo. [Botao] conta a largura do sprite."""
        import re
        f = self.font(edit['font'])
        esc = (altura or edit['height']) / 1024.0
        t = 0
        for m in re.finditer(r'\[(\*\d|[^\]]*)\]|(.)', texto):
            if m.group(2):
                g = f['codes'][ord(m.group(2))] if ord(m.group(2)) < 256 else 0xffff
                t += int(esc * f['adv'][g]) if g < f['n'] else 0
            elif not m.group(1).startswith('*'):
                t += int(esc * self.icones().get(m.group(1).lower(), 3 * f['adv'][f['codes'][48]]))
        return t / 20.0

    def icones(self):
        """[nome] -> largura do sprite com esse nome de instancia (raiz primeiro, depois na ordem dos personagens)."""
        if not hasattr(self, '_ic'):
            self._ic = {}
            for sp in [self.root] + [self.sprites[i] for k, i in self.chars if k == 7]:
                for t in sp['tracks']:
                    for pl in t['places']:
                        if pl['name'] != 0xffff and self.chars[pl['chr']][0] == 7:
                            self._ic.setdefault(self.s(pl['name']).lower(), self.sprites[self.chars[pl['chr']][1]]['v'][5])
        return self._ic


def _ops(flp, c):
    """ActionScript -> lista de (op, argumento), so' com o que interessa para achar os textos."""
    p, out = 0, []
    while p < len(c) and c[p]:
        o = c[p]
        if o in (0x8b, 0x8c):
            out.append((o, flp.s(struct.unpack_from('<H', c, p + 1)[0])))
            p += 3
        elif o in (0x81, 0x99, 0x9d):
            out.append((o, None))
            p += 3
        elif o == 0x83:
            out.append((o, None))
            p += 5
        elif o == 0x9f:
            out.append((o, None))
            p += 2
        elif o == 0x96:
            txt = c[p + 1] == 0
            out.append((o, flp.s(struct.unpack_from('<H', c, p + 2)[0]) if txt else None))
            p += 4 if txt else 6
        else:
            out.append((o, None))
            p += 1
    return out


def _filhos(flp, sp):
    """nome da instancia -> sprite (ou sprite do botao) colocado em `sp`."""
    r = {}
    for t in sp['tracks']:
        for pl in t['places']:
            if pl['chr'] and pl['name'] != 0xffff:
                kind, i = flp.chars[pl['chr']]
                if kind in (6, 7):
                    r.setdefault(flp.s(pl['name']).lower(), []).append(
                        flp.sprites[i] if kind == 7 else flp.buttons[i]['sprite'])
    return r


def _edits_de(flp, sp, var):
    r = set()
    for t in sp['tracks']:
        for pl in t['places']:
            if pl['chr'] and flp.chars[pl['chr']][0] == 5:
                i = flp.chars[pl['chr']][1]
                if (flp.s(flp.edits[i]['var']) or '').lower() == var.lower():
                    r.add(i)
    return r


def campos(flp):
    """indice do texto dinamico -> variaveis PS2_<id><linha> que ele pode mostrar."""
    import re
    ident = re.compile(r'(?:/:|_level0/:)?(PS2_\d{4}[a-z]?)$')
    r, glob = {}, {}
    for i, e in enumerate(flp.edits):
        m = ident.match(flp.s(e['var']) or '')
        if m:
            r.setdefault(i, set()).add(m.group(1))
    for sp in flp.sprites + [b['sprite'] for b in flp.buttons] + [flp.root]:
        for a in sp['actions']:
            for bl in a['list']:
                ops, alvo = _ops(flp, bl['code']), ''
                for k, (o, arg) in enumerate(ops):
                    if o == 0x8b:
                        alvo = arg or ''
                    if not (o == 0x96 and arg and k + 3 < len(ops) and ops[k + 1][0] == 0x96
                            and ops[k + 2][0] == 0x1c and ops[k + 3][0] == 0x1d):
                        continue
                    m = ident.match(ops[k + 1][1] or '')
                    if not m:
                        continue
                    cam, _, var = arg.rpartition(':')
                    if cam == '/' or (not cam and not alvo and sp is flp.root):
                        glob.setdefault(var.lower(), set()).add(m.group(1))
                        continue
                    cam = cam or alvo
                    lst = [flp.root] if cam.startswith('/') else [sp]
                    for parte in [x for x in cam.split('/') if x]:
                        lst = [f for s in lst for f in _filhos(flp, s).get(parte.lower(), [])]
                    for s in lst:
                        for i in _edits_de(flp, s, var):
                            r.setdefault(i, set()).add(m.group(1))
    for i, e in enumerate(flp.edits):
        v = (flp.s(e['var']) or '')
        for ident_ in glob.get(v.split(':')[-1].lower(), ()):
            r.setdefault(i, set()).add(ident_)
    return r


def ajustar(payload, tabela):
    """Reduz a letra dos textos dinamicos: `tabela` = {indice: altura nova}. A linha de base fica onde estava.

    A linha de base e' altura*em/1024 abaixo do topo do campo, entao a letra menor subiria. Cada colocacao do
    campo ganha uma matriz nova (no fim de p8; as antigas podem ser compartilhadas) descida dessa diferenca.
    """
    f = Flp2(payload)
    out = bytearray(payload)
    desce = {}
    for i, alt in tabela.items():
        e = f.edits[i]
        em = f.font(e['font'])['v'][1]
        if not 0 < alt < e['height']:
            raise ValueError('campo %d: altura %d nao reduz %d' % (i, alt, e['height']))
        struct.pack_into('<H', out, e['off'] + 6, alt)
        desce[i] = int(e['height'] * em / 1024) - int(alt * em / 1024)
    novas, indice = bytearray(), {}
    for sp in f.sprites + [b['sprite'] for b in f.buttons] + [f.root]:
        for t in sp['tracks']:
            for pl in t['places']:
                kind, i = f.chars[pl['chr']] if pl['chr'] else (0, 0)
                if kind != 5 or i not in desce:
                    continue
                k = (pl['mx'], desce[i])
                if k not in indice:
                    a, b, c, d, x, y = f.mats[pl['mx']] if pl['mx'] else (65536, 0, 0, 65536, 0, 0)
                    indice[k] = f.n[8] + len(novas) // 20
                    novas += struct.pack('<4i2h', a, b, c, d, x + round(c * desce[i] / 65536),
                                         y + round(d * desce[i] / 65536))
                struct.pack_into('<H', out, pl['off'] + 4, indice[k])
    total = f.n[8] + len(novas) // 20
    assert total <= 0xffff
    struct.pack_into('<H', out, f.n8_off, total)
    out[f.mats_fim:f.mats_fim] = novas
    return bytes(out)


def texto_fixo(payload, original, novo):
    """Troca um texto fixo (p3) de uma linha pelo novo, no mesmo tamanho, mantendo a borda direita."""
    f = Flp2(payload)
    out, feitos = bytearray(payload), 0
    novo = novo.ljust(len(original))
    for t in f.texts:
        d = t['data']                          # estilo: flags, fonte, altura, cor, [x], [y]; depois n, (glifo, avanco)*
        p = 1 + (4 if d[0] & 8 else 0) + (4 if d[0] & 4 else 0)
        px = p
        p += (2 if d[0] & 2 else 0) + (2 if d[0] & 1 else 0)
        ft = f.fonts[0]
        if d[p] != len(original) or not d[0] & 2:
            continue
        g = [struct.unpack_from('<Hh', d, p + 1 + 4 * k) for k in range(d[p])]
        if [x[0] for x in g] != [ft['codes'][ord(c)] for c in original]:
            continue
        alt = struct.unpack_from('<H', d, 3)[0]
        ng = [(ft['codes'][ord(c)], round(ft['adv'][ft['codes'][ord(c)]] * alt / 1024)) for c in novo]
        base = t['off'] + 24                   # inicio do cabecalho; os dados sao achados pelo conteudo
        at = payload.index(d, base)
        fim = sum(a for c, (_, a) in zip(novo, ng) if novo.rstrip() and c) - ng[-1][1] * (len(novo) - len(novo.rstrip()))
        x = struct.unpack_from('<h', d, px)[0] + sum(a for _, a in g) - fim
        struct.pack_into('<h', out, at + px, x)
        for k, (gl, a) in enumerate(ng):
            struct.pack_into('<Hh', out, at + p + 1 + 4 * k, gl, a)
        feitos += 1
    return bytes(out), feitos


def load_ajustes(path, nome):
    """gow2_flp_ajustes.tsv -> [(indices, altura ou None, limite ou None)] do FLP pedido."""
    r = []
    with open(path, encoding='utf-8') as fh:
        for ln in fh.read().splitlines()[1:]:
            flp, campos_, alt, lim = ln.split('\t')[:4]
            if flp != nome:
                continue
            ids = []
            for p in campos_.split(','):
                a, _, b = p.partition('-')
                ids += range(int(a), int(b or a) + 1)
            r.append((ids, None if alt == '-' else int(alt), None if lim == '-' else int(lim)))
    return r


def linha_msg(msgs, var):
    """PS2_<id><letra> -> a linha da mensagem (sem letra: a primeira)."""
    ls = msgs.get(int(var[4:8]), [''])
    k = ord(var[8]) - 97 if len(var) > 8 else 0
    return ls[k] if k < len(ls) else ''


def abrir(dados, nome):
    ch = wad.parse_wad(dados, 2)
    return Flp2(ch[wad.find_chunk_index(ch, nome)].payload)
