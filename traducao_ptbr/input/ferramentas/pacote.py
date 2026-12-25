# -*- coding: utf-8 -*-
"""Gera INSTALAR.bat, instalar.ps1, DESINSTALAR.bat, desinstalar.ps1, LEIA-ME.txt e DOCUMENTACAO.md,
e acrescenta os videos legendados ao manifesto.json (os WADs entram nele pelo construir.py)."""
import hashlib
import json
import os

INSTALAR_BAT = """@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
pause
"""

DESINSTALAR_BAT = """@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0desinstalar.ps1"
pause
"""

INSTALAR_PS1 = r"""param(
    [string]$GameDir = "C:\Games\GOWC-PC"
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  God of War Collection PC (GoW 1 + GoW 2) - PT-BR v1.3" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

if (-not (Test-Path (Join-Path $GameDir "gamesel.exe"))) {
    $GameDir = Read-Host "Informe o caminho da pasta do GOWC-PC (onde fica gamesel.exe)"
}
if (-not (Test-Path (Join-Path $GameDir "gamesel.exe"))) {
    throw "gamesel.exe nao encontrado em: $GameDir"
}

if (Get-Process gow1, gow2, gamesel -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$GameDir\*" }) {
    throw "Feche o jogo antes de instalar."
}

# Confere o pacote antes de copiar qualquer arquivo
$Manifesto = Get-Content (Join-Path $Root "manifesto.json") -Raw | ConvertFrom-Json
$Files = @($Manifesto.PSObject.Properties.Name | ForEach-Object { $_.Replace("/", "\") })
Write-Host "Conferindo $($Files.Count) arquivos do pacote (alguns minutos em HD)..."
function Test-Arquivo([string]$Caminho, [string]$Rel) {
    $esperado = $Manifesto.($Rel.Replace("\", "/")).sha256
    if (-not $esperado) { throw "$Rel nao esta no manifesto.json" }
    if ((Get-FileHash $Caminho -Algorithm SHA256).Hash -ne $esperado) { throw "SHA-256 nao confere: $Caminho" }
}
foreach ($rel in $Files) { Test-Arquivo (Join-Path $Root (Join-Path "arquivos" $rel)) $rel }
$Falta = ($Files | Where-Object { -not (Test-Path (Join-Path $GameDir $_)) } |
    ForEach-Object { $Manifesto.($_.Replace("\", "/")).size } | Measure-Object -Sum).Sum
$Livre = (Get-Item $GameDir).PSDrive.Free
if ($Falta -gt $Livre) { throw ("Faltam {0:N1} GB livres no disco do jogo." -f (($Falta - $Livre) / 1GB)) }

foreach ($rel in $Files) {
    $src = Join-Path $Root (Join-Path "arquivos" $rel)
    $dst = Join-Path $GameDir $rel
    $dstDir = Split-Path -Parent $dst
    if (-not (Test-Path $dstDir)) {
        New-Item -ItemType Directory -Path $dstDir -Force | Out-Null
    }
    Copy-Item $src $dst -Force
    Test-Arquivo $dst $rel
    Write-Host "  [OK] $rel" -ForegroundColor Green
}

Write-Host ""
Write-Host "Instalacao concluida! A ISO original nao foi modificada." -ForegroundColor Green
Write-Host "Inicie gamesel.exe normalmente para jogar God of War 1 e 2 em PT-BR." -ForegroundColor Yellow
"""

DESINSTALAR_PS1 = r"""param(
    [string]$GameDir = "C:\Games\GOWC-PC"
)
$ErrorActionPreference = 'Stop'

if (-not (Test-Path (Join-Path $GameDir "gamesel.exe"))) {
    $GameDir = Read-Host "Informe o caminho da pasta do GOWC-PC (onde fica gamesel.exe)"
}

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Manifesto = Get-Content (Join-Path $Root "manifesto.json") -Raw | ConvertFrom-Json
$Files = @($Manifesto.PSObject.Properties.Name | ForEach-Object { $_.Replace("/", "\") })
if (Get-Process gow1, gow2, gamesel -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$GameDir\*" }) {
    throw "Feche o jogo antes de desinstalar."
}

foreach ($rel in $Files) {
    $dst = Join-Path $GameDir $rel
    if (Test-Path $dst) {
        Remove-Item $dst -Force
        Write-Host "  [REMOVIDO] $rel" -ForegroundColor Yellow
    }
}
Write-Host "Desinstalacao concluida! O jogo voltou ao idioma original da ISO." -ForegroundColor Green
"""

