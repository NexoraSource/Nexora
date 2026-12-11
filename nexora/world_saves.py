"""World-save discovery and backup validation."""
from __future__ import annotations
import json
import re
import shutil
import time
import zipfile
from pathlib import Path, PurePosixPath
from .ark import ARK_LOCAL_MAPS
from .assets import CACHE_ROOT
from .game_assets import _loading_digest

def map_label(map_id: str) -> str:
    names = {
        "TheIsland": "The Island", "TheCenter": "The Center",
        "ScorchedEarth_P": "Scorched Earth", "Ragnarok": "Ragnarok",
        "Aberration_P": "Aberration", "Extinction": "Extinction", "Valguero_P": "Valguero",
        "Genesis": "Genesis: Part 1", "Genesis2": "Genesis: Part 2", "Gen2": "Genesis: Part 2",
        "CrystalIsles": "Crystal Isles", "LostIsland": "Lost Island", "Fjordur": "Fjordur",
    }
    return names.get(map_id, map_id.replace("_", " "))


def is_backup(ark_file: Path) -> bool:
    stem = ark_file.stem.casefold()
    return ("_newlaunchbackup" in stem
            or re.search(r"_\d{2}\.\d{2}\.\d{4}_\d{2}\.\d{2}\.\d{2}$", stem) is not None)


def snapshot(destination: Path, originals: list[Path], installed: list[str]) -> Path:
    """Record a complete restore point before changing local save files."""
    backup = CACHE_ROOT / "world_save_backups" / str(time.time_ns())
    backup.mkdir(parents=True, exist_ok=False)
    records = []
    for path in originals:
        shutil.copy2(path, backup / path.name)
        records.append({"name": path.name, "sha256": _loading_digest(backup / path.name)})
    manifest = {"version": 1, "destination": str(destination.resolve()),
                "originals": records, "installed": list(installed)}
    (backup / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return backup


def backup_data(backup: Path, destination: Path) -> dict:
    data = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
    if data.get("version") != 1 or data.get("destination") != str(destination.resolve()):
        raise ValueError("This restore point is for a different save folder.")
    originals, installed = data.get("originals"), data.get("installed")
    if not isinstance(originals, list) or not isinstance(installed, list):
        raise ValueError("The save restore point is incomplete.")
    if any(not isinstance(item, dict) or not isinstance(item.get("sha256"), str)
           for item in originals):
        raise ValueError("The save restore point has an invalid file record.")
    names = [item.get("name") for item in originals] + installed
    if any(not isinstance(name, str) or Path(name).name != name or
           Path(name).suffix.casefold() not in (".ark", ".arkprofile", ".arktribe")
           for name in names):
        raise ValueError("The save restore point contains an invalid filename.")
    if len({item["name"].casefold() for item in originals}) != len(originals):
        raise ValueError("The save restore point has duplicate files.")
    for item in originals:
        if _loading_digest(backup / item["name"]) != item.get("sha256"):
            raise ValueError("A save restore file is missing or damaged: " + item["name"])
    return data


def allowed_file(name: str) -> bool:
    return PurePosixPath(str(name).replace("\\", "/")).suffix.casefold() in {
        ".ark", ".arkprofile", ".arktribe"}


def source_matches_map(name: str, map_id: str) -> bool:
    stem = PurePosixPath(str(name).replace("\\", "/")).stem.casefold()
    _folder, aliases = ARK_LOCAL_MAPS.get(map_id, ("SavedArksLocal", ()))
    names = {map_id.casefold(), *(alias.casefold() for alias in aliases)}
    return any(stem == item or stem.startswith(item + "_") or stem.startswith(item + "-")
               for item in names)


def resolve_source(source_path: Path, destination_map: str) -> tuple[dict | None, str]:
    """Find the destination map's .ark and companion files in a folder, .ark, or ZIP."""
    source_path = Path(source_path).expanduser()
    ark_candidates = []
    if source_path.is_dir():
        try:
            ark_candidates = [path for path in source_path.rglob("*")
                              if path.is_file() and path.suffix.casefold() == ".ark"
                              and not is_backup(path)]
        except OSError as exc:
            return None, f"Couldn't read that save folder: {exc}"
        selected = [path for path in ark_candidates
                    if source_matches_map(path.name, destination_map)]
        if not selected and len(ark_candidates) == 1:
            selected = ark_candidates
        if not selected:
            return None, f"No {map_label(destination_map)} world file was found in that folder."
        ark_file = sorted(selected, key=lambda path: (len(path.parts), str(path).casefold()))[0]
        sidecars = [path for path in ark_file.parent.iterdir()
                    if path.is_file() and path.suffix.casefold() in (".arkprofile", ".arktribe")]
        return {"kind": "folder", "ark": ark_file, "sidecars": sidecars}, ""

    if source_path.is_file() and source_path.suffix.casefold() == ".ark":
        if is_backup(source_path):
            return None, "That file looks like a backup copy. Choose the active .ark world save."
        sidecars = [path for path in source_path.parent.iterdir()
                    if path.is_file() and path.suffix.casefold() in (".arkprofile", ".arktribe")]
        return {"kind": "folder", "ark": source_path, "sidecars": sidecars}, ""

    if source_path.is_file() and source_path.suffix.casefold() == ".zip":
        try:
            with zipfile.ZipFile(source_path, "r") as archive:
                infos = [info for info in archive.infolist()
                         if not info.is_dir() and allowed_file(info.filename)]
                ark_candidates = [info for info in infos
                                  if PurePosixPath(info.filename.replace("\\", "/")).suffix.casefold() == ".ark"
                                  and not is_backup(
                                      Path(PurePosixPath(info.filename.replace("\\", "/")).name))]
                selected = [info for info in ark_candidates
                            if source_matches_map(info.filename, destination_map)]
                if not selected and len(ark_candidates) == 1:
                    selected = ark_candidates
                if not selected:
                    return None, f"No {map_label(destination_map)} world file was found in that ZIP."
                selected.sort(key=lambda info: (len(PurePosixPath(info.filename.replace("\\", "/")).parts),
                                                info.filename.casefold()))
                ark_info = selected[0]
                ark_parent = PurePosixPath(ark_info.filename.replace("\\", "/")).parent
                sidecars = []
                seen_names = set()
                for info in infos:
                    member = PurePosixPath(info.filename.replace("\\", "/"))
                    if (member.parent == ark_parent and member.suffix.casefold() in (".arkprofile", ".arktribe")
                            and member.name.casefold() not in seen_names):
                        sidecars.append(info)
                        seen_names.add(member.name.casefold())
                return {"kind": "zip", "ark": ark_info, "sidecars": sidecars}, ""
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
            return None, f"Couldn't read that ZIP file: {exc}"
    return None, "Choose a ZIP archive, an extracted save folder, or a .ark save file."
