# Check or install the prerequisites for running/building this source package.
# No application build is started by this script.
param([switch]$Install, [switch]$CheckOnly, [switch]$WithOptionalRuntime)
$ErrorActionPreference = 'Stop'
if ($Install -and $CheckOnly) { throw 'Choose -Install or -CheckOnly, not both.' }
$projectFolder = $PSScriptRoot
$localRoots = @($env:LOCALAPPDATA, [Environment]::GetFolderPath('LocalApplicationData'),
    (Join-Path ([Environment]::GetFolderPath('UserProfile')) 'AppData\Local')) | Where-Object { $_ } | Select-Object -Unique
$missingCount = 0

function Write-Status([string]$Name, [bool]$Present, [string]$Detail = '') {
    $label = if ($Present) { 'OK' } else { 'MISSING' }
    $color = if ($Present) { 'Green' } else { 'Yellow' }
    Write-Host "[$label] $Name $Detail" -ForegroundColor $color
    if (-not $Present) { $script:missingCount++ }
}

function Test-Python312([string]$Path) {
    if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    if ($Path -match '(?i)\\WindowsApps\\python(?:3)?\.exe$') { return $false }
    try {
        & $Path -I -c "import sys,struct; sys.exit(0 if sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8 else 1)" 2>$null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}

function Find-Python312 {
    $candidates = @((Join-Path $projectFolder '.venv\Scripts\python.exe'))
    foreach ($localRoot in $localRoots) { $candidates += Join-Path $localRoot 'Programs\Python\Python312\python.exe' }
    if ($env:ProgramFiles) { $candidates += Join-Path $env:ProgramFiles 'Python312\python.exe' }
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        try {
            $output = & $launcher.Source -3.12 -c 'import sys; print(sys.executable)' 2>$null
            if ($LASTEXITCODE -eq 0 -and $output) { $candidates += ([string]($output | Select-Object -Last 1)).Trim() }
        } catch { }
    }
    $onPath = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($onPath) { $candidates += $onPath.Source }
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if (Test-Python312 $candidate) { return $candidate }
    }
    return $null
}

function Find-Inno {
    $paths = @()
    $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}) + @($localRoots | ForEach-Object { Join-Path $_ 'Programs' })
    foreach ($version in @('7','6')) {
        foreach ($root in $roots) { if ($root) { $paths += Join-Path $root "Inno Setup $version\ISCC.exe" } }
        foreach ($registryRoot in @('HKCU:\SOFTWARE', 'HKLM:\SOFTWARE', 'HKLM:\SOFTWARE\WOW6432Node')) {
            $entry = Get-ItemProperty -LiteralPath "$registryRoot\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup ${version}_is1" -ErrorAction SilentlyContinue
            if ($entry.InstallLocation) { $paths += Join-Path $entry.InstallLocation 'ISCC.exe' }
        }
    }
    $onPath = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($onPath) { $paths += $onPath.Source }
    return $paths | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
}

function Install-WingetPackage([string]$Id) {
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw 'Windows App Installer (winget) is missing. Install/update App Installer from https://apps.microsoft.com/detail/9NBLGGH4NNS1, reopen this window, and run setup again. Manual download links are in HOW TO BUILD.txt.'
    }
    Write-Host "Installing $Id ... Windows may request administrator permission." -ForegroundColor Cyan
    & $winget.Source install --id $Id --exact --source winget --silent --accept-package-agreements --accept-source-agreements --disable-interactivity
    $result = $LASTEXITCODE
    if ($result -notin @(0, 1641, 3010)) { throw "Installation failed for $Id (exit $result). Read the output above and retry setup." }
    if ($result -in @(1641, 3010)) { Write-Host 'Windows restart required to finish this component.' -ForegroundColor Yellow }
}

function Find-Tesseract {
    $candidates = @()
    $onPath = Get-Command tesseract.exe -ErrorAction SilentlyContinue
    if ($onPath) { $candidates += $onPath.Source }
    foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($root) { $candidates += Join-Path $root 'Tesseract-OCR\tesseract.exe' }
    }
    foreach ($root in $localRoots) { $candidates += Join-Path $root 'Programs\Tesseract-OCR\tesseract.exe' }
    return $candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
}

