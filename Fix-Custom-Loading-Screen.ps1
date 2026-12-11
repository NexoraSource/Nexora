[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
if (-not ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -NoExit -File `"$PSCommandPath`"" -Wait
    exit
}
if (Get-Process ShooterGame -ErrorAction SilentlyContinue) {
    throw 'Close ARK completely, then run this repair again.'
}
$movie = 'C:\Program Files (x86)\Steam\steamapps\common\ARK\ShooterGame\Content\Movies\LoadingScreen.wmv'
if (-not (Test-Path -LiteralPath $movie)) { throw "Loading screen file not found: $movie" }
& icacls.exe $movie /reset
if ($LASTEXITCODE -ne 0) { throw 'Windows could not restore the normal file permissions.' }
Get-FileHash -LiteralPath $movie -Algorithm SHA256 | Out-Null
Write-Host 'Fixed LoadingScreen.wmv permissions. Start ARK and test it now.' -ForegroundColor Green
