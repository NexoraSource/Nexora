# Nexora (source edition)

Nexora is a Windows desktop companion app for **ARK: Survival Evolved**. It
bundles visual tweaks, INI presets, HUD overlays, macros, server tools and other
single-player helpers into one local PyQt6 application.

> **Important: this codebase was built largely with AI assistance.**
> Large parts of the code were generated or refactored by AI models and then
> tested by hand. That means it can contain bugs, half-finished features, dead
> ends, inconsistent naming and code that only works on the machine it was
> written on. Read the code before trusting it, keep backups of your game files
> and saves, and expect to fix things. Nothing here is guaranteed to be correct
> or safe for your setup.

Nexora is intended for **single-player use only**. Do not use it on multiplayer
servers. See [Legal and responsibility](#legal-and-responsibility).

The source edition runs without an account, access key, license server, update
check or Discord presence. Everything is local to your PC.

---

## Features

Nexora is a collection of separate tools rather than one automatic mod. The main
areas are:

- **Visuals** — INI presets, custom loading screens, sky textures, inventory
  backgrounds, fonts, texture/glitch patches, material colours and glow.
- **Player / camera** — FOV and sensitivity, crosshair, HUD overlay, classic
  third-person camera, no-scope, Spyglass ESP.
- **Tools** — Deleted Map Landscape, Invisibility Disabler, Omni Tool patches,
  Visual Modifiers, ARK music replacement.
- **Automation** — macros, hotkeys, auto-clickers and the virtual Xbox
  controller.
- **Servers** — Steam Query / A2S browser and favourites helpers.
- **Utilities** — media converter, world save helpers, firewall desync toggle.

Every change that modifies game files is meant to be reversible from the same
page. Keep your own backups anyway.

---

## No prebuilt download

This repository is **source only**. There is no installer attached and no
compiled `.exe` to download. You either:

- run it from source (see [Run from source](#run-from-source)), or
- build the installer yourself (see [Build the installer](#build-the-installer)).

The build script can also bundle the ViGEmBus driver into the installer used by
the virtual controller.

---

## Contents

- [Features](#features)
- [No prebuilt download](#no-prebuilt-download)
- [Requirements](#requirements)
- [Run from source](#run-from-source)
- [Build the installer](#build-the-installer)
- [Project layout](#project-layout)
- [What each part does](#what-each-part-does)
- [Assets and the large `Nexora.assets` file](#assets-and-the-large-nexoraassets-file)
- [Where your data is stored](#where-your-data-is-stored)
- [Privacy](#privacy)
- [Troubleshooting](#troubleshooting)
- [Legal and responsibility](#legal-and-responsibility)
- [License](#license)

---

## Requirements

| Item | Version / notes |
| --- | --- |
| OS | Windows 10 or 11, 64-bit |
| Python | **3.12 (64-bit)** recommended |
| Game | ARK: Survival Evolved (Steam, single-player) |
| Permissions | Administrator on first run (global keyboard hook, firewall rules, driver setup) |
| Optional | Inno Setup 6 (only needed to build the installer) |

Python packages used by the app (see `requirements.txt`):

```
PyQt6==6.11.0
keyboard==0.13.5
vgamepad==0.1.0
numpy==2.5.4
Pillow==13.0.0
pytesseract==0.3.13
```

`requirements-build.txt` adds the build-only tools (Nuitka, ordered-set,
zstandard).

`vgamepad` needs the ViGEmBus driver. The installer can install it; when running
from source, install ViGEmBus manually if you use the virtual-controller
features.

The screen-reading features (auto-heal, timer detection, Auto Steak) also need
**Tesseract OCR**. Nexora offers to install it with `winget` the first time you
use one of those tools; everything else works without it.

---

## Run from source

1. Install 64-bit Python 3.12 and make sure `py -3.12` works.
2. Open a terminal in this folder.
3. Install the runtime dependencies:

   ```bat
   py -3.12 -m pip install -r requirements.txt
   ```

4. Start Nexora:

   ```bat
   py -3.12 Nexora.pyw
   ```

   You can also use `py -3.12 -m nexora` or `python Nexora.pyw`.

Windows will ask for administrator rights — this is required for the global
hotkeys, cursor control and firewall toggle features. The app writes a startup
log to your local Nexora data folder if something fails early.

To check that everything imports without opening the window:

```bat
py -3.12 -c "import nexora.ui"
```

---

## Build the installer

The build uses **Nuitka** (Python → standalone EXE folder) and **Inno Setup**
(standalone EXE → installer).

### One-click

```bat
SETUP-NEXORA.cmd
```

This checks/install prerequisites and can launch the build when it finishes.

### Build only

```bat
BUILD-NEXORA-AND-SHA256.cmd
```

Or run the PowerShell script directly:

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File ".\Build-Nexora-Setup.ps1"
```

Validate the toolchain without a full build:

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File ".\Build-Nexora-Setup.ps1" -CheckOnly
```

Build output:

```
build\Nexora.dist\                    Nuitka standalone app
installer\Nexora v1.0 Installer.exe   Inno Setup installer
installer\Nexora v1.0 Installer.exe.sha256
```

The first build takes several minutes. `build\`, `installer\`, `work\` and
`Backup Nexora v1.0\` are generated folders and are ignored by git.

---

## Project layout

```
Nexora.pyw                  Double-click launcher (no console window).
nexora\                     Application package (all Python source).
assets\                     Runtime media: previews, textures, INI presets.
Paints\                     Bundled paint artwork used by the Paints page.
Nexora.assets               Packed asset bundle read by the app at runtime.
Nexora.ico                  Application / installer icon.
Nexora Logo.png             Logo used by the UI and installer.
Nexora-Terms.txt            Terms shown on first launch and by the installer.
README.md                   This file.
LICENSE                     MIT license for the source code.
requirements.txt            Runtime packages (run from source).
requirements-build.txt      Extra packages for building the installer.
SETUP-NEXORA.cmd            Prerequisite checker/installer (double-click).
Setup-Nexora.ps1            PowerShell implementation of the prerequisite setup.
BUILD-NEXORA-AND-SHA256.cmd One-click build + SHA-256 launcher.
Build-Nexora-Setup.ps1      Nuitka + Inno Setup build script.
Nexora-Setup.iss            Inno Setup installer definition.
tools\                      Packaging helpers and the bundled FFmpeg runtime.
```

`tools\` is not part of the running app. It contains the scripts used to prepare
and package assets, plus a local FFmpeg build used for audio/video conversion.
You can delete it if you only want to run the app, but the build scripts may
expect it.

---

## What each part does

### Entry points

| File | Purpose |
| --- | --- |
| `Nexora.pyw` | Normal double-click entry point; calls `nexora.bootstrap.main()`. |
| `nexora\__main__.py` | Allows `python -m nexora`. |
| `nexora\bootstrap.py` | Startup: dependency check, elevation, single-instance handling, launches the UI. |
| `nexora\config.py` | Central paths, version, defaults, release notes and app-wide constants. |

### UI

| File | Purpose |
| --- | --- |
| `nexora\ui.py` | Main window and almost every page (visuals, settings, tools, overlays, automation). This is the largest source file. |
| `nexora\shell.py` | Reusable window chrome: title bar, icon rail, section list, buttons, theme helpers. |
| `nexora\labels.py` | User-facing text and rename overrides for pages/features. |
| `nexora\action_results.py` | Small helpers that report results of background actions in the UI. |
| `nexora\switches.py` | Converts pairs of Apply/Restore buttons into a single on/off switch. |
| `nexora\settings.py` | Local settings recovery/migration helpers. |

### Game and asset features

| File | Purpose |
| --- | --- |
| `nexora\ark.py` | ARK process/window detection, launching and game-lock helpers. |
| `nexora\assets.py` | Reads `Nexora.assets`, extracts bundled files and manages the local cache. |
| `nexora\asset_colours.py` | Colour/material/texture patching and the material-glow backup logic. |
| `nexora\game_assets.py` | Custom names, fonts, loading screens, textures and other file-level game edits. |
| `nexora\game_config.py` | Reads/writes ARK INI settings (inventory delay and similar). |
| `nexora\paints.py` | Paint collection import/export helpers. |
| `nexora\spyglass.py` | Spyglass ESP implementation and its data handling. |
| `nexora\visual_modifiers.py` | Applies/restores captured "visual modifier" packages. |
| `nexora\visual_modifier_data.py` | Embedded package data for Visual Modifiers (large data module). |
| `nexora\deleted_map_landscape.py` | Hides/restores map landscape files with a manifest-based backup. |
| `nexora\deleted_map_landscape_data.py` | Embedded file index for Deleted Map Landscape. |
| `nexora\scope_restore_data.py` | Embedded original data for No-Scope restore. |
| `nexora\omni_tool.py` | "All Tools"/Dino Scanner patching for the Omni Tool page. |
| `nexora\omni_tool_all_tools_patch.py` | Embedded patch bytes and hashes for Omni Tool. |
| `nexora\ark_music.py` | Replaces/restores ARK OGG music tracks with FFmpeg. |
| `nexora\media.py` | Audio/video conversion helpers and bundled engine discovery. |
| `nexora\world_saves.py` | World save discovery/copy helpers. |

### System, input and networking

| File | Purpose |
| --- | --- |
| `nexora\windows_input.py` | Windows cursor/keyboard input primitives used by automation. |
| `nexora\controllers.py` | Virtual Xbox controller (vgamepad) setup and diagnostics. |
| `nexora\automation.py` | Automation loop helpers. |
| `nexora\macros.py` | Macro model, validation and storage. |
| `nexora\desync.py` | Windows Firewall "desync" toggle, implemented with a PowerShell helper. |
| `nexora\servers.py` | Steam Query / A2S server queries and Steam favourites parsing. |
| `nexora\steam.py` | Steam library/favourites discovery and ARK launch URLs. |
| `nexora\tool_runtime.py` | Shared runtime helpers for tool pages. |
| `nexora\compression.py` | Compression helpers for packaged data. |

### Packaging helpers

| File | Purpose |
| --- | --- |
| `tools\prepare_package_assets.py` | Builds/prepares `Nexora.assets` from `assets\` and `Paints\`. |
| `tools\pack_visual_modifier_patches.py` | Rebuilds the embedded Visual Modifier package data. |
| `tools\media-runtime\` | Local FFmpeg binaries used for conversion. |

---

## Assets and the large `Nexora.assets` file

`Nexora.assets` is the packed archive the running app reads for previews,
presets and captured texture data. It is roughly **480 MB**.

GitHub rejects normal git files larger than **100 MB**, so this repository
already tracks `Nexora.assets` with **Git LFS** (see `.gitattributes`).

Cloning the repo:

```bat
git lfs install
git clone https://github.com/NexoraSource/Nexora.git
```

If Git LFS is not installed, the clone only gets a small pointer file and the app
cannot read the asset bundle. Install LFS first, or run `git lfs pull` afterwards.

**Using "Code → Download ZIP":** this repository has *Include Git LFS objects in
archives* enabled, so the ZIP contains the real ~480 MB asset (the download is
roughly 570 MB). If the ZIP is only ~90 MB, that setting is off or the LFS
bandwidth for the month is used up — in that case use the direct link:

```
https://media.githubusercontent.com/media/NexoraSource/Nexora/main/Nexora.assets
```

and put the file next to `Nexora.pyw`.

If you create a fresh copy of the repo:

```bat
git lfs install
git lfs track "Nexora.assets"
git add .gitattributes
```

**Alternative — Releases:** add `Nexora.assets` to `.gitignore` and attach it to
a GitHub Release instead, then tell users to place it next to `Nexora.pyw`.
Release assets allow up to 2 GB per file and do not consume LFS bandwidth.

The `assets\` and `Paints\` folders are normal-sized and stay in the repo.

---

## Where your data is stored

Nexora keeps per-user data outside the source folder, under your Windows local
AppData (typically `%LOCALAPPDATA%\Nexora`). This includes settings, backups of
modified game files, the asset cache, logs and recovery data.

Removing that folder resets Nexora's own state, but it does **not** restore game
files. Use the app's Restore buttons first, then delete the folder if needed.

---

## Privacy

- No account, key, activation or license server.
- No telemetry and no update checks in this edition.
- No Discord presence/RPC.
- Settings stay on your PC.
- The server browser queries game servers directly (A2S). External server
  directories are disabled in this source edition.

If you publish a fork, remember that logs and build output can contain local
paths. `build\`, `installer\` and `work\` are generated and git-ignored for that
reason.

---

## Troubleshooting

**"A required package is missing"** — install the dependencies with the exact
Python you use to launch Nexora:

```bat
py -3.12 -m pip install -r requirements.txt
```

**App closes immediately** — run it from a terminal to see the error:

```bat
py -3.12 Nexora.pyw
```

Also check the startup log in `%LOCALAPPDATA%\Nexora`.

**Virtual controller unavailable** — install ViGEmBus (the installer can do it)
and reboot if Windows asks.

**Feature says ARK is open** — close ARK completely; some file edits require the
game to be closed. Restart ARK after applying or restoring.

**Custom loading screen does not play** — go to the Custom Loading Screen page
and press **Repair file permissions**. This resets the normal Windows access
rules on the ARK loading video (the same repair that used to be a separate
script). Close ARK first.

**Build fails on Inno Setup** — install Inno Setup 6 and make sure `ISCC.exe`
is on `PATH`, or edit the path at the top of `Build-Nexora-Setup.ps1`.

**Antivirus flags the built EXE** — Nuitka/Inno output and input hooks often
trigger heuristics. Build locally and inspect the output before distributing.

---

## Legal and responsibility

- Nexora is an independent community project. It is **not affiliated with
  Studio Wildcard, Instinct Games, Valve or Steam**.
- Use Nexora only in **single-player**. Using file edits, overlays or automation
  on multiplayer servers can violate server rules and may get you banned.
- Some features modify game files or Windows firewall rules. Back up your game
  files and saves first. Every change should be reversible through the app, but
  you are responsible for checking.
- The software is provided as-is, with no warranty. The authors are not liable
  for data loss, bans, damaged installs or anything else that results from
  using it.
- The terms shown on first launch are in `Nexora-Terms.txt`.
- Bundled preview images and restore data may be derived from ARK: Survival
  Evolved. They are included so the restore features work. If you redistribute
  this repository or its asset bundle, check that you have permission to do so.

## License

The Nexora source code is released under the **MIT License** (see `LICENSE`).
That covers the code only — it does not grant any rights to ARK: Survival
Evolved, its game files, or the bundled preview images and restore data derived
from the game. ViGEmBus and FFmpeg keep their own licenses.

If you fork this project, feel free to swap in a different license for your own
changes.
