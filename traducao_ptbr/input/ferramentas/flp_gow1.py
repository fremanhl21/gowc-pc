# -*- coding: utf-8 -*-
"""Parser e rebuilder byte-a-byte de StaticTexts (DefineText) e ActionScript (PowerUp)
para FLP_Shell e FLP_HUD do God of War 1."""
import os
import struct
import sys
import wad
import fontes_gow1


def parse_define_text(raw, g2c):
    """Parseia um bloco SWF DefineText em lista de runs:
    cada run e dict(flags, font_id, height, rgba, x, y, glyphs=[(g, adv)...], text=str)."""
    pos = 0
    n = len(raw)
    runs = []
    cur_style = {
        'flags': 0, 'font_id': 0, 'height': 480,
        'rgba': b'\xff\xff\xff\xff', 'x': None, 'y': None,
    }
    while pos < n:
        b = raw[pos]
        if b == 0:
            # Registro terminador (raro dentro do hdr_len)
            runs.append({'kind': 'end', 'raw': raw[pos:]})
            break
        if b & 0x80:
            st = {
                'kind': 'style',
                'flags': b,
                'font_id': None, 'height': None,
                'rgba': None, 'x': None, 'y': None,
            }
            pos += 1
            if b & 0x08:
                st['font_id'], st['height'] = struct.unpack_from('<HH', raw, pos)
                pos += 4
                cur_style['font_id'] = st['font_id']
                cur_style['height'] = st['height']
            if b & 0x04:
                st['rgba'] = raw[pos:pos + 4]
                pos += 4
                cur_style['rgba'] = st['rgba']
            if b & 0x02:
                st['y'] = struct.unpack_from('<h', raw, pos)[0]
                pos += 2
                cur_style['y'] = st['y']
            if b & 0x01:
                st['x'] = struct.unpack_from('<h', raw, pos)[0]
                pos += 2
                cur_style['x'] = st['x']
            runs.append(st)
        else:
            cnt = b
            pos += 1
            glyphs = []
            chars = []
            for _ in range(cnt):
                g, adv = struct.unpack_from('<HH', raw, pos)
                pos += 4
                glyphs.append((g, adv))
                chars.append(g2c.get(g, '?'))
            runs.append({
                'kind': 'glyphs',
                'glyphs': glyphs,
                'text': ''.join(chars),
                'height': cur_style['height'],
            })
    return runs


def serialize_define_text(runs):
    out = bytearray()
    for r in runs:
        if r['kind'] == 'end':
            out.extend(r['raw'])
        elif r['kind'] == 'style':
            b = r['flags']
            out.append(b)
            if b & 0x08:
                out.extend(struct.pack('<HH', r['font_id'], r['height']))
            if b & 0x04:
                out.extend(r['rgba'])
            if b & 0x02:
                out.extend(struct.pack('<h', r['y']))
            if b & 0x01:
                out.extend(struct.pack('<h', r['x']))
        elif r['kind'] == 'glyphs':
            gs = r['glyphs']
            if len(gs) > 127:
                raise ValueError(f'Run de glifos excede 127 chars: {len(gs)}')
            out.append(len(gs))
            for g, adv in gs:
                out.extend(struct.pack('<HH', g, adv))
    return bytes(out)


def parse_static_texts(flp_payload, is_shell=False):
    """Extrai todos os StaticTexts de FLP_Shell (113) ou FLP_HUD (199)."""
    fi = fontes_gow1.parse_gow1_flp_font(flp_payload, is_shell=is_shell)
    g2c = {g: chr(c) for c, g in enumerate(fi['tbl']) if g != 0xFFFF}
    n_st = struct.unpack_from('<I', flp_payload, 36)[0]
    hdr_off = fi['tbl_end']
    data_off = hdr_off + n_st * 0x24
    pos = data_off
    items = []
    for k in range(n_st):
        hdr = bytearray(flp_payload[hdr_off + k * 0x24:hdr_off + (k + 1) * 0x24])
        hdr_len = struct.unpack_from('<I', hdr, 0x14)[0]
        raw = flp_payload[pos:pos + hdr_len]
        step = (hdr_len + 3) & ~3
        pad = flp_payload[pos + hdr_len:pos + step]
        runs = parse_define_text(raw, g2c)
        items.append({
            'index': k,
            'hdr': hdr,
            'hdr_len': hdr_len,
            'raw': raw,
            'pad': pad,
            'runs': runs,
        })
        pos += step
    return {
        'hdr_off': hdr_off,
        'data_off': data_off,
        'end_off': pos,
        'n_st': n_st,
        'items': items,
        'font_info': fi,
    }


