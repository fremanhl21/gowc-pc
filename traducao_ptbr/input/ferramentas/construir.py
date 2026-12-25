# -*- coding: utf-8 -*-
"""Constroi os 4 WADs traduzidos PT-BR de GoW 1 e GoW 2 em output/arquivos/mods/...
e valida round-trip de leitura de cada WAD gerado."""
import hashlib
import json
import os
import extrair
import flp_gow1
import flp_gow2
import fontes_gow1
import fontes_gow2
import layout_gow1
import qa
import wad

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJ_DIR = os.path.dirname(BASE_DIR)
ORIG_DIR = os.path.join(BASE_DIR, 'originais')
WORK_DIR = os.path.join(BASE_DIR, 'trabalho')
OUT_DIR = os.path.join(PROJ_DIR, 'output')
OUT_MODS = os.path.join(OUT_DIR, 'arquivos', 'mods')


def load_msgs_ptbr(path):
    _, rows = qa.read_tsv(path)
    items = []
    for oid, flg, tnl, _, trad in rows:
        items.append((int(oid), flg, int(tnl), extrair.unesc(trad)))
    return items


def load_flp_st_map(path):
    _, rows = qa.read_tsv(path)
    mp = {}
    for st_i, r_i, _, _, trad in rows:
        mp[(int(st_i), int(r_i))] = extrair.unesc(trad)
    return mp


def load_flp_act_map(path):
    _, rows = qa.read_tsv(path)
    mp = {}
    for b_i, a_i, _, _, trad in rows:
        mp[(int(b_i), int(a_i))] = extrair.unesc(trad)
    return mp


def load_ajustes(flp):
    """{st: escala} dos textos que precisam de letra menor."""
    _, rows = qa.read_tsv(os.path.join(WORK_DIR, 'gow1_flp_ajustes.tsv'))
    return {int(st): float(esc) for nome, st, esc, _ in rows if nome == flp}


def save_and_verify_wad(chunks, game, rel_path):
    built = wad.build_wad(chunks, game)
    # Re-parsear para garantir integridade estrutural 100% (rem == 0)
    re_chunks = wad.parse_wad(built, game)
    assert len(re_chunks) == len(chunks), f'Contagem de chunks divergiu em {rel_path}'
    dst = os.path.join(OUT_MODS, rel_path.replace('/', os.sep))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, 'wb') as f:
        f.write(built)
    sha = hashlib.sha256(built).hexdigest()
    print(f'OK {rel_path}: {len(built)} bytes, {len(re_chunks)} chunks, sha256={sha[:16]}...')
    return {'size': len(built), 'sha256': sha}


