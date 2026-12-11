from __future__ import annotations

import json
import os
import shutil
from pathlib import Path, PurePosixPath

from .config import NEXORA_CONFIG_DIR
from .deleted_map_landscape_data import landscape_files


BACKUP_ROOT = NEXORA_CONFIG_DIR / "deleted-map-landscape-backup"
MANIFEST_PATH = BACKUP_ROOT / "backup.json"
FILES_ROOT = BACKUP_ROOT / "files"


def _index() -> list[dict]:
    entries = landscape_files()
    if not entries:
        raise RuntimeError("Deleted Map Landscape data is empty.")
    return entries


def _safe_relative(value: str) -> Path:
    normalized = str(value).replace("\\", "/")
    path = Path(*PurePosixPath(normalized).parts)
    lowered = normalized.casefold()
    if (Path(normalized).is_absolute() or ".." in path.parts
            or not lowered.startswith(("shootergame/content/", "shootergame/seekfreecontent/"))):
        raise RuntimeError("Deleted Map Landscape contains an unsafe ARK path.")
    return path


def _write_manifest(data: dict) -> None:
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    temporary = MANIFEST_PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(temporary, MANIFEST_PATH)


def _read_manifest() -> dict | None:
    if not MANIFEST_PATH.is_file():
        return None
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RuntimeError("The landscape restore record is damaged.") from error
    if data.get("format") != 1 or not isinstance(data.get("files"), list):
        raise RuntimeError("The landscape restore record is invalid.")
    return data


def backup_state(ark_root: Path | None) -> str:
    if ark_root is None:
        return "ark-missing"
    try:
        data = _read_manifest()
    except RuntimeError:
        return "problem"
    if data is None:
        return "off"
    if str(data.get("ark_root", "")).casefold() != str(Path(ark_root).resolve()).casefold():
        return "different-install"
    return "on" if data.get("files") else "off"


def apply_selected(ark_root: Path, map_ids: set[str], progress=None) -> str:
    root = Path(ark_root).resolve()
    if not root.is_dir():
        raise RuntimeError("The selected ARK installation was not found.")
    if not map_ids:
        raise RuntimeError("Select at least one map first.")

    manifest = _read_manifest() or {"format": 1, "ark_root": str(root), "files": []}
    if str(manifest.get("ark_root", "")).casefold() != str(root).casefold():
        raise RuntimeError("The existing restore backup belongs to a different ARK installation.")
    recorded = {str(item.get("path", "")).replace("\\", "/").casefold()
                for item in manifest["files"]}
    entries = [item for item in _index() if item.get("map") in map_ids]
    moved = 0
    already_hidden = 0
    missing = 0
    for index, item in enumerate(entries, 1):
        relative = _safe_relative(item["path"])
        key = relative.as_posix().casefold()
        if progress and (index == 1 or index % 20 == 0 or index == len(entries)):
            progress(f"Applying {index}/{len(entries)}…")
        if key in recorded:
            already_hidden += 1
            continue
        source = root / relative
        if not source.is_file():
            missing += 1
            continue
        destination = FILES_ROOT / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise RuntimeError(f"A restore copy already exists for {relative.as_posix()}.")
        size = source.stat().st_size
        shutil.move(str(source), str(destination))
        manifest["files"].append({
            "map": item["map"],
            "path": relative.as_posix(),
            "size": size,
        })
        recorded.add(key)
        moved += 1
        _write_manifest(manifest)

    if moved == 0 and already_hidden == 0:
        raise RuntimeError("None of the selected map files were found in this ARK installation.")
    return (f"Applied {moved} landscape file change{'s' if moved != 1 else ''}. "
            f"{already_hidden} already applied; {missing} not installed.")


def restore_originals(ark_root: Path, progress=None) -> str:
    root = Path(ark_root).resolve()
    manifest = _read_manifest()
    if manifest is None or not manifest.get("files"):
        return "No landscape restore backup was found."
    if str(manifest.get("ark_root", "")).casefold() != str(root).casefold():
        raise RuntimeError("The landscape restore backup belongs to a different ARK installation.")

    files = list(manifest["files"])
    conflicts = []
    restored = 0
    remaining = []
    for index, item in enumerate(files, 1):
        relative = _safe_relative(item["path"])
        if progress and (index == 1 or index % 20 == 0 or index == len(files)):
            progress(f"Restoring {index}/{len(files)}…")
        backup = FILES_ROOT / relative
        target = root / relative
        if target.exists():
            conflicts.append(relative.as_posix())
            remaining.append(item)
            continue
        if not backup.is_file() or backup.stat().st_size != int(item.get("size", -1)):
            remaining.append(item)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(backup), str(target))
        restored += 1
        manifest["files"] = remaining + files[index:]
        _write_manifest(manifest)

    manifest["files"] = remaining
    if remaining:
        _write_manifest(manifest)
    else:
        shutil.rmtree(BACKUP_ROOT, ignore_errors=True)
    if conflicts:
        raise RuntimeError(
            f"Restored {restored} files, but {len(conflicts)} existing ARK files were left untouched. "
            "Verify ARK's files before restoring again."
        )
    if remaining:
        raise RuntimeError(f"Restored {restored} files; {len(remaining)} backup files need attention.")
    return f"Restored {restored} original landscape file{'s' if restored != 1 else ''}."
