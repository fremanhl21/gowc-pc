# -*- coding: utf-8 -*-
"""Upgrade da fonte nativa (GodOfWar_0) do God of War 1 para suportar todos os 24 acentos PT-BR.

Estrategia:
  - Expande ~013godofwar_0~pal_godo (r_perm) e ~007godofwar_0~pal_godo (r_shell) de 512x256
    para 512x512 (A8R8G8B8, 10 mipmaps), atualizando GFX_GodOfWar_0 (height 128 -> 256).
  - Metade superior (y=0..255): 100% dos pixels originais do GoW 1 preservados intactos;
    os UVs v dos 77/76 glifos originais em ~MD_HUD/~MD_Shell sao divididos por 2.0.
  - Metade inferior (y=256..511): 24 glifos acentuados PT-BR (Á À Â Ã Ç É Ê Í Ó Ô Õ Ú
    á à â ã ç é ê í ó ô õ ú) copiados pixel-perfeitos da textura PT-BR 512x512 do GoW 2
    (mesma familia tipografica God of War).
  - Adiciona 24 novas partes MODL (0x123 bytes cada) em ~MD_HUD e ~MD_Shell (e 24 partes
    correspondentes em HUD_0 e Shell_0) e expande FlashFont em FLP_HUD (78->102) e
    FLP_Shell (77->101) com char_to_glyph[256] completo para PT-BR.
"""
import os
import struct
import gtf
import wad
import fontes_gow2

# 24 caracteres PT-BR: (char, base_ascii_para_metricas, char_fonte_em_GoW2_PTBR)
PT_GLYPHS_SPEC = [
    ('Á', 'A', 'Á'),
    ('À', 'A', 'À'),
    ('Â', 'A', 'Â'),
    ('Ã', 'A', 'Ä'),  # ja composto em fontes_gow2 no slot de Ä
    ('Ç', 'C', 'Ç'),
    ('É', 'E', 'É'),
    ('Ê', 'E', 'Ê'),
    ('Í', 'I', 'Í'),
    ('Ó', 'O', 'Ó'),
    ('Ô', 'O', 'Ô'),
    ('Õ', 'O', 'Ö'),  # ja composto em fontes_gow2 no slot de Ö
    ('Ú', 'U', 'Ú'),
    ('á', 'a', 'á'),
    ('à', 'a', 'à'),
    ('â', 'a', 'â'),
    ('ã', 'a', 'ä'),  # ja composto em fontes_gow2 no slot de ä
    ('ç', 'c', 'ç'),
    ('é', 'e', 'é'),
    ('ê', 'e', 'ê'),
    ('í', 'i', 'í'),
    ('ó', 'o', 'ó'),
    ('ô', 'o', 'ô'),
    ('õ', 'o', 'ö'),  # ja composto em fontes_gow2 no slot de ö
    ('ú', 'u', 'ú'),
]


def _f16_to_f(h):
    return struct.unpack('>e', struct.pack('>H', h))[0]


def _f_to_f16(v):
    return struct.unpack('>H', struct.pack('>e', v))[0]