LEIAME = """God of War Collection PC (GoW 1 + GoW 2 - GOWC-PC) - Traducao PT-BR v1.3
=========================================================================

NOVIDADES DESTA VERSAO (v1.3)
-----------------------------
  - Legendas em portugues nas cutscenes em video: 36 do GoW 1 e 31 do GoW 2 (todas as
    que tem fala). As vozes continuam em ingles.
  Para atualizar, basta executar o INSTALAR.bat por cima. Os saves continuam valendo.
  Os videos ocupam cerca de @GB@ GB a mais na pasta mods.

NOVIDADES DA v1.2
-----------------
  - GoW 2: textos que invadiam outros ficaram com letra menor (Status, Itens, Desafio
    dos Titas e Arena dos Destinos), alinhados com os vizinhos.
  - GoW 2: os textos do pergaminho das Urnas cabem no pergaminho.
  - GoW 2: "Total PlayTime" agora e "Tempo de Jogo".

NOVIDADES DA v1.1
-----------------
  - GoW 1: acentos corrigidos nas mensagens, nomes de saves, golpes e melhorias.
  - GoW 1: todos os textos dos menus voltaram a ficar centrados; icones, numeros e
    botoes acompanham o texto, sem sobreposicao.
  - GoW 1: "Select a file to load", "Loading... please wait." e outros avisos que
    continuavam em ingles agora aparecem em portugues.
  - GoW 1 e GoW 2: mensagens largas demais foram encurtadas ou requebradas.
  - GoW 2: Opcoes e botoes dos menus sem texto sobreposto.

Conteudo:
  - God of War 1 (100% do texto in-game traduzido):
    * 397 mensagens em msgs_en.txt (tutoriais, dicas, placas/dialogos R2, locais,
      armas, magias, golpes, Tesouros, Desafio dos Deuses, Cemiterio de Personagens).
    * 113 StaticTexts em FLP_Shell (menu principal, opcoes, controles, Memory Card).
    * 199 StaticTexts + 50 strings ActionScript em FLP_HUD (pausa, morte, save/load,
      coletaveis, telas de conclusao e melhorias de armas/magias).
    * Fonte HD nativa (GodOfWar_0 expandida para 512x512 A8R8G8B8 + 24 glifos PT-BR:
      Á À Â Ã Ç É Ê Í Ó Ô Õ Ú á à â ã ç é ê í ó ô õ ú).

  - God of War 2 (100% do texto in-game traduzido):
    * 807 mensagens em MSGS_TXT (menus principais, pausa, opcoes, Memory Card, Status,
      melhorias, armas, magias, reliquias, golpes, Urnas, Trajes, Desafio dos Titas,
      Arena dos Destinos, tutoriais, dicas, placas e nomes de areas/saves).
    * Fonte HD nativa (GodOfWarEurope 512x512 e 256x256 A8R8G8B8) completada com os
      4 acentos faltantes (Ã Õ ã õ) usando o til nativo do jogo.

  - Cutscenes:
    * A versao americana (BCUS98229) nao tem sistema de legendas, entao elas foram
      gravadas na imagem dos videos e nao podem ser desligadas dentro do jogo. Para
      jogar sem elas, apague mods\\gow1\\_movies e mods\\gow2\\_movies.
    * Os letreiros em ingles ("Three Weeks Earlier", "The End Begins...") continuam na
      imagem, com a traducao acima deles.
    * Cenas com fala feitas em tempo real, dentro da fase, nao sao videos e continuam
      sem legenda.
    * Trofeus (TROPHY.TRP) e o menu F1 do GOWC-PC nao foram alterados.

COMO INSTALAR
-------------
1. Feche o jogo.
2. Execute INSTALAR.bat.
   Os textos (wad) e os videos legendados (_movies) serao copiados para mods\\gow1\\ e
   mods\\gow2\\. O instalador confere todos os arquivos antes e depois de copiar.
   A ISO original nao e alterada.

COMO DESINSTALAR
----------------
Execute DESINSTALAR.bat para remover os arquivos da traducao da pasta mods\\.
"""

