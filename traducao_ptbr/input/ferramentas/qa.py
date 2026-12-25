# -*- coding: utf-8 -*-
"""QA automatizado para a traducao PT-BR de God of War 1 e God of War 2."""
import collections
import os
import re
import sys
import unicodedata
import extrair

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK_DIR = os.path.join(BASE_DIR, 'trabalho')

PT_ACCENTS = 'ÁÀÂÃÇÉÊÍÓÔÕÚáàâãçéêíóôõú'

# Conjuntos exatos de caracteres suportados por cada fonte apos o patch PT-BR:
ALLOWED_GOW2 = set(
    ' !"&\'()*+,-./0123456789:;=?@ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
    '\x8c\x9c¡©®°¿ÀÁÂÃÇÈÉÊËÌÍÎÏÑÒÓÔÕÙÚÛÜßàáâãçèéêëìíîïñòóôõùúûü'
    '\n\r\t[]_:/'  # colchetes/underscore/barra usados apenas dentro de tags [...]
)
ALLOWED_GOW1_HUD = set(
    ' !"\'()*+,-./0123456789:;=?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
    + PT_ACCENTS
    + '\n\r\t[]_:/'
)
ALLOWED_GOW1_SHELL = set(
    ' !"\'()+,-./0123456789:;=?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
    + PT_ACCENTS
)

LARGURA_MAX = 615   # 640 = tela 4:3; o maior texto original tem 620
TAG_RE = re.compile(r'\[[^\]]+\]')


def read_tsv(path):
    with open(path, 'r', encoding='utf-8') as f:
        lines = f.read().splitlines()
    hdr = lines[0].split('\t')
    rows = []
    for ln_no, line in enumerate(lines[1:], start=2):
        cols = line.split('\t')
        if len(cols) != len(hdr):
            raise ValueError(f'{os.path.basename(path)} linha {ln_no}: {len(cols)} colunas != {len(hdr)}')
        rows.append(cols)
    return hdr, rows


def strip_tags(s):
    return TAG_RE.sub('', s)


def merge_gow2_parts():
    p1 = os.path.join(WORK_DIR, 'gow2_msgs_part1_ptbr.tsv')
    p2 = os.path.join(WORK_DIR, 'gow2_msgs_part2_ptbr.tsv')
    out = os.path.join(WORK_DIR, 'gow2_msgs_ptbr.tsv')
    if os.path.exists(p1) and os.path.exists(p2):
        h1, r1 = read_tsv(p1)
        h2, r2 = read_tsv(p2)
        assert h1 == h2
        extrair.write_tsv(out, h1, r1 + r2)
    return out