function Test-Vigem {
    if (Test-Path -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Services\ViGEmBus') { return $true }
    foreach ($root in @('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')) {
        foreach ($key in @(Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue)) {
            $entry = Get-ItemProperty -LiteralPath $key.PSPath -ErrorAction SilentlyContinue
            if ($entry.DisplayName -match '(?i)ViGEm|gamepad emulation bus') { return $true }
        }
    }
    return $false
}

function Install-Vigem {
    $downloadRoot = Join-Path ([IO.Path]::GetTempPath()) ('Nexora-prerequisites-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $downloadRoot -ErrorAction Stop | Out-Null
    $driver = Join-Path $downloadRoot 'ViGEmBus_1.22.0_x64_x86_arm64.exe'
    $url = 'https://github.com/nefarius/ViGEmBus/releases/download/v1.22.0/ViGEmBus_1.22.0_x64_x86_arm64.exe'
    Write-Host 'Downloading the official controller driver installer...' -ForegroundColor Cyan
    Invoke-WebRequest -Uri $url -OutFile $driver -UseBasicParsing -TimeoutSec 120
    if ((Get-FileHash -LiteralPath $driver -Algorithm SHA256).Hash -ne '89220A7865076B342892F98865F3499FB7C4CFD673159E89D352C360FD014C6A') {
        throw 'Controller driver checksum mismatch; the downloaded file was not run.'
    }
    $job = Start-Process -FilePath $driver -ArgumentList '/exenoui /qn /norestart' -Verb RunAs -WindowStyle Hidden -Wait -PassThru
    if ($job.ExitCode -notin @(0, 1641, 3010)) { throw "Controller driver installation failed (exit $($job.ExitCode))." }
    if ($job.ExitCode -in @(1641,3010)) { Write-Host 'Restart Windows before using controller features.' -ForegroundColor Yellow }
}

Write-Host 'Nexora source requirements' -ForegroundColor Cyan
Write-Host $(if ($Install) { 'Installing missing components. No application build will be started.' } else { 'Check only: nothing will be installed or downloaded.' })
$requiredResources = @('Nexora.pyw','Nexora.assets','Nexora.ico','Nexora Logo.png',
    'Build-Nexora-Setup.ps1','Nexora-Setup.iss','Nexora-Terms.txt','ViGEmBus-LICENSE.txt',
    'requirements-build.txt')
$missingResources = @($requiredResources | Where-Object { -not (Test-Path -LiteralPath (Join-Path $projectFolder $_) -PathType Leaf) })
$encoderFiles = @(Get-ChildItem -LiteralPath (Join-Path $projectFolder 'tools\media-runtime\imageio_ffmpeg\binaries') -Filter 'ffmpeg*.exe' -File -ErrorAction SilentlyContinue)
if ($missingResources.Count -gt 0 -or $encoderFiles.Count -eq 0) {
    throw ('The source folder is incomplete. Extract the complete package, including tools and assets. Missing source files: ' + ($missingResources -join ', ') + $(if ($encoderFiles.Count -eq 0) { '; bundled media encoder' } else { '' }))
}
Write-Status 'Source files and bundled resources' $true
$python = Find-Python312
if (-not $python -and $Install) {
    Install-WingetPackage 'Python.Python.3.12'
    $python = Find-Python312
    if (-not $python) { throw 'Python installed but was not detected. Reopen PowerShell and run setup again.' }
}
Write-Status '64-bit Python 3.12' ([bool]$python) $python

$inno = Find-Inno
if (-not $inno -and $Install) {
    Install-WingetPackage 'JRSoftware.InnoSetup.7'
    $inno = Find-Inno
    if (-not $inno) { throw 'Inno Setup installed but was not detected. Reopen PowerShell and run setup again.' }
}
Write-Status 'Inno Setup' ([bool]$inno) $inno

$requirements = Join-Path $projectFolder 'requirements-build.txt'
if (-not (Test-Path -LiteralPath $requirements -PathType Leaf)) { throw 'requirements-build.txt is missing. Extract the complete source folder.' }
if ($python) {
    $venv = Join-Path $projectFolder '.venv\Scripts\python.exe'
    if ($Install -and -not (Test-Path -LiteralPath $venv -PathType Leaf)) {
        & $python -m venv (Join-Path $projectFolder '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the local Python environment.' }
    }
    if (Test-Path -LiteralPath $venv -PathType Leaf) {
        if (-not (Test-Python312 $venv)) { throw 'The existing .venv uses a different Python. Rename it or select a fresh source folder; setup will not delete it.' }
        $python = $venv
    }
    $probe = "import importlib.metadata as m, pathlib, sys; rows=[s.split('==',1) for s in pathlib.Path(sys.argv[1]).read_text().splitlines() if s.strip() and not s.lstrip().startswith('#')]; missing=[]" + "`nfor name,want in rows:" + "`n try: got=m.version(name)" + "`n except m.PackageNotFoundError: got='not installed'" + "`n if got!=want: missing.append(name+' (have '+got+', need '+want+')')" + "`nprint('\n'.join(missing) if missing else 'Recorded Python package versions are installed.'); sys.exit(bool(missing))"
    $probeOutput = & $python -I -c $probe $requirements
    $packagesOk = $LASTEXITCODE -eq 0
    if (-not $packagesOk -and $Install) {
        Write-Host 'Installing the recorded Python packages in .venv ...' -ForegroundColor Cyan
        & $python -m pip install --upgrade pip
        if ($LASTEXITCODE -ne 0) { throw 'pip update failed. Check internet access and retry.' }
        & $python -m pip install -r $requirements
        if ($LASTEXITCODE -ne 0) { throw 'Python package installation failed. Read the pip error above.' }
        $probeOutput = & $python -I -c $probe $requirements
        $packagesOk = $LASTEXITCODE -eq 0
    }
    Write-Status 'Python packages' $packagesOk
    Write-Host ($probeOutput -join "`n")
} else {
    Write-Status 'Python packages' $false '(requires Python first)'
}

if ($WithOptionalRuntime) {
    $ocr = Find-Tesseract
    if (-not $ocr -and $Install) { Install-WingetPackage 'UB-Mannheim.TesseractOCR'; $ocr = Find-Tesseract }
    Write-Status 'Tesseract OCR (Steak / Antidote)' ([bool]$ocr) $ocr
    $driverOk = Test-Vigem
    if (-not $driverOk -and $Install) { Install-Vigem; $driverOk = Test-Vigem }
    Write-Status 'ViGEmBus controller driver' $driverOk
    Write-Host 'A detected driver may still need a Windows restart before it is usable.'
}

if ($missingCount -gt 0) {
    Write-Host "$missingCount requirement group(s) still missing. Run SETUP-NEXORA.cmd to install them, or use HOW TO BUILD.txt." -ForegroundColor Yellow
    exit 1
}
Write-Host 'Requirements ready. Nuitka downloads its supported compiler tools during the first Python 3.12 build if needed.' -ForegroundColor Green
Write-Host 'To build later: powershell -NoProfile -ExecutionPolicy Bypass -File ".\Build-Nexora-Setup.ps1"' -ForegroundColor Cyan
exit 0
