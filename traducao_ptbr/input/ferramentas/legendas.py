# -*- coding: utf-8 -*-
"""Queima legendas PT-BR numa cutscene .m2v da ISO (hardsub), para uso em mods/gow1|gow2/_movies/.

Uso: python legendas.py gow1|gow2 [nome1 nome2 ...]   (sem nomes: todos os .srt do jogo)
Le input/legendas/<jogo>/<nome>.srt; um bloco que comeca com {alto} vai para a parte de cima (traducao de
letreiros). O video sai com o mesmo tamanho, quadros por segundo e numero de quadros do original: MPEG-2
progressivo, que e' o que o decodificador do port le. No GoW 1 so' as 448 linhas de cima (de 480) aparecem.
O jogo estica o video para 16:9, por isso a letra e' estreitada (ScaleX 78).
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import iso_psarc

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = {1: 23.976, 2: 24, 3: 25, 4: 29.97, 5: 30}
ESTILO = """[Script Info]
ScriptType: v4.00+
PlayResX: 640
PlayResY: %(h)d
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Fala,Georgia,27,&H00F2F2F2,&H00F2F2F2,&H00000000,&H80000000,-1,0,0,0,78,100,0,0,1,1.8,0.8,2,30,30,%(baixo)d,1
Style: Alto,Georgia,24,&H00D8B070,&H00D8B070,&H00000000,&H80000000,-1,0,0,0,78,100,0,0,1,1.5,0.5,8,30,30,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass(srt, altura):
    out = ESTILO % {'h': altura, 'baixo': altura - 448 + 22}
    for b in re.split(r'\n\s*\n', srt.replace('\r', '').strip()):
        ls = b.split('\n')
        a, z = [re.sub(r'^0?(\d+:\d\d:\d\d),(\d\d)\d$', r'\1.\2', t.strip()) for t in ls[1].split('-->')]
        txt = '\\N'.join(ls[2:])
        est = 'Alto' if txt.startswith('{alto}') else 'Fala'
        out += 'Dialogue: 0,%s,%s,%s,,0,0,0,,{\\fad(120,120)}%s\n' % (a, z, est, txt.replace('{alto}', ''))
    return out


def cabecalho(b):
    """largura, altura, codigo de fps e numero de quadros de um MPEG-2 elementar (sem depender do ffprobe)"""
    i = b.index(b'\0\0\1\xb3')
    return (b[i + 4] << 4 | b[i + 5] >> 4, (b[i + 5] & 15) << 8 | b[i + 6], b[i + 7] & 15, b.count(b'\0\0\1\0'))


def gravar(jogo, nome, original, saida):
    antes = cabecalho(original)
    with open(os.path.join(BASE, 'legendas', jogo, nome + '.srt'), encoding='utf-8') as f:
        txt = ass(f.read(), antes[1])
    dst = os.path.abspath(os.path.join(saida, nome + '.m2v'))
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, 'orig.m2v'), 'wb') as f:
            f.write(original)
        with open(os.path.join(tmp, 'leg.ass'), 'w', encoding='utf-8') as f:
            f.write(txt)
        novo = os.path.join(tmp, 'novo.m2v')
        # no maximo a taxa media do original (+25%); GOP e B-frames como os do disco
        taxa = int(len(original) * 8 / (antes[3] / FPS[antes[2]]) / 1000 * 1.25)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-threads', '2', '-i', 'orig.m2v', '-vf', 'ass=leg.ass',
                        '-fps_mode', 'passthrough', '-c:v', 'mpeg2video', '-pix_fmt', 'yuv420p', '-q:v', '2',
                        '-maxrate', '%dk' % taxa, '-bufsize', '1835k', '-g', '15', '-bf', '2', '-f', 'mpeg2video',
                        novo], cwd=tmp, check=True)
        with open(novo, 'rb') as f:
            b = f.read()
        depois = cabecalho(b)
        if antes != depois:
            raise SystemExit('ERRO em %s: %s virou %s' % (nome, antes, depois))
        # troca de uma vez: o arquivo pode ter um hardlink instalado em mods
        with open(dst + '.tmp', 'wb') as f:
            f.write(b)
        os.replace(dst + '.tmp', dst)
    return '%-18s %dx%d %5d quadros  %6.1f -> %6.1f MB' % (nome, antes[0], antes[1], antes[3], len(original) / 1e6,
                                                          len(b) / 1e6)


def main():
    jogo, nomes = sys.argv[1], sys.argv[2:]
    if not nomes:
        nomes = sorted(f[:-4] for f in os.listdir(os.path.join(BASE, 'legendas', jogo)) if f.endswith('.srt'))
    saida = os.path.join(os.path.dirname(BASE), 'output', 'arquivos', 'mods', jogo, '_movies')
    os.makedirs(saida, exist_ok=True)
    with open(iso_psarc.ISO_PATH, 'rb') as f, ThreadPoolExecutor(3) as ex:
        ps = iso_psarc.PSARC(f, [t[0] for t in iso_psarc.TARGETS if jogo.upper() in t[0].upper()][0])
        fila = []
        for n in nomes:
            while len([x for x in fila if not x.done()]) >= 4:   # nao carregar a ISO inteira na memoria
                time.sleep(.05)
            fila.append(ex.submit(gravar, jogo, n, ps.extract(ps.files['/_movies/%s.m2v' % n]), saida))
        for x in fila:
            print(x.result(), flush=True)
    print('OK: %d videos em %s' % (len(nomes), saida))


if __name__ == '__main__':
    main()
