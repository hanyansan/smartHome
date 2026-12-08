# Install Git for Windows -- needed to put this repo under version control.
#
# Why not winget: winget did install Docker Desktop (tools\install_docker_ha.ps1), but on this
# machine it hangs forever with no CPU and no traffic for some packages (Microsoft.WSL) and it
# hides progress. A direct GitHub download + Inno Setup /VERYSILENT is deterministic and its
# exit code is visible. Logs to logs\git-install.log.
# ASCII only (Windows PowerShell 5.1 mis-reads BOM-less UTF-8 as ANSI).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\install_git.ps1
#   powershell -ExecutionPolicy Bypass -File tools\install_git.ps1 -Installer "C:\path\Git-2.56.1.2-64-bit.exe"
param(
    [switch]$Elevated,
    [string]$Installer = ''
)

$ErrorActionPreference = 'Continue'
$Repo = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $Repo 'logs'
if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }
$Log = Join-Path $LogDir 'git-install.log'

function Say($m) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $m) }
function GitExe {
    $c = @('C:\Program Files\Git\cmd\git.exe', 'C:\Program Files (x86)\Git\cmd\git.exe') |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $c) { $g = Get-Command git -ErrorAction SilentlyContinue; if ($g) { $c = $g.Source } }
    $c
}

$existing = GitExe
if ($existing) {
    Say ('git already installed: ' + (& $existing --version) + ' -> ' + $existing)
    Say 'nothing to do'
    exit 0
}

# --- 1) get the installer
if (-not $Installer) {
    $ProgressPreference = 'SilentlyContinue'
    $url = ''
    try {
        Say 'resolving latest git-for-windows release (GitHub API)'
        $r = Invoke-RestMethod -Uri 'https://api.github.com/repos/git-for-windows/git/releases/latest' `
            -UseBasicParsing -TimeoutSec 25 -Headers @{ 'User-Agent' = 'ps' }
        $asset = $r.assets | Where-Object { $_.name -like '*64-bit.exe' -and $_.name -notlike '*Portable*' } | Select-Object -First 1
        if (-not $asset) { throw 'no 64-bit installer asset in the latest release' }
        $url = $asset.browser_download_url
        $Installer = Join-Path $env:TEMP $asset.name
        Say ('latest: ' + $r.tag_name + ' / ' + $asset.name + ' (' + [math]::Round($asset.size / 1MB, 1) + ' MB)')
    } catch {
        Say ('API failed (' + $_.Exception.Message + '), falling back to 2.56.1.2')
        $url = 'https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/Git-2.56.1.2-64-bit.exe'
        $Installer = Join-Path $env:TEMP 'Git-2.56.1.2-64-bit.exe'
    }

    if (Test-Path -LiteralPath $Installer) {
        Say ('already downloaded: ' + [math]::Round((Get-Item -LiteralPath $Installer).Length / 1MB, 1) + ' MB -> ' + $Installer)
    } else {
        Say ('downloading -> ' + $Installer + '  (about 1 MB/s on this link)')
        & curl.exe -L --fail --retry 3 --no-progress-meter -o $Installer $url
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $Installer)) { Say 'download failed'; exit 1 }
        Say ('downloaded: ' + [math]::Round((Get-Item -LiteralPath $Installer).Length / 1MB, 1) + ' MB')
    }
}

# --- 2) install (writes to C:\Program Files, so it needs admin)
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    Say 'needs admin: re-launching elevated (accept the UAC prompt) ...'
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath, '-Elevated', '-Installer', $Installer)
    $p = Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $argList -Wait -PassThru
    Say ('elevated run finished, exit code ' + $p.ExitCode)
    $g = GitExe
    if ($g) { Say ('git: ' + (& $g --version) + ' -> ' + $g) } else { Say 'git not found at the usual install paths' }
    if (Test-Path -LiteralPath $Log) { Say '--- log tail ---'; Get-Content -LiteralPath $Log -Tail 25 }
    exit $p.ExitCode
}

Start-Transcript -Path $Log -Force | Out-Null
try {
    Say ('step 1: silent install of ' + (Split-Path -Leaf $Installer))
    $p = Start-Process -FilePath $Installer -Wait -PassThru -ArgumentList @(
        '/VERYSILENT', '/NORESTART', '/NOCANCEL', '/SP-', '/CLOSEAPPLICATIONS', '/RESTARTAPPLICATIONS'
    )
    Say ('installer exit code: ' + $p.ExitCode + '  (0 = ok, 3010 = ok + reboot wanted)')

    Say 'step 2: verify'
    $g = GitExe
    if ($g) { Say ('git: ' + (& $g --version) + ' -> ' + $g) } else { Say 'git.exe NOT found under C:\Program Files\Git\cmd' }
    $machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    Say ('system PATH contains Git\cmd: ' + [bool]($machinePath -like '*Git*cmd*'))

    Say 'Next: close and reopen the terminal so PATH is picked up, then: git --version'
    Say 'Then in the repo: git init -b main ; git add . ; git status --short (no secrets!) ; git commit'
}
finally {
    Stop-Transcript | Out-Null
}