def main():
    manifest = {}

    # --- 1. GoW 2: r_perma.wad_ps3 ---
    with open(os.path.join(ORIG_DIR, 'gow2', 'wad', 'r_perma.wad_ps3'), 'rb') as f:
        c2p = wad.parse_wad(f.read(), 2)
    fontes_gow2.patch_gow2_wad_chunks(c2p, is_shell=False)
    m2_items = load_msgs_ptbr(os.path.join(WORK_DIR, 'gow2_msgs_ptbr.tsv'))
    m2_bytes = extrair.rebuild_msgs_txt(m2_items, trailing_nul=2)
    # Calcular contagem segura de linhas para MSGS_LINES (original=2034)
    non_id_lines = sum(len(body.split('\n')) for _, _, _, body in m2_items)
    c2p[wad.find_chunk_index(c2p, 'MSGS_COUNT')].size = len(m2_items)
    c2p[wad.find_chunk_index(c2p, 'MSGS_LINES')].size = max(2034, non_id_lines + 64)
    c2p[wad.find_chunk_index(c2p, 'MSGS_TXT')].set_payload(m2_bytes)
    # Textos que nao cabem ao lado de outros: letra menor; "Total PlayTime" e' texto fixo do FLP
    i2 = wad.find_chunk_index(c2p, 'FLP_HUDA')
    aj = flp_gow2.load_ajustes(os.path.join(WORK_DIR, 'gow2_flp_ajustes.tsv'), 'FLP_HUDA')
    flp2, n_fixo = flp_gow2.texto_fixo(c2p[i2].payload, 'Total PlayTime', 'Tempo de Jogo')
    assert n_fixo == 1, n_fixo
    c2p[i2].set_payload(flp_gow2.ajustar(flp2, {i: alt for ids, alt, _ in aj if alt for i in ids}))
    manifest['mods/gow2/wad/r_perma.wad_ps3'] = save_and_verify_wad(c2p, 2, 'gow2/wad/r_perma.wad_ps3')

    # --- 2. GoW 2: r_shella.wad_ps3 ---
    with open(os.path.join(ORIG_DIR, 'gow2', 'wad', 'r_shella.wad_ps3'), 'rb') as f:
        c2s = wad.parse_wad(f.read(), 2)
    fontes_gow2.patch_gow2_wad_chunks(c2s, is_shell=True)
    manifest['mods/gow2/wad/r_shella.wad_ps3'] = save_and_verify_wad(c2s, 2, 'gow2/wad/r_shella.wad_ps3')

    # --- 3. GoW 1: r_perm.wad_ps3 ---
    with open(os.path.join(ORIG_DIR, 'gow1', 'wad', 'r_perm.wad_ps3'), 'rb') as f:
        c1p = wad.parse_wad(f.read(), 1)
    fontes_gow1.patch_gow1_wad_font(c1p, ORIG_DIR, is_shell=False)
    # Atualizar msgs_en.txt
    m1_items = load_msgs_ptbr(os.path.join(WORK_DIR, 'gow1_msgs_ptbr.tsv'))
    m1_bytes = extrair.rebuild_msgs_txt(m1_items, trailing_nul=2, enc='latin-1')
    c1p[wad.find_chunk_index(c1p, 'msgs_en.txt')].set_payload(m1_bytes)
    # Atualizar FLP_HUD (StaticTexts + ActionScript PowerUp)
    flp_h_idx = wad.find_chunk_index(c1p, 'FLP_HUD')
    flp_h, _ = layout_gow1.aplicar(c1p[flp_h_idx].payload, c1p, 'FLP_HUD',
                                   load_flp_st_map(os.path.join(WORK_DIR, 'gow1_flp_hud_st_ptbr.tsv')),
                                   load_ajustes('FLP_HUD'))
    act_h = flp_gow1.parse_hud_powerup_actions(flp_h)
    flp_h = flp_gow1.rebuild_hud_powerup_actions(flp_h, act_h, load_flp_act_map(os.path.join(WORK_DIR, 'gow1_flp_hud_act_ptbr.tsv')))
    flp_h, n_vib = flp_gow1.traduzir_vibracao(flp_h, b'PauseVibration')
    assert n_vib == 4, n_vib
    c1p[flp_h_idx].set_payload(flp_h)
    manifest['mods/gow1/wad/r_perm.wad_ps3'] = save_and_verify_wad(c1p, 1, 'gow1/wad/r_perm.wad_ps3')

    # --- 4. GoW 1: r_shell.wad_ps3 ---
    with open(os.path.join(ORIG_DIR, 'gow1', 'wad', 'r_shell.wad_ps3'), 'rb') as f:
        c1s = wad.parse_wad(f.read(), 1)
    fontes_gow1.patch_gow1_wad_font(c1s, ORIG_DIR, is_shell=True)
    flp_s_idx = wad.find_chunk_index(c1s, 'FLP_Shell')
    flp_s, _ = layout_gow1.aplicar(c1s[flp_s_idx].payload, c1s, 'FLP_Shell',
                                   load_flp_st_map(os.path.join(WORK_DIR, 'gow1_flp_shell_ptbr.tsv')),
                                   load_ajustes('FLP_Shell'))
    flp_s, n_vib = flp_gow1.traduzir_vibracao(flp_s, b'ShellVibration')
    assert n_vib == 6, n_vib
    c1s[flp_s_idx].set_payload(flp_s)
    manifest['mods/gow1/wad/r_shell.wad_ps3'] = save_and_verify_wad(c1s, 1, 'gow1/wad/r_shell.wad_ps3')

    os.makedirs(OUT_DIR, exist_ok=True)
    m_path = os.path.join(OUT_DIR, 'manifesto.json')
    with open(m_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    print(f'Manifesto salvo em: {m_path}')


if __name__ == '__main__':
    main()