def _get_gow2_ptbr_rgba512_and_boxes(orig_dir):
    """Retorna (rgba512_ptbr, boxes_by_char) lendo as caixas UV exatas de FLP_HUDA + ~MD_HUDA."""
    p = os.path.join(orig_dir, 'gow2', 'wad', 'r_perma.wad_ps3')
    with open(p, 'rb') as f:
        chunks = wad.parse_wad(f.read(), 2)
    t_idx = wad.find_chunk_index(chunks, '~01fgodofwareurope~pal_')
    info = gtf.decode_gtf_chunk(chunks[t_idx].payload)
    rgba = fontes_gow2.patch_font_rgba(info['rgba'], info['w'], info['h'])

    # Ler tabela char_to_glyph[256] e MeshElements de FLP_HUDA
    flp = chunks[wad.find_chunk_index(chunks, 'FLP_HUDA')].payload
    tbl_off = 0x3350
    ng = 132
    tbl = struct.unpack_from('<256H', flp, tbl_off)
    me_off = tbl_off - ng * 2 - ng * 8 - ng * 8
    m_idxs = [struct.unpack_from('<IHH', flp, me_off + i * 8)[1] for i in range(ng)]

    # Ler GMDL ~MD_HUDA
    gmdl = chunks[wad.find_chunk_index(chunks, '~MD_HUDA')].payload[4:]
    nparts = struct.unpack_from('>I', gmdl, 16)[0]
    offs = struct.unpack_from(f'>{nparts}I', gmdl, 24)

    boxes = {}
    for ch, _, src_ch in PT_GLYPHS_SPEC:
        g = tbl[ord(src_ch)]
        pi = m_idxs[g]
        rec = gmdl[offs[pi]:offs[pi] + 0x123]
        tex_off = struct.unpack_from('>I', rec, 0x38)[0] + 12
        us = [_f16_to_f(struct.unpack_from('>H', rec, tex_off + k * 4)[0]) * 512.0 for k in range(4)]
        vs = [_f16_to_f(struct.unpack_from('>H', rec, tex_off + k * 4 + 2)[0]) * 512.0 for k in range(4)]
        x0 = max(0, int(round(min(us))))
        y0 = max(0, int(round(min(vs))))
        x1 = min(512, int(round(max(us))))
        y1 = min(512, int(round(max(vs))))
        boxes[ch] = (x0, y0, x1, y1)
    return rgba, boxes


def _build_gow1_512x512_rgba(orig_rgba_512x256, gow2_ptbr_rgba512, gow2_boxes):
    """Monta atlas 512x512: metade superior = GoW1 original, metade inferior = 24 glifos PT-BR."""
    out = bytearray(512 * 512 * 4)
    # Metade superior: copia exata 512x256
    out[:512 * 256 * 4] = orig_rgba_512x256
    # Empacotar os 24 glifos PT-BR em linhas na metade inferior (y=260..508)
    placements = {}  # char -> (dx0, dy0, dx1, dy1)
    cx, cy = 4, 260
    row_h = 0
    for ch, base_ch, _ in PT_GLYPHS_SPEC:
        sx0, sy0, sx1, sy1 = gow2_boxes[ch]
        gw = sx1 - sx0
        gh = sy1 - sy0
        if cx + gw + 4 > 512:
            cx = 4
            cy += row_h + 6
            row_h = 0
        if cy + gh + 2 > 512:
            raise ValueError(f'Sem espaco na metade inferior 512x512 para {ch!r}')
        for y in range(gh):
            for x in range(gw):
                si = ((sy0 + y) * 512 + (sx0 + x)) * 4
                di = ((cy + y) * 512 + (cx + x)) * 4
                out[di:di + 4] = gow2_ptbr_rgba512[si:si + 4]
        placements[ch] = (cx, cy, cx + gw, cy + gh)
        cx += gw + 6
        if gh > row_h:
            row_h = gh
    return out, placements


