import atexit
import os
import shutil
import sys
import tempfile
import threading
import zipfile
import zlib
from pathlib import Path
from pathlib import PurePosixPath

from .config import (
    APP_DATA_DIR,
    APP_DIR,
    APP_IMAGE_DIR,
    LAUNCHER_PATH,
)


# Remove retired credit portraits and exact duplicate copies of packaged assets.
def _clean_legacy_asset_cache():
    """Clean old caches without copying bundled images or INI presets into AppData."""
    if APP_IMAGE_DIR.is_dir():
        old_credit_images = list(APP_IMAGE_DIR.glob("credits_*.*"))
        old_credit_images.append(APP_IMAGE_DIR / "17fe0ac61cd0dc3550797a9f5d447892.webp")
        for old_credit_image in old_credit_images:
            try:
                old_credit_image.unlink(missing_ok=True)
            except OSError:
                pass
    if not ASSET_BUNDLE_PATH.is_file():
        return
    try:
        with _ASSET_BUNDLE_LOCK, zipfile.ZipFile(ASSET_BUNDLE_PATH, "r") as archive:
            bundled = {info.filename: info for info in archive.infolist() if not info.is_dir()}
            roots = list((CACHE_ROOT / "bundled-assets").glob("*")) + [INI_CACHE_DIR, APP_IMAGE_DIR]
            for root in roots:
                if not root.is_dir():
                    continue
                for cached in root.rglob("*"):
                    if not cached.is_file():
                        continue
                    rel = cached.relative_to(root).as_posix()
                    if root == INI_CACHE_DIR:
                        names = (f"assets/ini-presets/{cached.name}", f"assets/ini-previews/{cached.name}")
                    elif root == APP_IMAGE_DIR:
                        names = (f"assets/{cached.name}",)
                    else:
                        names = (rel,)
                    info = next((bundled[n] for n in names if n in bundled), None)
                    try:
                        if info and cached.stat().st_size == info.file_size and \
                                (zlib.crc32(cached.read_bytes()) & 0xFFFFFFFF) == info.CRC:
                            cached.unlink()
                    except OSError:
                        pass
                for folder in sorted((p for p in root.rglob("*") if p.is_dir()),
                                     key=lambda p: len(p.parts), reverse=True):
                    try:
                        folder.rmdir()
                    except OSError:
                        pass
                try:
                    root.rmdir()
                except OSError:
                    pass
    except (OSError, ValueError, zipfile.BadZipFile):
        pass
    for empty_cache in (CACHE_ROOT / "bundled-assets", INI_CACHE_DIR, APP_IMAGE_DIR):
        try:
            empty_cache.rmdir()
        except OSError:
            pass


# INI presets/previews are shipped in Nexora.assets; they are never fetched at runtime.
# Legacy cache paths: current releases read these assets from Nexora.assets.
CACHE_ROOT = APP_DATA_DIR


INI_CACHE_DIR = CACHE_ROOT / "ini"


# Packed media/guide bundle read by the asset lookup helpers.
ASSET_BUNDLE_PATH = APP_DIR / "Nexora.assets"


# Protect bundled-asset cache work shared by multiple threads.
_ASSET_BUNDLE_LOCK = threading.RLock()


# Path-only consumers (Qt images and packaged seed archives) unpack into a
# per-run temporary folder, never into the user's persistent Nexora data.
_ASSET_RUNTIME_ROOT = Path(tempfile.mkdtemp(prefix="Nexora-assets-"))


atexit.register(shutil.rmtree, str(_ASSET_RUNTIME_ROOT), ignore_errors=True)


# Use a versioned temporary cache so an upgraded Nexora.assets never reuses stale files.
def _asset_cache_root():
    """Use a per-run temporary folder for assets that require a filesystem path."""
    try:
        stat = ASSET_BUNDLE_PATH.stat()
        version = f"{stat.st_size:x}-{stat.st_mtime_ns:x}"
    except OSError:
        version = "source"
    return _ASSET_RUNTIME_ROOT / version


# Validate a bundled asset name before resolving it inside the asset cache.
def _safe_asset_name(relative):
    name = PurePosixPath(str(relative).replace("\\", "/"))
    if name.is_absolute() or not name.parts or any(part in ("", ".", "..") for part in name.parts):
        raise ValueError("Invalid Nexora asset path.")
    return name.as_posix()


# List safe member names without unpacking the whole asset bundle.
def _asset_bundle_names(prefix="", suffix=None, direct_only=False):
    """List safe member names without unpacking the whole asset bundle."""
    if not ASSET_BUNDLE_PATH.is_file():
        return ()
    clean_prefix = str(prefix).replace("\\", "/").lstrip("/")
    with _ASSET_BUNDLE_LOCK, zipfile.ZipFile(ASSET_BUNDLE_PATH, "r") as archive:
        names = []
        for info in archive.infolist():
            if info.is_dir() or not info.filename.startswith(clean_prefix):
                continue
            name = _safe_asset_name(info.filename)
            remainder = name[len(clean_prefix):]
            if direct_only and "/" in remainder:
                continue
            if suffix is None or name.casefold().endswith(str(suffix).casefold()):
                names.append(name)
        return tuple(names)


# Return a loose development asset or lazily materialize one packed asset.
def _bundled_asset_path(relative):
    """Return a loose development asset or lazily materialize one packed asset."""
    name = _safe_asset_name(relative)
    relative_path = Path(*PurePosixPath(name).parts)
    roots = (APP_DIR, Path(getattr(sys, "_MEIPASS", APP_DIR)), LAUNCHER_PATH.parent)
    for root in roots:
        candidate = root / relative_path
        if candidate.is_file():
            return candidate
    if not ASSET_BUNDLE_PATH.is_file():
        return None
    destination = _asset_cache_root() / relative_path
    with _ASSET_BUNDLE_LOCK, zipfile.ZipFile(ASSET_BUNDLE_PATH, "r") as archive:
        try:
            info = archive.getinfo(name)
        except KeyError:
            return None
        try:
            if destination.is_file() and destination.stat().st_size == info.file_size:
                if (zlib.crc32(destination.read_bytes()) & 0xFFFFFFFF) == info.CRC:
                    return destination
        except OSError:
            pass
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + f".{threading.get_ident()}.part")
        try:
            with archive.open(info, "r") as source, temporary.open("wb") as output:
                shutil.copyfileobj(source, output)
            os.replace(temporary, destination)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
    return destination


# List the packaged preset filenames in the same alphabetical order as the UI.
def _bundled_ini_names():
    members = _asset_bundle_names("assets/ini-presets/", ".ini", direct_only=True)
    return sorted((PurePosixPath(member).name for member in members), key=str.casefold)


# Resolve a bundled INI/preview without copying it into persistent AppData.
def _cache_bundled_ini_asset(member, filename):
    filename = str(filename)
    if Path(filename).name != filename or filename in ("", ".", ".."):
        raise ValueError("Invalid INI asset filename.")
    return _bundled_asset_path(member)


# Load one bundled preset into the local cache used by Apply and active detection.
def _cached_ini_file(name):
    target = _cache_bundled_ini_asset(PurePosixPath("assets/ini-presets") / name, name)
    if target is None:
        raise FileNotFoundError("INI preset is missing from Nexora.assets: " + str(name))
    return target


# Read the selected preset's packaged preview, without any download or expiry timer.
def _cached_preview(stem):
    """Materialize the preview shipped in Nexora.assets for offline use."""
    name = stem.casefold().replace(" ", "-") + ".png"
    return _cache_bundled_ini_asset(PurePosixPath("assets/ini-previews") / name, name)
