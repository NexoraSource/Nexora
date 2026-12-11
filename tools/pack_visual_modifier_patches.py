from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np


FEATURES = {
    "Aberation Mushroom": ("aberration-mushroom", "Aberration Mushroom", "Reduce the Aberration mushroom visual effect."),
    "Astrocetus Particles": ("astrocetus-particles", "Astrocetus Particles", "Reduce Astrocetus particle effects."),
    "Beer Z Effect": ("beer-z-effect", "Beer & Z Effect", "Reduce the Beer and Z visual effect."),
    "Bushes": ("bushes", "Bushes", "Reduce bush visuals across supported maps."),
    "Clear Water": ("clear-water", "Clear Water", "Clearer water across supported maps."),
    "Flamethrower": ("flamethrower", "Flamethrower", "Reduce flamethrower effects."),
    "Forge Grinder Campfire Torches Replicators": ("structure-effects", "Forge, Grinder, Campfires, Torches & Replicator", "Reduce supported structure effects."),
    "Leaves": ("leaves", "Leaves", "Reduce leaf visuals across supported maps."),
    "Managarmr Breath Blue Breath": ("managarmr-blue-breath", "Managarmr Blue Breath", "Reduce the Managarmr blue-breath effect."),
    "Managarmr Breath Snow Flakes": ("managarmr-snowflakes", "Managarmr Snowflakes", "Reduce Managarmr snowflake effects."),
    "Rain Snow Fog": ("weather", "Rain, Snow & Fog", "Reduce supported weather effects."),
    "Rocket C4 Explosion": ("rocket-c4", "Rocket & C4 Explosion", "Reduce Rocket and C4 explosion effects."),
    "Scorched Earth Heatwave": ("scorched-heatwave", "Scorched Earth Heatwave", "Reduce the Scorched Earth heatwave effect."),
    "SkyClouds": ("sky-clouds", "Sky & Clouds", "Reduce sky and cloud visuals across supported maps."),
    "Snow And Rock Fix": ("snow-rock-fix", "Snow & Rock Fix", "Apply the captured snow and rock visual fix."),
    "Structure Destruction Smoke": ("destruction-smoke", "Structure Destruction Smoke", "Reduce smoke from destroyed structures."),
    "Tek Generator Particles": ("tek-generator-particles", "Tek Generator Particles", "Reduce Tek Generator particle effects."),
    "Tek Turret Impact": ("tek-turret-impact", "Tek Turret Impact", "Reduce Tek Turret impact effects."),
    "Tek Turret Muzzle Flash": ("tek-turret-muzzle", "Tek Turret Muzzle Flash", "Reduce Tek Turret muzzle flash."),
    "Water Surface": ("water-surface", "Water Surface", "Reduce supported water-surface visuals."),
    "World Border Patch 20261114-194133": ("world-border", "World Border", "Reduce supported world-border visuals."),
}

# Blue Breath was captured while ARK updated six unrelated Saved/config files.
# The eight Content/SeekFreeContent asset changes were packaged successfully.
ALLOWED_SKIPPED = {"Managarmr Breath Blue Breath": 6}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def exact_ranges(original: bytes, modified: bytes):
    if len(original) != len(modified):
        raise ValueError("Changed capture blocks must have matching sizes.")
    changed = np.flatnonzero(
        np.frombuffer(original, dtype=np.uint8) != np.frombuffer(modified, dtype=np.uint8)
    )
    if not changed.size:
        return
    cuts = np.flatnonzero(np.diff(changed) > 1)
    starts = np.r_[changed[0], changed[cuts + 1]]
    ends = np.r_[changed[cuts], changed[-1]] + 1
    for start, end in zip(starts.tolist(), ends.tolist()):
        yield int(start), int(end), original[start:end], modified[start:end]