def _patch_gmdl_and_ps2mesh(gmdl_payload, msh_payload, flp_info, placements):
    """Atualiza ~MD_HUD/~MD_Shell (GMDL) e HUD_0/Shell_0 (PS2 mesh) com +24 partes de glifos."""
    prefix = gmdl_payload[:4]  # 0f 00 03 00
    gmdl = gmdl_payload[4:]
    magic, v1, v2, v3, nparts, v5 = struct.unpack_from('>6I', gmdl, 0)
    if magic != 0x474D444C:
        raise ValueError(f'GMDL invalido: 0x{magic:x}')
    offs = list(struct.unpack_from(f'>{nparts}I', gmdl, 24))
    parts = []
    for i in range(nparts):
        p0 = offs[i]
        p1 = offs[i + 1] if i + 1 < nparts else len(gmdl)
        parts.append(bytearray(gmdl[p0:p1]))

    # 1. Nos glifos originais (part_idxs), dividir UV v por 2.0 (agora metade superior da 512x512)
    glyph_part_set = set(flp_info['mesh_parts'])
    for pi in glyph_part_set:
        rec = parts[pi]
        if rec[:4] != b'MODL':
            continue
        tex_off = struct.unpack_from('>I', rec, 0x38)[0] + 12
        for k in range(4):
            v_h = struct.unpack_from('>H', rec, tex_off + k * 4 + 2)[0]
            v_f = _f16_to_f(v_h) * 0.5
            struct.pack_into('>H', rec, tex_off + k * 4 + 2, _f_to_f16(v_f))

    # 2. Clonar 24 novas partes MODL baseadas na letra base e ajustar POS0 (altura do acento) e TEX0 (UV)
    tbl = flp_info['tbl']
    m_parts = flp_info['mesh_parts']  # indexado por glyph_idx - 1 (glyph 0 = espaco)
    new_part_idxs = []
    base_part_for_ps2 = []

    for ch, base_ch, _ in PT_GLYPHS_SPEC:
        base_g = tbl[ord(base_ch)]
        base_pi = m_parts[base_g - 1]
        base_part_for_ps2.append(base_pi)
        rec = bytearray(parts[base_pi])

        # Ler POS0 (4 vertices x 4 floats BE @ pos_off+12) e TEX0 (@ tex_off+12)
        pos_off = struct.unpack_from('>I', rec, 0x18)[0] + 12
        tex_off = struct.unpack_from('>I', rec, 0x38)[0] + 12

        # Achar min/max x,y da letra base em POS0 e u,v em TEX0
        xs = [struct.unpack_from('>f', rec, pos_off + k * 16)[0] for k in range(4)]
        ys = [struct.unpack_from('>f', rec, pos_off + k * 16 + 4)[0] for k in range(4)]
        us = [_f16_to_f(struct.unpack_from('>H', rec, tex_off + k * 4)[0]) for k in range(4)]
        vs = [_f16_to_f(struct.unpack_from('>H', rec, tex_off + k * 4 + 2)[0]) for k in range(4)]

        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        min_u, max_u = min(us), max(us)
        min_v, max_v = min(vs), max(vs)

        # Novas coordenadas UV na 512x512
        dx0, dy0, dx1, dy1 = placements[ch]
        nu0 = (dx0 + 0.5) / 512.0
        nu1 = (dx1 - 0.5) / 512.0
        nv0 = (dy0 + 0.5) / 512.0
        nv1 = (dy1 - 0.5) / 512.0

        # Ajustar altura da quad em POS0 proporcionalmente a altura da caixa acentuada vs base
        # (No GoW1, y negativo e para cima! Entao expandir min_y para cima para caber o acento,
        #  ou max_y para baixo no caso de Ç/ç com cedilha!)
        base_h_px = max(1.0, (max_v - min_v) * 512.0)
        new_h_px = float(dy1 - dy0)
        cur_h = max_y - min_y
        extra_h = max(0.0, cur_h * (new_h_px / base_h_px - 1.0))

        new_min_y = min_y
        new_max_y = max_y
        if ch in ('Ç', 'ç'):
            new_max_y = max_y + extra_h * 0.85
            new_min_y = min_y - extra_h * 0.15
        else:
            new_min_y = min_y - extra_h

        for k in range(4):
            # Preservar orientacao exata dos 4 vertices (qual canto e min/max)
            is_max_x = (abs(xs[k] - max_x) < abs(xs[k] - min_x))
            is_max_y = (abs(ys[k] - max_y) < abs(ys[k] - min_y))
            is_max_u = (abs(us[k] - max_u) < abs(us[k] - min_u))
            is_max_v = (abs(vs[k] - max_v) < abs(vs[k] - min_v))
            struct.pack_into('>f', rec, pos_off + k * 16 + 4, new_max_y if is_max_y else new_min_y)
            struct.pack_into('>H', rec, tex_off + k * 4, _f_to_f16(nu1 if is_max_u else nu0))
            struct.pack_into('>H', rec, tex_off + k * 4 + 2, _f_to_f16(nv1 if is_max_v else nv0))

        # Atualizar AABB (min_x, min_y, 0, max_x, max_y, 0) @ 0xf0..0x108;
        # preservar @0xe8, @0xec (num_draw_calls=1), @0x108 e @0x11f clonados da letra base!
        new_pi = len(parts)
        struct.pack_into('>ffffff', rec, 0xF0, min_x, new_min_y, 0.0, max_x, new_max_y, 0.0)

        parts.append(rec)
        new_part_idxs.append(new_pi)

    # Reconstruir GMDL
    new_nparts = len(parts)
    data_start = 24 + new_nparts * 4
    new_offs = []
    cur = data_start
    for pt in parts:
        new_offs.append(cur)
        cur += len(pt)
    new_gmdl = bytearray()
    new_gmdl.extend(prefix)
    new_gmdl.extend(struct.pack('>6I', magic, v1, v2, v3, new_nparts, v5))
    new_gmdl.extend(struct.pack(f'>{new_nparts}I', *new_offs))
    for pt in parts:
        new_gmdl.extend(pt)

    # 3. Atualizar PS2 mesh (HUD_0 / Shell_0) clonando 24 partes base
    msh_nparts = struct.unpack_from('<I', msh_payload, 8)[0]
    if msh_nparts != nparts:
        raise ValueError(f'PS2 mesh nparts ({msh_nparts}) != GMDL nparts ({nparts})')
    msh_offs = list(struct.unpack_from(f'<{msh_nparts}I', msh_payload, 0x50))
    msh_parts = []
    for i in range(msh_nparts):
        p0 = msh_offs[i]
        p1 = msh_offs[i + 1] if i + 1 < msh_nparts else len(msh_payload)
        msh_parts.append(msh_payload[p0:p1])
    for bpi in base_part_for_ps2:
        msh_parts.append(msh_parts[bpi])
    new_msh_nparts = len(msh_parts)
    # Alinhar inicio dos dados das partes a 16 bytes (0x50 + n*4)
    hdr_end = 0x50 + new_msh_nparts * 4
    pad_hdr = ((hdr_end + 15) & ~15) - hdr_end
    cur_m = hdr_end + pad_hdr
    new_msh_offs = []
    for mp in msh_parts:
        new_msh_offs.append(cur_m)
        cur_m += len(mp)
    new_msh = bytearray(msh_payload[:0x50])
    struct.pack_into('<I', new_msh, 4, cur_m - 0x50)
    struct.pack_into('<I', new_msh, 8, new_msh_nparts)
    new_msh.extend(struct.pack(f'<{new_msh_nparts}I', *new_msh_offs))
    new_msh.extend(b'\x00' * pad_hdr)
    for mp in msh_parts:
        new_msh.extend(mp)

    return bytes(new_gmdl), bytes(new_msh), new_part_idxs


