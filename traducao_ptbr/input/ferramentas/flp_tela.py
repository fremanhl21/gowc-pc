# -*- coding: utf-8 -*-
"""Leitor completo dos FLP do GoW 1 (FLP_HUD / FLP_Shell) para medir textos na tela.

Segue flp_parse() do gow1.exe: arrays em sequencia (p0 personagens, p1 shapes, p2 fontes, p3 textos
estaticos, p4 textos dinamicos, p5 botoes, p6 sprites, p7 raiz, p8 matrizes, p9 cores, p10 strings).
Unidade: twips (20 por pixel da tela 640x448 do PS2).
"""
import os
import struct

import wad

KINDS = {1: 'shape', 3: 'font', 4: 'text', 5: 'edit', 6: 'button', 7: 'sprite'}


class Cur:
    def __init__(self, d):
        self.d, self.p = d, 0

    def al(self):
        self.p = (self.p + 3) & ~3

    def u16(self):
        v = struct.unpack_from('<H', self.d, self.p)[0]
        self.p += 2
        return v

    def u32(self):
        v = struct.unpack_from('<I', self.d, self.p)[0]
        self.p += 4
        return v

    def ptr(self):
        self.al()
        self.p += 4

    def take(self, n):
        v = self.d[self.p:self.p + n]
        self.p += n
        return v


def _arr(c, n, head, body):
    c.al()
    items = [head(c) for _ in range(n)]
    for it in items:
        body(c, it)
    return items


def _bytes(c, n):
    c.al()
    return c.take(n)


def _none(c, it):
    pass


def _eddc_h(c):
    a, n = c.u16(), c.u16()
    c.ptr()
    return {'part': a, 'n': n}


def _eddc_b(c, o):
    o['mats'] = _arr(c, o['n'], lambda c: (c.u32(), c.u32()), _none)


def _dd34_h(c):
    d, n = c.u16(), c.u16()
    c.ptr()
    return {'depth': d, 'n': n}


def _dd34_b(c, o):
    def h(c):
        off = c.p
        f, ch, mx, cx, nm = struct.unpack_from('<5H', c.d, c.p)
        c.p += 10
        return {'off': off, 'frame': f, 'chr': ch, 'mx': mx, 'cx': cx, 'name': nm}
    o['places'] = _arr(c, o['n'], h, _none)


def _d8d8_h(c):
    n = c.u32()
    c.ptr()
    return {'n': n}


def _d8d8_b(c, o):
    c.al()
    o['off'] = c.p
    o['code'] = c.take(o['n'])


def _da90_h(c):
    f, n = c.u16(), c.u16()
    c.ptr()
    lab = c.u16()
    c.p += 2 if (c.p & 3) else 0
    return {'frame': f, 'n': n, 'label': lab}


def _da90_b(c, o):
    o['list'] = _arr(c, o['n'], _d8d8_h, _d8d8_b)


def _dfa4_h(c):
    v = [c.u16() for _ in range(7)]
    c.ptr()
    c.ptr()
    return {'frames': v[0], 'depths': v[1], 'labels': v[2], 'v': v}


def _dfa4_b(c, o):
    o['tracks'] = _arr(c, o['depths'], _dd34_h, _dd34_b)
    o['actions'] = _arr(c, o['labels'], _da90_h, _da90_b)


def _d5e4_h(c):
    n = c.u32()
    c.ptr()
    m = c.u32()
    f = c.u16()
    c.p += 2
    return {'n': n, 'mask': m, 'flags': f}


def _e4f8_h(c):
    c.ptr()
    c.ptr()
    n = c.u16()
    c.p += 2
    return {'n': n}


def _e4f8_b(c, o):
    c.al()
    s = _dfa4_h(c)
    _dfa4_b(c, s)
    o['sprite'] = s
    o['conds'] = _arr(c, o['n'], _d5e4_h, _d8d8_b)


def _e750_h(c):
    off = c.p
    m = struct.unpack_from('<4i2h', c.d, c.p)
    c.p += 20
    n = c.u32()
    c.ptr()
    c.p += 8
    return {'off': off, 'm': m, 'n': n}


def _f034_h(c):
    n = c.u32()
    v = [c.u16() for _ in range(5)]
    for _ in range(4):
        c.ptr()
    c.u32()
    return {'n': n, 'v': v, 'flags': v[4]}


def _f034_b(c, o):
    if o['flags'] & 2:
        o['big'] = _arr(c, o['n'], _eddc_h, _eddc_b)
    if o['flags'] & 4:
        o['small'] = _arr(c, o['n'], _eddc_h, _eddc_b)
    c.al()
    o['adv'] = list(struct.unpack('<%dH' % o['n'], c.take(2 * o['n'])))
    c.al()
    k = 256 if o['flags'] & 1 else o['n']
    o['codes'] = list(struct.unpack('<%dH' % k, c.take(2 * k)))


