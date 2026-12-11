# Nexora v1.0 - Nuitka build + Inno Setup installer
# Use -CheckOnly to validate prerequisites without compiling or downloading.
param([switch]$RefreshPreviews, [string]$PythonPath, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$folder = $PSScriptRoot
$source = Join-Path $folder 'Nexora.pyw'
$icon = Join-Path $folder 'Nexora.ico'
$logo = Join-Path $folder 'Nexora Logo.png'
$existingAssetBundle = Join-Path $folder 'Nexora.assets'
$hasExistingAssetBundle = Test-Path -LiteralPath $existingAssetBundle -PathType Leaf
$paintPreview = Join-Path (Join-Path $folder 'assets') 'Paints-preview.png'
$noScopePreview = Join-Path (Join-Path $folder 'assets') 'noscope_preview.png'
$terms = Join-Path $folder 'Nexora-Terms.txt'
$iss = Join-Path $folder 'Nexora-Setup.iss'
$buildFolder = Join-Path $folder 'build'
$installerFolder = Join-Path $folder 'installer'
$distFolder = Join-Path $buildFolder 'Nexora.dist'
$exe = Join-Path $distFolder 'Nexora.exe'
$buildLog = Join-Path $buildFolder 'nuitka-build.log'
$nuitkaReport = Join-Path $buildFolder 'nuitka-compilation-report.xml'
$vigemSetupName = 'ViGEmBus_1.22.0_x64_x86_arm64.exe'
$vigemSetupUrl = 'https://github.com/nefarius/ViGEmBus/releases/download/v1.22.0/ViGEmBus_1.22.0_x64_x86_arm64.exe'
$vigemSetupSha256 = '89220A7865076B342892F98865F3499FB7C4CFD673159E89D352C360FD014C6A'
$vigemSetup = Join-Path (Join-Path $buildFolder 'redist') $vigemSetupName
$vigemLicense = Join-Path $folder 'ViGEmBus-LICENSE.txt'
$localAppDataRoots = @($env:LOCALAPPDATA, [Environment]::GetFolderPath('LocalApplicationData'),
    (Join-Path ([Environment]::GetFolderPath('UserProfile')) 'AppData\Local')) | Where-Object { $_ } | Select-Object -Unique

Write-Host 'Finding Inno Setup compiler...' -ForegroundColor Cyan
$isccCandidates = @()
foreach ($version in @('6', '7')) {
    $installRoots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}) + @($localAppDataRoots | ForEach-Object { Join-Path $_ 'Programs' })
    foreach ($installRoot in $installRoots) {
        if ($installRoot) { $isccCandidates += Join-Path $installRoot "Inno Setup $version\ISCC.exe" }
    }
}
$registryPaths = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1',
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1'
)
foreach ($rp in $registryPaths) {
    $entry = Get-ItemProperty -LiteralPath $rp -ErrorAction SilentlyContinue
    if ($entry.InstallLocation) { $isccCandidates += (Join-Path $entry.InstallLocation 'ISCC.exe') }
}
$cmd = Get-Command 'ISCC.exe' -ErrorAction SilentlyContinue
if ($cmd) { $isccCandidates += $cmd.Source }
$iscc = $isccCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 or 7 was not found. Install it from https://jrsoftware.org/isdl.php, then reopen PowerShell.' }

$requiredFiles = @($source, $icon, $logo, $terms, $iss, $vigemLicense)
if (-not $hasExistingAssetBundle) {
    $requiredFiles += @($paintPreview, (Join-Path $folder 'tools\prepare_package_assets.py'))
}
foreach ($required in $requiredFiles) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Required file missing: $required" }
}
if ($hasExistingAssetBundle) {
    foreach ($assetDir in @('assets\ini-presets','assets\ini-previews')) {
        if (-not (Test-Path -LiteralPath (Join-Path $folder $assetDir) -PathType Container)) { throw "Required source asset folder missing: $assetDir" }
    }
}