DOCUMENTACAO = """# Documentação técnica: God of War Collection PC (GoW 1 + GoW 2) — PT-BR

## Onde fica o texto
- **God of War 2 (`r_perma.wad_ps3` e `r_shella.wad_ps3`)**:
  - `MSGS_TXT` (`r_perma.wad_ps3`, 807 mensagens, UTF-8): concentra 100% dos menus, HUD, melhorias, armas, magias, relíquias, Urnas, Trajes, Desafio dos Titãs, Arena dos Destinos, tutoriais, dicas e inscrições.
  - `FLP_HUDA` (`r_perma.wad_ps3`) e `FLP_ShellA` (`r_shella.wad_ps3`): fontes `GodOfWarEurope` (512×512 e 256×256 A8R8G8B8 Morton-swizzled) com 132 glifos nativos (20/24 acentos PT-BR originais + 4 compostos `Ã Õ ã õ` nos slots de `Ä Ö ä ö`).
- **God of War 1 (`r_perm.wad_ps3` e `r_shell.wad_ps3`)**:
  - `msgs_en.txt` (`r_perm.wad_ps3`, 397 mensagens, **Latin-1**: o GoW 1 lê um byte por letra; só o GoW 2 lê UTF-8): tutoriais, dicas, placas/diálogos R2, áreas, armas/magias/golpes, Tesouros, Desafio dos Deuses e Cemitério de Personagens.
  - `FLP_Shell` (`r_shell.wad_ps3`, 113 StaticTexts / 165 runs): menu principal, opções, controles e mensagens de disco/controle/Memory Card.
  - `FLP_HUD` (`r_perm.wad_ps3`, 199 StaticTexts / 304 runs + 14 blocos ActionScript / 50 strings `PowerUp_TextBox1..7`, também Latin-1): pausa, morte, falha, save/load, coletáveis e melhorias.
  - Os 6 rótulos âncora (`Controller Display`, `Grab`, `Jump`, `Normal Attack`, `Action / Interact`, `Use Magic`) foram preservados intactos para não quebrar o patcher de runtime do `gow1.exe` (`patch_pc_shell` / `patch_pc_hud`).
  - Fonte `GodOfWar_0` expandida de 512×256 para 512×512 A8R8G8B8 (`GFX_GodOfWar_0` height 128→256), adicionando 24 glifos PT-BR (`ÁÀÂÃÇÉÊÍÓÔÕÚáàâãçéêíóôõú`) pixel-perfeitos em `~MD_HUD`/`HUD_0`, `~MD_Shell`/`Shell_0` e `FLP_HUD` (78→102) / `FLP_Shell` (77→101).

## Layout do GoW 1 (`layout_gow1.py`)
- Registro de estilo do DefineText: bit `8` = fonte + altura, `4` = cor, `2` = X, `1` = Y. Cada linha tem X absoluto, calculado para o inglês; a tradução mantém o centro (ou a borda) que a linha tinha.
- Lacunas de 3+ espaços guardam lugar para ícones e números, que são objetos à parte: eles são movidos junto com a lacuna.
- `BINDS`: textos que o `gow1.exe` regrava em inglês pelo índice. A tradução entra em registros novos no fim de p3 e o personagem (p0) aponta para eles; o exe continua gravando no registro antigo, que ninguém desenha.
- `gow1_flp_ajustes.tsv`: textos que precisam de letra menor (`flp`, `st_idx`, `escala`).
- Vibração Sim/Não vem do ActionScript. O tamanho do código não pode mudar, porque o exe confere offsets fixos (`flp_gow1.traduzir_vibracao`).
- Mensagens dinâmicas: até 3 linhas por página (com mais, o jogo fecha a mensagem) e até ~615 unidades de largura; `[*1]` vale por linha. O `qa.py` confere os dois limites.

## Tamanho da letra no GoW 2 (`flp_gow2.py`)
- Quase todo texto de menu do GoW 2 é um texto dinâmico (p4, 0x20 bytes) que mostra a variável `PS2_<id><linha>`: `PS2_4640b` é a 2ª linha da mensagem 4640. `campos()` cruza cada campo com as mensagens que ele mostra.
- `+6` é a altura da letra (altura/1024), `+0x1a` a largura da caixa (twips) e `+0x1e` o alinhamento (0 esquerda, 1 direita, 2 centro).
- `gow2_flp_ajustes.tsv` (`flp`, `campos`, `altura`, `limite`, `motivo`): reduz a letra dos campos listados. `ajustar()` também desce o campo com uma matriz nova no fim de p8, para a linha de base não sair do lugar. O `qa.py` confere se o maior texto de cada campo cabe no `limite`.
- "Tempo de Jogo" (Status) é o único texto fixo traduzido do FLP do GoW 2 (`texto_fixo()`).

## Legendas nas cutscenes
- **Fluxo:** áudio da ISO (`.wav` no GoW 1, `.vpk` no GoW 2) em wav mono de 16 kHz → `transcrever.py` (inglês com tempos) → conferência com os roteiros → tradução nos `.srt` de `input/legendas/<jogo>/` → `legendas.py` → `pacote.py`.
- **Cobertura:** 36 de 53 vídeos do GoW 1 (430 legendas) e 31 de 42 do GoW 2 (386). Os outros 28 não têm fala (só música, gritos e efeitos; conferidos com o modelo `medium.en`).
- **Roteiros** (`input/legendas/referencias/`): FAQs de fãs, usados só para conferir nomes e trechos difíceis. Onde o roteiro e o áudio divergem, vale o áudio. Não vão no pacote.
- **Transcrição:** sem VAD o Whisper inventa frases em trechos só de música ("Thanks for watching!"); com VAD perde falas gritadas. Por isso cada vídeo passou nos dois modos, e os duvidosos também no `medium.en`.
- **Formato dos `.srt`:** até 2 linhas de 46 caracteres e 21 caracteres por segundo. Um bloco que começa com `{alto}` vai para o alto da tela (tradução de letreiro que já está na imagem).
- **Termos:** "the Fates" são as próprias personagens, então "as Irmãs (do Destino)"; os demais seguem o `glossario.tsv` e os menus.
- `python legendas.py gow1|gow2 [nomes...]` grava em `output/arquivos/mods/<jogo>/_movies/`; sem nomes, faz todos os `.srt`. O vídeo precisa manter tamanho, quadros por segundo e número de quadros (a ferramenta confere); o áudio continua o da ISO.
- A taxa máxima é 1,25× a média do original. Um teto fixo de 9000 kb/s borrava os vídeos mais pesados do GoW 2.
- No jogo, o `gowc.log` mostra `fios mods: /_movies/semo01.m2v read from mods/...` quando o vídeo legendado é usado.

## Ferramentas (`input/ferramentas/`)
| Script | Função |
|---|---|
| `iso_psarc.py` | Extrai os 4 WADs originais da ISO PS3 multi-extent/PSARC (somente leitura) |
| `wad.py` | Parser e rebuilder byte-a-byte (round-trip SHA-256) para WADs GoW 1 e GoW 2 |
| `gtf.py` | Decoder/encoder PS3 GTF `0x85` (A8R8G8B8 Morton-swizzled + mipmaps) e writer PNG |
| `fontes_gow2.py` | Composição de `Ã Õ ã õ` na fonte `GodOfWarEurope` + remap `char_to_glyph[256]` |
| `fontes_gow1.py` | Expansão 512×512 + 24 glifos PT-BR em `GodOfWar_0`, GMDL/PS2 mesh e `FlashFont` |
| `flp_gow1.py` | ActionScript do GoW 1 (`PowerUp_TextBox` e Vibração) e parser de `DefineText` usado pelo extrator |
| `flp_tela.py` | Leitor completo do FLP do GoW 1 (textos, campos, sprites, matrizes) |
| `flp_gow2.py` | Leitor completo do FLP do GoW 2, medidor de campos e redução de letra |
| `transcrever.py` | Transcreve o áudio das cutscenes na GPU. Única ferramenta com dependências: `pip install faster-whisper nvidia-cublas-cu12 nvidia-cudnn-cu12` |
| `legendas.py` | Queima as legendas PT-BR (`.srt`) nas cutscenes `.m2v` |
| `layout_gow1.py` | Grava os StaticTexts do GoW 1 com alinhamento, ícones e prompts reposicionados |
| `extrair.py` | Extrai todas as 1.723 unidades de texto para `input/trabalho/*.tsv` |
| `qa.py` | Valida IDs, tags, separadores, códigos internos, âncoras, caracteres da fonte, largura e linhas por página |
| `construir.py` | Compila, re-valida round-trip dos 4 WADs e gera `output/manifesto.json` (rodar `pacote.py` depois) |
| `pacote.py` | Põe os vídeos no manifesto e gera instalador/desinstalador `.bat`/`.ps1`, `LEIA-ME.txt` e esta documentação |
"""