def _cb1c_h(c):
    off = c.p
    b = c.take(0x20)
    g = lambda o: struct.unpack_from('<h', b, o)[0]
    return {'off': off, 'var': g(0) & 0xffff, 'text': g(2) & 0xffff, 'font': g(4), 'height': g(6),
            'x0': g(0xe), 'x1': g(0x12), 'x2': g(0x16), 'raw16': [g(k) for k in range(0xe, 0x1e, 2)],
            'width': g(0x1a), 'align': b[0x1e], 'max': g(0xc)}


def _text_b(c, o):
    c.al()
    o['data'] = c.take(o['n'])


class Flp:
    def __init__(self, d):
        self.d = d
        c = Cur(d)
        c.u32()
        self.head = [c.u16() for _ in range(4)]
        n = [0] * 11
        for i in range(7):
            n[i] = c.u32()
            c.ptr()
        c.ptr()   # p7
        for i in (8, 9, 10):
            n[i] = c.u16()
            c.ptr()
        self.n = n
        c.al()
        self.p0_off = c.p
        self.chars = _arr(c, n[0], lambda c: (c.u16(), c.u16()), _none)
        self.shapes = _arr(c, n[1], _eddc_h, _eddc_b)
        self.fonts = _arr(c, n[2], _f034_h, _f034_b)
        c.al()
        self.p3_off = c.p
        self.texts = _arr(c, n[3], _e750_h, _text_b)
        self.p3_end = c.p
        self.edits = _arr(c, n[4], _cb1c_h, _none)
        self.buttons = _arr(c, n[5], _e4f8_h, _e4f8_b)
        self.sprites = _arr(c, n[6], _dfa4_h, _dfa4_b)
        c.al()
        self.root = _dfa4_h(c)
        _dfa4_b(c, self.root)

        def mx(c):
            v = struct.unpack_from('<4i2h', c.d, c.p)
            c.p += 20
            return v
        self.mats = _arr(c, n[8], mx, _none)
        self.cxs = _arr(c, n[9], lambda c: [struct.unpack('<h', c.take(2))[0] for _ in range(4)], _none)
        self.strings = _bytes(c, n[10])
        self.end = c.p

    def s(self, off):
        if off == 0xffff:
            return None
        return self.strings[off:self.strings.index(b'\0', off)].decode('latin1')

    def font(self, chr_):
        return self.fonts[self.chars[chr_][1]]


IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mat(rec):
    a, b, c, d, x, y = rec
    return (a / 65536.0, b / 65536.0, c / 65536.0, d / 65536.0, float(x), float(y))


def mul(m, r):
    """r aplicado dentro de m (place_matrix)."""
    a, b, c, d, x, y = r
    A, B, C, D, X, Y = m
    return (A * a + C * b, B * a + D * b, A * c + C * d, B * c + D * d,
            A * x + C * y + X, B * x + D * y + Y)


def walk(flp, visit, sprite=None, m=IDENT, path=(), depth=0):
    """visit(tipo, indice, matriz, caminho) para cada colocacao de personagem alcancavel da raiz."""
    sp = sprite or flp.root
    if depth > 14:
        return
    for t in sp['tracks']:
        last = None
        for pl in t['places']:
            if not pl['chr']:
                last = None
                continue
            r = mat(flp.mats[pl['mx']]) if pl['mx'] else IDENT
            mm = mul(m, r)
            kind, idx = flp.chars[pl['chr']]
            nm = flp.s(pl['name'])
            node = (sp.get('id', 'root'), t['depth'], pl['frame'], nm, pl['chr'])
            key = (pl['chr'], pl['mx'], pl['name'])
            if key == last and kind == 7:
                continue
            last = key
            visit(kind, idx, mm, path + (node,), pl)
            if kind == 7:
                sub = flp.sprites[idx]
                walk(flp, visit, sub, mm, path + (node,), depth + 1)
            elif kind == 6:
                walk(flp, visit, flp.buttons[idx]['sprite'], mm, path + (node,), depth + 1)


def load(path, name):
    with open(path, 'rb') as f:
        ch = wad.parse_wad(f.read(), 1)
    f = Flp(ch[wad.find_chunk_index(ch, name)].payload)
    for i, s in enumerate(f.sprites):
        s['id'] = i
    f.root['id'] = 'root'
    return f, ch


if __name__ == '__main__':
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for rel, nm in (('gow1/wad/r_shell.wad_ps3', 'FLP_Shell'), ('gow1/wad/r_perm.wad_ps3', 'FLP_HUD')):
        f, _ = load(os.path.join(base, 'originais', rel), nm)
        print(nm, 'bytes', len(f.d), 'lidos', f.end, 'n', f.n)