def rebuild_static_texts(flp_payload, st_data, translations_map):
    """Reconstroi o bloco de StaticTexts aplicando translations_map[(st_idx, run_idx)] = new_text.
    Preserva exatamente headers, estilos e alinhamento de 4 bytes.
    """
    fi = st_data['font_info']
    tbl = fi['tbl']
    advs = fi['advances']

    hdrs_out = bytearray()
    data_out = bytearray()

    for item in st_data['items']:
        k = item['index']
        hdr = bytearray(item['hdr'])
        runs = item['runs']
        modified = False
        new_runs = []
        for ri, r in enumerate(runs):
            if r['kind'] == 'glyphs' and (k, ri) in translations_map:
                new_txt = translations_map[(k, ri)]
                if new_txt != r['text']:
                    modified = True
                    h = r['height']
                    old_w = sum(a for _, a in r['glyphs'])
                    new_gs = []
                    for ch in new_txt:
                        cp = ord(ch)
                        if cp >= 256 or tbl[cp] == 0xFFFF:
                            raise ValueError(f'ST[{k}][{ri}]: char {ch!r} (U+{cp:04X}) nao existe na fonte!')
                        g = tbl[cp]
                        a = int(round(advs[g] * h / 1024.0))
                        new_gs.append((g, a))
                    new_w = sum(a for _, a in new_gs)
                    # Se o run anterior for um style com xOffset negativo (texto centralizado),
                    # re-centraliza suavemente ajustando x pelo meio da diferenca de largura!
                    if new_runs and new_runs[-1]['kind'] == 'style' and new_runs[-1]['x'] is not None:
                        prev_x = new_runs[-1]['x']
                        if prev_x < -100:
                            dx = (new_w - old_w) // 2
                            nx = max(-32768, min(32767, prev_x - dx))
                            new_runs[-1] = dict(new_runs[-1], x=nx)
                    new_runs.append(dict(r, glyphs=new_gs, text=new_txt))
                    continue
            new_runs.append(r)

        if modified:
            raw_new = serialize_define_text(new_runs)
            struct.pack_into('<I', hdr, 0x14, len(raw_new))
            pad_len = ((len(raw_new) + 3) & ~3) - len(raw_new)
            hdrs_out.extend(hdr)
            data_out.extend(raw_new)
            data_out.extend(b'\x00' * pad_len)
        else:
            hdrs_out.extend(hdr)
            data_out.extend(item['raw'])
            data_out.extend(item['pad'])

    return flp_payload[:st_data['hdr_off']] + bytes(hdrs_out) + bytes(data_out) + flp_payload[st_data['end_off']:]


def parse_hud_powerup_actions(flp_payload):
    """Localiza e parseia os 14 blocos ActionScript de PowerUp_TextBox1..7 em FLP_HUD."""
    marker = b'_level0/:PowerUp_TextBox1\x00'
    first_i = flp_payload.find(marker)
    if first_i == -1:
        raise ValueError('PowerUp_TextBox1 nao encontrado em FLP_HUD')
    # Inicio do 1o bloco (8 bytes antes do opcode 0x96: u32 blen, u32 bptr)
    first_hdr = first_i - 4 - 8
    pos = first_hdr
    blocks = []
    for bidx in range(14):
        blen, bptr = struct.unpack_from('<II', flp_payload, pos)
        bstart = pos + 8
        code = flp_payload[bstart:bstart + blen]
        step = (blen + 3) & ~3
        pad = flp_payload[bstart + blen:bstart + step]
        # Parsear pares Push(var) + Push(val) + SetVariable(0x1d)
        assigns = []
        p = 0
        while p < len(code):
            op = code[p]
            if op == 0x00:
                break
            if op == 0x96:
                l1 = struct.unpack_from('<H', code, p + 1)[0]
                v1 = code[p + 4:p + 3 + l1 - 1].decode('latin-1')
                p2 = p + 3 + l1
                if p2 < len(code) and code[p2] == 0x96:
                    l2 = struct.unpack_from('<H', code, p2 + 1)[0]
                    v2 = code[p2 + 4:p2 + 3 + l2 - 1].decode('latin-1')
                    p3 = p2 + 3 + l2
                    if p3 < len(code) and code[p3] == 0x1D:
                        assigns.append((v1, v2))
                        p = p3 + 1
                        continue
                raise ValueError(f'ActionScript inesperado no bloco {bidx} @ {p}')
            else:
                raise ValueError(f'Opcode inesperado 0x{op:02x} no bloco {bidx} @ {p}')
        blocks.append({
            'bidx': bidx,
            'bptr': bptr,
            'code': code,
            'pad': pad,
            'assigns': assigns,
        })
        pos = bstart + step
    return {'start_off': first_hdr, 'end_off': pos, 'blocks': blocks}


