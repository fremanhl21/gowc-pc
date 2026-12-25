# -*- coding: utf-8 -*-
"""Extrai 100% dos textos traduziveis de GoW 1 e GoW 2 para input/trabalho/*.tsv."""
import os
import re
import wad
import flp_gow1

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG_DIR = os.path.join(BASE_DIR, 'originais')
WORK_DIR = os.path.join(BASE_DIR, 'trabalho')

# Rotulos usados pelo patcher de runtime de gow1.exe (patch_pc_shell / patch_pc_hud)
# para localizar e injetar o menu PC Settings / Controls.
GOW1_PC_ANCHORS = {
    'Controller Display',
    'Grab',
    'Jump',
    'Normal Attack',
    'Action / Interact',
    'Use Magic',
}


def esc(s):
    return s.replace('\\', '\\\\').replace('\t', '\\t').replace('\r', '').replace('\n', '\\n')


def unesc(s):
    out = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == '\\' and i + 1 < n:
            nxt = s[i + 1]
            if nxt == 'n':
                out.append('\n')
                i += 2
                continue
            elif nxt == 't':
                out.append('\t')
                i += 2
                continue
            elif nxt == '\\':
                out.append('\\')
                i += 2
                continue
        out.append(s[i])
        i += 1
    return ''.join(out)


def parse_msgs_txt(raw_bytes):
    """Parseia msgs_en.txt (GoW1) ou MSGS_TXT (GoW2) preservando ordem, IDs, flags e separadores exatos."""
    # Remover padding nulo no final
    text = raw_bytes.rstrip(b'\x00').decode('utf-8')
    # Dividir por cabecalhos *NNN* ou *NNN*FLAG no inicio de linha
    pattern = re.compile(r'(?m)^\*(\d+)\*([A-Z]?)\r?$')
    matches = list(pattern.finditer(text))
    items = []
    for i, m in enumerate(matches):
        mid = int(m.group(1))
        flag = m.group(2)
        body_start = m.end()
        # Pular \n logo apos o cabecalho
        if body_start < len(text) and text[body_start] == '\n':
            body_start += 1
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[body_start:body_end]
        # Preservar exatamente quantas quebras de linha ha no final do corpo (GoW1 tem \r\n\r\n entre blocos)
        # Normalizar para \n interno na extracao, guardando trailing_blanks
        body_lf = body.replace('\r\n', '\n')
        trailing_nl = 0
        while body_lf.endswith('\n'):
            body_lf = body_lf[:-1]
            trailing_nl += 1
        items.append((mid, flag, trailing_nl, body_lf))
    return items


def rebuild_msgs_txt(items, trailing_nul=0, enc='utf-8'):
    """Reconstroi msgs_en.txt / MSGS_TXT com \r\n exato."""
    parts = []
    for mid, flag, trailing_nl, body_lf in items:
        parts.append(f'*{mid}*{flag}\r\n')
        parts.append(body_lf.replace('\n', '\r\n'))
        parts.append('\r\n' * trailing_nl)
    # GoW 1 le um byte por letra (latin-1); GoW 2 le UTF-8
    raw = ''.join(parts).encode(enc)
    if trailing_nul:
        raw += b'\x00' * trailing_nul
    return raw


def write_tsv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(header) + '\n')
        for r in rows:
            f.write('\t'.join(str(x) for x in r) + '\n')


