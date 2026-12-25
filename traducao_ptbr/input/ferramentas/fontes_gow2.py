# -*- coding: utf-8 -*-
"""Patch da fonte nativa PT-BR (GodOfWarEurope) para God of War 2.

GoW 2 ja possui 20 dos 24 acentos do portugues (Á À Â Ç É Ê Í Ó Ô Ú á à â ç é ê í ó ô ú).
Este modulo reaproveita 4 slots nao usados em PT-BR (Ä Ö ä ö) para compor Ã Õ ã õ
usando o til nativo de Ñ/ñ na propria textura A8R8G8B8 e remapeia char_to_glyph[256]
em FLP_HUDA e FLP_ShellA sem alterar contagem de glifos ou tamanhos de structs.
"""
import os
import struct
import gtf
import wad

# Coordenadas (x0, y0, x1, y1) na textura 512x512 (r_perma) e split_y do diacritico
GLYPH_BOXES_512 = {
    'Ä': (57, 61, 105, 109, 10),    # -> Ã (0xC3, glyph 90)
    'Ö': (373, 3, 423, 51, 10),     # -> Õ (0xD5, glyph 104)
    'ä': (409, 221, 447, 259, 8),   # -> ã (0xE3, glyph 113)
    'ö': (187, 221, 227, 259, 8),   # -> õ (0xF5, glyph 127)
    'Ñ': (425, 115, 471, 161, 8),   # fonte do til maiusculo
    'ñ': (299, 169, 337, 209, 9),   # fonte do til minusculo
}

# Coordenadas (x0, y0, x1, y1, split_y) na textura 256x256 (r_shella)
GLYPH_BOXES_256 = {
    'Ä': (28, 30, 52, 54, 5),
    'Ö': (186, 1, 211, 25, 5),
    'ä': (204, 110, 223, 129, 4),
    'ö': (93, 110, 113, 129, 4),
    'Ñ': (212, 57, 235, 80, 4),
    'ñ': (149, 84, 168, 104, 5),
}

# Remapeamento em char_to_glyph[256]: novo_codepoint -> glyph_index (reaproveitado de Ä Ö ä ö)
REMAP_GOW2 = {
    0xC3: 90,   # Ã -> slot de Ä
    0xD5: 104,  # Õ -> slot de Ö
    0xE3: 113,  # ã -> slot de ä
    0xF5: 127,  # õ -> slot de ö
}

# Offsets exatos da tabela char_to_glyph[256] dentro dos chunks FLP originais
FLP_TBL_OFFSETS = {
    'FLP_HUDA': 0x3350,
    'FLP_ShellA': 0x12F4,
}


def _extract_tilde_bbox(rgba, w, box):
    """Extrai a sub-imagem RGBA (tw, th, pixels) do til recortado no topo da caixa de Ñ/ñ."""
    x0, y0, x1, y1, split_y = box
    min_x, max_x = x1, x0
    min_y, max_y = y0 + split_y, y0
    for y in range(y0, y0 + split_y):
        for x in range(x0, x1):
            a = rgba[(y * w + x) * 4 + 3]
            if a > 25:
                if x < min_x: min_x = x
                if x > max_x: max_x = x
                if y < min_y: min_y = y
                if y > max_y: max_y = y
    if min_x > max_x or min_y > max_y:
        raise ValueError(f'Til nao encontrado na caixa {box}')
    tw = max_x - min_x + 1
    th = max_y - min_y + 1
    buf = bytearray(tw * th * 4)
    for dy in range(th):
        for dx in range(tw):
            si = ((min_y + dy) * w + (min_x + dx)) * 4
            di = (dy * tw + dx) * 4
            buf[di:di + 4] = rgba[si:si + 4]
    return tw, th, buf


def _letter_center_x(rgba, w, box):
    """Calcula o centro horizontal da letra base (abaixo de split_y) dentro da caixa."""
    x0, y0, x1, y1, split_y = box
    min_x, max_x = x1, x0
    for y in range(y0 + split_y, y1):
        for x in range(x0, x1):
            if rgba[(y * w + x) * 4 + 3] > 30:
                if x < min_x: min_x = x
                if x > max_x: max_x = x
    if min_x > max_x:
        return (x0 + x1) // 2
    return (min_x + max_x + 1) // 2


def patch_font_rgba(rgba, w, h):
    """Compoe Ã Õ ã õ sobre as caixas de Ä Ö ä ö na textura RGBA (512x512 ou 256x256)."""
    boxes = GLYPH_BOXES_512 if w == 512 else GLYPH_BOXES_256
    out = bytearray(rgba)

    tilde_upper = _extract_tilde_bbox(rgba, w, boxes['Ñ'])
    tilde_lower = _extract_tilde_bbox(rgba, w, boxes['ñ'])

    targets = [
        ('Ä', tilde_upper),
        ('Ö', tilde_upper),
        ('ä', tilde_lower),
        ('ö', tilde_lower),
    ]
    for src_key, (tw, th, tbuf) in targets:
        x0, y0, x1, y1, split_y = boxes[src_key]
        # 1. Limpar os dois pontos do trema (faixa superior y0 .. y0 + split_y)
        for y in range(y0, y0 + split_y):
            for x in range(x0, x1):
                i = (y * w + x) * 4
                out[i:i + 4] = b'\x00\x00\x00\x00'
        # 2. Centralizar o til acima da letra base
        cx = _letter_center_x(out, w, boxes[src_key])
        dst_x0 = cx - tw // 2
        # Alinhar base do til logo acima da faixa do trema (com 1px de respiro na 512x512)
        gap = 1 if w == 512 else 0
        dst_y0 = max(y0, y0 + split_y - th - gap)
        for dy in range(th):
            ty = dst_y0 + dy
            if ty < y0 or ty >= y1:
                continue
            for dx in range(tw):
                tx = dst_x0 + dx
                if tx < x0 or tx >= x1:
                    continue
                si = (dy * tw + dx) * 4
                sa = tbuf[si + 3]
                if sa > 0:
                    di = (ty * w + tx) * 4
                    # Alpha-over simples (area de destino ja esta limpa)
                    da = out[di + 3]
                    if sa >= da:
                        out[di:di + 4] = tbuf[si:si + 4]
    return out