def rebuild_hud_powerup_actions(flp_payload, act_data, translations_map):
    """Reconstroi os 14 blocos ActionScript aplicando translations_map[(bidx, aidx)] = new_val (gravado em latin-1: o GoW 1 le um byte por letra)."""
    out = bytearray()
    for blk in act_data['blocks']:
        bidx = blk['bidx']
        code = bytearray()
        modified = False
        for aidx, (var_s, val_s) in enumerate(blk['assigns']):
            new_val = translations_map.get((bidx, aidx), val_s)
            if new_val != val_s:
                modified = True
            vb = var_s.encode('latin-1') + b'\x00'
            valb = new_val.encode('latin-1') + b'\x00'
            code.extend(b'\x96' + struct.pack('<H', len(vb) + 1) + b'\x00' + vb)
            code.extend(b'\x96' + struct.pack('<H', len(valb) + 1) + b'\x00' + valb)
            code.append(0x1D)
        code.append(0x00)
        if modified:
            blen = len(code)
            pad_len = ((blen + 3) & ~3) - blen
            out.extend(struct.pack('<II', blen, blk['bptr']))
            out.extend(code)
            out.extend(b'\x00' * pad_len)
        else:
            out.extend(struct.pack('<II', len(blk['code']), blk['bptr']))
            out.extend(blk['code'])
            out.extend(blk['pad'])
    return flp_payload[:act_data['start_off']] + bytes(out) + flp_payload[act_data['end_off']:]


def traduzir_vibracao(flp_payload, var):
    """Valor On/Off da linha Vibracao, gravado pelo ActionScript: Push(var) Push("On") SetVariable.

    O gow1.exe confere offsets fixos nesse codigo, entao o tamanho nao pode mudar: os dois Push viram um so
    (o interpretador aceita varios valores por Push) e a sobra vira 0x01, instrucao que ele ignora."""
    v = b'\x00_level0/:' + var + b'\x00'
    p1 = b'\x96' + struct.pack('<H', len(v)) + v
    out, total = flp_payload, 0
    for en, pt in ((b'On', b'Sim'), (b'Off', 'N\xe3o'.encode('latin-1'))):
        velho = p1 + b'\x96' + struct.pack('<H', len(en) + 2) + b'\x00' + en + b'\x00\x1d'
        valor = b'\x00' + pt + b'\x00'
        novo = b'\x96' + struct.pack('<H', len(v) + len(valor)) + v + valor + b'\x1d'
        novo += b'\x01' * (len(velho) - len(novo))
        assert len(novo) == len(velho)
        total += out.count(velho)
        out = out.replace(velho, novo)
    if not total:
        raise ValueError('valores de Vibracao nao encontrados')
    return out, total


def test_roundtrip():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for rel, flp_nm, is_shell in [
        ('gow1/wad/r_shell.wad_ps3', 'FLP_Shell', True),
        ('gow1/wad/r_perm.wad_ps3', 'FLP_HUD', False),
    ]:
        with open(os.path.join(base, 'originais', rel.replace('/', os.sep)), 'rb') as f:
            chunks = wad.parse_wad(f.read(), 1)
        flp = chunks[wad.find_chunk_index(chunks, flp_nm)].payload
        st = parse_static_texts(flp, is_shell=is_shell)
        # Testar serializacao de cada DefineText individualmente
        for it in st['items']:
            re_raw = serialize_define_text(it['runs'])
            if re_raw != it['raw']:
                raise AssertionError(f'{flp_nm} ST[{it["index"]}] round-trip falhou!')
        re_flp = rebuild_static_texts(flp, st, {})
        assert re_flp == flp, f'{flp_nm} StaticText rebuild round-trip falhou!'
        n_runs = sum(1 for it in st['items'] for r in it['runs'] if r['kind'] == 'glyphs')
        print(f'OK {flp_nm}: {st["n_st"]} StaticTexts ({n_runs} runs) round-trip 100% identico!')
        if not is_shell:
            act = parse_hud_powerup_actions(flp)
            re_flp2 = rebuild_hud_powerup_actions(flp, act, {})
            assert re_flp2 == flp, 'FLP_HUD ActionScript round-trip falhou!'
            n_nonempty = sum(1 for b in act['blocks'] for _, v in b['assigns'] if v)
            print(f'OK FLP_HUD ActionScript: {len(act["blocks"])} blocos ({n_nonempty} strings nao-vazias) round-trip 100% identico!')


if __name__ == '__main__':
    if '--test' in sys.argv:
        test_roundtrip()