def package_feature(folder: Path, output: Path):
    source = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    source_name = source.get("feature_name") or folder.name
    if source_name not in FEATURES:
        raise ValueError(f"No Nexora name is configured for {source_name!r}.")
    feature_id, title, description = FEATURES[source_name]
    skipped = int(source.get("skipped_records") or 0)
    if skipped and ALLOWED_SKIPPED.get(source_name) != skipped:
        print(f"SKIPPED {title}: capture is incomplete ({skipped} records were not packaged).")
        return None
    if skipped:
        print(f"Ignoring {skipped} unrelated Saved/config records for {title}.")

    payload = bytearray()
    entries = []
    operations = []
    changed_bytes = 0
    range_count = 0
    for entry in source.get("entries", []):
        relative = str(entry["path"]).replace("\\", "/")
        kind = entry["kind"]
        if kind == "patch":
            ranges = []
            for chunk in entry.get("chunks", []):
                original = (folder / chunk["original"]).read_bytes()
                modified = (folder / chunk["modified"]).read_bytes()
                base = int(chunk["offset"])
                for start, end, before, after in exact_ranges(original, modified):
                    payload_offset = len(payload)
                    payload.extend(after)
                    absolute = base + start
                    length = end - start
                    ranges.append([absolute, length, payload_offset, sha256(before), sha256(after)])
                    operations.append((relative.casefold(), absolute, absolute + length))
                    changed_bytes += length
                    range_count += 1
            if ranges:
                entries.append({"kind": "patch", "path": relative, "size": int(entry["size"]), "ranges": ranges})
        elif kind == "remove":
            original = folder / entry["restore_file"]
            entries.append({
                "kind": "remove", "path": relative, "size": original.stat().st_size,
                "original_sha256": file_sha256(original),
            })
            operations.append((relative.casefold(), None, None))
        elif kind == "add":
            data = (folder / entry["added_file"]).read_bytes()
            payload_offset = len(payload)
            payload.extend(data)
            entries.append({
                "kind": "add", "path": relative, "size": len(data),
                "payload_offset": payload_offset, "modified_sha256": sha256(data),
            })
            operations.append((relative.casefold(), None, None))

    manifest = {
        "format": 2,
        "id": feature_id,
        "name": title,
        "description": description,
        "source_capture": folder.name,
        "entries": entries,
        "changed_bytes": changed_bytes,
        "range_count": range_count,
    }
    output.mkdir(parents=True, exist_ok=True)
    package = output / f"{feature_id}.lvp"
    with ZipFile(package, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
        archive.writestr("payload.bin", payload)
    return manifest, operations, package


def overlaps(left, right) -> bool:
    left_by_path, right_by_path = {}, {}
    for path, start, end in left:
        left_by_path.setdefault(path, []).append((start, end))
    for path, start, end in right:
        right_by_path.setdefault(path, []).append((start, end))
    for path in left_by_path.keys() & right_by_path.keys():
        a, b = left_by_path[path], right_by_path[path]
        if any(start is None for start, _end in a + b):
            return True
        a.sort(); b.sort(); i = j = 0
        while i < len(a) and j < len(b):
            if a[i][0] < b[j][1] and b[j][0] < a[i][1]:
                return True
            if a[i][1] <= b[j][0]: i += 1
            else: j += 1
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    built = []
    for folder in sorted(args.source.iterdir()):
        if not (folder / "manifest.json").is_file():
            continue
        result = package_feature(folder, args.output)
        if result:
            built.append(result)
            manifest, _operations, package = result
            print(f"Packed {manifest['name']}: {manifest['range_count']:,} exact ranges -> {package.stat().st_size / 1048576:.2f} MB")

    conflicts = {manifest["id"]: [] for manifest, _ops, _package in built}
    for index, (left, left_ops, _left_package) in enumerate(built):
        for right, right_ops, _right_package in built[index + 1:]:
            if overlaps(left_ops, right_ops):
                conflicts[left["id"]].append(right["id"])
                conflicts[right["id"]].append(left["id"])
    index = {
        "format": 2,
        "features": [
            {
                "id": manifest["id"], "name": manifest["name"],
                "description": manifest["description"], "package": package.name,
                "entries": len(manifest["entries"]), "conflicts": sorted(conflicts[manifest["id"]]),
            }
            for manifest, _ops, package in sorted(built, key=lambda row: row[0]["name"].casefold())
        ],
    }
    (args.output / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    print(f"Completed {len(index['features'])} Nexora visual modifiers.")


if __name__ == "__main__":
    main()
