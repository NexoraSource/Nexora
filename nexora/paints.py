"""Paint-pack installation and hashing without UI dependencies."""
from __future__ import annotations
import hashlib
import json
import shutil
from pathlib import Path

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def install(destination: Path, backup_dir: Path, manifest_path: Path, source: Path | None) -> tuple[bool, str]:
    try:
        if source is None or not source.is_dir():
            raise FileNotFoundError("The local Paints folder was not found.")
        files_to_install = {paint.name: paint.read_bytes() for paint in source.glob("*.pnt")}
        if not files_to_install:
            raise ValueError("The local Paints folder contains no .pnt files.")
        normalized = [name.casefold() for name in files_to_install]
        if len(normalized) != len(set(normalized)):
            raise ValueError("Two files in the paint pack resolve to the same name.")
        destination.mkdir(parents=True, exist_ok=True)
        backup_dir.mkdir(parents=True, exist_ok=True)
        try:
            prior = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            prior = {}
        records = dict(prior.get("files", {})) if isinstance(prior, dict) else {}
        for name, content in files_to_install.items():
            target = destination / name
            record = records.get(name)
            if target.exists() and not record:
                backup = backup_dir / name
                shutil.copy2(target, backup)
                record = {"backup": name}
            elif not target.exists() and not record:
                record = {"backup": None}
            target.write_bytes(content)
            record["installed_hash"] = sha256(target)
            records[name] = record
        manifest_path.write_text(json.dumps({"destination": str(destination), "files": records}, indent=2),
                                 encoding="utf-8")
        message = f"Installed {len(files_to_install)} paints. Open ARK and choose Load Paint from Type at a canvas or structure."
        return True, message
    except Exception as exc:
        return False, f"Could not install paints: {exc}"
