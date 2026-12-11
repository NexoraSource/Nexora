import ctypes
import hashlib
import os
import shutil
from pathlib import Path

from .config import (
    APP_DATA_DIR,
    LEGACY_APP_DATA_ROOT,
    LEGACY_CACHE_ROOT,
)

from .utils import (
    _hash_file,
)


# Recovery copies are local to the Windows user, never shipped with the app.
def _local_recovery_path(category, original):
    identity = hashlib.sha256(str(Path(original).resolve()).casefold().encode('utf-8')).hexdigest()[:24]
    return APP_DATA_DIR / 'Recovery' / category / identity


def _merge_local_data(source: Path, destination: Path) -> None:
    """Move legacy per-user Nexora data into the current private app-data folder without losing conflicts."""
    if source.is_dir() and destination.is_dir():
        for child in source.iterdir():
            _merge_local_data(child, destination / child.name)
        try:
            source.rmdir()
        except OSError:
            pass
    elif not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))
    elif source.is_file() and destination.is_file():
        try:
            if source.stat().st_size == destination.stat().st_size and _hash_file(source) == _hash_file(destination):
                source.unlink()
        except OSError:
            pass


def _migrate_legacy_local_data() -> None:
    """Consolidate Nexora's old data-folder names under the hidden Nexora AppData folder."""
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for legacy_root in (LEGACY_APP_DATA_ROOT, LEGACY_CACHE_ROOT):
        if legacy_root.is_dir() and legacy_root.resolve() != APP_DATA_DIR.resolve():
            for child in legacy_root.iterdir():
                _merge_local_data(child, APP_DATA_DIR / child.name)
            try:
                legacy_root.rmdir()
            except OSError:
                # Leave any conflicting files in place rather than overwriting data.
                pass
    if os.name == "nt":
        try:
            kernel32 = ctypes.windll.kernel32
            attributes = kernel32.GetFileAttributesW(str(APP_DATA_DIR))
            if attributes != 0xFFFFFFFF:
                kernel32.SetFileAttributesW(str(APP_DATA_DIR), attributes | 0x2)
        except Exception:
            pass