Write-Host 'Finding Python...' -ForegroundColor Cyan
$pythonCandidates = @(
    (Join-Path $folder '.venv\Scripts\python.exe')
)
foreach ($localRoot in $localAppDataRoots) {
    foreach ($version in @('312','313')) { $pythonCandidates += Join-Path $localRoot "Programs\Python\Python$version\python.exe" }
}
if ($PythonPath) {
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw "Python executable not found: $PythonPath" }
    $python = (Resolve-Path -LiteralPath $PythonPath).ProviderPath
} else {
    $python = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
}
if (-not $python) {
    $py = Get-Command 'py.exe' -ErrorAction SilentlyContinue
    if ($py) {
        foreach ($version in @('3.12', '3.13')) {
            try {
                $resolvedPython = & $py.Source "-$version" -c 'import sys; print(sys.executable)' 2>$null
                if ($LASTEXITCODE -eq 0 -and $resolvedPython) {
                    $python = ([string]($resolvedPython | Select-Object -Last 1)).Trim()
                    break
                }
            } catch { }
        }
    }
}
if (-not $python) { throw '64-bit Python 3.12/3.13 not found. See HOW TO BUILD.txt or pass -PythonPath with the full python.exe path.' }
& $python -c "import struct, sys; sys.exit(0 if sys.version_info[:2] in ((3,12),(3,13)) and struct.calcsize('P') == 8 else 1)"
if ($LASTEXITCODE -ne 0) { throw 'Use 64-bit Python 3.12 (recommended) or 3.13 for this build.' }
Write-Host "Using Python: $python" -ForegroundColor Cyan
& $python -c "import importlib.util, sys; names=('PyQt6','keyboard','vgamepad','numpy','PIL','pytesseract'); missing=[n for n in names if importlib.util.find_spec(n) is None]; print('Missing Python dependencies: '+', '.join(missing) if missing else 'Application dependencies found.'); sys.exit(bool(missing))"
if ($LASTEXITCODE -ne 0) { throw 'Install requirements-build.txt into the selected Python environment before building. See HOW TO BUILD.txt.' }

# Check required resources before spending time compiling.
$mediaEngineFolder = Join-Path $folder 'tools\media-runtime\imageio_ffmpeg\binaries'
$mediaEngine = Get-ChildItem -LiteralPath $mediaEngineFolder -Filter 'ffmpeg*.exe' -File -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $mediaEngine) { throw 'The bundled media conversion engine is missing from tools\media-runtime.' }
# Keep Nuitka's cache and update check inside the project build folder.
$env:NUITKA_CACHE_DIR = Join-Path $buildFolder 'NuitkaCache'
$env:NUITKA_UPDATE_CHECK = 'never'

# vgamepad loads this DLL by a package-relative path at runtime. Explicitly
# bundle it at the same relative path in the installed standalone folder.
$vigemClient = $null
try {
    # Discover the package directory without importing vgamepad. Importing it
    # connects to ViGEmBus and raises when the driver is absent.
    $vigemPathOutput = & $python -c "from pathlib import Path; import importlib.util; spec=importlib.util.find_spec('vgamepad'); print(Path(next(iter(spec.submodule_search_locations))) / 'win' / 'vigem' / 'client' / 'x64' / 'ViGEmClient.dll' if spec and spec.submodule_search_locations else '')" 2>$null
    if ($LASTEXITCODE -eq 0 -and $vigemPathOutput) {
        $vigemClient = [string]($vigemPathOutput | Select-Object -Last 1)
        $vigemClient = $vigemClient.Trim()
    }
} catch {
    $vigemClient = $null
}
if (-not $vigemClient -or -not (Test-Path -LiteralPath $vigemClient -PathType Leaf)) {
    throw "Could not find vgamepad's ViGEmClient.dll in the selected Python environment: $vigemClient"
}