def parse_gow1_flp_font(flp_payload, is_shell=False):
    """Localiza e parseia exatamente o bloco FlashFont dentro de FLP_HUD ou FLP_Shell."""
    if is_shell:
        font_off = 0x8C4
        mat_idx = 0x1A
    else:
        font_off = 0x21F8
        mat_idx = 55
    num_glyphs = struct.unpack_from('<I', flp_payload, font_off)[0]
    n_vis = num_glyphs - 1  # glyph 0 e espaco (8 bytes em font_off+0x24)
    me_off = font_off + 0x2C
    mat_off = me_off + n_vis * 8
    adv_off = mat_off + n_vis * 8
    adv_end = adv_off + num_glyphs * 2
    tbl_off = (adv_end + 3) & ~3  # alinhado a 4 bytes!
    tbl_end = tbl_off + 512

    mesh_parts = [struct.unpack_from('<HH', flp_payload, me_off + i * 8)[0] for i in range(n_vis)]
    advances = list(struct.unpack_from(f'<{num_glyphs}H', flp_payload, adv_off))
    tbl = list(struct.unpack_from('<256H', flp_payload, tbl_off))

    # Sanity check: 'A' deve estar mapeado
    if tbl[0x41] == 0xFFFF or tbl[0x30] == 0xFFFF:
        raise ValueError(f'Tabela char_to_glyph invalida @ 0x{tbl_off:x}')

    return {
        'font_off': font_off,
        'mat_idx': mat_idx,
        'num_glyphs': num_glyphs,
        'me_off': me_off,
        'mat_off': mat_off,
        'adv_off': adv_off,
        'tbl_off': tbl_off,
        'tbl_end': tbl_end,
        'mesh_parts': mesh_parts,
        'advances': advances,
        'tbl': tbl,
    }


