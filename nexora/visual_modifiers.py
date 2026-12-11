from __future__ import annotations

import hashlib
import io
import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

from .config import APP_DATA_DIR, NEXORA_CONFIG_DIR
from .visual_modifier_data import feature_index_data, package_bytes


# Keep active backups beside Nexora's other local data. Older releases wrote
# these under Roaming; retain that location only to restore accessible backups.
BACKUP_ROOT = APP_DATA_DIR / "visual-modifier-backups"
LEGACY_BACKUP_ROOT = NEXORA_CONFIG_DIR / "visual-modifier-backups"
LEGACY_STATUS_RESET_FILE = BACKUP_ROOT / "ignored-legacy-backups.json"


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _safe_relative(value: str) -> Path:
    path = Path(value)
    normalized = value.replace("\\", "/").casefold()
    if (path.is_absolute() or path.drive or ".." in path.parts
            or not normalized.startswith(("shootergame/content/", "shootergame/seekfreecontent/"))):
        raise RuntimeError("A visual-modifier package contains an unsafe ARK path.")
    return path


def feature_index() -> list[dict]:
    return feature_index_data()


def _feature(feature_id: str) -> dict:
    for feature in feature_index():
        if feature.get("id") == feature_id:
            return feature
    raise RuntimeError("This visual modifier is not included in this Nexora build.")


def _package(feature_id: str):
    feature = _feature(feature_id)
    archive = ZipFile(io.BytesIO(package_bytes(feature_id)), "r")
    manifest = json.loads(archive.read("manifest.json"))
    if manifest.get("format") != 2 or manifest.get("id") != feature_id:
        archive.close()
        raise RuntimeError(f"{feature['name']} package data is invalid.")
    return feature, manifest, archive, archive.read("payload.bin")


def _backup_dir(feature_id: str) -> Path:
    current = BACKUP_ROOT / feature_id
    legacy = LEGACY_BACKUP_ROOT / feature_id
    return current if current.exists() or feature_id in _ignored_legacy_ids() or not legacy.exists() else legacy