def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(os.path.dirname(base_dir), 'output')
    # videos: um por .srt, nem mais nem menos
    m_path = os.path.join(out_dir, 'manifesto.json')
    with open(m_path, encoding='utf-8') as f:
        manifesto = {k: v for k, v in json.load(f).items() if '/_movies/' not in k}
    total = 0
    for jogo in ('gow1', 'gow2'):
        pasta = os.path.join(out_dir, 'arquivos', 'mods', jogo, '_movies')
        srt = {n[:-4] for n in os.listdir(os.path.join(base_dir, 'legendas', jogo)) if n.endswith('.srt')}
        dif = srt ^ {os.path.splitext(n)[0] for n in os.listdir(pasta)}
        if dif:
            raise SystemExit(f'ERRO: videos e legendas de {jogo} nao batem: {sorted(dif)}')
        for n in sorted(srt):
            caminho = os.path.join(pasta, n + '.m2v')
            with open(caminho, 'rb') as f:
                sha = hashlib.file_digest(f, 'sha256').hexdigest()
            manifesto[f'mods/{jogo}/_movies/{n}.m2v'] = {'sha256': sha, 'size': os.path.getsize(caminho)}
            total += os.path.getsize(caminho)
    with open(m_path, 'w', encoding='utf-8') as f:
        json.dump(manifesto, f, indent=2, sort_keys=True)
    leiame = LEIAME.replace('@GB@', f'{total / 1e9:.1f}'.replace('.', ','))
    for name, content in [
        ('INSTALAR.bat', INSTALAR_BAT),
        ('DESINSTALAR.bat', DESINSTALAR_BAT),
        ('instalar.ps1', INSTALAR_PS1),
        ('desinstalar.ps1', DESINSTALAR_PS1),
        ('LEIA-ME.txt', leiame),
    ]:
        cod = 'utf-8-sig' if name.endswith('.txt') else 'utf-8'
        with open(os.path.join(out_dir, name), 'w', encoding=cod, newline='\r\n') as f:
            f.write(content)
    with open(os.path.join(base_dir, 'DOCUMENTACAO.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(DOCUMENTACAO)
    print(f'Pacote de instalacao e DOCUMENTACAO.md gerados em {out_dir}')


if __name__ == '__main__':
    main()
