"""Replace ARK OGG tracks with recoverable originals."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import APP_DATA_DIR


BACKUP_DIR = APP_DATA_DIR / "ARK Music Originals"


def music_directory(game_root):
    return Path(game_root).resolve() / "ShooterGame" / "Content" / "Ogg"


def tracks(game_root):
    folder = music_directory(game_root)
    return sorted((p.name for p in folder.glob("*.ogg") if p.is_file()), key=str.casefold)


def _track(game_root, name):
    if not name or Path(name).name != name or name not in tracks(game_root):
        raise ValueError("Choose an installed ARK music track.")
    return music_directory(game_root) / name


def replace_tracks(game_root, names, source, encoder, volume=100):
    targets = [_track(game_root, name) for name in names]
    if not targets:
        raise ValueError("No installed ARK music tracks were found.")
    if not isinstance(volume, int) or not 0 <= volume <= 100:
        raise ValueError("Choose a volume from 0 to 100%.")
    source = Path(source).resolve()
    if not source.is_file():
        raise FileNotFoundError("Choose an audio file first.")
    if not encoder or not Path(encoder).is_file():
        raise RuntimeError("Nexora's audio converter is unavailable.")
    folder = music_directory(game_root)
    with tempfile.TemporaryDirectory(dir=str(folder), prefix="nexora-music-") as temporary:
        temporary = Path(temporary)
        converted = temporary / "replacement.ogg"
        result = subprocess.run(
            [encoder, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(source),
             "-vn", "-filter:a", f"volume={volume / 100:.2f}",
             "-c:a", "libvorbis", "-q:a", "5", str(converted)],
            capture_output=True, text=True, timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode or not converted.is_file() or converted.stat().st_size == 0:
            raise RuntimeError("Could not convert this audio to OGG: " + result.stderr[-500:])
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        for target in targets:
            shutil.copy2(target, temporary / (target.name + ".rollback"))
            original = BACKUP_DIR / target.name
            if not original.exists():
                shutil.copy2(target, original)
        changed = []
        try:
            for target in targets:
                staged = temporary / target.name
                shutil.copy2(converted, staged)
                os.replace(staged, target)
                changed.append(target)
        except Exception:
            for target in changed:
                shutil.copy2(temporary / (target.name + ".rollback"), target)
            raise


def restore_tracks(game_root, names):
    targets = [_track(game_root, name) for name in names]
    if not targets:
        raise ValueError("No installed ARK music tracks were found.")
    for target in targets:
        if not (BACKUP_DIR / target.name).is_file():
            raise FileNotFoundError(f"No original copy is saved for {target.name}.")
    with tempfile.TemporaryDirectory(dir=str(music_directory(game_root)), prefix="nexora-music-") as temporary:
        temporary = Path(temporary)
        for target in targets:
            shutil.copy2(target, temporary / (target.name + ".rollback"))
        changed = []
        try:
            for target in targets:
                staged = temporary / target.name
                shutil.copy2(BACKUP_DIR / target.name, staged)
                os.replace(staged, target)
                changed.append(target)
        except Exception:
            for target in changed:
                shutil.copy2(temporary / (target.name + ".rollback"), target)
            raise