# Check prerequisites without building, downloading, or installing components.
if ($CheckOnly) {
    if ($hasExistingAssetBundle) {
        $iniSourceAssets = Join-Path $folder 'assets'
        & $python -c "import pathlib,sys,zipfile; p=pathlib.Path(sys.argv[1]); z=zipfile.ZipFile(sys.argv[2]); dirs=(('ini-presets','.ini'),('ini-previews','.png')); source={d:{x.name.casefold() for x in (p/d).glob('*'+ext)} for d,ext in dirs}; bundled={d:{pathlib.PurePosixPath(n).name.casefold() for n in z.namelist() if n.startswith('assets/'+d+'/') and n.lower().endswith(ext)} for d,ext in dirs}; print('Source/Bundled assets:', {d:(len(source[d]),len(bundled[d])) for d,e in dirs}); sys.exit(0 if all(source[d] and source[d]==bundled[d] for d,e in dirs) else 1)" $iniSourceAssets $existingAssetBundle
        if ($LASTEXITCODE -ne 0) { throw 'Nexora.assets is missing the assets/ini-presets/*.ini files.' }
    }
    & $python -c "import importlib.util, sys; names=('nuitka','ordered_set','zstandard'); missing=[n for n in names if importlib.util.find_spec(n) is None]; print('Missing build dependencies: '+', '.join(missing) if missing else 'Build dependencies found.'); sys.exit(bool(missing))"
    if ($LASTEXITCODE -ne 0) { throw 'Install requirements-build.txt into the selected Python environment.' }
    Write-Host 'CHECK PASSED: Python, dependencies, Inno Setup, encoder, controller DLL and required files are available. Nothing was built.' -ForegroundColor Green
    return
}

# Check whether Nuitka is installed without asking it to select a compiler.
# Running `nuitka --version` can trigger a hidden download prompt here, before
# the actual build's --assume-yes-for-downloads option is applied.
Write-Host 'Checking Nuitka installation...' -ForegroundColor Cyan
& $python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('nuitka') else 1)" *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing Nuitka...' -ForegroundColor Yellow
    & $python -m pip install --upgrade nuitka ordered-set zstandard
    if ($LASTEXITCODE -ne 0) { throw 'Could not install Nuitka. Check Python/pip and try again.' }
}