def _expand_gow1_flp_font(flp_payload, flp_info, new_part_idxs):
    """Expande o bloco FlashFont em FLP_HUD / FLP_Shell com os 24 novos glifos PT-BR."""
    font_off = flp_info['font_off']
    old_ng = flp_info['num_glyphs']
    n_add = len(PT_GLYPHS_SPEC)
    new_ng = old_ng + n_add
    mat_idx = flp_info['mat_idx']

    # Copiar cabecalho da fonte (0x2c bytes: 0x24 header + 8 bytes do espaco)
    font_hdr = bytearray(flp_payload[font_off:font_off + 0x2C])
    struct.pack_into('<I', font_hdr, 0, new_ng)

    # MeshElements originais + 24 novos (u16 part_idx, u16 1, u32 0)
    me_bytes = bytearray(flp_payload[flp_info['me_off']:flp_info['mat_off']])
    for pi in new_part_idxs:
        me_bytes.extend(struct.pack('<HHI', pi, 1, 0))

    # Mat entries originais + 24 novos (-1, mat_idx)
    mat_bytes = bytearray(flp_payload[flp_info['mat_off']:flp_info['adv_off']])
    for _ in range(n_add):
        mat_bytes.extend(struct.pack('<ii', -1, mat_idx))

    # Advances originais + 24 novos (copiados da letra base correspondente)
    advs = list(flp_info['advances'])
    tbl = list(flp_info['tbl'])
    for i, (ch, base_ch, _) in enumerate(PT_GLYPHS_SPEC):
        base_g = tbl[ord(base_ch)]
        new_g = old_ng + i
        advs.append(advs[base_g])
        tbl[ord(ch)] = new_g

    adv_bytes = bytearray(struct.pack(f'<{new_ng}H', *advs))
    if len(adv_bytes) % 4 != 0:
        adv_bytes.extend(b'\x00' * (4 - (len(adv_bytes) % 4)))

    tbl_bytes = struct.pack('<256H', *tbl)

    new_flp = (
        flp_payload[:font_off]
        + bytes(font_hdr)
        + bytes(me_bytes)
        + bytes(mat_bytes)
        + bytes(adv_bytes)
        + tbl_bytes
        + flp_payload[flp_info['tbl_end']:]
    )
    return new_flp


