param(
    [string]$GameDir = ''
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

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

$GameDir = Resolve-GameDir $GameDir
$running = Get-Process gow1, gow2, gamesel -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$GameDir\*" }
if ($running) {
    throw 'Feche o jogo (gamesel.exe / gow1.exe / gow2.exe) antes de desinstalar.'
}

$ptbrManifestPath = Join-Path $GameDir 'mods\ptbr_manifesto.json'
$files = New-Object System.Collections.Generic.List[string]

if (Test-Path $ptbrManifestPath) {
    $manifest = Get-Content $ptbrManifestPath -Raw | ConvertFrom-Json
    foreach ($k in $manifest.PSObject.Properties.Name) {
        $files.Add($k.Replace('/', '\'))
    }
} else {
    foreach ($w in @(
        'mods\gow1\wad\r_perm.wad_ps3',
        'mods\gow1\wad\r_shell.wad_ps3',
        'mods\gow2\wad\r_perma.wad_ps3',
        'mods\gow2\wad\r_shella.wad_ps3'
    )) { $files.Add($w) }
    foreach ($jogo in @('gow1', 'gow2')) {
        $srtDir = Join-Path $Root "input\legendas\$jogo"
        if (Test-Path $srtDir) {
            foreach ($s in Get-ChildItem $srtDir -Filter '*.srt' -File) {
                $files.Add("mods\$jogo\_movies\$($s.BaseName).m2v")
            }
        }
    }
}

$removed = 0
foreach ($rel in $files) {
    $dst = Join-Path $GameDir $rel
    if (Test-Path $dst) {
        Remove-Item $dst -Force
        Write-Host "  [REMOVIDO] $rel" -ForegroundColor Yellow
        $removed++
    }
}
if (Test-Path $ptbrManifestPath) {
    Remove-Item $ptbrManifestPath -Force
}

Write-Host ''
Write-Host "Desinstalacao concluida! $removed arquivos removidos. Outros mods foram preservados." -ForegroundColor Green
