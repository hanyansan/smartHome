# Enable WSL2 + VirtualMachinePlatform, then install Docker Desktop.
# Runs elevated (UAC). All messages are ASCII on purpose: Windows PowerShell 5.1
# reads BOM-less UTF-8 as ANSI and can truncate non-ASCII string literals.
$ErrorActionPreference = 'Continue'
$Log = 'C:\Users\Public\install-docker.log'

function Log($msg) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg
    Add-Content -LiteralPath $Log -Value $line -Encoding utf8
    Write-Host $line
}

Set-Content -LiteralPath $Log -Value ("==== start {0} ====" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) -Encoding utf8
Log ("user: " + [Security.Principal.WindowsIdentity]::GetCurrent().Name)
Log ("elevated: " + ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator))

Log '--- 1/3 enable Microsoft-Windows-Subsystem-Linux ---'
$out = & dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart 2>&1
Log (($out | Out-String).Trim())

Log '--- 2/3 enable VirtualMachinePlatform ---'
$out = & dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart 2>&1
Log (($out | Out-String).Trim())

Log '--- 3/3 winget install Docker.DockerDesktop (about 600 MB) ---'
$out = & winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1
Log (($out | Out-String).Trim())

Log ("==== done, exit code {0} ====" -f $LASTEXITCODE)
Log 'If a reboot is required: reboot, then run start.bat (Docker Desktop installs the WSL kernel on first launch).'
Start-Sleep -Seconds 60