def patch_gow1_wad_font(chunks, orig_dir, is_shell=False):
    """Aplica o upgrade completo da fonte PT-BR (512x512 + 24 glifos) em r_perm ou r_shell."""
    tex_name = '~007godofwar_0~pal_godo' if is_shell else '~013godofwar_0~pal_godo'
    gmdl_name = '~MD_Shell' if is_shell else '~MD_HUD'
    msh_name = 'Shell_0' if is_shell else 'HUD_0'
    flp_name = 'FLP_Shell' if is_shell else 'FLP_HUD'

    gow2_rgba, gow2_boxes = _get_gow2_ptbr_rgba512_and_boxes(orig_dir)

    # 1. Textura 512x256 -> 512x512 + GFX_GodOfWar_0 height 128 -> 256
    t_idx = wad.find_chunk_index(chunks, tex_name)
    t_info = gtf.decode_gtf_chunk(chunks[t_idx].payload)
    new_rgba, placements = _build_gow1_512x512_rgba(t_info['rgba'], gow2_rgba, gow2_boxes)
    chunks[t_idx].set_payload(gtf.encode_gtf_chunk(t_info, new_rgba, new_w=512, new_h=512, new_mips=10))

    gfx_idx = wad.find_chunk_index(chunks, 'GFX_GodOfWar_0')
    gfx_pay = bytearray(chunks[gfx_idx].payload)
    struct.pack_into('<I', gfx_pay, 8, 256)
    chunks[gfx_idx].set_payload(bytes(gfx_pay))

    # 2. Parsear fonte atual no FLP
    f_idx = wad.find_chunk_index(chunks, flp_name)
    flp_info = parse_gow1_flp_font(chunks[f_idx].payload, is_shell=is_shell)

    # 3. Expandir GMDL (~MD_HUD / ~MD_Shell) e PS2 mesh (HUD_0 / Shell_0)
    g_idx = wad.find_chunk_index(chunks, gmdl_name)
    m_idx = wad.find_chunk_index(chunks, msh_name)
    new_gmdl, new_msh, new_part_idxs = _patch_gmdl_and_ps2mesh(
        chunks[g_idx].payload, chunks[m_idx].payload, flp_info, placements
    )
    chunks[g_idx].set_payload(new_gmdl)
    chunks[m_idx].set_payload(new_msh)

    # 4. Expandir FlashFont no FLP
    new_flp = _expand_gow1_flp_font(chunks[f_idx].payload, flp_info, new_part_idxs)
    chunks[f_idx].set_payload(new_flp)

    return new_rgba, placements


def main():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    orig_dir = os.path.join(base, 'originais')
    p_perm = os.path.join(orig_dir, 'gow1', 'wad', 'r_perm.wad_ps3')
    with open(p_perm, 'rb') as f:
        chunks = wad.parse_wad(f.read(), 1)
    new_rgba, placements = patch_gow1_wad_font(chunks, orig_dir, is_shell=False)
    out_png = os.path.join(base, 'trabalho', 'preview_fonte_gow1.png')
    gtf.write_png(out_png, 512, 512, new_rgba)
    print(f'GoW 1 fonte 512x512 gerada: {out_png} ({len(placements)} novos glifos PT-BR)')

    # Testar tambem r_shell
    p_shell = os.path.join(orig_dir, 'gow1', 'wad', 'r_shell.wad_ps3')
    with open(p_shell, 'rb') as f:
        chunks_s = wad.parse_wad(f.read(), 1)
    patch_gow1_wad_font(chunks_s, orig_dir, is_shell=True)
    # Verificar re-parse da fonte expandida
    fi_h = parse_gow1_flp_font(chunks[wad.find_chunk_index(chunks, 'FLP_HUD')].payload, is_shell=False)
    fi_s = parse_gow1_flp_font(chunks_s[wad.find_chunk_index(chunks_s, 'FLP_Shell')].payload, is_shell=True)
    print(f'Verificacao FLP_HUD: numGlyphs={fi_h["num_glyphs"]} | FLP_Shell: numGlyphs={fi_s["num_glyphs"]}')
    for ch, _, _ in PT_GLYPHS_SPEC:
        assert fi_h['tbl'][ord(ch)] != 0xFFFF, f'Faltando {ch} em FLP_HUD'
        assert fi_s['tbl'][ord(ch)] != 0xFFFF, f'Faltando {ch} em FLP_Shell'
    print('TODOS OS 24 ACENTOS PT-BR VERIFICADOS EM FLP_HUD E FLP_Shell!')


if __name__ == '__main__':
    main()
