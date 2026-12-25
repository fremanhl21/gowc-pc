param(
    [string]$GameDir = '',
    [string]$IsoPath = '',
    [switch]$ComCutscenes,
    [switch]$SemCutscenes,
    [switch]$ManterTemporarios
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host '============================================================' -ForegroundColor Cyan
Write-Host '  God of War Collection PC (GoW 1 + GoW 2) - PT-BR v1.3' -ForegroundColor Cyan
Write-Host '  Gerador e Instalador Limpo (a partir da sua ISO PS3)' -ForegroundColor Cyan
Write-Host '============================================================' -ForegroundColor Cyan
Write-Host ''

function Resolve-GameDir([string]$Hint) {
    $candidates = @()
    if ($Hint) { $candidates += $Hint.Trim().Trim('"') }
    $parent = Split-Path -Parent $Root
    if ($parent) { $candidates += $parent }
    $candidates += $Root
    $candidates += 'C:\Games\GOWC-PC'
    foreach ($c in $candidates) {
        if ($c -and (Test-Path (Join-Path $c 'gamesel.exe'))) {
            return (Resolve-Path $c).Path
        }
    }
    $asked = (Read-Host 'Informe o caminho da pasta do GOWC-PC (onde fica gamesel.exe)').Trim().Trim('"')
    if (-not $asked -or -not (Test-Path (Join-Path $asked 'gamesel.exe'))) {
        throw "gamesel.exe nao encontrado em: $asked"
    }
    return (Resolve-Path $asked).Path
}

function Resolve-IsoPath([string]$Hint, [string]$GDir) {
    if ($Hint) {
        $p = $Hint.Trim().Trim('"')
        if (Test-Path $p -PathType Leaf) { return (Resolve-Path $p).Path }
    }
    $ini = Join-Path $GDir 'gowc.ini'
    if (Test-Path $ini) {
        foreach ($line in Get-Content $ini) {
            if ($line -match '^\s*disc\s*=\s*(.+?)\s*$') {
                $val = $Matches[1].Trim().Trim('"')
                if (-not [IO.Path]::IsPathRooted($val)) {
                    $val = Join-Path $GDir $val
                }
                if (Test-Path $val -PathType Leaf) {
                    return (Resolve-Path $val).Path
                }
            }
        }
    }
    $asked = (Read-Host 'Informe o caminho completo da ISO PS3 (God of War Collection USA/Asia)').Trim().Trim('"')
    if (-not $asked -or -not (Test-Path $asked -PathType Leaf)) {
        throw "ISO nao encontrada em: $asked"
    }
    return (Resolve-Path $asked).Path
}

function Find-Python3 {
    foreach ($cmd in @(@('python'), @('py', '-3'))) {
        try {
            $exe = $cmd[0]
            $extra = if ($cmd.Count -gt 1) { @($cmd[1..($cmd.Count - 1)]) } else { @() }
            $out = & $exe @extra -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out) {
                $parts = $out.Trim().Split('.')
                if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 10) {
                    return @{ Exe = $exe; Args = $extra; Version = $out.Trim() }
                }
            }
        } catch {}
    }
    throw 'Python 3.10+ nao encontrado no PATH. Instale em https://www.python.org/downloads/ (marque Add Python to PATH).'
}

$GameDir = Resolve-GameDir $GameDir
Write-Host "Pasta do jogo: $GameDir" -ForegroundColor White

$running = Get-Process gow1, gow2, gamesel -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$GameDir\*" }
if ($running) {
    throw 'Feche o jogo (gamesel.exe / gow1.exe / gow2.exe) antes de instalar.'
}

$IsoPath = Resolve-IsoPath $IsoPath $GameDir
Write-Host "ISO PS3:       $IsoPath" -ForegroundColor White

$py = Find-Python3
Write-Host "Python:        $($py.Version) ($($py.Exe))" -ForegroundColor White
Write-Host ''

if ($ComCutscenes -and $SemCutscenes) {
    throw 'Nao use -ComCutscenes e -SemCutscenes ao mesmo tempo.'
}
if ($ComCutscenes) {
    $incluirVideos = $true
} elseif ($SemCutscenes) {
    $incluirVideos = $false
} else {
    Write-Host 'Escolha o modo de instalacao:' -ForegroundColor Yellow
    Write-Host '  [1] Somente textos, menus e fontes PT-BR (rapido, ~10 s, ~100 MB)'
    Write-Host '  [2] Textos/menus + 67 cutscenes legendadas PT-BR (opcional; requer FFmpeg, ~3,4 GB livres)'
    Write-Host ''
    $escolha = (Read-Host 'Digite 1 ou 2 [padrao: 1]').Trim()
    $incluirVideos = ($escolha -eq '2')
}