def main():
    os.makedirs(WORK_DIR, exist_ok=True)

    # 1. GoW 2 MSGS_TXT
    with open(os.path.join(ORIG_DIR, 'gow2', 'wad', 'r_perma.wad_ps3'), 'rb') as f:
        c2p = wad.parse_wad(f.read(), 2)
    m2_raw = c2p[wad.find_chunk_index(c2p, 'MSGS_TXT')].payload
    m2_nul = len(m2_raw) - len(m2_raw.rstrip(b'\x00'))
    m2_items = parse_msgs_txt(m2_raw)
    assert rebuild_msgs_txt(m2_items, m2_nul) == m2_raw, 'Round-trip GoW2 MSGS_TXT falhou!'
    write_tsv(
        os.path.join(WORK_DIR, 'gow2_msgs.tsv'),
        ['id', 'flag', 'trailing_nl', 'original', 'traducao'],
        [(mid, flg, tnl, esc(body), '') for mid, flg, tnl, body in m2_items],
    )
    print(f'OK gow2_msgs.tsv: {len(m2_items)} mensagens (round-trip 100% identico, trailing_nul={m2_nul})')

    # 2. GoW 1 msgs_en.txt
    with open(os.path.join(ORIG_DIR, 'gow1', 'wad', 'r_perm.wad_ps3'), 'rb') as f:
        c1p = wad.parse_wad(f.read(), 1)
    m1_raw = c1p[wad.find_chunk_index(c1p, 'msgs_en.txt')].payload
    m1_nul = len(m1_raw) - len(m1_raw.rstrip(b'\x00'))
    m1_items = parse_msgs_txt(m1_raw)
    assert rebuild_msgs_txt(m1_items, m1_nul) == m1_raw, 'Round-trip GoW1 msgs_en.txt falhou!'
    write_tsv(
        os.path.join(WORK_DIR, 'gow1_msgs.tsv'),
        ['id', 'flag', 'trailing_nl', 'original', 'traducao'],
        [(mid, flg, tnl, esc(body), '') for mid, flg, tnl, body in m1_items],
    )
    print(f'OK gow1_msgs.tsv: {len(m1_items)} mensagens (round-trip 100% identico, trailing_nul={m1_nul})')

    # 3. GoW 1 FLP_Shell StaticTexts
    with open(os.path.join(ORIG_DIR, 'gow1', 'wad', 'r_shell.wad_ps3'), 'rb') as f:
        c1s = wad.parse_wad(f.read(), 1)
    flp_s = c1s[wad.find_chunk_index(c1s, 'FLP_Shell')].payload
    st_s = flp_gow1.parse_static_texts(flp_s, is_shell=True)
    rows_s = []
    for it in st_s['items']:
        for ri, r in enumerate(it['runs']):
            if r['kind'] == 'glyphs' and r['text'].strip():
                anc = 'YES' if r['text'].strip() in GOW1_PC_ANCHORS else 'NO'
                rows_s.append((it['index'], ri, anc, esc(r['text']), ''))
    write_tsv(
        os.path.join(WORK_DIR, 'gow1_flp_shell.tsv'),
        ['st_idx', 'run_idx', 'anchor', 'original', 'traducao'],
        rows_s,
    )
    print(f'OK gow1_flp_shell.tsv: {len(rows_s)} runs de StaticText')

    # 4. GoW 1 FLP_HUD StaticTexts + ActionScript PowerUp
    flp_h = c1p[wad.find_chunk_index(c1p, 'FLP_HUD')].payload
    st_h = flp_gow1.parse_static_texts(flp_h, is_shell=False)
    rows_h = []
    for it in st_h['items']:
        for ri, r in enumerate(it['runs']):
            if r['kind'] == 'glyphs' and r['text'].strip():
                anc = 'YES' if r['text'].strip() in GOW1_PC_ANCHORS else 'NO'
                rows_h.append((it['index'], ri, anc, esc(r['text']), ''))
    write_tsv(
        os.path.join(WORK_DIR, 'gow1_flp_hud_st.tsv'),
        ['st_idx', 'run_idx', 'anchor', 'original', 'traducao'],
        rows_h,
    )
    print(f'OK gow1_flp_hud_st.tsv: {len(rows_h)} runs de StaticText')

    act_h = flp_gow1.parse_hud_powerup_actions(flp_h)
    rows_a = []
    for blk in act_h['blocks']:
        for aidx, (var_s, val_s) in enumerate(blk['assigns']):
            if val_s.strip():
                rows_a.append((blk['bidx'], aidx, var_s, esc(val_s), ''))
    write_tsv(
        os.path.join(WORK_DIR, 'gow1_flp_hud_act.tsv'),
        ['bidx', 'aidx', 'var', 'original', 'traducao'],
        rows_a,
    )
    print(f'OK gow1_flp_hud_act.tsv: {len(rows_a)} strings ActionScript')


if __name__ == '__main__':
    main()