def _ignored_legacy_ids() -> set[str]:
    try:
        return {str(item) for item in json.loads(LEGACY_STATUS_RESET_FILE.read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError):
        return set()


def reset_legacy_status() -> int:
    """Forget old backup markers after the user has verified ARK's files."""
    ignored = _ignored_legacy_ids()
    found = {item["id"] for item in feature_index()
             if (LEGACY_BACKUP_ROOT / item["id"]).exists()}
    if not found:
        return 0
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    LEGACY_STATUS_RESET_FILE.write_text(
        json.dumps(sorted(ignored | found), indent=2), encoding="utf-8"
    )
    return len(found)


def feature_state(feature_id: str, ark_root: Path | None) -> str:
    if ark_root is None:
        return "ark-missing"
    record = _backup_dir(feature_id) / "backup.json"
    if not record.is_file():
        # A previous elevated build may have left a folder that Windows will
        # not let the normal app read. It must not be shown as safely Off.
        if _backup_dir(feature_id).exists():
            return "locked-backup"
        return "off"
    try:
        data = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "problem"
    if str(data.get("ark_root", "")).casefold() != str(Path(ark_root).resolve()).casefold():
        return "different-install"
    return "on" if data.get("applied") is True else "problem"


def _active_conflict(feature: dict, ark_root: Path) -> str | None:
    names = {item["id"]: item["name"] for item in feature_index()}
    for conflict in feature.get("conflicts") or []:
        if feature_state(conflict, ark_root) == "on":
            return names.get(conflict, conflict)
    return None


def apply_feature(ark_root: Path, feature_id: str, progress=None) -> str:
    root = Path(ark_root).resolve()
    if not (root / "ShooterGame").is_dir():
        raise RuntimeError("Choose the ARK installation folder first.")
    feature, manifest, archive, payload = _package(feature_id)
    try:
        conflict = _active_conflict(feature, root)
        if conflict:
            raise RuntimeError(f"Restore {conflict} before enabling {feature['name']}; their captured changes overlap.")
        state = feature_state(feature_id, root)
        if state == "on":
            return f"{feature['name']} is already enabled."
        if state != "off":
            raise RuntimeError("This feature has an incomplete or different-install backup. Restore or remove that backup first.")

        entries = manifest["entries"]
        prepared = []
        for index, entry in enumerate(entries, 1):
            target = root / _safe_relative(entry["path"])
            if progress: progress(f"Checking {index:,}/{len(entries):,}…")
            if entry["kind"] == "patch":
                if not target.is_file() or target.stat().st_size != int(entry["size"]):
                    raise RuntimeError(f"Unsupported or missing ARK file: {entry['path']}")
                original_parts = []
                with target.open("rb") as current_file:
                    for offset, length, payload_offset, original_hash, modified_hash in entry["ranges"]:
                        current_file.seek(offset)
                        current = current_file.read(length)
                        if _hash(current) != original_hash:
                            if _hash(current) == modified_hash:
                                raise RuntimeError(f"{feature['name']} appears partly enabled without a Nexora backup. Verify ARK files first.")
                            raise RuntimeError(f"Another change overlaps {entry['path']}. Restore it before applying this feature.")
                        original_parts.append(current)
                prepared.append((entry, target, original_parts))
            elif entry["kind"] == "remove":
                if not target.is_file() or target.stat().st_size != int(entry["size"]) or _hash_file(target) != entry["original_sha256"]:
                    raise RuntimeError(f"Unsupported, missing or already changed ARK file: {entry['path']}")
                prepared.append((entry, target, None))
            elif entry["kind"] == "add":
                if target.exists():
                    raise RuntimeError(f"A file this feature needs to add already exists: {entry['path']}")
                prepared.append((entry, target, None))

        BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
        temp = Path(tempfile.mkdtemp(prefix=feature_id + "-", dir=BACKUP_ROOT))
        original_stream = bytearray()
        backup_entries = []
        try:
            removed_dir = temp / "removed"
            for number, (entry, target, originals) in enumerate(prepared):
                saved = {"kind": entry["kind"], "path": entry["path"]}
                if entry["kind"] == "patch":
                    saved_ranges = []
                    for source_range, original in zip(entry["ranges"], originals):
                        backup_offset = len(original_stream)
                        original_stream.extend(original)
                        saved_ranges.append([source_range[0], source_range[1], backup_offset, source_range[4]])
                    saved["ranges"] = saved_ranges
                elif entry["kind"] == "remove":
                    removed_dir.mkdir(parents=True, exist_ok=True)
                    filename = f"{number:05d}.bin"
                    shutil.copy2(target, removed_dir / filename)
                    saved["backup_file"] = "removed/" + filename
                    saved["original_sha256"] = entry["original_sha256"]
                elif entry["kind"] == "add":
                    saved["modified_sha256"] = entry["modified_sha256"]
                backup_entries.append(saved)
            (temp / "original.bin").write_bytes(original_stream)
            backup = {
                "format": 2, "feature_id": feature_id, "feature_name": feature["name"],
                "ark_root": str(root), "applied": False, "entries": backup_entries,
            }
            (temp / "backup.json").write_text(json.dumps(backup, indent=2), encoding="utf-8")
            final = _backup_dir(feature_id)
            temp.rename(final)

            for index, (entry, target, _originals) in enumerate(prepared, 1):
                if progress: progress(f"Applying {index:,}/{len(prepared):,}…")
                if entry["kind"] == "patch":
                    with target.open("r+b") as output:
                        for offset, length, payload_offset, _original_hash, modified_hash in entry["ranges"]:
                            data = payload[payload_offset:payload_offset + length]
                            if _hash(data) != modified_hash:
                                raise RuntimeError("The bundled visual-modifier payload failed verification.")
                            output.seek(offset)
                            output.write(data)
                elif entry["kind"] == "remove":
                    target.unlink()
                elif entry["kind"] == "add":
                    start = int(entry["payload_offset"]); size = int(entry["size"])
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(payload[start:start + size])
            backup["applied"] = True
            (final / "backup.json").write_text(json.dumps(backup, indent=2), encoding="utf-8")
        except Exception:
            final = _backup_dir(feature_id)
            if final.is_dir():
                try: _restore_from_backup(final, root, remove_backup=True, verify_modified=False)
                except Exception: pass
            shutil.rmtree(temp, ignore_errors=True)
            raise
        return f"{feature['name']} enabled."
    finally:
        archive.close()


def _restore_from_backup(folder: Path, root: Path, remove_backup: bool, verify_modified: bool) -> str:
    record = json.loads((folder / "backup.json").read_text(encoding="utf-8"))
    original_data = (folder / "original.bin").read_bytes()
    entries = record["entries"]
    if verify_modified:
        for entry in entries:
            target = root / _safe_relative(entry["path"])
            if entry["kind"] == "patch":
                if not target.is_file():
                    raise RuntimeError(f"Missing modified ARK file: {entry['path']}")
                with target.open("rb") as current_file:
                    for offset, length, _backup_offset, modified_hash in entry["ranges"]:
                        current_file.seek(offset)
                        if _hash(current_file.read(length)) != modified_hash:
                            raise RuntimeError(f"Another change overlaps {entry['path']}. It was left untouched.")
            elif entry["kind"] == "remove" and target.exists():
                if _hash_file(target) != entry["original_sha256"]:
                    raise RuntimeError(f"A different file now exists at {entry['path']}. It was left untouched.")
            elif entry["kind"] == "add" and (not target.is_file() or _hash_file(target) != entry["modified_sha256"]):
                raise RuntimeError(f"The added file changed outside Nexora: {entry['path']}")
    for entry in entries:
        target = root / _safe_relative(entry["path"])
        if entry["kind"] == "patch":
            with target.open("r+b") as output:
                for offset, length, backup_offset, _modified_hash in entry["ranges"]:
                    output.seek(offset)
                    output.write(original_data[backup_offset:backup_offset + length])
        elif entry["kind"] == "remove":
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(folder / entry["backup_file"], target)
        elif entry["kind"] == "add" and target.exists():
            target.unlink()
    if remove_backup:
        shutil.rmtree(folder)
    return f"{record['feature_name']} restored."


def restore_feature(ark_root: Path, feature_id: str, progress=None) -> str:
    root = Path(ark_root).resolve()
    folder = _backup_dir(feature_id)
    if not folder.is_dir():
        return f"{_feature(feature_id)['name']} is already off."
    if progress: progress("Checking and restoring original ARK data…")
    return _restore_from_backup(folder, root, remove_backup=True, verify_modified=True)
