# Tradução PT-BR v1.3 — God of War Collection PC (GoW 1 + GoW 2)

> **Optional community mod / translation generator (Brazilian Portuguese).**  
> This package contains **zero copyrighted game assets** (no WADs, fonts, textures, or videos from Sony/Santa Monica). All modded files are generated locally from your own legal copy of the PS3 ISO (`BCUS98229`).

Tradução completa em português do Brasil para o port nativo de PC (**GOWC-PC**), cobrindo **God of War 1** e **God of War 2**, sem alterar a ISO original (tudo vai na pasta `mods\`).

---

## O que está incluído

- **God of War 1 (100% dos textos in-game):**
  - 397 mensagens (`msgs_en.txt`): tutoriais, dicas, placas/diálogos R2, locais, armas, magias, golpes, Tesouros, Desafio dos Deuses e Cemitério de Personagens.
  - 113 textos fixos do menu principal (`FLP_Shell`) + 199 textos fixos e 50 strings ActionScript do HUD/pausa/melhorias (`FLP_HUD`).
  - Fonte HD nativa expandida (`512x512`) com todos os 24 acentos PT-BR (`Á À Â Ã Ç É Ê Í Ó Ô Õ Ú á à â ã ç é ê í ó ô õ ú`).
- **God of War 2 (100% dos textos in-game):**
  - 807 mensagens (`MSGS_TXT`): menus, pausa, opções, Memory Card, Status, melhorias, armas, magias, relíquias, golpes, Urnas, Trajes, Desafio dos Titãs, Arena dos Destinos, tutoriais, dicas e placas.
  - Fonte HD nativa (`GodOfWarEurope`) completada com `Ã Õ ã õ` usando o til nativo do jogo.
- **Cutscenes legendadas em PT-BR (opcional no instalador):**
  - 36 vídeos do GoW 1 (430 legendas) + 31 vídeos do GoW 2 (386 legendas) = **67 vídeos / 816 legendas** cobrindo todas as cutscenes em vídeo que possuem fala, além da tradução dos letreiros (*Three Weeks Earlier*, *The End Begins...*).

---

## Requisitos

- **God of War Collection PC (GOWC-PC)** instalado com a ISO americana/asiática do PS3 (`BCUS98229`, `God of War Collection (USA, Asia) (v01.00).iso`) configurada no `gowc.ini`.
- **Python 3.10+** no `PATH` (usa apenas biblioteca padrão — não precisa instalar nenhum pacote `pip`).
- **FFmpeg** no `PATH` *(somente se você escolher instalar também as legendas nas 67 cutscenes; para instalar: `winget install Gyan.FFmpeg`)*.

---

## Como instalar

1. Extraia o ZIP em qualquer pasta (por exemplo, dentro da pasta do seu `GOWC-PC`).
2. Feche o jogo (`gamesel.exe`, `gow1.exe`, `gow2.exe`).
3. Dê duplo clique em **`GERAR_E_INSTALAR.bat`**.
4. O instalador detecta automaticamente a pasta do jogo e a ISO a partir do `gowc.ini` (ou pede o caminho caso não encontre) e pergunta qual modo você quer:
   - **`[1]` Somente textos, menus e fontes PT-BR** — leva ~10 segundos e ocupa ~100 MB em `mods\`.
   - **`[2]` Textos/menus + 67 cutscenes legendadas PT-BR** — requer FFmpeg no `PATH`, ocupa ~3,4 GB em `mods\` e leva alguns minutos para gerar os vídeos.
5. Ao concluir, os arquivos temporários são limpos automaticamente e o jogo já abre em PT-BR pelo `gamesel.exe`.

> **Modo linha de comando (sem perguntas):**
> ```powershell
> powershell -NoProfile -ExecutionPolicy Bypass -File .\gerar_e_instalar.ps1 -GameDir "C:\Games\GOWC-PC" -SemCutscenes
> # ou -ComCutscenes para incluir os 67 videos legendados
> ```

---

## Como desinstalar

Execute **`DESINSTALAR.bat`** com o jogo fechado. Ele remove apenas os arquivos registrados em `mods\ptbr_manifesto.json`, preservando outros mods e deixando a ISO original intacta.

---

## Observações e limitações

- A versão americana (`BCUS98229`) não tem sistema nativo de legendas para cutscenes; por isso, na opção com cutscenes, as legendas são gravadas na imagem dos vídeos `.m2v` (hardsub). Para jogar sem legendas mantendo os menus em PT-BR, basta apagar `mods\gow1\_movies` e `mods\gow2\_movies`.
- Diálogos em tempo real dentro das fases (fora dos vídeos `.m2v`) não são vídeos e continuam sem legenda.
- Troféus (`TROPHY.TRP`) e o menu **F1** do port de PC não são alterados.
- Detalhes técnicos completos das ferramentas e do formato dos WADs/FLPs/fontes estão em [`input/DOCUMENTACAO.md`](input/DOCUMENTACAO.md).