def check_msgs(orig_path, ptbr_path, allowed_chars, game_label):
    errors = []
    _, orig_rows = read_tsv(orig_path)
    _, ptbr_rows = read_tsv(ptbr_path)
    if len(orig_rows) != len(ptbr_rows):
        errors.append(f'{game_label}: contagem de linhas {len(ptbr_rows)} != {len(orig_rows)}')
        return errors

    for i, (orow, prow) in enumerate(zip(orig_rows, ptbr_rows)):
        oid, oflg, otnl, oorig, _ = orow
        pid, pfl, ptnl, porig, ptrad = prow
        mid = int(oid)
        if (oid, oflg, otnl) != (pid, pfl, ptnl):
            errors.append(f'{game_label} *{oid}*: metadados divergem ({pid},{pfl},{ptnl})')
            continue
        if not oorig.strip():
            if ptrad.strip():
                errors.append(f'{game_label} *{oid}*: slot originalmente vazio foi preenchido')
            continue
        if not ptrad.strip():
            errors.append(f'{game_label} *{oid}*: traducao vazia')
            continue
        o_txt = extrair.unesc(oorig)
        p_txt = extrair.unesc(ptrad)

        # 1. Tags [...]
        # [*1] (cor) vale por linha: a quantidade muda quando a frase ocupa outro numero de linhas
        o_tags = collections.Counter(t for t in TAG_RE.findall(o_txt) if t != '[*1]')
        p_tags = collections.Counter(t for t in TAG_RE.findall(p_txt) if t != '[*1]')
        if ('[*1]' in o_txt) != ('[*1]' in p_txt):
            errors.append(f'{game_label} *{oid}*: cor [*1] perdida ou sobrando')
        if o_tags != p_tags:
            errors.append(f'{game_label} *{oid}*: tags divergem orig={dict(o_tags)} ptbr={dict(p_tags)}')

        # 2. Quebras de pagina ---- / ---
        o_lines = o_txt.split('\n')
        p_lines = p_txt.split('\n')
        o_dash = [l.strip() for l in o_lines if l.strip() in ('---', '----')]
        p_dash = [l.strip() for l in p_lines if l.strip() in ('---', '----')]
        if o_dash != p_dash:
            errors.append(f'{game_label} *{oid}*: separadores {o_dash} != {p_dash}')

        # 3. Caracteres permitidos (fora das tags [...])
        p_notags = strip_tags(p_txt)
        bad_chars = sorted(set(ch for ch in p_notags if ch not in allowed_chars))
        if bad_chars:
            errors.append(f'{game_label} *{oid}*: chars fora da fonte: {bad_chars!r} em {p_txt[:60]!r}')

        # 4. Listas separadas por virgula (*7*, *8*)
        if mid == 7 and o_txt.count(',') != p_txt.count(','):
            errors.append(f'{game_label} *7*: virgulas {p_txt.count(",")} != {o_txt.count(",")}')
        if game_label == 'GoW2' and mid == 8 and o_txt.count(',') != p_txt.count(','):
            errors.append(f'{game_label} *8*: virgulas {p_txt.count(",")} != {o_txt.count(",")}')

        # 5. Codigos internos estruturados
        if 800 <= mid <= 899 and len(o_lines) >= 2:
            if o_lines[-1].strip().isdigit() and (len(p_lines) < 2 or p_lines[-1].strip() != o_lines[-1].strip()):
                errors.append(f'{game_label} *{oid}*: linha de codigo final {o_lines[-1]!r} alterada')
            if o_lines[0].endswith('*') and not p_lines[0].endswith('*'):
                errors.append(f'{game_label} *{oid}*: perdeu "*" final na linha 0')
        if game_label == 'GoW1' and 1000 <= mid <= 1099:
            o_star = sum(1 for l in o_lines if l.startswith('*'))
            p_star = sum(1 for l in p_lines if l.startswith('*'))
            if o_star != p_star:
                errors.append(f'{game_label} *{oid}*: contagem de opcoes "*" {p_star} != {o_star}')
        if game_label == 'GoW2' and 1500 <= mid <= 1599 and len(o_lines) == 2:
            if len(p_lines) != 2 or p_lines[1] != o_lines[1]:
                errors.append(f'{game_label} *{oid}*: modelo inimigo {o_lines[1]!r} alterado para {p_lines!r}')
        if game_label == 'GoW2' and 3900 <= mid <= 3999:
            if o_txt.strip().isdigit() and p_txt.strip() != o_txt.strip():
                errors.append(f'{game_label} *{oid}*: numero {o_txt!r} alterado para {p_txt!r}')

    return errors