def patch_flp_charmap(flp_payload, flp_name):
    """Atualiza char_to_glyph[256] no FLP do GoW 2 para mapear Ã Õ ã õ."""
    tbl_off = FLP_TBL_OFFSETS[flp_name]
    out = bytearray(flp_payload)
    # Sanity check: 'A' (0x41) deve estar mapeado como glyph 30
    gA = struct.unpack_from('<H', out, tbl_off + 0x41 * 2)[0]
    if gA != 30:
        raise ValueError(f'{flp_name}: char_to_glyph["A"]={gA} != 30 @ 0x{tbl_off:x}')
    for cp, glyph_idx in REMAP_GOW2.items():
        struct.pack_into('<H', out, tbl_off + cp * 2, glyph_idx)
    return bytes(out)


def patch_gow2_wad_chunks(chunks, is_shell=False):
    """Aplica o patch da fonte PT-BR nos chunks de r_perma.wad_ps3 ou r_shella.wad_ps3."""
    tex_name = '~00fgodofwareurope~pal_' if is_shell else '~01fgodofwareurope~pal_'
    flp_name = 'FLP_ShellA' if is_shell else 'FLP_HUDA'

    t_idx = wad.find_chunk_index(chunks, tex_name)
    info = gtf.decode_gtf_chunk(chunks[t_idx].payload)
    new_rgba = patch_font_rgba(info['rgba'], info['w'], info['h'])
    chunks[t_idx].set_payload(gtf.encode_gtf_chunk(info, new_rgba))

    f_idx = wad.find_chunk_index(chunks, flp_name)
    chunks[f_idx].set_payload(patch_flp_charmap(chunks[f_idx].payload, flp_name))
    return info['w'], info['h'], new_rgba


def render_preview(rgba512, out_png):
    """Gera preview PNG com zoom 2x dos 4 glifos compostos (Ã Õ ã õ) + Ñ ñ + A O a o."""
    w = 512
    items = [
        ('Ã', GLYPH_BOXES_512['Ä']),
        ('Õ', GLYPH_BOXES_512['Ö']),
        ('ã', GLYPH_BOXES_512['ä']),
        ('õ', GLYPH_BOXES_512['ö']),
        ('Ñ', GLYPH_BOXES_512['Ñ']),
        ('ñ', GLYPH_BOXES_512['ñ']),
        ('Á', (371, 115, 419, 161, 0)),
        ('Ç', (267, 61, 309, 109, 0)),
    ]
    scale = 2
    cell_w = 56 * scale
    cell_h = 56 * scale
    pw = cell_w * len(items)
    ph = cell_h
    canvas = bytearray(pw * ph * 4)
    # Fundo cinza escuro opaco para contraste nitido
    for i in range(0, len(canvas), 4):
        canvas[i] = 28
        canvas[i + 1] = 28
        canvas[i + 2] = 36
        canvas[i + 3] = 255

    for idx, (_, (x0, y0, x1, y1, _)) in enumerate(items):
        gw = x1 - x0
        gh = y1 - y0
        ox = idx * cell_w + (cell_w - gw * scale) // 2
        oy = (cell_h - gh * scale) // 2
        for y in range(gh):
            for x in range(gw):
                si = ((y0 + y) * w + (x0 + x)) * 4
                sr, sg, sb, sa = rgba512[si:si + 4]
                for sy in range(scale):
                    for sx in range(scale):
                        di = ((oy + y * scale + sy) * pw + (ox + x * scale + sx)) * 4
                        br, bg, bb = canvas[di], canvas[di + 1], canvas[di + 2]
                        canvas[di] = (sr * sa + br * (255 - sa)) // 255
                        canvas[di + 1] = (sg * sa + bg * (255 - sa)) // 255
                        canvas[di + 2] = (sb * sa + bb * (255 - sa)) // 255
                        canvas[di + 3] = 255
    gtf.write_png(out_png, pw, ph, canvas)


def main():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p_perm = os.path.join(base, 'originais', 'gow2', 'wad', 'r_perma.wad_ps3')
    with open(p_perm, 'rb') as f:
        chunks = wad.parse_wad(f.read(), 2)
    w, h, new_rgba = patch_gow2_wad_chunks(chunks, is_shell=False)
    out_png = os.path.join(base, 'trabalho', 'preview_fonte_gow2.png')
    render_preview(new_rgba, out_png)
    print(f'GoW 2 preview gerado: {out_png} ({w}x{h})')


if __name__ == '__main__':
    main()