if ($incluirVideos) {
    $ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if (-not $ff) {
        throw 'FFmpeg nao encontrado no PATH. Instale com: winget install Gyan.FFmpeg (e reabra o terminal) ou escolha a opcao [1].'
    }
    Write-Host "FFmpeg:        $($ff.Source)" -ForegroundColor White
}

$minBytes = if ($incluirVideos) { 3.6GB } else { 200MB }
$livre = (Get-Item $GameDir).PSDrive.Free
if ($livre -lt $minBytes) {
    throw ('Espaco insuficiente no disco do jogo. Necessario ~{0:N1} GB, livre {1:N1} GB.' -f ($minBytes / 1GB), ($livre / 1GB))
}

$env:GOWC_ISO_PATH = $IsoPath
$ferr = Join-Path $Root 'input\ferramentas'

function Invoke-PyScript([string]$ScriptName, [string[]]$ScriptArgs = @()) {
    $scriptPath = Join-Path $ferr $ScriptName
    & $py.Exe @($py.Args) $scriptPath @ScriptArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao executar $ScriptName (codigo $LASTEXITCODE)."
    }
}

Write-Host ''
Write-Host '[1/4] Extraindo os 4 WADs originais da ISO (somente leitura)...' -ForegroundColor Cyan
Invoke-PyScript 'iso_psarc.py'

Write-Host ''
Write-Host '[2/4] Gerando os 4 WADs traduzidos em PT-BR com fontes HD...' -ForegroundColor Cyan
Invoke-PyScript 'construir.py'

if ($incluirVideos) {
    Write-Host ''
    Write-Host '[3/4] Queimando legendas PT-BR nas 67 cutscenes (GoW 1 + GoW 2)...' -ForegroundColor Cyan
    Write-Host '      Isso pode levar alguns minutos.' -ForegroundColor DarkGray
    Invoke-PyScript 'legendas.py' @('gow1')
    Invoke-PyScript 'legendas.py' @('gow2')
} else {
    Write-Host ''
    Write-Host '[3/4] Cutscenes legendadas puladas (modo somente textos/menus).' -ForegroundColor DarkGray
}

Write-Host ''
Write-Host '[4/4] Instalando arquivos em mods\ e conferindo SHA-256...' -ForegroundColor Cyan
$outMods = Join-Path $Root 'output\arquivos\mods'
$wadManifestPath = Join-Path $Root 'output\manifesto.json'
$wadManifest = Get-Content $wadManifestPath -Raw | ConvertFrom-Json

$arquivos = Get-ChildItem $outMods -Recurse -File | Sort-Object FullName
if ($arquivos.Count -eq 0) {
    throw "Nenhum arquivo gerado em $outMods"
}

$installedManifest = [ordered]@{}
foreach ($f in $arquivos) {
    $relInsideMods = $f.FullName.Substring($outMods.Length).TrimStart('\')
    $relKey = ('mods/' + $relInsideMods.Replace('\', '/'))
    $srcHash = (Get-FileHash $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()

    if ($wadManifest.PSObject.Properties.Name -contains $relKey) {
        $expHash = $wadManifest.$relKey.sha256.ToLowerInvariant()
        if ($srcHash -ne $expHash) {
            throw "SHA-256 do WAD gerado nao confere com manifesto: $relKey"
        }
    }

    $dst = Join-Path $GameDir ('mods\' + $relInsideMods)
    $dstDir = Split-Path -Parent $dst
    if (-not (Test-Path $dstDir)) {
        New-Item -ItemType Directory -Path $dstDir -Force | Out-Null
    }
    Copy-Item $f.FullName $dst -Force
    $dstHash = (Get-FileHash $dst -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($dstHash -ne $srcHash) {
        throw "SHA-256 apos copia nao confere: $dst"
    }
    $installedManifest[$relKey] = @{ sha256 = $dstHash; size = $f.Length }
    Write-Host "  [OK] $relKey" -ForegroundColor Green
}

$ptbrManifestPath = Join-Path $GameDir 'mods\ptbr_manifesto.json'
$jsonOut = $installedManifest | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText($ptbrManifestPath, $jsonOut, [Text.UTF8Encoding]::new($false))

if (-not $ManterTemporarios) {
    foreach ($tmpDir in @((Join-Path $Root 'input\originais'), (Join-Path $Root 'output'))) {
        if (Test-Path $tmpDir) {
            Remove-Item -Recurse -Force $tmpDir
        }
    }
}

Write-Host ''
Write-Host "Instalacao concluida! $($arquivos.Count) arquivos instalados em $GameDir\mods\." -ForegroundColor Green
Write-Host 'A ISO original nao foi modificada. Para remover depois, execute DESINSTALAR.bat.' -ForegroundColor Yellow