def medidor_gow1():
    """largura(linha, altura) em unidades de tela (640 = tela 4:3 inteira), com a fonte do jogo."""
    import flp_tela
    flp, _ = flp_tela.load(os.path.join(BASE_DIR, 'originais', 'gow1', 'wad', 'r_perm.wad_ps3'), 'FLP_HUD')
    adv, cod = flp.fonts[0]['adv'], flp.fonts[0]['codes']

    def letra(c):
        b = unicodedata.normalize('NFD', c)[0]     # as letras acentuadas herdam o avanco da letra base
        g = cod[ord(b)] if ord(b) < 256 else 0xffff
        return adv[g] if g != 0xffff else 0

    def largura(s, h=440):
        s = s.rstrip()
        icones = len(re.findall(r'\[(?!\*)[^\]]+\]', s))
        return (sum(letra(c) for c in TAG_RE.sub('', s)) * h // 1024 + icones * 600) / 20.0
    return largura


def check_caixas_gow1():
    """Linhas que vazariam da tela e paginas com mais linhas do que o jogo aceita."""
    larg, errors = medidor_gow1(), []
    paginas = lambda t: [p.split('\n') for p in re.split(r'\n-{3,4}\n', t)]
    _, rows = read_tsv(os.path.join(WORK_DIR, 'gow1_msgs_ptbr.tsv'))
    for oid, _, _, orig, trad in rows:
        o, t = extrair.unesc(orig), extrair.unesc(trad)
        for l in t.split('\n'):
            if larg(l) > LARGURA_MAX:
                errors.append(f'GoW1 *{oid}*: linha com {larg(l):.0f} de {LARGURA_MAX}: {l!r}')
        if not 700 <= int(oid) <= 999:
            for po, pt in zip(paginas(o), paginas(t)):
                if len(pt) > max(3, len(po)):
                    errors.append(f'GoW1 *{oid}*: pagina com {len(pt)} linhas (o jogo fecha a mensagem)')
        elif int(oid) < 800:
            a = t.split('\n')
            if larg(a[0]) + larg(a[1]) > 560:
                errors.append(f'GoW1 *{oid}*: nome do golpe encosta nos botoes')
        elif int(oid) >= 900 and len(t.split('\n')) != len(o.split('\n')):
            errors.append(f'GoW1 *{oid}*: numero de linhas mudou')
    _, rows = read_tsv(os.path.join(WORK_DIR, 'gow2_msgs_ptbr.tsv'))
    for oid, _, _, _, trad in rows:     # GoW 2: mesma fonte e mesma caixa; o maior texto original tem 638
        for l in extrair.unesc(trad).split('\n'):
            if larg(l) > 630:
                errors.append(f'GoW2 *{oid}*: linha com {larg(l):.0f} de 630: {l!r}')
    _, rows = read_tsv(os.path.join(WORK_DIR, 'gow1_flp_hud_act_ptbr.tsv'))
    for b, a, var, _, trad in rows:
        n = int(var[-1])
        v = larg(extrair.unesc(trad), 480 if n <= 5 else 420)
        if v > 532:
            errors.append(f'GoW1:FLP_HUD_ACT [{b}][{a}]: {v:.0f} de 532: {trad!r}')
    return errors


def check_flp_st(orig_path, ptbr_path, allowed_chars, label):
    errors = []
    _, orig_rows = read_tsv(orig_path)
    _, ptbr_rows = read_tsv(ptbr_path)
    if len(orig_rows) != len(ptbr_rows):
        errors.append(f'{label}: contagem {len(ptbr_rows)} != {len(orig_rows)}')
        return errors
    for orow, prow in zip(orig_rows, ptbr_rows):
        ost, ori, oanc, oorig, _ = orow
        pst, pri, panc, porig, ptrad = prow
        if (ost, ori, oanc) != (pst, pri, panc):
            errors.append(f'{label} ST[{ost}][{ori}]: indices divergem')
            continue
        if not ptrad.strip():
            errors.append(f'{label} ST[{ost}][{ori}]: traducao vazia')
            continue
        p_txt = extrair.unesc(ptrad)
        o_txt = extrair.unesc(oorig)
        if oanc == 'YES' and p_txt != o_txt:
            errors.append(f'{label} ST[{ost}][{ori}]: ancora GOWC-PC alterada ({o_txt!r} -> {p_txt!r})')
        if len(p_txt) > 127:
            errors.append(f'{label} ST[{ost}][{ori}]: excede 127 chars ({len(p_txt)})')
        bad_chars = sorted(set(ch for ch in p_txt if ch not in allowed_chars))
        if bad_chars:
            errors.append(f'{label} ST[{ost}][{ori}]: chars fora da fonte: {bad_chars!r} em {p_txt!r}')
    return errors


def check_flp_act(orig_path, ptbr_path, allowed_chars, label):
    errors = []
    _, orig_rows = read_tsv(orig_path)
    _, ptbr_rows = read_tsv(ptbr_path)
    if len(orig_rows) != len(ptbr_rows):
        errors.append(f'{label}: contagem {len(ptbr_rows)} != {len(orig_rows)}')
        return errors
    for orow, prow in zip(orig_rows, ptbr_rows):
        ob, oa, ovar, oorig, _ = orow
        pb, pa, pvar, porig, ptrad = prow
        if (ob, oa, ovar) != (pb, pa, pvar):
            errors.append(f'{label} [{ob}][{oa}]: indices divergem')
            continue
        if not ptrad.strip():
            errors.append(f'{label} [{ob}][{oa}]: traducao vazia')
            continue
        o_txt = extrair.unesc(oorig)
        p_txt = extrair.unesc(ptrad)
        if collections.Counter(TAG_RE.findall(o_txt)) != collections.Counter(TAG_RE.findall(p_txt)):
            errors.append(f'{label} [{ob}][{oa}]: tags divergem em {p_txt!r}')
        bad_chars = sorted(set(ch for ch in strip_tags(p_txt) if ch not in allowed_chars))
        if bad_chars:
            errors.append(f'{label} [{ob}][{oa}]: chars fora da fonte: {bad_chars!r} em {p_txt!r}')
    return errors


def check_campos_gow2():
    """Campos do GoW 2 com limite em gow2_flp_ajustes.tsv: o maior texto precisa caber no espaco livre."""
    import flp_gow2
    import fontes_gow2
    import wad
    with open(os.path.join(os.path.dirname(WORK_DIR), 'originais', 'gow2', 'wad', 'r_perma.wad_ps3'), 'rb') as f:
        ch = wad.parse_wad(f.read(), 2)
    pl = fontes_gow2.patch_flp_charmap(ch[wad.find_chunk_index(ch, 'FLP_HUDA')].payload, 'FLP_HUDA')
    flp = flp_gow2.Flp2(pl)
    campos = flp_gow2.campos(flp)
    _, rows = read_tsv(os.path.join(WORK_DIR, 'gow2_msgs_ptbr.tsv'))
    msgs = {int(r[0]): extrair.unesc(r[4]).split('\n') for r in rows}
    errors = []
    for ids, alt, lim in flp_gow2.load_ajustes(os.path.join(WORK_DIR, 'gow2_flp_ajustes.tsv'), 'FLP_HUDA'):
        for i in ids if lim else ():
            for var in sorted(campos.get(i, ())):
                t = flp_gow2.linha_msg(msgs, var)
                w = flp.largura(t, flp.edits[i], alt)
                if w > lim:
                    errors.append(f'GoW2 FLP_HUDA campo {i} ({var}): {w:.0f} de {lim}: {t!r}')
    return errors


def main():
    gow2_ptbr = merge_gow2_parts()
    all_errors = []
    all_errors.extend(check_msgs(
        os.path.join(WORK_DIR, 'gow2_msgs.tsv'),
        gow2_ptbr,
        ALLOWED_GOW2,
        'GoW2',
    ))
    all_errors.extend(check_msgs(
        os.path.join(WORK_DIR, 'gow1_msgs.tsv'),
        os.path.join(WORK_DIR, 'gow1_msgs_ptbr.tsv'),
        ALLOWED_GOW1_HUD,
        'GoW1',
    ))
    all_errors.extend(check_flp_st(
        os.path.join(WORK_DIR, 'gow1_flp_shell.tsv'),
        os.path.join(WORK_DIR, 'gow1_flp_shell_ptbr.tsv'),
        ALLOWED_GOW1_SHELL,
        'GoW1:FLP_Shell',
    ))
    all_errors.extend(check_flp_st(
        os.path.join(WORK_DIR, 'gow1_flp_hud_st.tsv'),
        os.path.join(WORK_DIR, 'gow1_flp_hud_st_ptbr.tsv'),
        ALLOWED_GOW1_HUD,
        'GoW1:FLP_HUD_ST',
    ))
    all_errors.extend(check_flp_act(
        os.path.join(WORK_DIR, 'gow1_flp_hud_act.tsv'),
        os.path.join(WORK_DIR, 'gow1_flp_hud_act_ptbr.tsv'),
        ALLOWED_GOW1_HUD,
        'GoW1:FLP_HUD_ACT',
    ))

    all_errors.extend(check_caixas_gow1())
    all_errors.extend(check_campos_gow2())

    if all_errors:
        print(f'QA FALHOU: {len(all_errors)} erros encontrados:')
        for e in all_errors[:80]:
            print('  -', e)
        if len(all_errors) > 80:
            print(f'  ... (+{len(all_errors) - 80} erros)')
        sys.exit(1)
    print('QA 100% APROVADO: 0 erros em GoW 1 e GoW 2!')


if __name__ == '__main__':
    main()
