# One-shot setup for the voice-stack upgrade (2026-12-13).
#
# Installs everything the new stack needs, idempotently:
#   1) piper TTS container (Wyoming, port 10200, zh_CN-huayan-medium)
#   2) Python 3.13 venv in services\pc-voice\.venv + sherpa-onnx / numpy / sounddevice
#   3) sherpa-onnx KWS model (38 MB) + keywords.txt generated from keywords_raw.txt
#   4) read-only self check (tools\voice_check.py)
#
# Needs network (Clash on) and Docker Desktop running. ASCII only (PS 5.1).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\setup_voice_stack.ps1
#   powershell -ExecutionPolicy Bypass -File tools\setup_voice_stack.ps1 -Force
#   powershell -ExecutionPolicy Bypass -File tools\setup_voice_stack.ps1 -SkipPiper -SkipPip -SkipModel
param(
    [switch]$SkipPiper,
    [switch]$SkipPip,
    [switch]$SkipModel,
    [switch]$SkipCheck,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$Repo = Split-Path -Parent $PSScriptRoot
$PcVoice = Join-Path $Repo 'services\pc-voice'
$Venv = Join-Path $PcVoice '.venv'
$VenvPy = Join-Path $Venv 'Scripts\python.exe'
$ModelDir = Join-Path $PcVoice 'models\kws'
$KeywordsRaw = Join-Path $PcVoice 'keywords_raw.txt'
$KwsTool = Join-Path $PcVoice 'kws_sherpa.py'
$ModelUrl = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20.tar.bz2'
$CondaPy = 'C:\ProgramData\miniconda3\python.exe'

function Say($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) }
function Fail($msg) { Say ('FAILED: ' + $msg); exit 1 }

function Test-Port([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1', $Port); return $true }
    catch { return $false }
    finally { $client.Close() }
}

function Get-Docker {
    $cmd = Get-Command docker -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $full = 'C:\Program Files\Docker\Docker\resources\bin\docker.exe'
    if (Test-Path $full) { return $full }
    throw 'docker.exe not found (is Docker Desktop installed?)'
}

# --------------------------------------------------------------- 1) piper
if (-not $SkipPiper) {
    Say 'STEP 1/4  piper TTS container (port 10200)'
    $docker = Get-Docker
    Push-Location $Repo
    & $docker compose up -d piper 2>&1 | ForEach-Object { Write-Host ('  ' + $_) }
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { Fail 'docker compose up -d piper' }

    $up = $false
    for ($i = 0; $i -lt 60; $i++) {
        if (Test-Port 10200) { $up = $true; break }
        Start-Sleep -Seconds 2
    }
    if ($up) { Say 'piper is listening on 10200' }
    else { Say 'WARN piper not listening yet - first start downloads the voice; check: docker logs piper' }
}

# --------------------------------------------------------------- 2) venv
if (-not $SkipPip) {
    Say 'STEP 2/4  Python 3.13 venv + sherpa-onnx'
    if (-not (Test-Path $VenvPy)) {
        if (-not (Test-Path $CondaPy)) { Fail ('no python 3.13 at ' + $CondaPy) }
        Say 'creating venv (miniconda 3.13)'
        & $CondaPy -m venv $Venv
        if ($LASTEXITCODE -ne 0) { Fail 'python -m venv' }
    } else {
        Say 'venv already exists, reusing'
    }
    & $VenvPy -m pip install --upgrade pip 2>&1 | Select-Object -Last 1 | ForEach-Object { Write-Host ('  ' + $_) }
    Say 'installing sherpa-onnx numpy sounddevice (may take a few minutes)'
    & $VenvPy -m pip install sherpa-onnx numpy sounddevice 2>&1 | ForEach-Object { Write-Host ('  ' + $_) }
    if ($LASTEXITCODE -ne 0) { Fail 'pip install (slow? retry with: -i https://pypi.tuna.tsinghua.edu.cn/simple)' }
    & $VenvPy -c "import sherpa_onnx, numpy, sounddevice; print('deps ok')"
    if ($LASTEXITCODE -ne 0) { Fail 'import check' }
}

# --------------------------------------------------------------- 3) model
if (-not $SkipModel) {
    Say 'STEP 3/4  KWS model + keywords.txt'
    if (-not (Test-Path $ModelDir)) { New-Item -ItemType Directory -Path $ModelDir -Force | Out-Null }
    $haveEncoder = Get-ChildItem $ModelDir -Filter 'encoder*.onnx' -ErrorAction SilentlyContinue
    if ($haveEncoder -and -not $Force) {
        Say 'model files already present, skipping download'
    } else {
        $tarball = Join-Path $env:TEMP 'sherpa-kws-model.tar.bz2'
        Say ('downloading ' + $ModelUrl)
        $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
        if ($curl) {
            & curl.exe -L --fail -o $tarball $ModelUrl
        } else {
            Invoke-WebRequest -Uri $ModelUrl -OutFile $tarball
        }
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $tarball)) { Fail 'model download' }
        & tar.exe -xf $tarball -C $ModelDir --strip-components=1
        if ($LASTEXITCODE -ne 0) { Fail 'tar extract' }
        Remove-Item $tarball -Force
        Say 'model extracted'
    }
    if (-not (Test-Path $VenvPy)) { Fail 'venv missing, cannot generate keywords' }
    & $VenvPy $KwsTool --model-dir $ModelDir --make-keywords $KeywordsRaw (Join-Path $ModelDir 'keywords.txt')
    if ($LASTEXITCODE -ne 0) { Fail 'text2token' }
    Say 'keywords.txt:'
    Get-Content (Join-Path $ModelDir 'keywords.txt') -Encoding UTF8 | ForEach-Object { Write-Host ('  ' + $_) }
}

# --------------------------------------------------------------- 4) check
if (-not $SkipCheck) {
    Say 'STEP 4/4  self check'
    & py (Join-Path $Repo 'tools\voice_check.py')
}

Say 'done. Next: switch the engine and restart the daemon when you are ready:'
Say '  set "wake_engine": "sherpa" in services\pc-voice\config.json'
Say '  py tools\pc_voice_supervisor.py --stop      (then start it again)'