New-Item -ItemType Directory -Force -Path $buildFolder, $installerFolder | Out-Null
$vigemRedistFolder = Split-Path -Parent $vigemSetup
New-Item -ItemType Directory -Force -Path $vigemRedistFolder | Out-Null
$validVigemSetup = $false
if (Test-Path -LiteralPath $vigemSetup -PathType Leaf) {
    $validVigemSetup = (Get-FileHash -LiteralPath $vigemSetup -Algorithm SHA256).Hash -eq $vigemSetupSha256
}
if (-not $validVigemSetup) {
    Write-Host 'Downloading the official ViGEmBus driver installer...' -ForegroundColor Cyan
    $vigemDownload = "$vigemSetup.download"
    try {
        Invoke-WebRequest -Uri $vigemSetupUrl -OutFile $vigemDownload -UseBasicParsing -TimeoutSec 120
        $downloadHash = (Get-FileHash -LiteralPath $vigemDownload -Algorithm SHA256).Hash
        if ($downloadHash -ne $vigemSetupSha256) {
            throw "ViGEmBus installer checksum mismatch. Expected $vigemSetupSha256, got $downloadHash."
        }
        Move-Item -LiteralPath $vigemDownload -Destination $vigemSetup -Force
    } finally {
        if (Test-Path -LiteralPath $vigemDownload -PathType Leaf) {
            Remove-Item -LiteralPath $vigemDownload -Force
        }
    }
} else {
    Write-Host 'Using the verified cached ViGEmBus driver installer.' -ForegroundColor Green
}
if ($hasExistingAssetBundle) {
    $packageRoot = Join-Path $folder 'work\package-assets'
    $assetBundle = Join-Path $packageRoot 'Nexora.assets'
    New-Item -ItemType Directory -Force -Path $packageRoot | Out-Null
    $iniSourceAssets = Join-Path $folder 'assets'
    $mergeIniScript = @'
import hashlib, json, sys
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile

existing_bundle, source_assets, output_bundle = map(Path, sys.argv[1:4])
replacements = {
    "assets/ini-presets": source_assets / "ini-presets",
    "assets/ini-previews": source_assets / "ini-previews",
    "assets/brand": source_assets / "brand",
}
for source in replacements.values():
    if not source.is_dir():
        raise SystemExit(f"Missing source asset folder: {source}")
presets = sorted(replacements["assets/ini-presets"].glob("*.ini"))
previews = sorted(replacements["assets/ini-previews"].glob("*.png"))
if not presets or not previews:
    raise SystemExit("INI source presets and preview PNGs must both be present.")

output_bundle.parent.mkdir(parents=True, exist_ok=True)
with ZipFile(existing_bundle, "r") as old:
    try:
        manifest = json.loads(old.read("assets/ini-presets/manifest.json"))
    except (KeyError, ValueError):
        manifest = None
    replace_prefixes = tuple(prefix + "/" for prefix in replacements)
    with ZipFile(output_bundle, "w", ZIP_DEFLATED, compresslevel=6) as new:
        count = 0
        for info in old.infolist():
            name = info.filename
            image_name = PurePosixPath(name).name.casefold()
            if (name.startswith(replace_prefixes) or name.startswith((
                    "assets/scope-restore/", "assets/visual-modifiers/",
                    "assets/deleted-map-landscape/"))
                    or image_name.startswith("credits_")
                    or image_name == "17fe0ac61cd0dc3550797a9f5d447892.webp"):
                continue
            new.writestr(info, old.read(name))
            count += 1
        for prefix, source in replacements.items():
            for path in sorted(source.iterdir()):
                if not path.is_file():
                    continue
                if prefix.endswith("ini-presets") and path.suffix.lower() != ".ini":
                    continue
                if prefix.endswith("ini-previews") and path.suffix.lower() != ".png":
                    continue
                new.write(path, f"{prefix}/{path.name}")
                count += 1
        if manifest is not None:
            bundled = {}
            for prefix, source in replacements.items():
                for path in source.iterdir():
                    if path.is_file():
                        bundled[f"{prefix}/{path.name}"] = path
            for item in manifest.get("files", []):
                path = bundled.get(item.get("archive_path"))
                if path:
                    item["bundled_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            new.writestr("assets/ini-presets/manifest.json", json.dumps(manifest, indent=2).encode("utf-8"))

with ZipFile(output_bundle, "r") as result:
    names = set(result.namelist())
    found_presets = sum(name.startswith("assets/ini-presets/") and name.lower().endswith(".ini") for name in names)
    found_previews = sum(name.startswith("assets/ini-previews/") and name.lower().endswith(".png") for name in names)
    required = {
        "assets/brand/nexora-logo.png", "assets/brand/nexora.ico",
        "assets/classic_camera_preview_1.jpg", "assets/classic_camera_preview_2.jpg",
        "assets/noscope_preview.png", "assets/Paints-preview.png",
    }
    missing = sorted(required - names)
    credit_images = sorted(name for name in names
                           if PurePosixPath(name).name.casefold().startswith("credits_")
                           or PurePosixPath(name).name.casefold() == "17fe0ac61cd0dc3550797a9f5d447892.webp")
    if manifest is not None and "assets/ini-presets/manifest.json" not in names:
        raise SystemExit("The preset manifest was not preserved.")
if missing or credit_images or found_presets != len(presets) or found_previews != len(previews):
    output_bundle.unlink(missing_ok=True)
    raise SystemExit(f"Bundle validation failed: missing={missing}, credit_images={credit_images}, "
                     f"INI presets={found_presets}, previews={found_previews}.")
print(f"Bundled {found_presets} INI presets, {found_previews} previews and brand assets; "
      "credit portraits excluded.")
'@
    $mergeIniScriptPath = Join-Path $packageRoot 'merge_ini_assets.py'
    [IO.File]::WriteAllText($mergeIniScriptPath, $mergeIniScript, [Text.UTF8Encoding]::new($false))
    try {
        & $python $mergeIniScriptPath $existingAssetBundle $iniSourceAssets $assetBundle
        $mergeExitCode = $LASTEXITCODE
    } finally {
        Remove-Item -LiteralPath $mergeIniScriptPath -Force -ErrorAction SilentlyContinue
    }
    if ($mergeExitCode -ne 0) { throw 'Could not merge source INI presets and previews into Nexora.assets.' }
    if ($RefreshPreviews) {
        Write-Warning 'The build uses the repository files already placed in assets/ini-previews; refresh those files before building if needed.'
    }
    Write-Host 'Merged source INI presets and previews into Nexora.assets while retaining the other bundled media.' -ForegroundColor Green
} else {
    $iniPreviewFolder = Join-Path (Join-Path $folder 'assets') 'ini-previews'
    New-Item -ItemType Directory -Force -Path $iniPreviewFolder | Out-Null

    if ($RefreshPreviews) { Write-Warning 'Use the local assets/ini-previews files for this source copy.' }

    Write-Host 'Preparing compact package media (originals are kept)...' -ForegroundColor Cyan
    $packageRoot = Join-Path $folder 'work\package-assets'
    & $python -u (Join-Path $folder 'tools\prepare_package_assets.py') --project $folder --output $packageRoot
    if ($LASTEXITCODE -ne 0) { throw 'Package media preparation failed; original assets are unchanged.' }
    $packageAssets = Join-Path $packageRoot 'assets'
    $iniPreviewFolder = Join-Path $packageAssets 'ini-previews'
    $assetBundle = Join-Path $packageRoot 'Nexora.assets'
    if (Test-Path -LiteralPath $assetBundle -PathType Leaf) { Remove-Item -LiteralPath $assetBundle -Force }
    Add-Type -AssemblyName System.IO.Compression
    $bundleStream = [System.IO.File]::Open($assetBundle, [System.IO.FileMode]::CreateNew,
        [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    $bundleArchive = [System.IO.Compression.ZipArchive]::new(
        $bundleStream, [System.IO.Compression.ZipArchiveMode]::Create, $false)
    try {
        $packedCount = 0
        foreach ($file in Get-ChildItem -LiteralPath $packageAssets -Recurse -File) {
            $relativeAsset = $file.FullName.Substring($packageAssets.Length).TrimStart([char[]]@('\','/'))
            $assetName = [IO.Path]::GetFileName($relativeAsset)
            if ($assetName -match '^(?i)credits_' -or $assetName -ieq '17fe0ac61cd0dc3550797a9f5d447892.webp') { continue }
            $entryName = ('assets/' + $relativeAsset.Replace('\','/'))
            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $bundleArchive, $file.FullName, $entryName,
                [System.IO.Compression.CompressionLevel]::Optimal) | Out-Null
            $packedCount++
        }
    } finally {
        $bundleArchive.Dispose()
        $bundleStream.Dispose()
    }
    if ($packedCount -lt 1 -or -not (Test-Path -LiteralPath $assetBundle -PathType Leaf)) {
        throw 'Nexora.assets was not created correctly.'
    }
    Write-Host "Packed $packedCount media files into Nexora.assets." -ForegroundColor Green
}

Write-Host 'Building Nexora v1.0 with Nuitka (first build can take several minutes)...' -ForegroundColor Cyan
$env:NUITKA_CACHE_DIR = Join-Path $buildFolder 'NuitkaCache'
$env:NUITKA_UPDATE_CHECK = 'never'
$argsNuitka = @(
    '-m', 'nuitka',
    '--assume-yes-for-downloads',
    '--disable-ccache',
    '--mode=standalone',
    '--enable-plugin=pyqt6',
    '--include-qt-plugins=platforms,styles,imageformats,multimedia',
    "--include-data-files=$icon=Nexora.ico",
    "--include-data-files=$logo=Nexora Logo.png",
    "--include-data-files=$assetBundle=Nexora.assets",
    "--include-data-files=$vigemClient=vgamepad/win/vigem/client/x64/ViGEmClient.dll",
    '--windows-console-mode=disable',
    '--windows-uac-admin',
    '--python-flag=no_docstrings',
    "--windows-icon-from-ico=$icon",
    "--output-dir=$buildFolder",
    '--output-filename=Nexora.exe',
    '--company-name=Nexora',
    '--product-name=Nexora v1.0',
    '--file-version=1.0.0.0',
    '--product-version=1.0.0.0',
    '--file-description=Nexora v1.0'
)
$argsNuitka += "--include-data-files=$($mediaEngine.FullName)=tools/ffmpeg.exe"
$mediaLicenses = Join-Path $folder 'tools\media-licenses'
if (Test-Path -LiteralPath $mediaLicenses -PathType Container) {
    $argsNuitka += "--include-data-dir=$mediaLicenses=tools/media-licenses"
}
$paintsFolder = Join-Path $folder "Paints"
$argsNuitka += "--include-data-dir=$paintsFolder=Paints"

if (-not $hasExistingAssetBundle) {
    $previewFiles = @(Get-ChildItem -LiteralPath $iniPreviewFolder -Filter '*.png' -File -ErrorAction SilentlyContinue)
    if ($previewFiles.Count -eq 0) {
        Write-Warning 'No INI preview images are cached; the app can load them online later.'
    }
}
$argsNuitka += "--report=$nuitkaReport"
$argsNuitka += $source
$previousErrorActionPreference = $ErrorActionPreference
try {
    # Windows PowerShell promotes native stderr to red ErrorRecords. Nuitka
    # writes ordinary progress and diagnostics to stderr, so render each line
    # as plain host text while preserving a combined build log.
    $ErrorActionPreference = 'Continue'
    Set-Content -LiteralPath $buildLog -Value '' -Encoding UTF8
    & $python @argsNuitka 2>&1 | ForEach-Object {
        $line = [string]$_
        Add-Content -LiteralPath $buildLog -Value $line -Encoding UTF8
        Write-Host $line
    }
    $nuitkaExitCode = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previousErrorActionPreference
}
if ($nuitkaExitCode -ne 0) { throw "Nuitka build failed (exit code $nuitkaExitCode). See $buildLog and $nuitkaReport." }
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw "Nuitka did not create $exe" }

# Make the INI preset archive explicit in the standalone folder, then inspect it
# before the installer can ship an EXE that silently has no presets.
$distAssetBundle = Join-Path $distFolder 'Nexora.assets'
if (-not (Test-Path -LiteralPath $distAssetBundle -PathType Leaf)) { Copy-Item -LiteralPath $assetBundle -Destination $distAssetBundle }
& $python -c "import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); n=[x for x in z.namelist() if x.startswith('assets/ini-presets/') and x.casefold().endswith('.ini')]; print(f'EXE folder INI presets: {len(n)}'); sys.exit(0 if n else 1)" $distAssetBundle
if ($LASTEXITCODE -ne 0) { throw 'The EXE folder Nexora.assets is missing assets/ini-presets/*.ini; installer was not compiled.' }

Write-Host 'Compiling the installer...' -ForegroundColor Cyan
$installer = Join-Path $installerFolder 'Nexora v1.0 Installer.exe'
if (Test-Path -LiteralPath $installer -PathType Leaf) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fffffff'
    $backupFolder = Join-Path $folder 'Backup Nexora v1.0'
    New-Item -ItemType Directory -Force -Path $backupFolder | Out-Null
    $archive = Join-Path $backupFolder ($stamp + '-previous-Nexora v1.0 Installer.exe')
    Copy-Item -LiteralPath $installer -Destination $archive
}
Push-Location $folder
try { & $iscc $iss } finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed (exit code $LASTEXITCODE)." }
$installer = Join-Path $installerFolder 'Nexora v1.0 Installer.exe'
if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) { throw "Installer not found: $installer" }
$checksumFile = $installer + '.sha256'
$checksum = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath $checksumFile -Value ($checksum + '  ' + [IO.Path]::GetFileName($installer)) -Encoding Ascii
if (-not (Test-Path -LiteralPath $checksumFile -PathType Leaf)) { throw "SHA-256 file was not created: $checksumFile" }
Write-Host "SUCCESS! Installer: $installer" -ForegroundColor Green
Write-Host ('Installer size: {0:N1} MiB' -f ((Get-Item -LiteralPath $installer).Length / 1MB)) -ForegroundColor Green
Write-Host "SHA-256 file: $checksumFile" -ForegroundColor Green
Write-Host "SHA-256: $checksum" -ForegroundColor Green

