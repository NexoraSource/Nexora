import bisect
import csv
import hashlib
import io
import json
import mmap
import os
import shutil
import struct
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path
from pathlib import PurePosixPath

from .ark import (
    ark_running_processes,
)

from .config import (
    APP_DATA_DIR,
    CHUNK_BYTES,
    PROGRESS_INTERVAL,
)

from .utils import (
    _hash_file,
    _notify,
)


ASSET_PATHS = (
    "Content/PrimalEarth/TekTier/tek_turret/tek_turret_Colorize_d.uasset",
    "Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_Deactivated_MIC.uasset",
    "Content/PrimalEarth/TekTier/tek_turret/tek_turret_Colorize_m.uasset",
    "Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_MIC.uasset",
    "Content/PrimalEarth/TekTier/tek_turret/tek_turret_low_Layered.uasset",
    "Content/PrimalEarth/TekTier/tek_turret/Tek_turret_MIC.uasset",
    "SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset",
)


BASE_ASSET = ASSET_PATHS[-1]


PATCH_MAGIC = b"LMGBASE1"


DIFFUSE_OFFSET, DIFFUSE_STRIDE, MIN_DIFFUSE_BLOCKS = 0x345, 16, 300_000


LOW_ENDPOINT_BASE = 0x6CF3C98E


LOW_BLOCKS = (
    *range(256), *range(258, 322), *range(324, 340), *range(342, 346),
    348, 351, 354,
)


LOOSE_VECTORS = {
    "Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_MIC.uasset": 0x1DA2,
    "Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_Deactivated_MIC.uasset": 0x1CDF,
    "Content/PrimalEarth/TekTier/tek_turret/Tek_turret_MIC.uasset": 0x154B,
}


BASE_VECTOR_OFFSETS = (0x4035BC3C, 0x40485BE0, 0x405AF821)


def _copy_file(source: Path, destination: Path, progress=None, label: str = "Copying") -> str:
    size, copied, next_report = source.stat().st_size, 0, PROGRESS_INTERVAL
    digest = hashlib.sha256()
    destination.parent.mkdir(parents=True, exist_ok=True)
    _notify(progress, f"{label}: {source.name}" + (f" (0%)" if size >= CHUNK_BYTES else ""))
    with source.open("rb") as src, destination.open("wb") as dst:
        while block := src.read(CHUNK_BYTES):
            dst.write(block)
            digest.update(block)
            copied += len(block)
            if copied >= next_report or copied == size:
                _notify(progress, f"{label}: {source.name} ({min(100, copied * 100 // max(size, 1))}%)")
                next_report += PROGRESS_INTERVAL
    shutil.copystat(source, destination)
    if destination.stat().st_size != size:
        raise OSError(f"Copy size check failed for {destination}")
    return digest.hexdigest()


def _tree_file(shooter_game_root: Path, relative: str) -> Path:
    return shooter_game_root.joinpath(*PurePosixPath(relative).parts)


def _manifest(bundle: Path) -> tuple[dict, dict[str, bytes], bytes]:
    if not bundle.is_file():
        raise RuntimeError(f"Colour Material seed data is missing: {bundle}")
    try:
        with zipfile.ZipFile(bundle, "r") as archive:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            if manifest.get("format_version") != 1:
                raise RuntimeError("Colour Material seed data has an unsupported format.")
            seeds = {
                name: archive.read("seed/" + name)
                for name in ASSET_PATHS[:-1]
            }
            base_patch = archive.read("base_delta.bin")
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise RuntimeError(f"Could not read Colour Material seed data: {error}") from error
    expected = manifest.get("expected_originals")
    if not isinstance(expected, dict) or any(name not in expected for name in ASSET_PATHS):
        raise RuntimeError("Colour Material seed data is incomplete.")
    return manifest, seeds, base_patch


def _backup_root(game_root: Path, backup_parent: Path) -> Path:
    identity = hashlib.sha256(str(game_root.resolve()).casefold().encode("utf-8")).hexdigest()[:16]
    return backup_parent / identity


def _original_base_source(game_root: Path, backup_parent: Path, expected_hash: str) -> Path:
    """Find the vanilla shared BASE file, including a sibling Material Glow backup."""
    live = _tree_file(game_root / "ShooterGame", BASE_ASSET)
    if live.is_file() and _hash_file(live) == expected_hash:
        return live
    identity = _backup_root(game_root, backup_parent).name
    for sibling in ("MaterialGlowTekTurret", "MaterialGlowHeavyTurret"):
        candidate = _tree_file(backup_parent.parent / sibling / identity / "ShooterGame", BASE_ASSET)
        if candidate.is_file() and _hash_file(candidate) == expected_hash:
            return candidate
    raise RuntimeError(
        "ARK's shared BASE asset is already changed and Nexora could not find a verified original backup. "
        "Restore the supported original ARK files first."
    )


def _ensure_backup(game_root: Path, backup_parent: Path, manifest: dict, progress=None) -> Path:
    game_root = game_root.resolve()
    expected = manifest["expected_originals"]
    final = _backup_root(game_root, backup_parent)
    info_path = final / "backup.json"
    if final.exists():
        if not info_path.is_file():
            raise RuntimeError(f"The Colour Material backup is incomplete: {final}")
        info = json.loads(info_path.read_text(encoding="utf-8"))
        if Path(info.get("ark_root", "")).resolve() != game_root:
            raise RuntimeError("The saved Colour Material backup belongs to another ARK folder.")
        backup_tree = final / "ShooterGame"
        for index, relative in enumerate(ASSET_PATHS, 1):
            path = _tree_file(backup_tree, relative)
            if relative == BASE_ASSET and path.is_file():
                digest = _hash_file(path, progress, f"Verifying backup {index}/{len(ASSET_PATHS)}")
                if digest != expected[relative]:
                    # A prior Nexora build used a different BASE baseline. Refresh
                    # this single shared backup from a verified sibling/current
                    # original when the installed game is on the supported one.
                    source = _original_base_source(game_root, backup_parent, expected[relative])
                    digest = _copy_file(source, path, progress, "Updating verified original BASE backup")
                    info.setdefault("hashes", {})[relative] = digest
                    info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
            else:
                digest = _hash_file(path, progress, f"Verifying backup {index}/{len(ASSET_PATHS)}") if path.is_file() else ""
            if not path.is_file():
                raise RuntimeError(f"The Colour Material backup is missing {path.name}.")
            if digest != expected[relative] or info.get("hashes", {}).get(relative) != digest:
                raise RuntimeError(f"The saved original backup no longer verifies: {path.name}")
        return final

    backup_parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{final.name}.", suffix=".partial", dir=backup_parent))
    try:
        hashes = {}
        for index, relative in enumerate(ASSET_PATHS, 1):
            source = (
                _original_base_source(game_root, backup_parent, expected[relative])
                if relative == BASE_ASSET else
                game_root / "ShooterGame" / Path(*PurePosixPath(relative).parts)
            )
            if not source.is_file():
                raise RuntimeError(f"ARK is missing the Tek Turret asset {source}.")
            destination = _tree_file(staging / "ShooterGame", relative)
            digest = _copy_file(source, destination, progress, f"Saving original {index}/{len(ASSET_PATHS)}")
            if digest != expected[relative]:
                raise RuntimeError(
                    f"{source.name} does not match the supported original ARK asset version. "
                    "No game files were changed. Restore/verify ARK files, then try again."
                )
            hashes[relative] = digest
        (staging / "backup.json").write_text(
            json.dumps({"ark_root": str(game_root), "hashes": hashes}, indent=2) + "\n",
            encoding="utf-8",
        )
        staging.rename(final)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return final


def _apply_sparse_patch(base_file: Path, patch: bytes) -> None:
    if len(patch) < 20 or patch[:8] != PATCH_MAGIC:
        raise RuntimeError("The embedded BASE seed patch failed its format check.")
    source_size, count = struct.unpack_from("<QI", patch, 8)
    if base_file.stat().st_size != source_size:
        raise RuntimeError("The BASE asset version does not match the colorization seed.")
    cursor = 20
    with base_file.open("r+b") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_WRITE) as mapped:
        for _ in range(count):
            if cursor + 12 > len(patch):
                raise RuntimeError("The embedded BASE seed patch is truncated.")
            offset, length = struct.unpack_from("<QI", patch, cursor)
            cursor += 12
            end = cursor + length
            if length < 1 or end > len(patch) or offset + length > source_size:
                raise RuntimeError("The embedded BASE seed patch contains an invalid range.")
            mapped[offset:offset + length] = patch[cursor:end]
            cursor = end
        if cursor != len(patch):
            raise RuntimeError("The embedded BASE seed patch has trailing data.")
        mapped.flush()


def _restore_sparse_profile(base_file: Path, original_base: Path, patch: bytes,
                            extra_ranges=(), progress=None) -> None:
    """Revert one colour profile's sparse BASE edits while preserving other profiles."""
    if len(patch) < 20 or patch[:8] != PATCH_MAGIC:
        raise RuntimeError("The embedded BASE seed patch failed its format check.")
    source_size, count = struct.unpack_from("<QI", patch, 8)
    if base_file.stat().st_size != source_size or original_base.stat().st_size != source_size:
        raise RuntimeError("The BASE asset version does not match this colour profile.")
    cursor = 20
    ranges = []
    for _ in range(count):
        if cursor + 12 > len(patch):
            raise RuntimeError("The embedded BASE seed patch is truncated.")
        offset, length = struct.unpack_from("<QI", patch, cursor)
        cursor += 12
        end = cursor + length
        if length < 1 or end > len(patch) or offset + length > source_size:
            raise RuntimeError("The embedded BASE seed patch contains an invalid range.")
        ranges.append((offset, length))
        cursor = end
    if cursor != len(patch):
        raise RuntimeError("The embedded BASE seed patch has trailing data.")
    ranges.extend((int(offset), int(length)) for offset, length in extra_ranges)
    with original_base.open("rb") as original_stream, mmap.mmap(original_stream.fileno(), 0, access=mmap.ACCESS_READ) as original_map:
        with base_file.open("r+b") as target_stream, mmap.mmap(target_stream.fileno(), 0, access=mmap.ACCESS_WRITE) as target_map:
            for offset, length in ranges:
                if offset < 0 or length < 1 or offset + length > source_size:
                    raise RuntimeError("A colour profile contains an invalid BASE restore range.")
                target_map[offset:offset + length] = original_map[offset:offset + length]
            target_map.flush()
    _notify(progress, "Restored this turret's distant mip data; other turret colours were preserved.")


def _srgb_linear(channel: int) -> float:
    value = channel / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _vector(rgb: tuple[int, int, int]) -> bytes:
    return struct.pack("<4f", *(_srgb_linear(channel) for channel in rgb), 4.0)


def _rgb565(rgb: tuple[int, int, int]) -> bytes:
    r, g, b = rgb
    value = ((r * 31 + 127) // 255 << 11) | ((g * 63 + 127) // 255 << 5) | ((b * 31 + 127) // 255)
    return struct.pack("<H", value) * 2


def _check_vector(data, offset: int, expected: bytes, label: str) -> None:
    if offset < 0 or offset + 16 > len(data):
        raise RuntimeError(f"{label}: material vector offset is outside the file.")
    actual = struct.unpack_from("<4f", data, offset)
    wanted = struct.unpack("<4f", expected)
    if any(abs(a - b) > 0.003 for a, b in zip(actual, wanted)):
        raise RuntimeError(f"{label}: the expected red seed material vector was not found.")


def _recolor_seed(shooter_game_root: Path, rgb: tuple[int, int, int], progress=None) -> None:
    red565, new565 = _rgb565((255, 0, 0)), _rgb565(rgb)
    diffuse = _tree_file(shooter_game_root, ASSET_PATHS[0])
    data = bytearray(diffuse.read_bytes())
    offsets = [
        offset for offset in range(DIFFUSE_OFFSET, len(data) - 7, DIFFUSE_STRIDE)
        if data[offset:offset + 4] == red565
    ]
    if len(offsets) < MIN_DIFFUSE_BLOCKS:
        raise RuntimeError(f"Colorized texture validation failed: found only {len(offsets):,} red blocks.")
    for offset in offsets:
        data[offset:offset + 4] = new565
        # Each DXT5 color block stores its pixel selectors after the two RGB565
        # endpoints. Keeping the original selectors preserves the grayscale
        # surface pattern, so select endpoint 0 for all pixels to make the TEK
        # close-up colour uniform like the Heavy Turret.
        data[offset + 4:offset + 8] = b"\0\0\0\0"
    diffuse.write_bytes(data)
    _notify(progress, f"Updated {len(offsets):,} high-detail glow blocks.")

    red_vector, new_vector = _vector((255, 0, 0)), _vector(rgb)
    for relative, offset in LOOSE_VECTORS.items():
        path = _tree_file(shooter_game_root, relative)
        current = bytearray(path.read_bytes())
        _check_vector(current, offset, red_vector, path.name)
        current[offset:offset + 16] = new_vector
        path.write_bytes(current)

    base = _tree_file(shooter_game_root, BASE_ASSET)
    low_offsets = tuple(LOW_ENDPOINT_BASE + index * DIFFUSE_STRIDE for index in LOW_BLOCKS)
    red_seed_vector = _vector((255, 0, 0))
    with base.open("r+b") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_WRITE) as mapped:
        for offset in low_offsets:
            # Reset only the TEK low mip endpoints so recolouring remains repeatable
            # and does not undo an independent Heavy Turret change in the same file.
            mapped[offset:offset + 4] = red565
        for offset in BASE_VECTOR_OFFSETS:
            mapped[offset:offset + 16] = red_seed_vector
        for offset in low_offsets:
            mapped[offset:offset + 4] = new565
        for offset in BASE_VECTOR_OFFSETS:
            mapped[offset:offset + 16] = new_vector
        mapped.flush()
    _notify(progress, f"Updated {len(low_offsets)} low-detail blocks and 6 material vectors.")


def _prepare_working_set(backup: Path, game_root: Path, manifest: dict, seeds: dict[str, bytes],
                         base_patch: bytes, rgb: tuple[int, int, int], progress=None) -> Path:
    temporary = Path(tempfile.mkdtemp(prefix="nexora-material-glow-"))
    shooter_game_root = temporary / "ShooterGame"
    try:
        _notify(progress, "Preparing a clean copy of the original ARK assets…")
        for index, relative in enumerate(ASSET_PATHS, 1):
            source = (
                _tree_file(game_root / "ShooterGame", relative)
                if relative == BASE_ASSET else
                _tree_file(backup / "ShooterGame", relative)
            )
            destination = _tree_file(shooter_game_root, relative)
            _copy_file(source, destination, progress, f"Preparing copy {index}/{len(ASSET_PATHS)}")
        for relative, data in seeds.items():
            destination = _tree_file(shooter_game_root, relative)
            destination.write_bytes(data)
        _notify(progress, "Applying verified material changes to the original BASE asset…")
        _apply_sparse_patch(_tree_file(shooter_game_root, BASE_ASSET), base_patch)
        _notify(progress, "Applying your HEX colour…")
        _recolor_seed(shooter_game_root, rgb, progress)
        return temporary
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def _install_set(source_tree: Path, game_root: Path, progress=None, label: str = "Installing",
                 relative_paths=None) -> None:
    paths = ASSET_PATHS if relative_paths is None else tuple(relative_paths)
    for index, relative in enumerate(paths, 1):
        source = _tree_file(source_tree, relative)
        target = game_root / "ShooterGame" / Path(*PurePosixPath(relative).parts)
        _copy_file(source, target, progress, f"{label} {index}/{len(paths)}")


def _validate_game_root(game_root: Path) -> None:
    if not (game_root / "ShooterGame" / "Binaries" / "Win64" / "ShooterGame.exe").is_file():
        raise RuntimeError(f"Select the ARK install folder; ShooterGame.exe was not found in {game_root}.")
    missing = [
        str(game_root / "ShooterGame" / Path(*PurePosixPath(name).parts))
        for name in ASSET_PATHS
        if not (game_root / "ShooterGame" / Path(*PurePosixPath(name).parts)).is_file()
    ]
    if missing:
        raise RuntimeError("ARK is missing required Tek Turret assets:\n" + "\n".join(missing))


def _ensure_ark_closed() -> None:
    if os.name != "nt":
        return
    result = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq ShooterGame.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=15,
    )
    if result.returncode:
        raise RuntimeError("Could not check whether ARK is closed.")
    rows = csv.reader(io.StringIO(result.stdout))
    if any(row and row[0].casefold() == "shootergame.exe" for row in rows):
        raise RuntimeError("Close ARK completely before applying or restoring Colour Material.")


def apply_tek_turret_color(game_root: Path, color: str, seed_bundle: Path, backup_parent: Path,
                           progress=None) -> str:
    """Generate from saved vanilla assets, install to ARK, and keep a verified restore backup."""
    color = str(color).strip().lstrip("#").upper()
    if len(color) != 6:
        raise ValueError("Enter a six-digit HEX colour.")
    try:
        rgb = tuple(int(color[index:index + 2], 16) for index in (0, 2, 4))
    except ValueError as error:
        raise ValueError("HEX colour must use digits 0–9 and letters A–F.") from error
    if not all(0 <= channel <= 255 for channel in rgb):
        raise ValueError("HEX colour is outside the supported range.")
    game_root = Path(game_root).resolve()
    _validate_game_root(game_root)
    _ensure_ark_closed()
    manifest, seeds, base_patch = _manifest(Path(seed_bundle))
    expected_sizes = manifest.get("asset_sizes", {})
    for relative in ASSET_PATHS:
        live = game_root / "ShooterGame" / Path(*PurePosixPath(relative).parts)
        if live.stat().st_size != expected_sizes.get(relative):
            raise RuntimeError(f"ARK's {live.name} is not the supported asset size.")
    _notify(progress, "Saving or verifying the original ARK backup…")
    backup = _ensure_backup(game_root, Path(backup_parent), manifest, progress)
    temporary = _prepare_working_set(backup, game_root, manifest, seeds, base_patch, rgb, progress)
    try:
        _notify(progress, f"Installing #{color} into ARK…")
        try:
            _ensure_ark_closed()
            _install_set(temporary / "ShooterGame", game_root, progress, "Installing")
        except Exception as error:
            _notify(progress, "An install step failed; restoring the saved original assets…")
            try:
                _install_set(
                    backup / "ShooterGame", game_root, progress,
                    "Restoring original", ASSET_PATHS[:-1],
                )
                live_base = _tree_file(game_root / "ShooterGame", BASE_ASSET)
                original_base = _tree_file(backup / "ShooterGame", BASE_ASSET)
                tek_restore_ranges = [
                    *((LOW_ENDPOINT_BASE + index * DIFFUSE_STRIDE, 8) for index in LOW_BLOCKS),
                    *((offset, 16) for offset in BASE_VECTOR_OFFSETS),
                ]
                _restore_sparse_profile(
                    live_base, original_base, base_patch, tek_restore_ranges, progress
                )
            except Exception as restore_error:
                raise RuntimeError(f"Install failed ({error}); restore also failed ({restore_error}).") from error
            raise RuntimeError(f"Install failed; the original Tek Turret assets were restored: {error}") from error
        state = backup / "installed-state.json"
        state.write_text(json.dumps({"current_hex": color, "original_restored": False}, indent=2) + "\n", encoding="utf-8")
    finally:
        shutil.rmtree(temporary, ignore_errors=True)
    return f"Installed Tek Turret Colour Material #{color}. Restart ARK to load it."


def restore_tek_turret_original(game_root: Path, seed_bundle: Path, backup_parent: Path,
                               progress=None) -> str:
    """Restore just the seven Tek Turret assets saved before Material Glow was first applied."""
    game_root = Path(game_root).resolve()
    _validate_game_root(game_root)
    _ensure_ark_closed()
    manifest, _seeds, base_patch = _manifest(Path(seed_bundle))
    backup = _backup_root(game_root, Path(backup_parent))
    if not (backup / "backup.json").is_file():
        raise RuntimeError("No Colour Material backup exists yet. Apply a colour first to create one.")
    backup = _ensure_backup(game_root, Path(backup_parent), manifest, progress)
    _notify(progress, "Restoring the original Tek Turret assets…")
    _ensure_ark_closed()
    _install_set(backup / "ShooterGame", game_root, progress, "Restoring original", ASSET_PATHS[:-1])
    original_base = _tree_file(backup / "ShooterGame", BASE_ASSET)
    tek_restore_ranges = [
        *((LOW_ENDPOINT_BASE + index * DIFFUSE_STRIDE, 8) for index in LOW_BLOCKS),
        *((offset, 16) for offset in BASE_VECTOR_OFFSETS),
    ]
    live_base = _tree_file(game_root / "ShooterGame", BASE_ASSET)
    _restore_sparse_profile(live_base, original_base, base_patch, tek_restore_ranges, progress)
    state = backup / "installed-state.json"
    state.write_text(json.dumps({"original_restored": True}, indent=2) + "\n", encoding="utf-8")
    return "Original TEK Turret assets restored. Restart ARK to load them."


# Heavy Turret profile derived from the supplied original and red ARK assets.
HEAVY_ASSETS = {
    "Content/PrimalEarth/WeaponTurret/HeavyTurret/T_HeavyTurret_D.uasset":
        "5fc6c9d65e686eb87b42d6318710f2fc572ae5e88f36b56da8253af852f9dd7b",
    "Content/PrimalEarth/WeaponTurret/HeavyTurret/HeavyTurret_MIC.uasset":
        "aedd35ce27d9fa7490a14a0cd594ae48f162a80dfdcb7b2a156579e53edb9a45",
    "Content/PrimalEarth/WeaponTurret/HeavyTurret/HeavyTurret_OFF_MIC.uasset":
        "4a1f11f167c7effe2ca1a97d4e5b464b7d753eecc8c577a6d7e63cd0e7894c26",
}


HEAVY_BASE_ASSET = "SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset"


HEAVY_BASE_HASH = "575d7b79dfd6b557bb0ee044166dbe29984491b08c65c9fc591d7e5dc6d3f634"


HEAVY_TEXTURE_SIZE = 5_593_467


HEAVY_MIPS = (4_194_304, 1_048_576, 262_144, 65_536, 16_384)


HEAVY_MIP_START = 0x1977


HEAVY_MIC_VECTOR = 0x15C3


HEAVY_OFF_VECTOR = 0x4BE


def _heavy_seed(bundle: Path) -> tuple[dict, bytes]:
    if not bundle.is_file():
        raise RuntimeError(f"Heavy Turret Colour Material data is missing: {bundle}")
    try:
        with zipfile.ZipFile(bundle, "r") as archive:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            base_patch = archive.read("base_delta.bin")
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise RuntimeError(f"Could not read Heavy Turret Colour Material data: {error}") from error
    expected = manifest.get("expected_originals")
    required = (*HEAVY_ASSETS, HEAVY_BASE_ASSET)
    if manifest.get("format_version") != 1 or not isinstance(expected, dict) or any(name not in expected for name in required):
        raise RuntimeError("Heavy Turret Colour Material data is incomplete or unsupported.")
    profile = manifest.get("base_texture_profile", {})
    indices = profile.get("block_indices")
    vectors = manifest.get("base_vector_offsets")
    if not isinstance(indices, list) or len(indices) != 343 or not isinstance(vectors, list) or len(vectors) != 2:
        raise RuntimeError("Heavy Turret distant mip profile failed its completeness check.")
    if expected[HEAVY_BASE_ASSET] != HEAVY_BASE_HASH:
        raise RuntimeError("Heavy Turret seed data does not match the supported BASE version.")
    return manifest, base_patch


def _heavy_color(color: str) -> tuple[str, tuple[int, int, int]]:
    value = str(color).strip().lstrip("#").upper()
    if len(value) != 6 or any(char not in "0123456789ABCDEF" for char in value):
        raise ValueError("Enter a six-digit HEX colour using 0–9 and A–F.")
    return value, tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def _heavy_linear(channel: int) -> float:
    value = channel / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _heavy_pack565(rgb: tuple[int, int, int]) -> int:
    red, green, blue = rgb
    return (((red * 31 + 127) // 255) << 11) | (((green * 63 + 127) // 255) << 5) | ((blue * 31 + 127) // 255)


def _heavy_emissive(rgb: tuple[int, int, int], alpha: float) -> bytes:
    return struct.pack("<4f", *(200.0 * _heavy_linear(channel) for channel in rgb), alpha)


def _heavy_recolor_texture(data: bytes, rgb: tuple[int, int, int]) -> bytes:
    if len(data) != HEAVY_TEXTURE_SIZE:
        raise RuntimeError(f"Heavy Turret diffuse texture is an unsupported size ({len(data):,} bytes).")
    end = HEAVY_MIP_START + sum(HEAVY_MIPS)
    if end > len(data):
        raise RuntimeError("Heavy Turret mip data does not fit this supported asset version.")
    output = bytearray(data)
    # The Heavy Turret's original diffuse texture contains a grayscale surface
    # pattern. Tinting that pattern kept the grooves and mottling visible, which
    # made the result look textured instead of like one solid colour. Replace
    # every DXT5 colour block with the selected RGB while leaving its separate
    # alpha block untouched for the game's material/mask data.
    target565 = _heavy_pack565(rgb)
    offset = HEAVY_MIP_START
    for mip_size in HEAVY_MIPS:
        if mip_size % 16:
            raise RuntimeError("Heavy Turret mip size is not aligned to DXT5 blocks.")
        blocks = mip_size // 16
        for index in range(blocks):
            block = offset + index * 16
            struct.pack_into("<HHI", output, block + 8, target565, target565, 0)
        offset += mip_size
    return bytes(output)


def _heavy_backup_root(game_root: Path, backup_parent: Path) -> Path:
    return _backup_root(game_root, backup_parent)


def _heavy_backup_path(root: Path, relative: str) -> Path:
    return _tree_file(root / "ShooterGame", relative)


def _heavy_verify_backup(path: Path, game_root: Path, backup_parent: Path, manifest: dict, progress=None) -> None:
    info_path = path / "backup.json"
    if not info_path.is_file():
        raise RuntimeError(f"The Heavy Turret original backup is incomplete: {path}")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if Path(info.get("ark_root", "")).resolve() != game_root.resolve():
        raise RuntimeError("The Heavy Turret backup belongs to a different ARK folder.")
    expected = manifest["expected_originals"]
    base_backup = _heavy_backup_path(path, HEAVY_BASE_ASSET)
    if not base_backup.is_file():
        # Upgrade backups made by the early Heavy-only draft, which saved the three
        # close-up assets but did not yet include the shared distant mip container.
        source = _original_base_source(game_root, backup_parent, expected[HEAVY_BASE_ASSET])
        digest = _copy_file(source, base_backup, progress, "Adding verified original Heavy Turret distant mip backup")
        if digest != expected[HEAVY_BASE_ASSET]:
            raise RuntimeError("The Heavy Turret BASE backup does not match the supported original version.")
        info.setdefault("hashes", {})[HEAVY_BASE_ASSET] = digest
        info_path.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    relatives = (*HEAVY_ASSETS, HEAVY_BASE_ASSET)
    for index, relative in enumerate(relatives, 1):
        path_item = _heavy_backup_path(path, relative)
        if not path_item.is_file():
            raise RuntimeError(f"The saved Heavy Turret original is missing: {path_item.name}")
        digest = _hash_file(path_item, progress, f"Verifying Heavy Turret backup {index}/{len(relatives)}")
        recorded = info.get("hashes", {}).get(relative)
        if recorded is None and f"ShooterGame/{relative}" in info.get("hashes", {}):
            recorded = info["hashes"][f"ShooterGame/{relative}"]
        if relative == HEAVY_BASE_ASSET:
            # BASE is shared with TEK turrets, dinos, and other profiles. Its saved
            # snapshot may include those other colours, so validate snapshot integrity
            # against its own recorded hash and use the verified vanilla sibling as
            # the source when restoring only Heavy Turret's sparse ranges.
            if recorded is None or digest != recorded:
                raise RuntimeError(f"The saved Heavy Turret shared BASE snapshot no longer verifies: {path_item.name}")
            _original_base_source(game_root, backup_parent, expected[relative])
        elif digest != expected[relative] or (recorded is not None and recorded != digest):
            raise RuntimeError(f"The saved Heavy Turret original no longer verifies: {path_item.name}")


def _ensure_heavy_backup(game_root: Path, backup_parent: Path, manifest: dict, progress=None) -> Path:
    final = _heavy_backup_root(game_root, backup_parent)
    if final.exists():
        _heavy_verify_backup(final, game_root, backup_parent, manifest, progress)
        return final
    backup_parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{final.name}.", suffix=".partial", dir=backup_parent))
    try:
        hashes = {}
        relatives = (*HEAVY_ASSETS, HEAVY_BASE_ASSET)
        for index, relative in enumerate(relatives, 1):
            expected_hash = manifest["expected_originals"][relative]
            source = (
                _original_base_source(game_root, backup_parent, expected_hash)
                if relative == HEAVY_BASE_ASSET else
                game_root / "ShooterGame" / Path(*PurePosixPath(relative).parts)
            )
            if not source.is_file():
                raise RuntimeError(f"ARK is missing the Heavy Turret asset {source}.")
            destination = _heavy_backup_path(staging, relative)
            digest = _copy_file(source, destination, progress, f"Saving Heavy Turret original {index}/{len(relatives)}")
            if digest != expected_hash:
                raise RuntimeError(
                    f"{source.name} does not match the supported original ARK version. "
                    "No game files were changed. Verify ARK files, then try again."
                )
            hashes[relative] = digest
        (staging / "backup.json").write_text(
            json.dumps({"ark_root": str(game_root.resolve()), "hashes": hashes}, indent=2) + "\n",
            encoding="utf-8",
        )
        staging.rename(final)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return final


def _heavy_profile_ranges(manifest: dict):
    profile = manifest["base_texture_profile"]
    blocks = [
        (int(profile["block_start"]) + int(index) * int(profile["block_stride"]) + int(profile["color_endpoint_offset"]), 4)
        for index in profile["block_indices"]
    ]
    vectors = [(int(offset), 16) for offset in manifest["base_vector_offsets"]]
    return blocks + vectors


def _heavy_recolor_base(base_file: Path, manifest: dict, rgb: tuple[int, int, int], progress=None) -> None:
    profile = manifest["base_texture_profile"]
    red565 = int(profile["reference_rgb565"])
    target565 = _heavy_pack565(rgb)
    red_vector = struct.pack("<4f", *manifest["reference_base_vector"])
    target_vector = _heavy_emissive(rgb, 4.0)
    with base_file.open("r+b") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_WRITE) as mapped:
        for offset, _length in _heavy_profile_ranges(manifest)[:-len(manifest["base_vector_offsets"])]:
            # The original red seed has a fixed endpoint colour. Reset these known
            # blocks first so choosing a second HEX never layers onto the last one.
            struct.pack_into("<HH", mapped, offset, red565, red565)
            if struct.unpack_from("<HH", mapped, offset) != (red565, red565):
                raise RuntimeError("Heavy Turret distant mip endpoint validation failed.")
            struct.pack_into("<HH", mapped, offset, target565, target565)
        for offset in manifest["base_vector_offsets"]:
            mapped[int(offset):int(offset) + 16] = red_vector
            if mapped[int(offset):int(offset) + 16] != red_vector:
                raise RuntimeError("Heavy Turret distant material vector validation failed.")
            mapped[int(offset):int(offset) + 16] = target_vector
        mapped.flush()
    _notify(progress, f"Updated {len(profile['block_indices'])} Heavy Turret distant mip blocks and 2 material vectors.")


def _heavy_install_set(source_tree: Path, game_root: Path, progress=None, label="Installing", include_base=True) -> None:
    relatives = (*HEAVY_ASSETS, *((HEAVY_BASE_ASSET,) if include_base else ()))
    for index, relative in enumerate(relatives, 1):
        source_file = _heavy_backup_path(source_tree, relative)
        target = game_root / "ShooterGame" / Path(*PurePosixPath(relative).parts)
        _copy_file(source_file, target, progress, f"{label} Heavy Turret {index}/{len(relatives)}")


def apply_heavy_turret_color(game_root: Path, color: str, seed_bundle: Path,
                             backup_parent: Path, progress=None) -> str:
    """Tint close and distant Heavy Turret mips from verified originals and the embedded red seed."""
    color, rgb = _heavy_color(color)
    game_root = Path(game_root).resolve()
    if not (game_root / "ShooterGame" / "Binaries" / "Win64" / "ShooterGame.exe").is_file():
        raise RuntimeError(f"Select the ARK install folder; ShooterGame.exe was not found in {game_root}.")
    _ensure_ark_closed()
    manifest, base_patch = _heavy_seed(Path(seed_bundle))
    expected_sizes = manifest.get("asset_sizes", {})
    for relative in (*HEAVY_ASSETS, HEAVY_BASE_ASSET):
        live = game_root / "ShooterGame" / Path(*PurePosixPath(relative).parts)
        if not live.is_file() or live.stat().st_size != expected_sizes.get(relative):
            raise RuntimeError(f"ARK's {live.name} is not the supported Heavy Turret asset size.")
    backup_parent = Path(backup_parent)
    backup = _ensure_heavy_backup(game_root, backup_parent, manifest, progress)
    temporary = Path(tempfile.mkdtemp(prefix="nexora-heavy-turret-glow-"))
    try:
        shooter_root = temporary / "ShooterGame"
        files = {}
        for relative in HEAVY_ASSETS:
            files[relative] = _heavy_backup_path(backup, relative).read_bytes()
        texture_path = next(relative for relative in HEAVY_ASSETS if relative.endswith("T_HeavyTurret_D.uasset"))
        mic_path = next(relative for relative in HEAVY_ASSETS if relative.endswith("HeavyTurret_MIC.uasset"))
        off_path = next(relative for relative in HEAVY_ASSETS if relative.endswith("HeavyTurret_OFF_MIC.uasset"))
        mic_data, off_data = files[mic_path], files[off_path]
        if len(mic_data) != 1_781_751 or len(off_data) != 1_302:
            raise RuntimeError("Heavy Turret material asset sizes changed; no game files were changed.")
        if struct.unpack_from("<4f", mic_data, HEAVY_MIC_VECTOR) != (200.0, 0.0, 0.0, 4.0):
            raise RuntimeError("Heavy Turret ON material does not match its supported original values.")
        if struct.unpack_from("<4f", off_data, HEAVY_OFF_VECTOR) != (200.0, 0.0, 0.0, 0.0):
            raise RuntimeError("Heavy Turret OFF material does not match its supported original values.")
        files[texture_path] = _heavy_recolor_texture(files[texture_path], rgb)
        changed_mic, changed_off = bytearray(mic_data), bytearray(off_data)
        changed_mic[HEAVY_MIC_VECTOR:HEAVY_MIC_VECTOR + 16] = _heavy_emissive(rgb, 4.0)
        changed_off[HEAVY_OFF_VECTOR:HEAVY_OFF_VECTOR + 16] = _heavy_emissive(rgb, 0.0)
        files[mic_path], files[off_path] = bytes(changed_mic), bytes(changed_off)
        for relative, data in files.items():
            destination = _tree_file(shooter_root, relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        base_target = _tree_file(shooter_root, HEAVY_BASE_ASSET)
        base_source = _tree_file(game_root / "ShooterGame", HEAVY_BASE_ASSET)
        _notify(progress, "Preparing the 1.8 GB shared BASE asset for distant Heavy Turret mips…")
        _copy_file(base_source, base_target, progress, "Preparing shared BASE copy")
        _apply_sparse_patch(base_target, base_patch)
        _heavy_recolor_base(base_target, manifest, rgb, progress)
        _ensure_ark_closed()
        try:
            _heavy_install_set(temporary, game_root, progress)
        except Exception as error:
            try:
                _heavy_install_set(backup, game_root, progress, "Restoring original", include_base=False)
                live_base = _tree_file(game_root / "ShooterGame", HEAVY_BASE_ASSET)
                _restore_sparse_profile(
                    live_base,
                    _original_base_source(game_root, backup_parent, manifest["expected_originals"][HEAVY_BASE_ASSET]),
                    base_patch,
                    _heavy_profile_ranges(manifest),
                    progress,
                )
            except Exception as restore_error:
                raise RuntimeError(f"Install failed ({error}); Heavy Turret rollback also failed ({restore_error}).") from error
            raise RuntimeError(f"Install failed; Heavy Turret original assets were restored: {error}") from error
        (backup / "installed-state.json").write_text(
            json.dumps({"current_hex": color, "original_restored": False}, indent=2) + "\n", encoding="utf-8"
        )
    finally:
        shutil.rmtree(temporary, ignore_errors=True)
    return f"Installed Heavy Turret colour #{color}. Restart ARK to load it. Distant mips were updated from BASE_ExtraResourcesContainer."


def restore_heavy_turret_original(game_root: Path, seed_bundle: Path,
                                 backup_parent: Path, progress=None) -> str:
    """Restore only the Heavy Turret's close-up and distant assets, preserving TEK changes."""
    game_root = Path(game_root).resolve()
    if not (game_root / "ShooterGame" / "Binaries" / "Win64" / "ShooterGame.exe").is_file():
        raise RuntimeError(f"Select the ARK install folder; ShooterGame.exe was not found in {game_root}.")
    _ensure_ark_closed()
    manifest, base_patch = _heavy_seed(Path(seed_bundle))
    backup_parent = Path(backup_parent)
    backup = _heavy_backup_root(game_root, backup_parent)
    if not backup.exists():
        raise RuntimeError("No Heavy Turret original backup exists yet. Apply a colour first to create one.")
    _heavy_verify_backup(backup, game_root, backup_parent, manifest, progress)
    _notify(progress, "Restoring original Heavy Turret assets…")
    _ensure_ark_closed()
    _heavy_install_set(backup, game_root, progress, "Restoring original", include_base=False)
    live_base = _tree_file(game_root / "ShooterGame", HEAVY_BASE_ASSET)
    original_base = _original_base_source(
        game_root, backup_parent, manifest["expected_originals"][HEAVY_BASE_ASSET]
    )
    _restore_sparse_profile(live_base, original_base, base_patch, _heavy_profile_ranges(manifest), progress)
    state = backup / "installed-state.json"
    state.write_text(json.dumps({"original_restored": True}, indent=2) + "\n", encoding="utf-8")
    return "Original Heavy Turret close-up and distant assets restored. Other turret colours were preserved. Restart ARK."


# Tek Generator profile derived from the saved ARK Tool capture.
GENERATOR_ASSETS = (
    "Content/PrimalEarth/TekTier/Tek_Generator/tek_generator_D.uasset",
    "Content/PrimalEarth/TekTier/Tek_Generator/tek_generator_Layered.uasset",
    "Content/PrimalEarth/TekTier/Tek_Generator/tek_generator_MIC.uasset",
)


GENERATOR_BASE_ASSET = "SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset"


def _generator_seed(bundle: Path):
    if not bundle.is_file():
        raise RuntimeError(f"Tek Generator Colour Material data is missing: {bundle}")
    try:
        with zipfile.ZipFile(bundle, "r") as archive:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            originals = {name: archive.read("original/" + name) for name in GENERATOR_ASSETS}
            red = {name: archive.read("red/" + name) for name in GENERATOR_ASSETS}
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise RuntimeError(f"Could not read Tek Generator Colour Material data: {error}") from error
    expected = manifest.get("expected_originals")
    expected_red = manifest.get("expected_modded")
    profiles = manifest.get("base_profiles")
    if (manifest.get("format_version") != 1 or not isinstance(expected, dict)
            or not isinstance(expected_red, dict) or not isinstance(profiles, dict)
            or any(name not in expected or name not in expected_red for name in (*GENERATOR_ASSETS, GENERATOR_BASE_ASSET))):
        raise RuntimeError("Tek Generator Colour Material data is incomplete or unsupported.")
    if len(profiles.get("dxt5", {}).get("offsets", [])) != 343 or len(profiles.get("dxt1", {}).get("offsets", [])) != 343:
        raise RuntimeError("Tek Generator distant texture profile failed its completeness check.")
    for relative in GENERATOR_ASSETS:
        if len(originals[relative]) != manifest["asset_sizes"].get(relative):
            raise RuntimeError(f"Tek Generator original seed has the wrong size: {Path(relative).name}")
        if len(red[relative]) != manifest["asset_sizes"].get(relative):
            raise RuntimeError(f"Tek Generator colour seed has the wrong size: {Path(relative).name}")
        if hashlib.sha256(originals[relative]).hexdigest() != expected[relative]:
            raise RuntimeError(f"Tek Generator original seed failed verification: {Path(relative).name}")
        if hashlib.sha256(red[relative]).hexdigest() != expected_red[relative]:
            raise RuntimeError(f"Tek Generator colour seed failed verification: {Path(relative).name}")
    return manifest, originals, red


def _generator_color(color: str):
    value = str(color).strip().lstrip("#").upper()
    if len(value) != 6 or any(char not in "0123456789ABCDEF" for char in value):
        raise ValueError("Enter a six-digit HEX colour using 0–9 and A–F.")
    return value, tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def _generator_pack565(rgb):
    red, green, blue = rgb
    return (((red * 31 + 127) // 255) << 11) | (((green * 63 + 127) // 255) << 5) | ((blue * 31 + 127) // 255)


def _generator_linear(channel):
    value = channel / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _generator_vector(rgb):
    # This asset stores the colour channels in BGR order with a fixed 4x emissive scale.
    red, green, blue = rgb
    return struct.pack("<3f", 4.0 * _generator_linear(blue),
                       4.0 * _generator_linear(green), 4.0 * _generator_linear(red))


def _generator_recolor_seed(data: bytes, profile: dict, rgb, inverse=False, progress=None, label="texture") -> bytes:
    output = bytearray(data)
    start, stride = int(profile["start"]), int(profile["stride"])
    red_pattern = bytes.fromhex(profile["pattern"])
    target_rgb = tuple(255 - channel for channel in rgb) if inverse else rgb
    packed = struct.pack("<H", _generator_pack565(target_rgb))
    target = packed * 2 + b"\0\0\0\0"
    count = 0
    for offset in range(start, len(output) - 7, stride):
        if output[offset:offset + 8] == red_pattern:
            output[offset:offset + 8] = target
            count += 1
    if count != int(profile["block_count"]):
        raise RuntimeError(f"Tek Generator {label} validation failed: found {count:,} colour blocks.")
    _notify(progress, f"Updated {count:,} Tek Generator {label} blocks.")
    return bytes(output)


def _generator_base_patch(manifest: dict, rgb):
    profiles = manifest["base_profiles"]
    red565 = struct.pack("<H", _generator_pack565(rgb))
    inverse = tuple(255 - channel for channel in rgb)
    layered565 = struct.pack("<H", _generator_pack565(inverse))
    records = []
    for name, packed in (("dxt5", red565), ("dxt1", layered565)):
        profile = profiles[name]
        offsets = profile["offsets"]
        originals = profile["original_blocks"]
        if len(offsets) != len(originals) or len(offsets) != 343:
            raise RuntimeError(f"Tek Generator {name} BASE backup profile is incomplete.")
        target = packed * 2 + b"\0\0\0\0"
        for offset, old_hex in zip(offsets, originals):
            old = bytes.fromhex(old_hex)
            if len(old) != 8:
                raise RuntimeError("Tek Generator BASE profile contains an invalid saved block.")
            records.append((int(offset), old, target))
    vector = profiles["vector"]
    original_vector = bytes.fromhex(vector["original"])
    red_vector = bytes.fromhex(vector["red"])
    if len(original_vector) != 14 or len(red_vector) != 14:
        raise RuntimeError("Tek Generator BASE material vector profile is invalid.")
    target_vector = red_vector[:2] + _generator_vector(rgb)
    records.append((int(vector["offset"]), original_vector, target_vector))
    return sorted(records)


def _generator_patch_base(base_path: Path, records, use_target: bool):
    with base_path.open("r+b") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_WRITE) as mapped:
        for offset, original, target in records:
            mapped[offset:offset + len(target)] = target if use_target else original
        mapped.flush()


def _generator_check_base(base_path: Path, records, allowed_targets=()):
    with base_path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        for offset, original, target in records:
            current = mapped[offset:offset + len(target)]
            if current != original and current not in allowed_targets and current != target:
                raise RuntimeError("The shared BASE asset has an unrecognized Tek Generator colour change. Restore/verify ARK files first.")


def _generator_check_version(base_path: Path, manifest: dict):
    expected_size = manifest["asset_sizes"][GENERATOR_BASE_ASSET]
    if not base_path.is_file() or base_path.stat().st_size != expected_size:
        raise RuntimeError("ARK's shared BASE asset is not the supported Tek Generator version.")
    sentinels = manifest.get("base_sentinels", [])
    if len(sentinels) < 4:
        raise RuntimeError("Tek Generator shared BASE version markers are missing.")
    with base_path.open("rb") as stream:
        for item in sentinels:
            stream.seek(int(item["offset"]))
            data = stream.read(int(item["length"]))
            if hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise RuntimeError("ARK's shared BASE asset does not match the supported version markers.")


def _generator_backup_root(game_root: Path, backup_parent: Path) -> Path:
    return _backup_root(game_root, backup_parent)


def _generator_backup_assets(backup: Path):
    return backup / "ShooterGame"


def _generator_ensure_backup(game_root: Path, backup_parent: Path, manifest: dict,
                             originals: dict[str, bytes], progress=None) -> Path:
    final = _generator_backup_root(game_root, backup_parent)
    if final.exists():
        info_file = final / "backup.json"
        if not info_file.is_file():
            raise RuntimeError(f"The Tek Generator original backup is incomplete: {final}")
        info = json.loads(info_file.read_text(encoding="utf-8"))
        if Path(info.get("ark_root", "")).resolve() != game_root.resolve():
            raise RuntimeError("The Tek Generator backup belongs to a different ARK folder.")
        for relative in GENERATOR_ASSETS:
            path = _tree_file(_generator_backup_assets(final), relative)
            if not path.is_file() or _hash_file(path, progress, "Verifying Tek Generator backup") != manifest["expected_originals"][relative]:
                raise RuntimeError(f"The saved Tek Generator original no longer verifies: {path.name}")
        base_info_path = final / "base-original.json"
        if not base_info_path.is_file():
            raise RuntimeError("The Tek Generator shared BASE backup fragments are missing.")
        expected_base_info = {key: manifest["base_profiles"][key] for key in ("dxt5", "dxt1", "vector")}
        if json.loads(base_info_path.read_text(encoding="utf-8")) != expected_base_info:
            raise RuntimeError("The saved Tek Generator shared BASE backup fragments do not verify.")
        return final

    backup_parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{final.name}.", suffix=".partial", dir=backup_parent))
    try:
        hashes = {}
        for index, relative in enumerate(GENERATOR_ASSETS, 1):
            data = originals[relative]
            if hashlib.sha256(data).hexdigest() != manifest["expected_originals"][relative]:
                raise RuntimeError(f"The bundled Tek Generator original failed verification: {Path(relative).name}")
            destination = _tree_file(_generator_backup_assets(staging), relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
            hashes[relative] = manifest["expected_originals"][relative]
            _notify(progress, f"Saving original Tek Generator asset {index}/{len(GENERATOR_ASSETS)}")
        base_info = {key: manifest["base_profiles"][key] for key in ("dxt5", "dxt1", "vector")}
        (staging / "base-original.json").write_text(json.dumps(base_info, separators=(",", ":")) + "\n", encoding="utf-8")
        (staging / "backup.json").write_text(json.dumps({
            "ark_root": str(game_root.resolve()), "hashes": hashes,
            "base_original_sha256": manifest["expected_originals"][GENERATOR_BASE_ASSET],
        }, indent=2) + "\n", encoding="utf-8")
        staging.rename(final)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return final


def _generator_validate_game_root(game_root: Path):
    if not (game_root / "ShooterGame" / "Binaries" / "Win64" / "ShooterGame.exe").is_file():
        raise RuntimeError(f"Select the ARK install folder; ShooterGame.exe was not found in {game_root}.")
    missing = [str(game_root / "ShooterGame" / Path(*PurePosixPath(name).parts))
               for name in (*GENERATOR_ASSETS, GENERATOR_BASE_ASSET)
               if not (game_root / "ShooterGame" / Path(*PurePosixPath(name).parts)).is_file()]
    if missing:
        raise RuntimeError("ARK is missing required Tek Generator assets:\n" + "\n".join(missing))


def apply_tek_generator_color(game_root: Path, color: str, seed_bundle: Path,
                              backup_parent: Path, progress=None) -> str:
    """Recolour the Tek Generator close and distance textures from its verified captured seed."""
    color, rgb = _generator_color(color)
    game_root = Path(game_root).resolve()
    _generator_validate_game_root(game_root)
    _ensure_ark_closed()
    manifest, originals, red = _generator_seed(Path(seed_bundle))
    base_path = _tree_file(game_root / "ShooterGame", GENERATOR_BASE_ASSET)
    _generator_check_version(base_path, manifest)
    profiles = manifest
    outputs = {
        GENERATOR_ASSETS[0]: _generator_recolor_seed(red[GENERATOR_ASSETS[0]], profiles["generator_d"], rgb, False, progress, "close-up DXT5"),
        GENERATOR_ASSETS[1]: _generator_recolor_seed(red[GENERATOR_ASSETS[1]], profiles["generator_layered"], rgb, True, progress, "layered DXT1"),
    }
    mic = bytearray(red[GENERATOR_ASSETS[2]])
    mic_profile = manifest["mic_profile"]
    mic_offset = int(mic_profile["offset"])
    red_mic = bytes.fromhex(mic_profile["red"])
    if mic[mic_offset:mic_offset + len(red_mic)] != red_mic:
        raise RuntimeError("Tek Generator MIC seed failed its colour profile check.")
    mic[mic_offset + 2:mic_offset + 14] = _generator_vector(rgb)
    outputs[GENERATOR_ASSETS[2]] = bytes(mic)

    base_records = _generator_base_patch(manifest, rgb)
    backup_parent = Path(backup_parent)
    backup = _generator_ensure_backup(game_root, backup_parent, manifest, originals, progress)
    prior_state_path = backup / "installed-state.json"
    prior_state = {}
    if prior_state_path.is_file():
        prior_state = json.loads(prior_state_path.read_text(encoding="utf-8"))
    previous_color = prior_state.get("current_hex", "") if not prior_state.get("original_restored", False) else ""
    allowed_base_records = (
        _generator_base_patch(manifest, _generator_color(previous_color)[1])
        if previous_color else _generator_base_patch(manifest, (255, 0, 0))
    )
    _generator_check_base(base_path, allowed_base_records)
    for relative in GENERATOR_ASSETS:
        live = _tree_file(game_root / "ShooterGame", relative)
        if live.stat().st_size != manifest["asset_sizes"][relative]:
            raise RuntimeError(f"ARK's {live.name} is not the supported Tek Generator asset size.")
        current_hash = _hash_file(live, progress, "Checking Tek Generator asset")
        allowed = {manifest["expected_originals"][relative], manifest["expected_modded"][relative]}
        if prior_state.get("installed_hashes", {}).get(relative):
            allowed.add(prior_state["installed_hashes"][relative])
        if current_hash not in allowed:
            raise RuntimeError(f"ARK's {live.name} has an unrecognized change. Restore/verify ARK files first.")

    rollback_base_records = []
    with base_path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        rollback_base_records = [
            (offset, mapped[offset:offset + len(target)], target)
            for offset, _original, target in base_records
        ]
    previous_files = {
        relative: _tree_file(game_root / "ShooterGame", relative).read_bytes()
        for relative in GENERATOR_ASSETS
    }
    try:
        _ensure_ark_closed()
        _generator_patch_base(base_path, base_records, True)
        for relative in GENERATOR_ASSETS:
            target = _tree_file(game_root / "ShooterGame", relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(outputs[relative])
        hashes = {relative: hashlib.sha256(data).hexdigest() for relative, data in outputs.items()}
        prior_state_path.write_text(json.dumps({
            "current_hex": color, "original_restored": False, "installed_hashes": hashes,
        }, indent=2) + "\n", encoding="utf-8")
    except Exception as error:
        try:
            _generator_patch_base(base_path, rollback_base_records, False)
            for relative in GENERATOR_ASSETS:
                _tree_file(game_root / "ShooterGame", relative).write_bytes(previous_files[relative])
        except Exception as rollback_error:
            raise RuntimeError(f"Tek Generator install failed ({error}); rollback also failed ({rollback_error}).") from error
        raise RuntimeError(f"Tek Generator install failed; its saved original assets were restored: {error}") from error
    return f"Installed Tek Generator colour #{color}. Close-up and distant textures updated. Restart ARK to load it."


def restore_tek_generator_original(game_root: Path, seed_bundle: Path,
                                   backup_parent: Path, progress=None) -> str:
    """Restore only Tek Generator files and its BASE fragments, preserving other structure colours."""
    game_root = Path(game_root).resolve()
    _generator_validate_game_root(game_root)
    _ensure_ark_closed()
    manifest, originals, _red = _generator_seed(Path(seed_bundle))
    base_path = _tree_file(game_root / "ShooterGame", GENERATOR_BASE_ASSET)
    _generator_check_version(base_path, manifest)
    backup = _generator_backup_root(game_root, Path(backup_parent))
    if not (backup / "backup.json").is_file():
        raise RuntimeError("No Tek Generator original backup exists yet. Apply a colour first to create one.")
    info = json.loads((backup / "backup.json").read_text(encoding="utf-8"))
    if Path(info.get("ark_root", "")).resolve() != game_root:
        raise RuntimeError("The Tek Generator backup belongs to a different ARK folder.")
    state_file = backup / "installed-state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
    if state.get("current_hex") and not state.get("original_restored", False):
        current_records = _generator_base_patch(manifest, _generator_color(state["current_hex"])[1])
        _generator_check_base(base_path, current_records)
    else:
        _generator_check_base(base_path, _generator_base_patch(manifest, (255, 0, 0)))
    for relative in GENERATOR_ASSETS:
        source = _tree_file(_generator_backup_assets(backup), relative)
        target = _tree_file(game_root / "ShooterGame", relative)
        if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != manifest["expected_originals"][relative]:
            raise RuntimeError(f"The saved Tek Generator original does not verify: {source.name}")
        current_hash = _hash_file(target, progress, "Checking Tek Generator before restore")
        allowed_hashes = {manifest["expected_originals"][relative], manifest["expected_modded"][relative]}
        if state.get("installed_hashes", {}).get(relative):
            allowed_hashes.add(state["installed_hashes"][relative])
        if current_hash not in allowed_hashes:
            raise RuntimeError(f"ARK's {target.name} has an unrecognized change; it was left untouched.")
    _ensure_ark_closed()
    for relative in GENERATOR_ASSETS:
        source = _tree_file(_generator_backup_assets(backup), relative)
        target = _tree_file(game_root / "ShooterGame", relative)
        _copy_file(source, target, progress, f"Restoring Tek Generator {source.name}")
    _generator_patch_base(base_path, _generator_base_patch(manifest, (255, 0, 0)), False)
    state_file.write_text(json.dumps({"original_restored": True}, indent=2) + "\n", encoding="utf-8")
    return "Original Tek Generator assets restored. Other structure colours were preserved. Restart ARK."


def restore_all_material_glow_originals(game_root: Path, tek_seed_bundle: Path,
                                        heavy_seed_bundle: Path, tek_backup_parent: Path,
                                        heavy_backup_parent: Path, progress=None,
                                        generator_seed_bundle=None, generator_backup_parent=None,
                                        on_restored=None) -> str:
    """Restore saved originals for every supported Material Glow structure."""
    game_root = Path(game_root).resolve()
    tek_backup = _backup_root(game_root, Path(tek_backup_parent))
    heavy_backup = _heavy_backup_root(game_root, Path(heavy_backup_parent))
    generator_backup = (_generator_backup_root(game_root, Path(generator_backup_parent))
                        if generator_backup_parent is not None else None)
    restored, skipped = [], []

    if (tek_backup / "backup.json").is_file():
        restored.append(restore_tek_turret_original(
            game_root, Path(tek_seed_bundle), Path(tek_backup_parent), progress
        ))
        if on_restored:
            on_restored("tek")
    else:
        skipped.append("TEK Turret (no saved Nexora original backup)")

    if (heavy_backup / "backup.json").is_file():
        restored.append(restore_heavy_turret_original(
            game_root, Path(heavy_seed_bundle), Path(heavy_backup_parent), progress
        ))
        if on_restored:
            on_restored("heavy")
    else:
        skipped.append("Heavy Turret (no saved Nexora original backup)")

    if generator_backup is not None and (generator_backup / "backup.json").is_file():
        if generator_seed_bundle is None:
            raise RuntimeError("Tek Generator Colour Material data is missing.")
        restored.append(restore_tek_generator_original(
            game_root, Path(generator_seed_bundle), Path(generator_backup_parent), progress
        ))
        if on_restored:
            on_restored("tek_generator")
    else:
        skipped.append("Tek Generator (no saved Nexora original backup)")

    if not restored:
        raise RuntimeError("No saved Colour Material original backups were found for this ARK installation.")

    summary = " ".join(restored)
    if skipped:
        summary += " Skipped: " + "; ".join(skipped) + "."
    return summary


_CAPTURED_MATERIAL_GLOW_ITEMS = {
    "female_character": "Female Character", "male_character": "Male Character",
    "astro": "Astro", "bloodstalker": "Bloodstalker", "desmodus": "Desmodus",
    "noglin": "Noglin", "shadowmane": "Shadowmane", "wyvern": "Wyvern",
    "dinopithecus": "Dinopithecus", "giganotosaurus": "Giganotosaurus", "maewing": "Maewing",
    "mantis": "Mantis", "paraceratherium": "Paraceratherium", "pelagornis": "Pelagornis",
    "pteranodon": "Pteranodon", "quetzal": "Quetzal", "reaper": "Reaper", "rex": "Rex",
    "snow_owl": "Snow Owl", "stryder": "Stryder", "tapejara": "Tapejara",
    "therizinosaurus": "Therizinosaurus", "tusoteuthis": "Tusoteuthis",
    "voidwyrm": "Voidwyrm", "yutyrannus": "Yutyrannus",
    "auto_turrets": "Auto Turrets", "cryoridge": "Cryoridge",
    "tek_dedicated_storage": "Tek Dedicated Storage", "tek_force": "Tek Forcefield",
    "tek_rep": "Tek Replicator", "tek_sensor": "Tek Sensor",
    "tek_sleeping_pod": "Tek Sleeping Pod", "tek_teleporter": "Tek Teleporter",
    "tek_trans": "Tek Transmitter", "vault": "Vault",
}


_MGC_PATCH_MAGIC = b"MGDEL1\0\0"


_MGC_RED_BLOCK = bytes.fromhex("00f800f800000000")


def _mgc_hash_file(path, progress=None, label="Verifying ARK files"):
    digest = hashlib.sha256()
    size = path.stat().st_size
    read = 0
    next_report = 256 * 1024 * 1024
    with path.open("rb") as stream:
        while True:
            block = stream.read(16 * 1024 * 1024)
            if not block:
                break
            digest.update(block)
            read += len(block)
            if progress is not None and read >= next_report:
                progress.emit(f"{label} ({read * 100 // max(size, 1)}%)")
                next_report += 256 * 1024 * 1024
    return digest.hexdigest()


def _mgc_patch_records(patch, file_size):
    if len(patch) < 12 or patch[:8] != _MGC_PATCH_MAGIC:
        raise RuntimeError("The captured colour data failed its format check.")
    count = struct.unpack_from("<I", patch, 8)[0]
    cursor = 12
    records = []
    for _ in range(count):
        if cursor + 12 > len(patch):
            raise RuntimeError("The captured colour data is incomplete.")
        offset, length = struct.unpack_from("<QI", patch, cursor)
        cursor += 12
        end = cursor + length
        if not length or end > len(patch) or offset + length > file_size:
            raise RuntimeError("The captured colour data has an invalid range.")
        records.append((offset, patch[cursor:end]))
        cursor = end
    if cursor != len(patch):
        raise RuntimeError("The captured colour data contains extra bytes.")
    return records


def _mgc_apply_patch(path, patch, file_size):
    records = _mgc_patch_records(patch, file_size)
    with path.open("r+b") as stream:
        for offset, data in records:
            stream.seek(offset)
            stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _mgc_linear(channel):
    value = channel / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _mgc_rgb565(rgb):
    red, green, blue = rgb
    return ((red * 31 + 127) // 255 << 11) | ((green * 63 + 127) // 255 << 5) | ((blue * 31 + 127) // 255)


def _mgc_recolor_bytes(data, file_entry, rgb):
    output = bytearray(data)
    target = struct.pack("<HHI", _mgc_rgb565(rgb), _mgc_rgb565(rgb), 0)
    expected_blocks = int(file_entry.get("red_block_count", 0))
    count = 0
    cursor = 0
    while True:
        offset = output.find(_MGC_RED_BLOCK, cursor)
        if offset < 0:
            break
        output[offset:offset + 8] = target
        count += 1
        cursor = offset + 8
    if count != expected_blocks:
        raise RuntimeError("A captured texture no longer matches its supported colour pattern.")
    for vector in file_entry.get("linear_red_vectors", []):
        if isinstance(vector, dict):
            offset = int(vector["offset"])
            scale = float(vector.get("scale", 1.0))
        else:
            offset, scale = int(vector[0]), float(vector[1])
        if offset < 0 or offset + 12 > len(output):
            raise RuntimeError("A captured material colour is outside its supported asset.")
        struct.pack_into("<3f", output, offset,
                         scale * _mgc_linear(rgb[0]), scale * _mgc_linear(rgb[1]),
                         scale * _mgc_linear(rgb[2]))
    return bytes(output)


def _mgc_apply_shared_colour(path, shared, patch, rgb, restore=False):
    file_size = int(shared["size"])
    records = _mgc_patch_records(patch, file_size)
    red_offsets = [int(offset) for offset in shared.get("red_block_offsets", [])]
    vectors = [(int(vector["offset"]), float(vector.get("scale", 1.0)))
               for vector in shared.get("linear_red_vectors", [])]
    if any(offset < 0 or offset + 8 > file_size for offset in red_offsets):
        raise RuntimeError("A distant texture colour is outside its supported asset.")
    if any(offset < 0 or offset + 12 > file_size for offset, _scale in vectors):
        raise RuntimeError("A distant material colour is outside its supported asset.")
    ranges = sorted((offset, offset + len(data)) for offset, data in records)
    starts = [start for start, _end in ranges]
    ends = [end for _start, end in ranges]

    def patched(position):
        index = bisect.bisect_right(starts, position) - 1
        return index >= 0 and position < ends[index]

    _mgc_apply_patch(path, patch, file_size)
    red = struct.pack("<H", 0xF800) * 2 + b"\0\0\0\0"
    target565 = struct.pack("<H", _mgc_rgb565(rgb)) * 2 + b"\0\0\0\0"
    red_vector = lambda scale: struct.pack("<3f", scale, 0.0, 0.0)
    with path.open("r+b") as stream:
        for offset in red_offsets:
            if restore:
                stream.seek(offset)
                block = bytearray(stream.read(8))
                for index, value in enumerate(red):
                    if not patched(offset + index):
                        block[index] = value
                stream.seek(offset)
                stream.write(block)
            else:
                stream.seek(offset)
                stream.write(target565)
        for offset, scale in vectors:
            if restore:
                stream.seek(offset)
                value = bytearray(stream.read(12))
                original = red_vector(scale)
                for index, byte in enumerate(original):
                    if not patched(offset + index):
                        value[index] = byte
                stream.seek(offset)
                stream.write(value)
            else:
                stream.seek(offset)
                stream.write(struct.pack("<3f", scale * _mgc_linear(rgb[0]),
                                         scale * _mgc_linear(rgb[1]), scale * _mgc_linear(rgb[2])))
        stream.flush()
        os.fsync(stream.fileno())


def _mgc_atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{threading.get_ident()}.nexora-part")
    try:
        with temporary.open("wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink()
        except OSError:
            pass


def _mgc_copy_file(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + f".{threading.get_ident()}.nexora-part")
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, destination)
    finally:
        try:
            temporary.unlink()
        except OSError:
            pass


def _mgc_state_paths(game_root, backup_parent):
    root = Path(game_root).resolve()
    identity = hashlib.sha256(str(root).casefold().encode("utf-8")).hexdigest()[:20]
    folder = Path(backup_parent) / identity
    return folder, folder / "material-glow-state.json"


def _mgc_load_state(path, game_root):
    if not path.is_file():
        return {"ark_root": str(Path(game_root).resolve()), "managed_shared": {}, "applied_items": []}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RuntimeError("The hidden Colour Material backup record could not be read.") from error
    if Path(state.get("ark_root", "")).resolve() != Path(game_root).resolve():
        raise RuntimeError("The hidden Colour Material backup belongs to a different ARK folder.")
    state.setdefault("managed_shared", {})
    state.setdefault("applied_items", [])
    return state


def _mgc_json_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{threading.get_ident()}.part")
    try:
        temp.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, path)
    finally:
        try:
            temp.unlink()
        except OSError:
            pass


def _mgc_captured_change(game_root, color, bundle, backup_parent, item_id, restore=False, progress=None):
    game_root = Path(game_root).resolve()
    if item_id not in _CAPTURED_MATERIAL_GLOW_ITEMS:
        raise RuntimeError("This captured Colour Material item is not supported.")
    try:
        rgb = tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))
        if len(rgb) != 3 or len(str(color)) != 6:
            raise ValueError
    except (TypeError, ValueError):
        raise RuntimeError("Choose a valid HEX colour before applying this item.") from None
    bundle = Path(bundle)
    if not bundle.is_file():
        raise RuntimeError("The captured Colour Material data is missing from Nexora.")
    try:
        archive = zipfile.ZipFile(bundle, "r")
        manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        item = manifest["items"][item_id]
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise RuntimeError(f"Could not read the captured Colour Material data: {error}") from error
    folder, state_path = _mgc_state_paths(game_root, backup_parent)
    state = _mgc_load_state(state_path, game_root)
    item_backup = folder / "items" / item_id
    backup_info_path = item_backup / "backup.json"
    local_sources = []
    shared_sources = []
    try:
        if restore:
            backup_info = {}
            if backup_info_path.is_file():
                try:
                    backup_info = json.loads(backup_info_path.read_text(encoding="utf-8"))
                except (OSError, ValueError) as error:
                    raise RuntimeError("A saved original item backup record could not be read.") from error
            for entry in item["files"]:
                target = game_root.joinpath(*PurePosixPath(entry["path"]).parts)
                if not target.is_file() or target.stat().st_size != int(entry["size"]):
                    raise RuntimeError("A captured ARK item file is missing or has an unsupported size.")
                saved_original = item_backup.joinpath(*PurePosixPath(entry["path"]).parts)
                saved_record = backup_info.get("files", {}).get(entry["path"])
                if saved_original.is_file() and saved_record:
                    saved_hash = _mgc_hash_file(saved_original, progress, "Verifying saved original item files")
                    if (saved_hash != saved_record.get("sha256")
                            or saved_hash != entry["original_sha256"]
                            or saved_original.stat().st_size != int(entry["size"])):
                        raise RuntimeError("A saved original item file failed its integrity check; no files were changed.")
                    local_sources.append((target, saved_original, int(entry["size"]), True,
                                          entry["original_sha256"]))
                else:
                    inverse = archive.read(entry["restore_patch_member"])
                    _mgc_patch_records(inverse, int(entry["size"]))
                    local_sources.append((target, inverse, int(entry["size"]), False,
                                          entry["original_sha256"]))
            for shared in item.get("shared", []):
                target = game_root.joinpath(*PurePosixPath(shared["path"]).parts)
                if not target.is_file() or target.stat().st_size != int(shared["size"]):
                    raise RuntimeError("A shared ARK resource file is missing or has an unsupported size.")
                inverse = archive.read(shared["restore_patch_member"])
                _mgc_patch_records(inverse, int(shared["size"]))
                shared_sources.append((target, shared, inverse))
        else:
            for entry in item["files"]:
                target = game_root.joinpath(*PurePosixPath(entry["path"]).parts)
                if not target.is_file() or target.stat().st_size != int(entry["size"]):
                    raise RuntimeError("A required ARK item file is missing or has an unsupported size.")
                backup = item_backup.joinpath(*PurePosixPath(entry["path"]).parts)
                if backup.is_file():
                    info = json.loads(backup_info_path.read_text(encoding="utf-8")) if backup_info_path.is_file() else {}
                    record = info.get("files", {}).get(entry["path"])
                    if not record or _mgc_hash_file(backup) != record.get("sha256"):
                        raise RuntimeError("A saved original item backup failed its integrity check.")
                else:
                    digest = _mgc_hash_file(target, progress, "Checking the original item files")
                    if digest != entry["original_sha256"]:
                        raise RuntimeError("The original ARK item files do not match this captured profile. Restore/verify ARK files, then try again.")
                    local_sources.append((target, None))
            for shared in item.get("shared", []):
                target = game_root.joinpath(*PurePosixPath(shared["path"]).parts)
                if not target.is_file() or target.stat().st_size != int(shared["size"]):
                    raise RuntimeError("A shared ARK resource file is missing or has an unsupported size.")
                if not state["managed_shared"].get(shared["key"]):
                    baseline = manifest["shared_baselines"][shared["key"]]
                    digest = _mgc_hash_file(target, progress, "Checking shared ARK resources")
                    if digest not in baseline["accepted_sha256"]:
                        # The main BASE resource is also edited by Nexora's three existing glow profiles.
                        # They validate their own offsets and supported version before writing.
                        if shared["key"] != "base_main":
                            raise RuntimeError("A shared ARK resource file does not match this captured profile version. Restore/verify ARK files, then try again.")
                patch = archive.read(shared["patch_member"])
                _mgc_patch_records(patch, int(shared["size"]))
                shared_sources.append((target, shared, patch))
        # Validate all bundled local seeds before changing any game files.
        prepared = []
        if not restore:
            for entry in item["files"]:
                seed = archive.read(entry["seed_member"])
                if len(seed) != int(entry["size"]) or hashlib.sha256(seed).hexdigest() != entry["modded_sha256"]:
                    raise RuntimeError("A bundled captured item failed its integrity check.")
                output = _mgc_recolor_bytes(seed, entry, rgb)
                target = game_root.joinpath(*PurePosixPath(entry["path"]).parts)
                prepared.append((target, output, entry))
        # Save original local files before the first install, then apply the sparse shared data.
        if not restore:
            item_backup.mkdir(parents=True, exist_ok=True)
            records = {}
            for entry in item["files"]:
                target = game_root.joinpath(*PurePosixPath(entry["path"]).parts)
                backup = item_backup.joinpath(*PurePosixPath(entry["path"]).parts)
                if not backup.is_file():
                    _mgc_copy_file(target, backup)
                digest = _mgc_hash_file(backup)
                if digest != entry["original_sha256"]:
                    raise RuntimeError("A saved original item backup does not match the verified ARK original.")
                records[entry["path"]] = {"sha256": digest, "size": int(entry["size"])}
            _mgc_json_write(backup_info_path, {"ark_root": str(game_root), "files": records})
            try:
                for target, output, _entry in prepared:
                    _mgc_atomic_write(target, output)
                for target, shared, patch in shared_sources:
                    _mgc_apply_shared_colour(target, shared, patch, rgb, False)
                    state["managed_shared"][shared["key"]] = True
                if item_id not in state["applied_items"]:
                    state["applied_items"].append(item_id)
                _mgc_json_write(state_path, state)
            except Exception:
                for target, shared, _patch in reversed(shared_sources):
                    try:
                        inverse = archive.read(shared["restore_patch_member"])
                        _mgc_apply_shared_colour(target, shared, inverse, rgb, True)
                    except Exception:
                        pass
                for target, _output, entry in prepared:
                    backup = item_backup.joinpath(*PurePosixPath(entry["path"]).parts)
                    if backup.is_file():
                        try: _mgc_copy_file(backup, target)
                        except Exception: pass
                raise
            return f"Applied {_CAPTURED_MATERIAL_GLOW_ITEMS[item_id]} colour #{color.upper()}. Restart ARK to load it."
        # Restore only this profile's recorded ranges, preserving other colours in shared containers.
        for target, shared, patch in shared_sources:
            _mgc_apply_shared_colour(target, shared, patch, rgb, True)
            state["managed_shared"][shared["key"]] = True
        for target, source, file_size, is_saved_original, expected_hash in local_sources:
            if is_saved_original:
                _mgc_copy_file(source, target)
                if _mgc_hash_file(target, progress, "Verifying restored item files") != expected_hash:
                    raise RuntimeError("A restored original item file failed verification.")
            else:
                _mgc_apply_patch(target, source, file_size)
        state["applied_items"] = [key for key in state["applied_items"] if key != item_id]
        _mgc_json_write(state_path, state)
        return f"Restored the saved original {_CAPTURED_MATERIAL_GLOW_ITEMS[item_id]} assets. Restart ARK to load them."
    finally:
        archive.close()


def _mgc_restore_all(game_root, bundle, backup_parent, progress=None, on_restored=None):
    folder, state_path = _mgc_state_paths(game_root, backup_parent)
    state = _mgc_load_state(state_path, game_root)
    known_applied = set(state.get("applied_items", []))
    restored = []
    for item_id in _CAPTURED_MATERIAL_GLOW_ITEMS:
        backup_record = folder / "items" / item_id / "backup.json"
        # A profile backup proves Nexora applied that item at least once. Skip profiles
        # with no backup and no applied-state record; writing their historical patch
        # into a newer or otherwise untouched ARK install can corrupt shared assets.
        if item_id not in known_applied and not backup_record.is_file():
            continue
        try:
            _mgc_captured_change(game_root, "FFFFFF", bundle, backup_parent, item_id, True, progress)
            restored.append(_CAPTURED_MATERIAL_GLOW_ITEMS[item_id])
            if on_restored:
                on_restored(item_id)
        except Exception as error:
            raise RuntimeError(f"Could not restore {_CAPTURED_MATERIAL_GLOW_ITEMS[item_id]}: {error}") from error
    if not restored:
        return "No saved captured-item colours were found. Restart ARK to load any structure restores."
    return "Restored captured item originals: " + ", ".join(restored) + ". Restart ARK to load them."


_FLAK_BASE_REL = "ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset"


_FLAK_MESH_REL = "ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset"


_FLAK_TEST_STATE = APP_DATA_DIR / "Flak Armor Test" / "state.json"


_FLAK_CUSTOM_PARTS = {
    "Boots": {
        "material": "ShooterGame/Content/PrimalEarth/Human/Male/Outfits/Metal/Materials/Male_Metal_Boots_Colorize_MIC.uasset",
        "shared": _FLAK_BASE_REL, "delta": 1040048314,
        "regions": {"Region 1": (6144, "0AD7233F4ED1113F4ED1113F"), "Region 6": (6280, "AF5F203FC5AB143F5C8F223F")},
    },
    "Chest": {
        "material": "ShooterGame/Content/PrimalEarth/Human/Male/Outfits/Metal/Materials/Male_Metal_Shirt_Colorize_MIC.uasset",
        "shared": _FLAK_BASE_REL, "delta": 1044774046,
        "regions": {
            "Region 1": (6144, "B6BF2F3F82732E3FB81E453F"), "Region 2": (6280, "85EB713F64E6323FA470B53E"),
            "Region 3": (6416, "C976223F096F1B3FCDCC2C3F"), "Region 5": (6552, "0000803F28F2E43EF6285C3E"),
            "Region 6": (6688, "FC8B283FAC1C223F52B83E3F"),
        },
    },
    "First Person": {
        "material": "ShooterGame/Content/PrimalEarth/Human/Male/Outfits/Metal/Materials/Male_Metal_FPV_Colorize_MIC.uasset",
        "shared": _FLAK_BASE_REL, "delta": 1041229587,
        "regions": {
            "Region 1": (6460, "C592463F711B453F52B85E3F"), "Region 2": (6596, "85EB713F64E6323FA470B53E"),
            "Region 5": (6732, "3D0A773FA375243F70CEE03E"), "Region 6": (6868, "FC8B283FAC1C223F52B83E3F"),
        },
    },
    "Gloves": {
        "material": "ShooterGame/Content/PrimalEarth/Human/Male/Outfits/Metal/Materials/Male_Metal_Gloves_Colorize_MIC.uasset",
        "shared": _FLAK_BASE_REL, "delta": 1042410874,
        "regions": {
            "Region 1": (6154, "C592463F711B453F52B85E3F"), "Region 2": (6290, "85EB713F64E6323FA470B53E"),
            "Region 5": (6426, "3D0A773FA375243F70CEE03E"), "Region 6": (6562, "FC8B283FAC1C223F52B83E3F"),
        },
    },
    "Helmet": {
        "material": "ShooterGame/Content/PrimalEarth/Human/Male/Outfits/Metal/Materials/Male_Metal_Hat_Colorize_MIC.uasset",
        "shared": _FLAK_MESH_REL, "delta": 293483064,
        "regions": {
            "Region 1": (6124, "EDB6473F713D463F0000603F"), "Region 5": (6260, "E17A143F363C2D3E00000000"),
            "Region 6": (6396, "FC8B283FAC1C223F52B83E3F"),
        },
    },
    "Legs": {
        "material": "ShooterGame/Content/PrimalEarth/Human/Male/Outfits/Metal/Materials/Male_Metal_Pants_Colorize_MIC.uasset",
        "shared": _FLAK_BASE_REL, "delta": 1043592397,
        "regions": {
            "Region 1": (6144, "5839DC3E632ADD3E7B14EE3E"), "Region 2": (6280, "F6285C3FB75D343F7958C83E"),
            "Region 3": (6416, "52B9013F6495FA3E1F850B3F"), "Region 5": (6552, "A470FD3E98DC383E4A29283D"),
            "Region 6": (6688, "7E57283F399C253F9A99393F"),
        },
    },
}


_FLAK_CAPTURED_COLOURS = {
    "Region 1": "0000803F0000000000000000", "Region 2": "000000000000803FA90A833C",
    "Region 3": "AEF5763F000000000000803F", "Region 5": "00000000C9B6543C0000803F",
    "Region 6": "0000803F80924A3F00000000",
}


def _flak_srgb_linear(channel):
    value = int(channel) / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _flak_hex_vector(value):
    text = str(value).strip().lstrip("#")
    if len(text) != 6:
        raise ValueError("Choose a six-digit HEX colour.")
    try:
        rgb = tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        raise ValueError("HEX colours can only contain 0–9 and A–F.") from None
    return struct.pack("<3f", *(_flak_srgb_linear(channel) for channel in rgb))


def _flak_read_vector(path, offset):
    with Path(path).open("rb") as stream:
        stream.seek(int(offset))
        data = stream.read(12)
    if len(data) != 12:
        raise RuntimeError(f"{Path(path).name} is too short at a captured Flak colour location.")
    return data


def _flak_write_vectors(changes):
    handles = {}
    try:
        for path, offset, data in changes:
            path = Path(path)
            if path not in handles:
                handles[path] = path.open("r+b")
            handles[path].seek(int(offset))
            handles[path].write(data)
        for stream in handles.values():
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        for stream in handles.values():
            stream.close()


def _flak_load_test_state(game_root):
    if not _FLAK_TEST_STATE.is_file():
        return {"parts": {}}
    try:
        state = json.loads(_FLAK_TEST_STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError("The saved Flak colour restore data could not be read.") from None
    saved_root = str(state.get("ark_root", ""))
    if saved_root and Path(saved_root).resolve() != Path(game_root).resolve():
        raise RuntimeError("The saved Flak colour data belongs to a different ARK folder.")
    state.setdefault("parts", {})
    return state


def _flak_save_test_state(state):
    _FLAK_TEST_STATE.parent.mkdir(parents=True, exist_ok=True)
    temp = _FLAK_TEST_STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(temp, _FLAK_TEST_STATE)


def _flak_apply_custom_colours(game_root, parts, colours):
    game_root = Path(game_root).resolve()
    if ark_running_processes(("ShooterGame.exe",)):
        raise RuntimeError("Close ARK completely before applying or restoring Flak colours.")
    state = _flak_load_test_state(game_root)
    updates, prior, pending = [], {}, {}
    for part in parts:
        config = _FLAK_CUSTOM_PARTS[part]
        material = game_root.joinpath(*PurePosixPath(config["material"]).parts)
        shared = game_root.joinpath(*PurePosixPath(config["shared"]).parts)
        if not material.is_file() or not shared.is_file():
            raise RuntimeError(f"The {part} material or shared ARK asset was not found.")
        existing = state["parts"].get(part)
        original_values = existing.get("originals", {"material": {}, "shared": {}}) if existing else {"material": {}, "shared": {}}
        last_applied = existing.get("last_applied", {"material": {}, "shared": {}}) if existing else {"material": {}, "shared": {}}
        for region, (offset, original_hex) in config["regions"].items():
            if region not in colours:
                continue
            original = bytes.fromhex(original_hex)
            captured = bytes.fromhex(_FLAK_CAPTURED_COLOURS[region])
            target = _flak_hex_vector(colours[region])
            for label, path, target_offset in (("material", material, offset), ("shared", shared, offset + config["delta"])):
                current = _flak_read_vector(path, target_offset)
                allowed = {original, captured}
                if existing:
                    previous = existing.get("last_applied", {}).get(label, {}).get(str(target_offset))
                    if previous:
                        allowed.add(bytes.fromhex(previous))
                if current not in allowed:
                    raise RuntimeError(f"{path.name} has an unexpected value at {region} ({part}). No files were changed.")
                key = str(target_offset)
                original_values[label][key] = original.hex()
                prior[(path, target_offset)] = current
                updates.append((path, target_offset, target))
                last_applied[label][key] = target.hex()
        record = existing or {}
        record["originals"] = original_values
        record["last_applied"] = last_applied
        pending[part] = record
    state["ark_root"] = str(game_root)
    state["parts"].update(pending)
    _flak_save_test_state(state)
    try:
        _flak_write_vectors(updates)
    except Exception:
        _flak_write_vectors([(path, offset, value) for (path, offset), value in prior.items()])
        raise
    return f"Applied. Restart ARK to see the changes."


def _flak_restore_custom_colours(game_root, parts=None, region_filter=None):
    game_root = Path(game_root).resolve()
    if ark_running_processes(("ShooterGame.exe",)):
        raise RuntimeError("Close ARK completely before applying or restoring Flak colours.")
    state = _flak_load_test_state(game_root)
    active = [part for part in (parts or list(state.get("parts", {}))) if part in state.get("parts", {})]
    if not active:
        raise RuntimeError("No saved Flak colour changes were found.")
    plans, prior, restored_offsets = [], {}, {}
    for part in active:
        config = _FLAK_CUSTOM_PARTS[part]
        record = state["parts"][part]
        material = game_root.joinpath(*PurePosixPath(config["material"]).parts)
        shared = game_root.joinpath(*PurePosixPath(config["shared"]).parts)
        for label, path in (("material", material), ("shared", shared)):
            for offset_text, original_hex in record["originals"][label].items():
                offset = int(offset_text)
                region_name = next(name for name, (start, _hex) in config["regions"].items()
                                   if start + (config["delta"] if label == "shared" else 0) == offset)
                if region_filter is not None and region_name != region_filter:
                    continue
                current = _flak_read_vector(path, offset)
                last = record.get("last_applied", {}).get(label, {}).get(offset_text)
                allowed = {bytes.fromhex(original_hex), bytes.fromhex(_FLAK_CAPTURED_COLOURS[region_name])}
                if last:
                    allowed.add(bytes.fromhex(last))
                if current not in allowed:
                    raise RuntimeError(f"{path.name} no longer matches the saved {part} Flak data. No files were changed.")
                prior[(path, offset)] = current
                plans.append((path, offset, bytes.fromhex(original_hex)))
                restored_offsets.setdefault(part, {}).setdefault(label, set()).add(offset_text)
    if not plans:
        raise RuntimeError(f"No saved Flak changes were found for {region_filter or 'the selected parts'}.")
    try:
        _flak_write_vectors(plans)
    except Exception:
        _flak_write_vectors([(path, offset, value) for (path, offset), value in prior.items()])
        raise
    for part in active:
        if region_filter is None:
            state["parts"].pop(part, None)
            continue
        record = state["parts"].get(part, {})
        for label, keys in restored_offsets.get(part, {}).items():
            for offset_text in keys:
                record.get("originals", {}).get(label, {}).pop(offset_text, None)
                record.get("last_applied", {}).get(label, {}).pop(offset_text, None)
        if not any(record.get("originals", {}).get(label) for label in ("material", "shared")):
            state["parts"].pop(part, None)
    if state["parts"]:
        _flak_save_test_state(state)
    else:
        _FLAK_TEST_STATE.unlink(missing_ok=True)
    return "Restored. Restart ARK to see the changes."


_CAPTURED_WEAPON_CUSTOM_COLOUR_ITEMS = frozenset({
    "Bola", "C4", "Compound Bow", "Fabricated Sniper", "Harpoon", "Longneck Rifle",
    "Metal Hatchet", "Metal Pickaxe", "Metal Sickle", "Pump Action Shotgun", "Rocket Launcher",
    "Tek Bow", "Tek Rifle", "Tek Sword", "Whip",
})


_CAPTURED_CUSTOM_COLOUR_PROFILES = {'Tek Shield': {'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/TekShield/TekShield_Colorize_MIC.uasset',
                                                                   6239,
                                                                   '000000000000003f0000003f',
                                                                   '00000000000000000000803f'),
                                                                  ('ShooterGame/Content/PrimalEarth/TekTier/TekShield/TekShield_Colorize_MIC.uasset',
                                                                   6647,
                                                                   '0000000000000000bff36b3f',
                                                                   '00000000000000000000803f'),
                                                                  ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                                                   439261508,
                                                                   '000000000000003f0000003f',
                                                                   '00000000000000000000803f'),
                                                                  ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                                                   439261916,
                                                                   '0000000000000000bff36b3f',
                                                                   '00000000000000000000803f')],
                                               'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/TekShield/TekShield_Colorize_MIC.uasset',
                                                             6511,
                                                             '000000000000003f0000003f',
                                                             '000000000000803f0000803f'),
                                                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                                             439261780,
                                                             '000000000000003f0000003f',
                                                             '000000000000803f0000803f')]}, 'Bola': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponBola/Bola_MIC.uasset',
                        5583,
                        '0000803f0000803f0000803f',
                        '0000803f0000000000000000'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                        484943981,
                        '0000803f0000803f0000803f',
                        '0000803f0000000000000000')],
          'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponBola/Bola_MIC.uasset',
                        5719,
                        '0000803f0000803f0000803f',
                        '000000000000803f00000000'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                        484944117,
                        '0000803f0000803f0000803f',
                        '000000000000803f00000000')],
          'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponBola/Bola_MIC.uasset',
                        5855,
                        '0000803f0000803f0000803f',
                        '00000000000000000000803f'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                        484944253,
                        '0000803f0000803f0000803f',
                        '00000000000000000000803f')],
          'Region 4': [('ShooterGame/Content/PrimalEarth/WeaponBola/Bola_MIC.uasset',
                        5991,
                        '0000803f0000803f0000803f',
                        '0000803f0000803f00000000'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                        484944389,
                        '0000803f0000803f0000803f',
                        '0000803f0000803f00000000')],
          'Region 5': [('ShooterGame/Content/PrimalEarth/WeaponBola/Bola_MIC.uasset',
                        6127,
                        '0000803f0000803f0000803f',
                        '0000803f000000000000803f'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                        484944525,
                        '0000803f0000803f0000803f',
                        '0000803f000000000000803f')],
          'Region 6': [('ShooterGame/Content/PrimalEarth/WeaponBola/Bola_MIC.uasset',
                        6263,
                        '0000803f0000803f0000803f',
                        '000000000000803f0000803f'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                        484944661,
                        '0000803f0000803f0000803f',
                        '000000000000803f0000803f')]},
 'C4': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponC4/Materials/C4Detonator_Colorize_MIC.uasset',
                      6734,
                      '52b89e3e2f50623e33c4313e',
                      '0000803f0000000000000000'),
                     ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                      1094142701,
                      '52b89e3e2f50623e33c4313e',
                      '0000803f0000000000000000')],
        'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponC4/Materials/C4Detonator_Colorize_MIC.uasset',
                      6870,
                      '9a99193e882a0c3ed1229b3d',
                      '000000000000803f00000000'),
                     ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                      1094142837,
                      '9a99193e882a0c3ed1229b3d',
                      '000000000000803f00000000')],
        'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponC4/Materials/C4Detonator_Colorize_MIC.uasset',
                      7006,
                      '8c85213d0ad7233d721a223d',
                      '00000000000000000000803f'),
                     ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                      1094142973,
                      '8c85213d0ad7233d721a223d',
                      '00000000000000000000803f')],
        'Region 4': [('ShooterGame/Content/PrimalEarth/WeaponC4/Materials/C4Detonator_Colorize_MIC.uasset',
                      7142,
                      'df4fbd3edb30ca3e52b8de3e',
                      '0000803f0000803f00000000'),
                     ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                      1094143109,
                      'df4fbd3edb30ca3e52b8de3e',
                      '0000803f0000803f00000000')],
        'Region 5': [('ShooterGame/Content/PrimalEarth/WeaponC4/Materials/C4Detonator_Colorize_MIC.uasset',
                      7278,
                      '35794a3ead336e3e0ad7a33e',
                      '0000803f000000000000803f'),
                     ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                      1094143245,
                      '35794a3ead336e3e0ad7a33e',
                      '0000803f000000000000803f')],
        'Region 6': [('ShooterGame/Content/PrimalEarth/WeaponC4/Materials/C4Detonator_Colorize_MIC.uasset',
                      7414,
                      '9a99193f9011d03da69bc43d',
                      '000000000000803f0000803f'),
                     ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                      1094143381,
                      '9a99193f9011d03da69bc43d',
                      '000000000000803f0000803f')]},
 'Harpoon': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponHarpoon/Harpoon_Colorize_MIC.uasset',
                           7314,
                           '295ccf3e3a95bc3e2191be3e',
                           '0000803f0000000000000000'),
                          ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                           504079708,
                           '295ccf3e3a95bc3e2191be3e',
                           '0000803f0000000000000000')],
             'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponHarpoon/Harpoon_Colorize_MIC.uasset',
                           7450,
                           '0ad7033fc7d6d33e0534813e',
                           '000000000000803f00000000'),
                          ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                           504079844,
                           '0ad7033fc7d6d33e0534813e',
                           '000000000000803f00000000')]},
 'Longneck Rifle': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponRifle/Rifle_Colorize_MIC.uasset',
                                  6295,
                                  '3203f53d6a13073ee17a143e',
                                  '0000803f0000000000000000'),
                                 ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                  1127180680,
                                  '3203f53d6a13073ee17a143e',
                                  '0000803f0000000000000000')],
                    'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponRifle/Rifle_Colorize_MIC.uasset',
                                  6431,
                                  'b81e853db81e853db81e853d',
                                  '000000000000803f00000000'),
                                 ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                  1127180816,
                                  'b81e853db81e853db81e853d',
                                  '000000000000803f00000000')],
                    'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponRifle/Rifle_Colorize_MIC.uasset',
                                  6567,
                                  '5da4d03d68e6e93db81e053e',
                                  '00000000000000000000803f'),
                                 ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                  1127180952,
                                  '5da4d03d68e6e93db81e053e',
                                  '00000000000000000000803f')],
                    'Region 4': [('ShooterGame/Content/PrimalEarth/WeaponRifle/Rifle_Colorize_MIC.uasset',
                                  6703,
                                  '734bcb3d82c5c13dcdcccc3d',
                                  '0000803f0000803f00000000'),
                                 ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                  1127181088,
                                  '734bcb3d82c5c13dcdcccc3d',
                                  '0000803f0000803f00000000')],
                    'Region 6': [('ShooterGame/Content/PrimalEarth/WeaponRifle/Rifle_Colorize_MIC.uasset',
                                  6839,
                                  '5c8f823e5ef67b3e54a86e3e',
                                  '000000000000803f0000803f'),
                                 ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                  1127181224,
                                  '5c8f823e5ef67b3e54a86e3e',
                                  '000000000000803f0000803f')]},
 'Metal Beam': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Beam_Colorize_MIC.uasset',
                              2350,
                              '0000803f0000803f0000803f',
                              '0000803f0000000000000000')],
                'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Beam_Colorize_MIC.uasset',
                              2486,
                              '0000803f0000803f0000803f',
                              '000000000000803f00000000')],
                'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Beam_Colorize_MIC.uasset',
                              2622,
                              '0000803f0000803f0000803f',
                              '0000803f0000803f00000000')],
                'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Beam_Colorize_MIC.uasset',
                              2758,
                              '0000803f0000803f0000803f',
                              '0000803f000000000000803f')]},
 'Metal Ceiling': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_Colorize_MIC.uasset',
                                 1986,
                                 '0000803f0000803f0000803f',
                                 '0000803f0000000000000000')],
                   'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_Colorize_MIC.uasset',
                                 2122,
                                 '0000803f0000803f0000803f',
                                 '000000000000803f00000000')],
                   'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_Colorize_MIC.uasset',
                                 2258,
                                 '0000803f0000803f0000803f',
                                 '0000803f0000803f00000000')],
                   'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_Colorize_MIC.uasset',
                                 2394,
                                 '0000803f0000803f0000803f',
                                 '0000803f000000000000803f')]},
 'Metal Ceiling Door': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_Door_Colorize_MIC.uasset',
                                      1974,
                                      '0000803f0000803f0000803f',
                                      '0000803f0000000000000000')],
                        'Region 3': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_Door_Colorize_MIC.uasset',
                                      2110,
                                      '0000803f0000803f0000803f',
                                      '00000000000000000000803f')]},
 'Metal Ceiling Door Frame': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_DoorFrame_Colorize_MIC.uasset',
                                            2376,
                                            '0000803f0000803f0000803f',
                                            '0000803f0000000000000000')],
                              'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_DoorFrame_Colorize_MIC.uasset',
                                            2512,
                                            '0000803f0000803f0000803f',
                                            '000000000000803f00000000')],
                              'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_DoorFrame_Colorize_MIC.uasset',
                                            2648,
                                            '0000803f0000803f0000803f',
                                            '0000803f0000803f00000000')],
                              'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ceiling_DoorFrame_Colorize_MIC.uasset',
                                            2784,
                                            '0000803f0000803f0000803f',
                                            '0000803f000000000000803f')]},
 'Metal Door': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Door_Colorize_MIC.uasset',
                              1991,
                              '0000803f0000803f0000803f',
                              '0000803f0000000000000000')],
                'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Door_Colorize_MIC.uasset',
                              2127,
                              '0000803f0000803f0000803f',
                              '000000000000803f00000000')],
                'Region 3': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Door_Colorize_MIC.uasset',
                              2263,
                              '0000803f0000803f0000803f',
                              '00000000000000000000803f')],
                'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Door_Colorize_MIC.uasset',
                              2399,
                              '0000803f0000803f0000803f',
                              '0000803f000000000000803f')],
                'Region 6': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Door_Colorize_MIC.uasset',
                              2535,
                              '0000803f0000803f0000803f',
                              '000000000000803f0000803f')]},
 'Metal Door Frame': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_DoorFrame_Colorize_MIC.uasset',
                                    1979,
                                    '0000803f0000803f0000803f',
                                    '0000803f0000000000000000')],
                      'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_DoorFrame_Colorize_MIC.uasset',
                                    2115,
                                    '0000803f0000803f0000803f',
                                    '0000803f0000803f00000000')],
                      'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_DoorFrame_Colorize_MIC.uasset',
                                    2251,
                                    '0000803f0000803f0000803f',
                                    '0000803f000000000000803f')]},
 'Metal Floor': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Floor_Colorize_MIC.uasset',
                               1982,
                               '0000803f0000803f0000803f',
                               '0000803f0000000000000000')],
                 'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Floor_Colorize_MIC.uasset',
                               2118,
                               '0000803f0000803f0000803f',
                               '000000000000803f00000000')],
                 'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Floor_Colorize_MIC.uasset',
                               2254,
                               '0000803f0000803f0000803f',
                               '0000803f0000803f00000000')],
                 'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Floor_Colorize_MIC.uasset',
                               2390,
                               '0000803f0000803f0000803f',
                               '0000803f000000000000803f')]},
 'Metal Gate': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Gate_Colorize_MIC.uasset',
                              2377,
                              '0000803f0000803f0000803f',
                              '0000803f0000000000000000')],
                'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Gate_Colorize_MIC.uasset',
                              2513,
                              '0000803f0000803f0000803f',
                              '000000000000803f00000000')],
                'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Gate_Colorize_MIC.uasset',
                              2649,
                              '0000803f0000803f0000803f',
                              '0000803f0000803f00000000')],
                'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Gate_Colorize_MIC.uasset',
                              2785,
                              '0000803f0000803f0000803f',
                              '0000803f000000000000803f')],
                'Region 6': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Gate_Colorize_MIC.uasset',
                              2921,
                              '0000803f0000803f0000803f',
                              '000000000000803f0000803f')]},
 'Metal Gate Frame': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_GateFrame_Colorize_MIC.uasset',
                                    1980,
                                    '0000803f0000803f0000803f',
                                    '0000803f0000000000000000')],
                      'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_GateFrame_Colorize_MIC.uasset',
                                    2116,
                                    '0000803f0000803f0000803f',
                                    '000000000000803f00000000')],
                      'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_GateFrame_Colorize_MIC.uasset',
                                    2252,
                                    '0000803f0000803f0000803f',
                                    '0000803f0000803f00000000')],
                      'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_GateFrame_Colorize_MIC.uasset',
                                    2388,
                                    '0000803f0000803f0000803f',
                                    '0000803f000000000000803f')]},
 'Metal Hatchet': {'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponMetalAxe/MetalAxe_Colorize_MIC.uasset',
                                 7032,
                                 '6ea75d3f19cb703f0000803f',
                                 '00000000000000000000803f'),
                                ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                 1111897537,
                                 '6ea75d3f19cb703f0000803f',
                                 '00000000000000000000803f')],
                   'Region 5': [('ShooterGame/Content/PrimalEarth/WeaponMetalAxe/MetalAxe_Colorize_MIC.uasset',
                                 7168,
                                 '0ad7233f7f6b473ea3e6ab3d',
                                 '0000803f000000000000803f'),
                                ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                 1111897673,
                                 '0ad7233f7f6b473ea3e6ab3d',
                                 '0000803f000000000000803f')]},
 'Metal Ladder': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ladder_Colorize_MIC.uasset',
                                2332,
                                '0000803f0000803f0000803f',
                                '0000803f0000000000000000')],
                  'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ladder_Colorize_MIC.uasset',
                                2468,
                                '0000803f0000803f0000803f',
                                '0000803f000000000000803f')]},
 'Metal Pickaxe': {'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponMetalPick/MetalPick_Colorize_MIC.uasset',
                                 7165,
                                 '33fb443fa4705d3f97525b3f',
                                 '00000000000000000000803f'),
                                ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                 1113350617,
                                 '33fb443fa4705d3f97525b3f',
                                 '00000000000000000000803f')],
                   'Region 5': [('ShooterGame/Content/PrimalEarth/WeaponMetalPick/MetalPick_Colorize_MIC.uasset',
                                 7301,
                                 '7b140e3f9b3d703e8d47293e',
                                 '0000803f000000000000803f'),
                                ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                 1113350753,
                                 '7b140e3f9b3d703e8d47293e',
                                 '0000803f000000000000803f')]},
 'Metal Pillar': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Pillar_Colorize_MIC.uasset',
                                2354,
                                '0000803f0000803f0000803f',
                                '0000803f0000000000000000')],
                  'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Pillar_Colorize_MIC.uasset',
                                2490,
                                '0000803f0000803f0000803f',
                                '000000000000803f00000000')],
                  'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Pillar_Colorize_MIC.uasset',
                                2626,
                                '0000803f0000803f0000803f',
                                '0000803f0000803f00000000')],
                  'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Pillar_Colorize_MIC.uasset',
                                2762,
                                '0000803f0000803f0000803f',
                                '0000803f000000000000803f')]},
 'Metal Railing': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Railing_Colorize_MIC.uasset',
                                 1979,
                                 '0000803f0000803f00000000',
                                 '0000803f0000000000000000')],
                   'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Railing_Colorize_MIC.uasset',
                                 2115,
                                 '0000803f0000803f0000803f',
                                 '0000803f000000000000803f')],
                   'Region 6': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Railing_Colorize_MIC.uasset',
                                 2251,
                                 '0000803f0000803f0000803f',
                                 '000000000000803f0000803f')]},
 'Metal Ramp': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ramp_Colorize_MIC.uasset',
                              2350,
                              '0000803f0000803f0000803f',
                              '0000803f0000000000000000')],
                'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ramp_Colorize_MIC.uasset',
                              2486,
                              '0000803f0000803f0000803f',
                              '000000000000803f00000000')],
                'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ramp_Colorize_MIC.uasset',
                              2622,
                              '0000803f0000803f0000803f',
                              '0000803f0000803f00000000')],
                'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Ramp_Colorize_MIC.uasset',
                              2758,
                              '0000803f0000803f0000803f',
                              '0000803f000000000000803f')]},
 'Metal Shield': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponShieldMetal/MetalShield_Colorize_MIC.uasset',
                                6473,
                                '1572753e0000803ef9877d3e',
                                '0000803f0000000000000000'),
                               ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                522268518,
                                '1572753e0000803ef9877d3e',
                                '0000803f0000000000000000')],
                  'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponShieldMetal/MetalShield_Colorize_MIC.uasset',
                                6609,
                                '598a843e713d8a3e21e8883e',
                                '000000000000803f00000000'),
                               ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                522268654,
                                '598a843e713d8a3e21e8883e',
                                '000000000000803f00000000')],
                  'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponShieldMetal/MetalShield_Colorize_MIC.uasset',
                                6745,
                                '295ccf3e1f86763e9f751d3e',
                                '00000000000000000000803f'),
                               ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                522268790,
                                '295ccf3e1f86763e9f751d3e',
                                '00000000000000000000803f')],
                  'Region 4': [('ShooterGame/Content/PrimalEarth/WeaponShieldMetal/MetalShield_Colorize_MIC.uasset',
                                6881,
                                '1572753e0000803ef9877d3e',
                                '0000803f0000803f00000000'),
                               ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                522268926,
                                '1572753e0000803ef9877d3e',
                                '0000803f0000803f00000000')],
                  'Region 5': [('ShooterGame/Content/PrimalEarth/WeaponShieldMetal/MetalShield_Colorize_MIC.uasset',
                                7017,
                                '598a843e713d8a3e21e8883e',
                                '0000803f000000000000803f'),
                               ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                522269062,
                                '598a843e713d8a3e21e8883e',
                                '0000803f000000000000803f')],
                  'Region 6': [('ShooterGame/Content/PrimalEarth/WeaponShieldMetal/MetalShield_Colorize_MIC.uasset',
                                7153,
                                'ec51f83e63d5a03e8ab0413e',
                                '000000000000803f0000803f'),
                               ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                                522269198,
                                'ec51f83e63d5a03e8ab0413e',
                                '000000000000803f0000803f')]},
 'Metal Sickle': {'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponMetalSickle/MetalSickle_Colorize_MIC.uasset',
                                7716,
                                '000000000ad7233f7f6b473e',
                                '000000000000803f00000000'),
                               ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                1114804281,
                                '000000000ad7233f7f6b473e',
                                '000000000000803f00000000')],
                  'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponMetalSickle/MetalSickle_Colorize_MIC.uasset',
                                7584,
                                '6ea75d3f19cb703f0000803f',
                                '00000000000000000000803f'),
                               ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                1114804149,
                                '6ea75d3f19cb703f0000803f',
                                '00000000000000000000803f')]},
 'Metal Sign': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Colorize_MIC.uasset',
                              5933,
                              '0000803f0000803f0000803f',
                              '0000803f0000000000000000')],
                'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Colorize_MIC.uasset',
                              6069,
                              '0000803f0000803f0000803f',
                              '000000000000803f00000000')],
                'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Colorize_MIC.uasset',
                              6205,
                              '0000803f0000803f0000803f',
                              '0000803f000000000000803f')]},
 'Metal Sign Ground': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Ground_Colorize_MIC.uasset',
                                     5947,
                                     '0000803f0000803f0000803f',
                                     '0000803f0000000000000000')],
                       'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Ground_Colorize_MIC.uasset',
                                     6083,
                                     '0000803f0000803f0000803f',
                                     '0000803f000000000000803f')]},
 'Metal Sign Large': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Large_Colorize_MIC.uasset',
                                    6235,
                                    '0000803f0000803f0000803f',
                                    '0000803f0000000000000000')],
                      'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Large_Colorize_MIC.uasset',
                                    6371,
                                    '0000803f0000803f0000803f',
                                    '000000000000803f00000000')],
                      'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Large_Colorize_MIC.uasset',
                                    6507,
                                    '0000803f0000803f0000803f',
                                    '0000803f0000803f00000000')],
                      'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Sign_Large_Colorize_MIC.uasset',
                                    6643,
                                    '0000803f0000803f0000803f',
                                    '0000803f000000000000803f')]},
 'Metal Wall': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Wall_Colorize_MIC.uasset',
                              1969,
                              '0000803f0000803f0000803f',
                              '0000803f0000000000000000')],
                'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Wall_Colorize_MIC.uasset',
                              2105,
                              '0000803f0000803f0000803f',
                              '0000803f0000803f00000000')],
                'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_Wall_Colorize_MIC.uasset',
                              2241,
                              '0000803f0000803f0000803f',
                              '0000803f000000000000803f')]},
 'Metal Wall Window': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_WallWindow_Colorize_MIC.uasset',
                                     1992,
                                     '0000803f0000803f0000803f',
                                     '0000803f0000000000000000')],
                       'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_WallWindow_Colorize_MIC.uasset',
                                     2128,
                                     '0000803f0000803f0000803f',
                                     '000000000000803f00000000')],
                       'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_WallWindow_Colorize_MIC.uasset',
                                     2264,
                                     '0000803f0000803f0000803f',
                                     '0000803f0000803f00000000')],
                       'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Materials/IndividualPieces/Metal_WallWindow_Colorize_MIC.uasset',
                                     2400,
                                     '0000803f0000803f0000803f',
                                     '0000803f000000000000803f')]},
 'Pump Action Shotgun': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponMachinedShotgun/Shotgun_Machined_Colorize_MIC.uasset',
                                       6289,
                                       'd7a3b03e6ef9983e93e2933e',
                                       '0000803f0000000000000000'),
                                      ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                       1109144348,
                                       'd7a3b03e6ef9983e93e2933e',
                                       '0000803f0000000000000000')],
                         'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponMachinedShotgun/Shotgun_Machined_Colorize_MIC.uasset',
                                       6425,
                                       '6e4caf3d5c8fc23d8f1db43d',
                                       '000000000000803f00000000'),
                                      ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                       1109144484,
                                       '6e4caf3d5c8fc23d8f1db43d',
                                       '000000000000803f00000000')],
                         'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponMachinedShotgun/Shotgun_Machined_Colorize_MIC.uasset',
                                       6561,
                                       '295c2f3f295c2f3f295c2f3f',
                                       '00000000000000000000803f'),
                                      ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                       1109144620,
                                       '295c2f3f295c2f3f295c2f3f',
                                       '00000000000000000000803f')],
                         'Region 4': [('ShooterGame/Content/PrimalEarth/WeaponMachinedShotgun/Shotgun_Machined_Colorize_MIC.uasset',
                                       6697,
                                       'c3f5283fc3f5283fc3f5283f',
                                       '0000803f0000803f00000000'),
                                      ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                       1109144756,
                                       'c3f5283fc3f5283fc3f5283f',
                                       '0000803f0000803f00000000')],
                         'Region 5': [('ShooterGame/Content/PrimalEarth/WeaponMachinedShotgun/Shotgun_Machined_Colorize_MIC.uasset',
                                       6833,
                                       '350cdf3dae47e13d8b17cb3d',
                                       '0000803f000000000000803f'),
                                      ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                       1109144892,
                                       '350cdf3dae47e13d8b17cb3d',
                                       '0000803f000000000000803f')],
                         'Region 6': [('ShooterGame/Content/PrimalEarth/WeaponMachinedShotgun/Shotgun_Machined_Colorize_MIC.uasset',
                                       6969,
                                       '0000803e54726e3e836d643e',
                                       '000000000000803f0000803f'),
                                      ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                       1109145028,
                                       '0000803e54726e3e836d643e',
                                       '000000000000803f0000803f')]},
 'Riot Shield': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponRiotShieldTransparent/RiotShield_Transparent_Colorize_MIC.uasset',
                               6309,
                               '8fc2f53d8fc2f53d8fc2f53d',
                               '0000803f0000000000000000'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               517976116,
                               '8fc2f53d8fc2f53d8fc2f53d',
                               '0000803f0000000000000000')],
                 'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponRiotShieldTransparent/RiotShield_Transparent_Colorize_MIC.uasset',
                               6445,
                               '8fc2f53d8fc2f53d8fc2f53d',
                               '000000000000803f00000000'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               517976252,
                               '8fc2f53d8fc2f53d8fc2f53d',
                               '000000000000803f00000000')],
                 'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponRiotShieldTransparent/RiotShield_Transparent_Colorize_MIC.uasset',
                               6581,
                               'f6285c3e20d0393eb3251b3e',
                               '00000000000000000000803f'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               517976388,
                               'f6285c3e20d0393eb3251b3e',
                               '00000000000000000000803f')],
                 'Region 4': [('ShooterGame/Content/PrimalEarth/WeaponRiotShieldTransparent/RiotShield_Transparent_Colorize_MIC.uasset',
                               6717,
                               '8fc2f53d8fc2f53d8fc2f53d',
                               '0000803f0000803f00000000'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               517976524,
                               '8fc2f53d8fc2f53d8fc2f53d',
                               '0000803f0000803f00000000')],
                 'Region 5': [('ShooterGame/Content/PrimalEarth/WeaponRiotShieldTransparent/RiotShield_Transparent_Colorize_MIC.uasset',
                               6853,
                               '8fc2f53d8fc2f53d8fc2f53d',
                               '0000803f000000000000803f'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               517976660,
                               '8fc2f53d8fc2f53d8fc2f53d',
                               '0000803f000000000000803f')]},
 'Rocket Launcher': {'Region 1': [('ShooterGame/Content/PrimalEarth/Test_Henrique/RocketLauncher/RocketLauncher_Colorize_MIC.uasset',
                                   6710,
                                   'ecc0013f1f850b3f72f9ef3e',
                                   '0000803f0000000000000000'),
                                  ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                   1089312158,
                                   'ecc0013f1f850b3f72f9ef3e',
                                   '0000803f0000000000000000')],
                     'Region 2': [('ShooterGame/Content/PrimalEarth/Test_Henrique/RocketLauncher/RocketLauncher_Colorize_MIC.uasset',
                                   6846,
                                   '3333b33e780ead3ec18ca93e',
                                   '000000000000803f00000000'),
                                  ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                   1089312294,
                                   '3333b33e780ead3ec18ca93e',
                                   '000000000000803f00000000')],
                     'Region 3': [('ShooterGame/Content/PrimalEarth/Test_Henrique/RocketLauncher/RocketLauncher_Colorize_MIC.uasset',
                                   6982,
                                   '6666063f876efe3e193bf93e',
                                   '00000000000000000000803f'),
                                  ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                   1089312430,
                                   '6666063f876efe3e193bf93e',
                                   '00000000000000000000803f')],
                     'Region 4': [('ShooterGame/Content/PrimalEarth/Test_Henrique/RocketLauncher/RocketLauncher_Colorize_MIC.uasset',
                                   7118,
                                   'b56fb63e9962ee3e713d0a3f',
                                   '0000803f0000803f00000000'),
                                  ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                   1089312566,
                                   'b56fb63e9962ee3e713d0a3f',
                                   '0000803f0000803f00000000')],
                     'Region 5': [('ShooterGame/Content/PrimalEarth/Test_Henrique/RocketLauncher/RocketLauncher_Colorize_MIC.uasset',
                                   7254,
                                   '7b140e3f7502023fc4b1ee3e',
                                   '0000803f000000000000803f'),
                                  ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                                   1089312702,
                                   '7b140e3f7502023fc4b1ee3e',
                                   '0000803f000000000000803f')]},
 'Tek Behemoth Gate': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_behemoth_gate/Tek_behemoth_gate_frame_Colorize_MIC.uasset',
                                     6834,
                                     '069dd03ee57eef3e1f850b3f',
                                     '0000803f0000000000000000')],
                       'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/tek_behemoth_gate/Tek_behemoth_gate_frame_Colorize_MIC.uasset',
                                     6970,
                                     '00000000a1f8b13e0000803f',
                                     '000000000000803f00000000')],
                       'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/tek_behemoth_gate/Tek_behemoth_gate_frame_Colorize_MIC.uasset',
                                     7106,
                                     'b37b0e3fbb0a153fa4701d3f',
                                     '00000000000000000000803f')],
                       'Region 4': [('ShooterGame/Content/PrimalEarth/TekTier/tek_behemoth_gate/Tek_behemoth_gate_frame_Colorize_MIC.uasset',
                                     7242,
                                     'f6289c3ecc0c7b3e1ac34c3e',
                                     '0000803f0000803f00000000')],
                       'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/tek_behemoth_gate/Tek_behemoth_gate_frame_Colorize_MIC.uasset',
                                     7378,
                                     '6b46ce3e19a9ef3e1f850b3f',
                                     '0000803f000000000000803f')],
                       'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/tek_behemoth_gate/Tek_behemoth_gate_frame_Colorize_MIC.uasset',
                                     7514,
                                     '05a3123f2c2e1a3f0ad7233f',
                                     '000000000000803f0000803f')]},
 'Tek Bow': {'Region 1': [('ShooterGame/Content/Genesis2/Weapons/TekBow/MIC_TekBow_Colorized.uasset',
                           7111,
                           '0000803f0000803f0000803f',
                           '0000803f0000000000000000'),
                          ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                           772526461,
                           '0000803f0000803f0000803f',
                           '0000803f0000000000000000')],
             'Region 2': [('ShooterGame/Content/Genesis2/Weapons/TekBow/MIC_TekBow_Colorized.uasset',
                           7247,
                           'e10b633ffb5a633f14ae673f',
                           '000000000000803f00000000'),
                          ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                           772526597,
                           'e10b633ffb5a633f14ae673f',
                           '000000000000803f00000000')],
             'Region 3': [('ShooterGame/Content/Genesis2/Weapons/TekBow/MIC_TekBow_Colorized.uasset',
                           7383,
                           '0000803f0000803f0000803f',
                           '00000000000000000000803f'),
                          ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                           772526733,
                           '0000803f0000803f0000803f',
                           '00000000000000000000803f')],
             'Region 4': [('ShooterGame/Content/Genesis2/Weapons/TekBow/MIC_TekBow_Colorized.uasset',
                           7519,
                           '9565f83e59dc133f0000803f',
                           '0000803f0000803f00000000'),
                          ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                           772526869,
                           '9565f83e59dc133f0000803f',
                           '0000803f0000803f00000000')],
             'Region 5': [('ShooterGame/Content/Genesis2/Weapons/TekBow/MIC_TekBow_Colorized.uasset',
                           7655,
                           '8d0e083ec784083f0000803f',
                           '0000803f000000000000803f'),
                          ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                           772527005,
                           '8d0e083ec784083f0000803f',
                           '0000803f000000000000803f')],
             'Region 6': [('ShooterGame/Content/Genesis2/Weapons/TekBow/MIC_TekBow_Colorized.uasset',
                           7791,
                           '0000803fdcb87d3fb133793f',
                           '000000000000803f0000803f'),
                          ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                           772527141,
                           '0000803fdcb87d3fb133793f',
                           '000000000000803f0000803f')]},
 'Tek Ceiling': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Ceiling/Tek_Ceiling_Colorize_MIC.uasset',
                               6684,
                               '6727c33dee40dd3d8fc2f53d',
                               '0000803f0000000000000000')],
                 'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Ceiling/Tek_Ceiling_Colorize_MIC.uasset',
                               6820,
                               '3d0a173f3d0a173f3d0a173f',
                               '000000000000803f00000000')],
                 'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Ceiling/Tek_Ceiling_Colorize_MIC.uasset',
                               6956,
                               '3d0a173f3d0a173f3d0a173f',
                               '00000000000000000000803f')],
                 'Region 4': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Ceiling/Tek_Ceiling_Colorize_MIC.uasset',
                               7092,
                               '00000000a1f8b13e0000803f',
                               '0000803f0000803f00000000')],
                 'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Ceiling/Tek_Ceiling_Colorize_MIC.uasset',
                               7228,
                               '3d0a173f3d0a173f3d0a173f',
                               '0000803f000000000000803f')],
                 'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Ceiling/Tek_Ceiling_Colorize_MIC.uasset',
                               7364,
                               '6727c33dee40dd3d8fc2f53d',
                               '000000000000803f0000803f')]},
 'Tek Door': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/BaseMaterials/TekDoor_BASEMIC.uasset',
                            11723,
                            '5839f43d0b0a833e14ae873e',
                            '0000803f0000000000000000'),
                           ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                            1069775364,
                            '7b140e3f575b493f0000803f',
                            '0000803f0000000000000000')]},
 'Tek Doorframe': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_doorframe/Tek_Doorframe_Colorize_MIC.uasset',
                                 6754,
                                 'e3c7143fea93183fa4701d3f',
                                 '0000803f0000000000000000')],
                   'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/tek_doorframe/Tek_Doorframe_Colorize_MIC.uasset',
                                 6890,
                                 '00000000a1f8b13e0000803f',
                                 '000000000000803f00000000')],
                   'Region 4': [('ShooterGame/Content/PrimalEarth/TekTier/tek_doorframe/Tek_Doorframe_Colorize_MIC.uasset',
                                 7026,
                                 'c3f5e83e0611b93e30bba73e',
                                 '0000803f0000803f00000000')],
                   'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/tek_doorframe/Tek_Doorframe_Colorize_MIC.uasset',
                                 7162,
                                 '6666e63e3a75e53e103bc33e',
                                 '0000803f000000000000803f')],
                   'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/tek_doorframe/Tek_Doorframe_Colorize_MIC.uasset',
                                 7298,
                                 'c3b7e83eac71023fe17a143f',
                                 '000000000000803f0000803f')]},
 'Tek Fence Foundation': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/Fence_Foundation/Tek_Fence_Foundation_Colorize_MIC.uasset',
                                        6526,
                                        'e3c7143fea93183fa4701d3f',
                                        '0000803f0000000000000000')],
                          'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/Fence_Foundation/Tek_Fence_Foundation_Colorize_MIC.uasset',
                                        6662,
                                        'e3c7143fea93183fa4701d3f',
                                        '000000000000803f00000000')]},
 'Tek Floor': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Floor/Tek_Floor_Colorize_MIC.uasset',
                             6654,
                             '9cc2aa3df298c13d3d0ad73d',
                             '0000803f0000000000000000')],
               'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Floor/Tek_Floor_Colorize_MIC.uasset',
                             6790,
                             '00000000a1f8b13e0000803f',
                             '000000000000803f00000000')],
               'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Floor/Tek_Floor_Colorize_MIC.uasset',
                             6926,
                             '295cff3e95ee023f6666063f',
                             '00000000000000000000803f')],
               'Region 4': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Floor/Tek_Floor_Colorize_MIC.uasset',
                             7062,
                             '9cc2aa3df298c13d3d0ad73d',
                             '0000803f0000803f00000000')],
               'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Floor/Tek_Floor_Colorize_MIC.uasset',
                             7198,
                             '0000003ee78cc83de17ab43d',
                             '0000803f000000000000803f')],
               'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/Tek_Floor/Tek_Floor_Colorize_MIC.uasset',
                             7334,
                             '20636e3e0799743e8fc2753e',
                             '000000000000803f0000803f')]},
 'Tek Gateframe': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_gateframe/Tech_Gateframe_Colorize_MIC.uasset',
                                 6724,
                                 '7446143fb5191b3f0ad7233f',
                                 '0000803f0000000000000000')],
                   'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/tek_gateframe/Tech_Gateframe_Colorize_MIC.uasset',
                                 6860,
                                 '00000000a1f8b13e0000803f',
                                 '000000000000803f00000000')],
                   'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/tek_gateframe/Tech_Gateframe_Colorize_MIC.uasset',
                                 6996,
                                 '2effe93e8bc4f43eae47013f',
                                 '00000000000000000000803f')],
                   'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/tek_gateframe/Tech_Gateframe_Colorize_MIC.uasset',
                                 7132,
                                 'f6289c3ecc0c7b3e1ac34c3e',
                                 '0000803f000000000000803f')],
                   'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/tek_gateframe/Tech_Gateframe_Colorize_MIC.uasset',
                                 7268,
                                 'a7e8183f80f21f3fc3f5283f',
                                 '000000000000803f0000803f')]},
 'Tek Ladder': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_ladder/Tek_Ladder_Colorize_MIC.uasset',
                              6669,
                              'e0baca3e90bbe03e0000003f',
                              '0000803f0000000000000000')],
                'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/tek_ladder/Tek_Ladder_Colorize_MIC.uasset',
                              6805,
                              'ec51383ee7e4253e35eb1c3e',
                              '00000000000000000000803f')],
                'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/tek_ladder/Tek_Ladder_Colorize_MIC.uasset',
                              6941,
                              '00000000a1f8b13e0000803f',
                              '000000000000803f0000803f')]},
 'Tek Light': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_light/Tek_Light_Colorize_Disabled_MIC.uasset',
                             6569,
                             '7b140e3f575b493f0000803f',
                             '0000803f0000000000000000'),
                            ('ShooterGame/Content/PrimalEarth/TekTier/tek_light/Tek_Light_Colorize_MIC.uasset',
                             6551,
                             '7b140e3f575b493f0000803f',
                             '0000803f0000000000000000')]},
 'Tek Pillar': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_pillar/Tech_Pilar_Colorize_MIC.uasset',
                              6661,
                              '0000143f1843193f0000203f',
                              '0000803f0000000000000000')],
                'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/tek_pillar/Tech_Pilar_Colorize_MIC.uasset',
                              6797,
                              '00000000a1f8b13e0000803f',
                              '000000000000803f00000000')],
                'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/tek_pillar/Tech_Pilar_Colorize_MIC.uasset',
                              6933,
                              '0000143f1843193f0000203f',
                              '00000000000000000000803f')],
                'Region 4': [('ShooterGame/Content/PrimalEarth/TekTier/tek_pillar/Tech_Pilar_Colorize_MIC.uasset',
                              7069,
                              '0000143f1843193f0000203f',
                              '0000803f0000803f00000000')],
                'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/tek_pillar/Tech_Pilar_Colorize_MIC.uasset',
                              7205,
                              '8fc2753d4487403dc4422d3d',
                              '0000803f000000000000803f')],
                'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/tek_pillar/Tech_Pilar_Colorize_MIC.uasset',
                              7341,
                              '0000143f1843193f0000203f',
                              '000000000000803f0000803f')]},
 'Tek Ramp': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_ramp/Tek_ramp_Colorize_MIC.uasset',
                            6675,
                            '48e1ba3e48e1ba3e48e1ba3e',
                            '0000803f0000000000000000')],
              'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/tek_ramp/Tek_ramp_Colorize_MIC.uasset',
                            6811,
                            '00000000a1f8b13e0000803f',
                            '000000000000803f00000000')],
              'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/tek_ramp/Tek_ramp_Colorize_MIC.uasset',
                            6947,
                            '38dbbc3dabceea3d295c0f3e',
                            '00000000000000000000803f')],
              'Region 4': [('ShooterGame/Content/PrimalEarth/TekTier/tek_ramp/Tek_ramp_Colorize_MIC.uasset',
                            7083,
                            '8fc2753d4487403dc4422d3d',
                            '0000803f0000803f00000000')],
              'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/tek_ramp/Tek_ramp_Colorize_MIC.uasset',
                            7219,
                            '0ebe703e35f1863e9a99993e',
                            '000000000000803f0000803f')]},
 'Tek Rifle': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponTekRifle/TekRifle_Colorize_MIC.uasset',
                             7676,
                             '9a99993dc8ed573dd21b2e3d',
                             '0000803f0000000000000000'),
                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                             1139280910,
                             '9a99993dc8ed573dd21b2e3d',
                             '0000803f0000000000000000')],
               'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponTekRifle/TekRifle_Colorize_MIC.uasset',
                             7812,
                             'f8fdcb3e2e01e03e7b14ee3e',
                             '000000000000803f00000000'),
                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                             1139281046,
                             'f8fdcb3e2e01e03e7b14ee3e',
                             '000000000000803f00000000')],
               'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponTekRifle/TekRifle_Colorize_MIC.uasset',
                             7948,
                             'fcab0f3f44c41d3f14ae273f',
                             '00000000000000000000803f'),
                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                             1139281182,
                             'fcab0f3f44c41d3f14ae273f',
                             '00000000000000000000803f')],
               'Region 4': [('ShooterGame/Content/PrimalEarth/WeaponTekRifle/TekRifle_Colorize_MIC.uasset',
                             8084,
                             'e2e9153f2d051c3f0ad7233f',
                             '0000803f0000803f00000000'),
                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                             1139281318,
                             'e2e9153f2d051c3f0ad7233f',
                             '0000803f0000803f00000000')],
               'Region 6': [('ShooterGame/Content/PrimalEarth/WeaponTekRifle/TekRifle_Colorize_MIC.uasset',
                             8220,
                             '00000000548e393e0000803f',
                             '000000000000803f0000803f'),
                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                             1139281454,
                             '00000000548e393e0000803f',
                             '000000000000803f0000803f')]},
 'Tek Sword': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/TekSword/TekSword_Colorize_MIC.uasset',
                             6232,
                             '05c5f73edd5def3e00000000',
                             '0000803f0000000000000000'),
                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                             441329662,
                             '05c5f73edd5def3e00000000',
                             '0000803f0000000000000000')],
               'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/TekSword/TekSword_Colorize_MIC.uasset',
                             6504,
                             '7b14ee3e7b14ee3e0000803f',
                             '0000803f000000000000803f'),
                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                             441329934,
                             '7b14ee3e7b14ee3e0000803f',
                             '0000803f000000000000803f')],
               'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/TekSword/TekSword_Colorize_MIC.uasset',
                             6368,
                             '7b14ee3e7b14ee3e0000803f',
                             '000000000000803f0000803f'),
                            ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                             441329798,
                             '7b14ee3e7b14ee3e0000803f',
                             '000000000000803f0000803f')]},
 'Tek Turret': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_Deactivated_MIC.uasset',
                              6711,
                              '000000000000803f0000803f',
                              '0000803f0000000000000000'),
                             ('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_MIC.uasset',
                              6770,
                              'e9982b3f737f2d3f3333333f',
                              '0000803f0000000000000000'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1077262740,
                              'e9982b3f737f2d3f3333333f',
                              '0000803f0000000000000000'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1078483120,
                              'e9982b3f737f2d3f3333333f',
                              '0000803f0000000000000000')],
                'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_Deactivated_MIC.uasset',
                              6847,
                              '000000000000803f0000803f',
                              '000000000000803f00000000'),
                             ('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_MIC.uasset',
                              6906,
                              'e9982b3f737f2d3f3333333f',
                              '000000000000803f00000000'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1077262876,
                              'e9982b3f737f2d3f3333333f',
                              '000000000000803f00000000'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1078483256,
                              'e9982b3f737f2d3f3333333f',
                              '000000000000803f00000000')],
                'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_Deactivated_MIC.uasset',
                              6983,
                              '000000000000803f0000803f',
                              '00000000000000000000803f'),
                             ('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_MIC.uasset',
                              7042,
                              'c0ec263fbe683b3f7b144e3f',
                              '00000000000000000000803f'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1077263012,
                              'c0ec263fbe683b3f7b144e3f',
                              '00000000000000000000803f'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1078483392,
                              'c0ec263fbe683b3f7b144e3f',
                              '00000000000000000000803f')],
                'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_Deactivated_MIC.uasset',
                              7119,
                              '000000000000803f0000803f',
                              '0000803f000000000000803f'),
                             ('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_MIC.uasset',
                              7314,
                              'e17a143ea037053eb762ff3d',
                              '0000803f000000000000803f'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1077263148,
                              'e17a143ea037053eb762ff3d',
                              '0000803f000000000000803f'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1078483528,
                              '0000803f0000803f00000000',
                              '0000803f0000803f00000000')],
                'Region 6': [('ShooterGame/Content/PrimalEarth/TekTier/tek_turret/Tek_turret_Colorize_MIC.uasset',
                              7450,
                              '00000000a1f8b13e0000803f',
                              '000000000000803f0000803f'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1077263284,
                              '00000000a1f8b13e0000803f',
                              '000000000000803f0000803f'),
                             ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset',
                              1078483664,
                              'e17a143ea037053eb762ff3d',
                              '0000803f000000000000803f')]},
 'Tek Wall': {'Region 1': [('ShooterGame/Content/PrimalEarth/TekTier/tek_wall/Tek_Wall_Colorize_MIC.uasset',
                            6639,
                            '8065e53e880df63ea470fd3e',
                            '0000803f0000000000000000'),
                           ('ShooterGame/Content/PrimalEarth/TekTier/tek_wall/Tek_Wall_Colorize_MIC.uasset',
                            6779,
                            '880df63ea470fd3e00000000',
                            '0000803f0000000000000000')],
              'Region 2': [('ShooterGame/Content/PrimalEarth/TekTier/tek_wall/Tek_Wall_Colorize_MIC.uasset',
                            6775,
                            '8065e53e880df63ea470fd3e',
                            '000000000000803f00000000'),
                           ('ShooterGame/Content/PrimalEarth/TekTier/tek_wall/Tek_Wall_Colorize_MIC.uasset',
                            6915,
                            '0684963d4ed1913d00000000',
                            '000000000000803f00000000')],
              'Region 3': [('ShooterGame/Content/PrimalEarth/TekTier/tek_wall/Tek_Wall_Colorize_MIC.uasset',
                            6911,
                            '0ad7a33d0684963d4ed1913d',
                            '00000000000000000000803f')],
              'Region 4': [('ShooterGame/Content/PrimalEarth/TekTier/tek_wall/Tek_Wall_Colorize_MIC.uasset',
                            7047,
                            '00000000a1f8b13e0000803f',
                            '0000803f0000803f00000000')],
              'Region 5': [('ShooterGame/Content/PrimalEarth/TekTier/tek_wall/Tek_Wall_Colorize_MIC.uasset',
                            7051,
                            'a1f8b13e0000803f0000803f',
                            '0000803f000000000000803f')]},
 'Whip': {'Region 1': [('ShooterGame/Content/ScorchedEarth/WeaponWhip/Whip_Colorize_MIC.uasset',
                        2514,
                        'ec51b83e64204f3ed87d073e',
                        '0000803f0000000000000000'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer_2.uasset',
                        1228370162,
                        'ec51b83e64204f3ed87d073e',
                        '0000803f0000000000000000')],
          'Region 2': [('ShooterGame/Content/ScorchedEarth/WeaponWhip/Whip_Colorize_MIC.uasset',
                        2650,
                        '52b81e3ffb039d3e3d0d583e',
                        '000000000000803f00000000'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer_2.uasset',
                        1228370298,
                        '52b81e3ffb039d3e3d0d583e',
                        '000000000000803f00000000')],
          'Region 3': [('ShooterGame/Content/ScorchedEarth/WeaponWhip/Whip_Colorize_MIC.uasset',
                        2786,
                        'b81e853ec0951c3ec807bd3d',
                        '00000000000000000000803f'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer_2.uasset',
                        1228370434,
                        'b81e853ec0951c3ec807bd3d',
                        '00000000000000000000803f')],
          'Region 4': [('ShooterGame/Content/ScorchedEarth/WeaponWhip/Whip_Colorize_MIC.uasset',
                        2922,
                        '3d0a573ec7292a3ef9c00e3e',
                        '0000803f0000803f00000000'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer_2.uasset',
                        1228370570,
                        '3d0a573ec7292a3ef9c00e3e',
                        '0000803f0000803f00000000')],
          'Region 5': [('ShooterGame/Content/ScorchedEarth/WeaponWhip/Whip_Colorize_MIC.uasset',
                        3058,
                        '0ad7233e6133003e38f8c23d',
                        '0000803f000000000000803f'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer_2.uasset',
                        1228370706,
                        '0ad7233e6133003e38f8c23d',
                        '0000803f000000000000803f')],
          'Region 6': [('ShooterGame/Content/ScorchedEarth/WeaponWhip/Whip_Colorize_MIC.uasset',
                        3194,
                        '295c8f3e541c573e516c153e',
                        '000000000000803f0000803f'),
                       ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer_2.uasset',
                        1228370842,
                        '295c8f3e541c573e516c153e',
                        '000000000000803f0000803f')]},
 'Wood Shield': {'Region 1': [('ShooterGame/Content/PrimalEarth/WeaponWoodShield/WoodShield_colorize_MIC.uasset',
                               7335,
                               '0000803f0000803f0000803f',
                               '0000803f0000000000000000'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               530347317,
                               '0000803f0000803f0000803f',
                               '0000803f0000000000000000')],
                 'Region 2': [('ShooterGame/Content/PrimalEarth/WeaponWoodShield/WoodShield_colorize_MIC.uasset',
                               7471,
                               '0000803f0000803f0000803f',
                               '000000000000803f00000000'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               530347453,
                               '0000803f0000803f0000803f',
                               '000000000000803f00000000')],
                 'Region 3': [('ShooterGame/Content/PrimalEarth/WeaponWoodShield/WoodShield_colorize_MIC.uasset',
                               7607,
                               'c3f5083f840ef23e86c9b43e',
                               '00000000000000000000803f'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               530347589,
                               'c3f5083f840ef23e86c9b43e',
                               '00000000000000000000803f')],
                 'Region 4': [('ShooterGame/Content/PrimalEarth/WeaponWoodShield/WoodShield_colorize_MIC.uasset',
                               7743,
                               'c3f5083f840ef23e86c9b43e',
                               '0000803f0000803f00000000'),
                              ('ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset',
                               530347725,
                               'c3f5083f840ef23e86c9b43e',
                               '0000803f0000803f00000000')]}}


_TEK_SUIT_STATE = APP_DATA_DIR / "Custom Colour" / "Tek Suit state.json"


_TEK_SUIT_CAPTURED = {
    "Region 1": "0000803f0000000000000000",
    "Region 2": "000000000000803f00000000",
    "Region 3": "00000000000000000000803f",
    "Region 4": "0000803f0000803f00000000",
    "Region 5": "0000803f000000000000803f",
    "Region 6": "000000000000803f0000803f",
    "Glow": "0000803f890a5d3e00000000",
}


_TEK_T = "ShooterGame/Content/PrimalEarth/Human/Male/Outfits/Tek/"


_TEK_BASE = "ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset"


_TEK_MESH = "ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset"


# Exact colour vectors changed in the All Tek Suit capture. Shared-file entries
# are only the small captured Tek Suit locations; the rest of either large file
# remains untouched.
_TEK_SUIT_PATCHES = {
    "Region 1": [
        (_TEK_T+"Tek_gloves_Colorize_MIC.uasset",6333,"6875123f1154113f9a99193f"),
        (_TEK_T+"Tek_helmet_Colorize_MIC.uasset",7519,"713d0a3f713d0a3f713d0a3f"),
        (_TEK_T+"Tek_jetpack_Colorize_MIC.uasset",2585,"8f39233fcd562a3f88f62d3f"),
        (_TEK_T+"Tek_pants_Colorize_MIC.uasset",2621,"b58ade3eef58e43ec3f5e83e"),
        (_TEK_T+"Tek_shirt_Colorize_MIC.uasset",2632,"f244243fcff32b3f295c2f3f"),
        (_TEK_T+"Tek_shoes_Colorize_MIC.uasset",2621,"c1ca013f88b9043fb81e053f"),
        (_TEK_T+"tek_Gloves_FPV_Colorize_MIC.uasset",6184,"6875123f1154113f9a99193f"),
        (_TEK_BASE,1049670653,"6875123f1154113f9a99193f"),(_TEK_BASE,1050875606,"6875123f1154113f9a99193f"),
        (_TEK_BASE,1052080670,"8f39233fcd562a3f88f62d3f"),(_TEK_BASE,1052082262,"b58ade3eef58e43ec3f5e83e"),
        (_TEK_BASE,1052083854,"f244243fcff32b3f295c2f3f"),(_TEK_BASE,1052085582,"c1ca013f88b9043fb81e053f"),
        (_TEK_MESH,300280824,"713d0a3f713d0a3f713d0a3f"),
    ],
    "Region 2": [
        (_TEK_T+"Tek_gloves_Colorize_MIC.uasset",6469,"3d0a573e6b10363e3770273e"),
        (_TEK_T+"Tek_helmet_Colorize_MIC.uasset",7655,"0ad7233e15560a3ea12bf13d"),
        (_TEK_T+"Tek_shirt_Colorize_MIC.uasset",2768,"8fc2f53de222d73d57cebe3d"),
        (_TEK_T+"Tek_shoes_Colorize_MIC.uasset",2757,"b81ec53eb6dba63e2941873e"),
        (_TEK_T+"tek_Gloves_FPV_Colorize_MIC.uasset",6320,"3d0a573e6b10363e3770273e"),
        (_TEK_BASE,1049670789,"3d0a573e6b10363e3770273e"),(_TEK_BASE,1050875742,"3d0a573e6b10363e3770273e"),
        (_TEK_BASE,1052083990,"8fc2f53de222d73d57cebe3d"),(_TEK_BASE,1052085718,"b81ec53eb6dba63e2941873e"),
        (_TEK_MESH,300280960,"0ad7233e15560a3ea12bf13d"),
    ],
    "Region 3": [
        (_TEK_T+"Tek_gloves_Colorize_MIC.uasset",6605,"6842d33e376de63ea470fd3e"),
        (_TEK_T+"Tek_helmet_Colorize_MIC.uasset",7791,"cc28063f7fbc033f7b140e3f"),
        (_TEK_T+"Tek_jetpack_Colorize_MIC.uasset",2721,"e945fd3e36ca163f295c2f3f"),
        (_TEK_T+"Tek_pants_Colorize_MIC.uasset",2757,"f374b63e6c42ca3e6666e63e"),
        (_TEK_T+"Tek_shirt_Colorize_MIC.uasset",2904,"e945fd3e36ca163f295c2f3f"),
        (_TEK_T+"Tek_shoes_Colorize_MIC.uasset",2893,"390cce3e2e8ddf3e6666063f"),
        (_TEK_T+"tek_Gloves_FPV_Colorize_MIC.uasset",6456,"6842d33e376de63ea470fd3e"),
        (_TEK_BASE,1049670925,"6842d33e376de63ea470fd3e"),(_TEK_BASE,1050875878,"6842d33e376de63ea470fd3e"),
        (_TEK_BASE,1052080806,"e945fd3e36ca163f295c2f3f"),(_TEK_BASE,1052082398,"f374b63e6c42ca3e6666e63e"),
        (_TEK_BASE,1052084126,"e945fd3e36ca163f295c2f3f"),(_TEK_BASE,1052085854,"390cce3e2e8ddf3e6666063f"),
        (_TEK_MESH,300281096,"cc28063f7fbc033f7b140e3f"),
    ],
    "Region 4": [
        (_TEK_T+"Tek_jetpack_Colorize_MIC.uasset",2857,"e2069c3d3673883d79e6653d"),
        (_TEK_T+"Tek_pants_Colorize_MIC.uasset",2893,"ec51383e3df0213e9b91113e"),
        (_TEK_T+"Tek_shirt_Colorize_MIC.uasset",3040,"9a99993d96ed833d0aa3593d"),
        (_TEK_BASE,1052080942,"e2069c3d3673883d79e6653d"),(_TEK_BASE,1052082534,"ec51383e3df0213e9b91113e"),
        (_TEK_BASE,1052084262,"9a99993d96ed833d0aa3593d"),
    ],
    "Region 5": [
        (_TEK_T+"Tek_gloves_Colorize_MIC.uasset",6741,"f6285c3e64af373e268c263e"),
        (_TEK_T+"Tek_helmet_Colorize_MIC.uasset",7927,"ae47013f7d79e13e0a4caf3e"),
        (_TEK_T+"Tek_pants_Colorize_MIC.uasset",3029,"5c8f823eb266643ee564423e"),
        (_TEK_T+"Tek_shirt_Colorize_MIC.uasset",3176,"b81e053e8010e93deab4ce3d"),
        (_TEK_T+"Tek_shoes_Colorize_MIC.uasset",3029,"a470fd3e48e1fa3e0000003f"),
        (_TEK_T+"tek_Gloves_FPV_Colorize_MIC.uasset",6592,"f6285c3e64af373e268c263e"),
        (_TEK_BASE,1049671061,"f6285c3e64af373e268c263e"),(_TEK_BASE,1050876014,"f6285c3e64af373e268c263e"),
        (_TEK_BASE,1052082670,"5c8f823eb266643ee564423e"),(_TEK_BASE,1052084398,"b81e053e8010e93deab4ce3d"),
        (_TEK_BASE,1052085990,"a470fd3e48e1fa3e0000003f"),
        (_TEK_MESH,300281232,"ae47013f7d79e13e0a4caf3e"),
    ],
    "Region 6": [
        (_TEK_T+"Tek_gloves_Colorize_MIC.uasset",6877,"643db53ccdcccc3d0000803f"),
        (_TEK_T+"Tek_helmet_Colorize_MIC.uasset",8063,"c8ed073e69c90f3fb273c440"),
        (_TEK_T+"Tek_jetpack_Colorize_MIC.uasset",2993,"643db53ccdcccc3d0000803f"),
        (_TEK_T+"Tek_pants_Colorize_MIC.uasset",3165,"643db53ccdcccc3d0000803f"),
        (_TEK_T+"Tek_shirt_Colorize_MIC.uasset",3312,"643db53ccdcccc3d0000803f"),
        (_TEK_T+"Tek_shoes_Colorize_MIC.uasset",3165,"643db53ccdcccc3d0000803f"),
        (_TEK_T+"tek_Gloves_FPV_Colorize_MIC.uasset",6728,"643db53ccdcccc3d0000803f"),
        (_TEK_BASE,1049671197,"643db53ccdcccc3d0000803f"),(_TEK_BASE,1050876150,"643db53ccdcccc3d0000803f"),
        (_TEK_BASE,1052081078,"643db53ccdcccc3d0000803f"),(_TEK_BASE,1052082806,"643db53ccdcccc3d0000803f"),
        (_TEK_BASE,1052084534,"643db53ccdcccc3d0000803f"),(_TEK_BASE,1052086126,"643db53ccdcccc3d0000803f"),
        (_TEK_MESH,300281368,"c8ed073e69c90f3fb273c440"),
    ],
    "Glow": [
        (_TEK_T+"Tek_Colorize_BaseMIC.uasset",6202,"0000803f0000803f0000803f"),
        (_TEK_T+"Tek_helmet_Colorize_MIC.uasset",8199,"0000803f0000803f0000803f"),
        (_TEK_T+"Tek_jetpack_Colorize_MIC.uasset",3129,"0000803f0000803f0000803f"),
        (_TEK_T+"tek_Gloves_FPV_Colorize_MIC.uasset",6864,"000000009d65d63e0000803f"),
        (_TEK_BASE,1048466232,"0000803f0000803f0000803f"),(_TEK_BASE,1050876286,"000000009d65d63e0000803f"),
        (_TEK_BASE,1052081214,"0000803f0000803f0000803f"),(_TEK_MESH,300281504,"0000803f0000803f0000803f"),
    ],
}


_EXO_SUIT_STATE = APP_DATA_DIR / "Custom Colour" / "Exo Suit state.json"


_EXO_SUIT_CAPTURED = {
    "Region 1": "0000803f0000000000000000",
    "Region 2": "000000000000803f00000000",
    "Region 3": "00000000000000000000803f",
    "Region 4": "0000803f0000803f00000000",
    "Region 5": "0000803f000000000000803f",
    "Region 6": "000000000000803f0000803f",
}


_EXO_T = "ShooterGame/Content/PrimalEarth/Human/Male/Outfits/TekGen2/"


_EXO_BASE = "ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer_2.uasset"


_EXO_MESH = _TEK_MESH


# Captured Exo Suit colour slots only. Region 1 starts two bytes before its
# first changed byte in this capture; these are the verified vector boundaries.
_EXO_SUIT_PATCHES = {
    "Region 1": [
        (_EXO_T+"MIC_TekSuitGen2_Gloves_Colorized.uasset",6280,"0000003e0000003e0000003e"),
        (_EXO_T+"MIC_TekSuitGen2_Helmet_Colorized.uasset",2677,"0000003e0000003e0000003e"),
        (_EXO_T+"MIC_TekSuitGen2_Jetpack_Colorized.uasset",2676,"0000003e0000003e0000003e"),
        (_EXO_T+"MIC_TekSuitGen2_Pants_Colorized.uasset",6270,"0000003e0000003e0000003e"),
        (_EXO_T+"MIC_TekSuitGen2_Shirt_Colorized.uasset",6270,"0000003e0000003e0000003e"),
        (_EXO_T+"MIC_TekSuitGen2_Shoes_Colorized.uasset",6270,"0000003e0000003e0000003e"),
        (_EXO_BASE,1100790600,"0000003e0000003e0000003e"),(_EXO_BASE,1101995254,"0000003e0000003e0000003e"),
        (_EXO_BASE,1101996463,"0000003e0000003e0000003e"),(_EXO_BASE,1103202018,"0000003e0000003e0000003e"),
        (_EXO_BASE,1104406697,"0000003e0000003e0000003e"),(_EXO_MESH,303678955,"0000003e0000003e0000003e"),
    ],
    "Region 2": [
        (_EXO_T+"MIC_TekSuitGen2_Helmet_Colorized.uasset",2813,"7b14ee3e8ffa373f0000803f"),
        (_EXO_MESH,303679091,"7b14ee3e8ffa373f0000803f"),
    ],
    "Region 3": [
        (_EXO_T+"MIC_TekSuitGen2_Gloves_Colorized.uasset",6416,"0ad7e33e0ad7e33e0ad7e33e"),
        (_EXO_T+"MIC_TekSuitGen2_Helmet_Colorized.uasset",2949,"0ad7e33e0ad7e33e0ad7e33e"),
        (_EXO_T+"MIC_TekSuitGen2_Jetpack_Colorized.uasset",2812,"0ad7e33e0ad7e33e0ad7e33e"),
        (_EXO_T+"MIC_TekSuitGen2_Pants_Colorized.uasset",6406,"0ad7e33e0ad7e33e0ad7e33e"),
        (_EXO_T+"MIC_TekSuitGen2_Shirt_Colorized.uasset",6406,"0ad7e33e0ad7e33e0ad7e33e"),
        (_EXO_T+"MIC_TekSuitGen2_Shoes_Colorized.uasset",6406,"0ad7e33e0ad7e33e0ad7e33e"),
        (_EXO_BASE,1100790736,"0ad7e33e0ad7e33e0ad7e33e"),(_EXO_BASE,1101995390,"0ad7e33e0ad7e33e0ad7e33e"),
        (_EXO_BASE,1101996599,"0ad7e33e0ad7e33e0ad7e33e"),(_EXO_BASE,1103202154,"0ad7e33e0ad7e33e0ad7e33e"),
        (_EXO_BASE,1104406833,"0ad7e33e0ad7e33e0ad7e33e"),(_EXO_MESH,303679227,"0ad7e33e0ad7e33e0ad7e33e"),
    ],
    "Region 4": [
        (_EXO_T+"MIC_TekSuitGen2_Gloves_Colorized.uasset",6552,"b54e2c3eb54e2c3eb54e2c3e"),
        (_EXO_T+"MIC_TekSuitGen2_Pants_Colorized.uasset",6542,"b54e2c3eb54e2c3eb54e2c3e"),
        (_EXO_T+"MIC_TekSuitGen2_Shirt_Colorized.uasset",6542,"b54e2c3eb54e2c3eb54e2c3e"),
        (_EXO_T+"MIC_TekSuitGen2_Shoes_Colorized.uasset",6542,"b54e2c3eb54e2c3eb54e2c3e"),
        (_EXO_BASE,1100790872,"b54e2c3eb54e2c3eb54e2c3e"),(_EXO_BASE,1101996735,"b54e2c3eb54e2c3eb54e2c3e"),
        (_EXO_BASE,1103202290,"b54e2c3eb54e2c3eb54e2c3e"),(_EXO_BASE,1104406969,"b54e2c3eb54e2c3eb54e2c3e"),
    ],
    "Region 5": [
        (_EXO_T+"MIC_TekSuitGen2_Pants_Colorized.uasset",6678,"7b142e3e7b142e3e7b142e3e"),
        (_EXO_BASE,1101996871,"7b142e3e7b142e3e7b142e3e"),
    ],
    "Region 6": [
        (_EXO_T+"MIC_TekSuitGen2_Gloves_Colorized.uasset",6688,"85eb713f85eb713f85eb713f"),
        (_EXO_T+"MIC_TekSuitGen2_Helmet_Colorized.uasset",3085,"85eb713f85eb713f85eb713f"),
        (_EXO_T+"MIC_TekSuitGen2_Jetpack_Colorized.uasset",2948,"85eb713f85eb713f85eb713f"),
        (_EXO_T+"MIC_TekSuitGen2_Pants_Colorized.uasset",6814,"85eb713f85eb713f85eb713f"),
        (_EXO_T+"MIC_TekSuitGen2_Shirt_Colorized.uasset",6678,"85eb713f85eb713f85eb713f"),
        (_EXO_T+"MIC_TekSuitGen2_Shoes_Colorized.uasset",6678,"85eb713f85eb713f85eb713f"),
        (_EXO_BASE,1100791008,"85eb713f85eb713f85eb713f"),(_EXO_BASE,1101995526,"85eb713f85eb713f85eb713f"),
        (_EXO_BASE,1101997007,"85eb713f85eb713f85eb713f"),(_EXO_BASE,1103202426,"85eb713f85eb713f85eb713f"),
        (_EXO_BASE,1104407105,"85eb713f85eb713f85eb713f"),(_EXO_MESH,303679363,"85eb713f85eb713f85eb713f"),
    ],
}


_TEK_SUIT_PARTS = ("Helmet", "Chest", "Legs", "Gloves", "Boots", "Jetpack", "First Person", "Glow")


_EXO_SUIT_PARTS = ("Helmet", "Chest", "Legs", "Gloves", "Boots", "Jetpack")


def _suit_part_patch_subset(patch_map, suit, part):
    """Return only capture-verified offsets for the selected suit piece."""
    if part in ("All parts", "All Tek Suit", "All Exo Suit"):
        return patch_map
    if suit == "Tek Suit":
        local_match = {
            "Helmet": ("Tek_helmet_Colorize_MIC.uasset",),
            "Chest": ("Tek_shirt_Colorize_MIC.uasset",),
            "Legs": ("Tek_pants_Colorize_MIC.uasset",),
            "Gloves": ("Tek_gloves_Colorize_MIC.uasset",),
            "Boots": ("Tek_shoes_Colorize_MIC.uasset",),
            "Jetpack": ("Tek_jetpack_Colorize_MIC.uasset",),
            "First Person": ("tek_Gloves_FPV_Colorize_MIC.uasset",),
            "Glow": ("Tek_Colorize_BaseMIC.uasset",),
        }
        shared_starts = {
            "Gloves": ((_TEK_BASE, 1049670653),),
            "First Person": ((_TEK_BASE, 1050875606),),
            "Jetpack": ((_TEK_BASE, 1052080670),),
            "Legs": ((_TEK_BASE, 1052082262),),
            "Chest": ((_TEK_BASE, 1052083854),),
            "Boots": ((_TEK_BASE, 1052085582),),
            "Helmet": ((_TEK_MESH, 300280824),),
            "Glow": ((_TEK_BASE, 1048466232), (_TEK_BASE, 1050876286),
                     (_TEK_BASE, 1052081214), (_TEK_MESH, 300281504)),
        }
    else:
        local_match = {
            "Helmet": ("MIC_TekSuitGen2_Helmet_Colorized.uasset",),
            "Chest": ("MIC_TekSuitGen2_Shirt_Colorized.uasset",),
            "Legs": ("MIC_TekSuitGen2_Pants_Colorized.uasset",),
            "Gloves": ("MIC_TekSuitGen2_Gloves_Colorized.uasset",),
            "Boots": ("MIC_TekSuitGen2_Shoes_Colorized.uasset",),
            "Jetpack": ("MIC_TekSuitGen2_Jetpack_Colorized.uasset",),
        }
        shared_starts = {
            "Gloves": ((_EXO_BASE, 1100790600),),
            "Jetpack": ((_EXO_BASE, 1101995254),),
            "Legs": ((_EXO_BASE, 1101996463),),
            "Chest": ((_EXO_BASE, 1103202018),),
            "Boots": ((_EXO_BASE, 1104406697),),
            "Helmet": ((_EXO_MESH, 303678955),),
        }
    names = local_match.get(part, ())
    bases = shared_starts.get(part, ())
    result = {}
    for region, entries in patch_map.items():
        selected = []
        if region == "Glow" and part not in ("Glow", "All parts", "All Tek Suit", "All Exo Suit"):
            continue
        if part == "Glow" and region != "Glow":
            continue
        for rel, offset, original in entries:
            local = any(rel.endswith(name) for name in names)
            shared = any(rel == base_rel and base <= offset < base + 136 * 16
                         and (offset - base) % 136 == 0 for base_rel, base in bases)
            # The Tek Suit glow region is a separate captured material channel;
            # its verified material/shared locations are exposed only as Glow.
            if region == "Glow" and part == "Glow":
                local = (rel.endswith("Tek_Colorize_BaseMIC.uasset") or
                         rel.endswith("Tek_helmet_Colorize_MIC.uasset") or
                         rel.endswith("Tek_jetpack_Colorize_MIC.uasset") or
                         rel.endswith("tek_Gloves_FPV_Colorize_MIC.uasset"))
                shared = any(rel == base_rel and offset == base for base_rel, base in bases)
            if local or shared:
                selected.append((rel, offset, original))
        if selected:
            result[region] = selected
    return result


def _suit_apply_part_colours(game_root, suit, part, colours):
    if suit == "Tek Suit":
        patch_map, state, captured = _TEK_SUIT_PATCHES, _TEK_SUIT_STATE, _TEK_SUIT_CAPTURED
    else:
        patch_map, state, captured = _EXO_SUIT_PATCHES, _EXO_SUIT_STATE, _EXO_SUIT_CAPTURED
    subset = _suit_part_patch_subset(patch_map, suit, part)
    selected = {region: colour for region, colour in colours.items() if region in subset}
    if not selected:
        raise RuntimeError(f"No captured colour regions are available for {part}.")
    return _captured_colour_apply(game_root, state, subset, captured, selected, f"{suit} {part}")


def _suit_restore_part_colours(game_root, suit, part, region=None):
    if suit == "Tek Suit":
        patch_map, state = _TEK_SUIT_PATCHES, _TEK_SUIT_STATE
    else:
        patch_map, state = _EXO_SUIT_PATCHES, _EXO_SUIT_STATE
    subset = _suit_part_patch_subset(patch_map, suit, part)
    if region is not None and region not in subset:
        raise RuntimeError(f"{region} is not captured for {part}.")
    if region is not None or part in ("All parts", "All Tek Suit", "All Exo Suit"):
        return _captured_colour_restore(game_root, state, f"{suit} {part}", subset, region)
    restored = []
    for part_region in subset:
        try:
            _captured_colour_restore(game_root, state, f"{suit} {part}", subset, part_region)
            restored.append(part_region)
        except RuntimeError as error:
            if "No saved" not in str(error):
                raise
    if not restored:
        raise RuntimeError(f"No saved {suit} colour changes were found for {part}.")
    return f"Restored. Restart ARK to see the changes."


_COMPOUND_BOW_STATE = APP_DATA_DIR / "Custom Colour" / "Compound Bow state.json"


_FABRICATED_SNIPER_STATE = APP_DATA_DIR / "Custom Colour" / "Fabricated Sniper state.json"


_WEAPON_CAPTURED_COLOURS = {
    "Region 1": "0000803f0000000000000000",
    "Region 2": "000000000000803f00000000",
    "Region 3": "00000000000000000000803f",
    "Region 4": "0000803f0000803f00000000",
    "Region 5": "0000803f000000000000803f",
    "Region 6": "000000000000803f0000803f",
}


_COMPOUND_BOW_ASSET = "ShooterGame/Content/PrimalEarth/WeaponCompoundBow/CompoundBow_Colorize_MIC.uasset"


_FABRICATED_SNIPER_ASSET = "ShooterGame/Content/PrimalEarth/WeaponMachinedSniper/SniperRifle_Colorize_MIC.uasset"


_WEAPON_MESH = "ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset"


_COMPOUND_BOW_PATCHES = {
    "Region 1": [(_COMPOUND_BOW_ASSET,6161,"f6285c3e6132553e0056573e"),(_WEAPON_MESH,495087605,"f6285c3e6132553e0056573e")],
    "Region 2": [(_COMPOUND_BOW_ASSET,6297,"f6285c3e6132553e0056573e"),(_WEAPON_MESH,495087741,"f6285c3e6132553e0056573e")],
    "Region 3": [(_COMPOUND_BOW_ASSET,6433,"0ad7a33b81069b3b973c9e3b"),(_WEAPON_MESH,495087877,"0ad7a33b81069b3b973c9e3b")],
    "Region 4": [(_COMPOUND_BOW_ASSET,6569,"713d8a3e16de853e0536873e"),(_WEAPON_MESH,495088013,"713d8a3e16de853e0536873e")],
    "Region 5": [(_COMPOUND_BOW_ASSET,6705,"f6285c3e6132553e0056573e"),(_WEAPON_MESH,495088149,"f6285c3e6132553e0056573e")],
    "Region 6": [(_COMPOUND_BOW_ASSET,6841,"9fcb543d6f29673d8fc2753d"),(_WEAPON_MESH,495088285,"9fcb543d6f29673d8fc2753d")],
}


_FABRICATED_SNIPER_PATCHES = {
    "Region 1": [(_FABRICATED_SNIPER_ASSET,2584,"f628dc3ea2f0c93e31b5c53e"),(_WEAPON_MESH,511162335,"f628dc3ea2f0c93e31b5c53e")],
    "Region 2": [(_FABRICATED_SNIPER_ASSET,2720,"b81e053e0d50fa3dc286e73d"),(_WEAPON_MESH,511162471,"b81e053e0d50fa3dc286e73d")],
    "Region 3": [(_FABRICATED_SNIPER_ASSET,2856,"f1f48a3e3d0a973e3d0a973e"),(_WEAPON_MESH,511162607,"f1f48a3e3d0a973e3d0a973e")],
    "Region 4": [(_FABRICATED_SNIPER_ASSET,2992,"713d2a3f713d2a3f713d2a3f"),(_WEAPON_MESH,511162743,"713d2a3f713d2a3f713d2a3f")],
    "Region 5": [(_FABRICATED_SNIPER_ASSET,3128,"3333b33e3333b33e3333b33e"),(_WEAPON_MESH,511162879,"3333b33e3333b33e3333b33e")],
    "Region 6": [(_FABRICATED_SNIPER_ASSET,3264,"3d0a573e25cf553eba494c3e"),(_WEAPON_MESH,511163015,"3d0a573e25cf553eba494c3e")],
}


def _tek_suit_load_state(game_root):
    if not _TEK_SUIT_STATE.is_file():
        return {"offsets": {}}
    try:
        state = json.loads(_TEK_SUIT_STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError("The saved Tek Suit restore data could not be read.") from None
    saved_root = str(state.get("ark_root", ""))
    if saved_root and Path(saved_root).resolve() != Path(game_root).resolve():
        raise RuntimeError("The saved Tek Suit colour data belongs to a different ARK folder.")
    return state


def _tek_suit_save_state(state):
    _TEK_SUIT_STATE.parent.mkdir(parents=True, exist_ok=True)
    temp = _TEK_SUIT_STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(temp, _TEK_SUIT_STATE)


def _tek_suit_restore_colours(game_root, region=None):
    game_root = Path(game_root).resolve()
    if ark_running_processes(("ShooterGame.exe",)):
        raise RuntimeError("Close ARK completely before applying or restoring Tek Suit colours.")
    state = _tek_suit_load_state(game_root)
    offsets = state.get("offsets", {})
    if not offsets:
        raise RuntimeError("No saved Tek Suit colour changes were found.")
    region_keys = None
    if region is not None:
        if region not in _TEK_SUIT_PATCHES:
            raise RuntimeError(f"Unknown Tek Suit colour region: {region}.")
        region_keys = {f"{rel}|{offset}" for rel, offset, _ in _TEK_SUIT_PATCHES[region]}
    plans, prior, restored_keys = [], {}, set()
    for key, saved in offsets.items():
        if region_keys is not None and key not in region_keys:
            continue
        rel, offset_text = key.rsplit("|", 1)
        path = game_root.joinpath(*PurePosixPath(rel).parts)
        offset = int(offset_text)
        original = bytes.fromhex(saved["original"])
        allowed = {original, bytes.fromhex(saved["captured"])}
        if saved.get("last_applied"):
            allowed.add(bytes.fromhex(saved["last_applied"]))
        current = _flak_read_vector(path, offset)
        if current not in allowed:
            raise RuntimeError(f"{Path(rel).name} no longer matches the saved Tek Suit colour data. No files were changed.")
        plans.append((path, offset, original))
        prior[(path, offset)] = current
        restored_keys.add(key)
    if not plans:
        raise RuntimeError(f"No saved Tek Suit changes were found for {region or 'any region'}.")
    try:
        _flak_write_vectors(plans)
    except Exception:
        _flak_write_vectors([(path, offset, value) for (path, offset), value in prior.items()])
        raise
    for key in restored_keys:
        offsets.pop(key, None)
    if offsets:
        state["offsets"] = offsets
        _tek_suit_save_state(state)
    else:
        _TEK_SUIT_STATE.unlink(missing_ok=True)
    return (f"Original Tek Suit {region} restored. Restart ARK to load it." if region
            else "Restored. Restart ARK to see the changes.")


def _captured_colour_load_state(state_file, game_root, item_name):
    state_file = Path(state_file)
    if not state_file.is_file():
        return {"offsets": {}}
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError(f"The saved {item_name} restore data could not be read.") from None
    saved_root = str(state.get("ark_root", ""))
    if saved_root and Path(saved_root).resolve() != Path(game_root).resolve():
        raise RuntimeError(f"The saved {item_name} colour data belongs to a different ARK folder.")
    state.setdefault("offsets", {})
    return state


def _captured_colour_save_state(state_file, state):
    state_file = Path(state_file)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    temp = state_file.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(temp, state_file)


def _captured_colour_apply(game_root, state_file, patches, captured_values, colours, item_name):
    game_root = Path(game_root).resolve()
    if ark_running_processes(("ShooterGame.exe",)):
        raise RuntimeError(f"Close ARK completely before applying or restoring {item_name} colours.")
    state = _captured_colour_load_state(state_file, game_root, item_name)
    prior_state = json.loads(json.dumps(state))
    offsets = dict(state.get("offsets", {}))
    pending_records, planned, prior = {}, [], {}
    # A partial colour map is intentional: callers can apply one selected
    # region without rewriting the other regions or their shared-file values.
    for region, colour_value in colours.items():
        if region not in patches:
            raise RuntimeError(f"Unknown {item_name} colour region: {region}.")
        entries = patches[region]
        target = _flak_hex_vector(colour_value)
        captured = bytes.fromhex(captured_values[region])
        for rel, offset, original_hex in entries:
            path = game_root.joinpath(*PurePosixPath(rel).parts)
            if not path.is_file():
                raise RuntimeError(f"A captured {item_name} asset was not found: {Path(rel).name}.")
            key = f"{rel}|{offset}"
            original = bytes.fromhex(original_hex)
            current = _flak_read_vector(path, offset)
            saved = dict(offsets.get(key, {}))
            allowed = {original, captured}
            if saved.get("last_applied"):
                allowed.add(bytes.fromhex(saved["last_applied"]))
            if current not in allowed:
                raise RuntimeError(f"{Path(rel).name} has an unexpected value at a captured {item_name} {region} location. No files were changed.")
            saved.setdefault("original", original.hex())
            saved["captured"] = captured.hex()
            saved["last_applied"] = target.hex()
            pending_records[key] = saved
            prior[(path, offset)] = current
            planned.append((path, offset, target))
    offsets.update(pending_records)
    state["offsets"] = offsets
    state["ark_root"] = str(game_root)
    state["item_name"] = item_name
    state_file = Path(state_file)
    _captured_colour_save_state(state_file, state)
    try:
        _flak_write_vectors(planned)
    except Exception:
        _flak_write_vectors([(path, offset, value) for (path, offset), value in prior.items()])
        if prior_state.get("offsets"):
            _captured_colour_save_state(state_file, prior_state)
        else:
            state_file.unlink(missing_ok=True)
        raise
    return f"Applied. Restart ARK to see the changes."


def _captured_colour_restore(game_root, state_file, item_name, patches=None, region=None):
    game_root = Path(game_root).resolve()
    if ark_running_processes(("ShooterGame.exe",)):
        raise RuntimeError(f"Close ARK completely before applying or restoring {item_name} colours.")
    state_file = Path(state_file)
    state = _captured_colour_load_state(state_file, game_root, item_name)
    offsets = state.get("offsets", {})
    if not offsets:
        raise RuntimeError(f"No saved {item_name} colour changes were found.")
    region_keys = None
    if region is not None:
        if not patches or region not in patches:
            raise RuntimeError(f"Unknown {item_name} colour region: {region}.")
        region_keys = {f"{rel}|{offset}" for rel, offset, _ in patches[region]}
    plans, prior, restored_keys = [], {}, set()
    for key, saved in offsets.items():
        if region_keys is not None and key not in region_keys:
            continue
        rel, offset_text = key.rsplit("|", 1)
        path = game_root.joinpath(*PurePosixPath(rel).parts)
        if not path.is_file():
            raise RuntimeError(f"A saved {item_name} asset was not found: {Path(rel).name}. No files were changed.")
        offset = int(offset_text)
        original = bytes.fromhex(saved["original"])
        allowed = {original, bytes.fromhex(saved["captured"])}
        if saved.get("last_applied"):
            allowed.add(bytes.fromhex(saved["last_applied"]))
        current = _flak_read_vector(path, offset)
        if current not in allowed:
            raise RuntimeError(f"{Path(rel).name} no longer matches the saved {item_name} colour data. No files were changed.")
        plans.append((path, offset, original))
        prior[(path, offset)] = current
        restored_keys.add(key)
    if not plans:
        raise RuntimeError(f"No saved {item_name} changes were found for {region or 'any region'}.")
    try:
        _flak_write_vectors(plans)
    except Exception:
        _flak_write_vectors([(path, offset, value) for (path, offset), value in prior.items()])
        raise
    for key in restored_keys:
        offsets.pop(key, None)
    if offsets:
        state["offsets"] = offsets
        _captured_colour_save_state(state_file, state)
    else:
        state_file.unlink(missing_ok=True)
    return (f"Original {item_name} {region} restored. Restart ARK to load it." if region
            else f"Restored. Restart ARK to see the changes.")


_CAPTURED_STRUCTURE_NAMES = {
    "Metal Beam", "Metal Ceiling", "Metal Ceiling Door", "Metal Ceiling Door Frame",
    "Metal Door", "Metal Door Frame", "Metal Floor", "Metal Gate", "Metal Gate Frame",
    "Metal Ladder", "Metal Pillar", "Metal Railing", "Metal Ramp", "Metal Sign",
    "Metal Sign Ground", "Metal Sign Large", "Metal Wall", "Metal Wall Window",
    "Tek Behemoth Gate", "Tek Ceiling", "Tek Door", "Tek Doorframe",
    "Tek Fence Foundation", "Tek Floor", "Tek Gateframe", "Tek Ladder", "Tek Light",
    "Tek Pillar", "Tek Ramp", "Tek Turret", "Tek Wall",
}


def _captured_custom_colour_state_file(item_name):
    slug = "".join(ch if ch.isalnum() else "_" for ch in str(item_name)).strip("_")
    return APP_DATA_DIR / "Custom Colour" / f"{slug} state.json"


def _captured_custom_colour_apply(game_root, item_name, region, colour):
    profile = _CAPTURED_CUSTOM_COLOUR_PROFILES.get(item_name, {})
    if region not in profile:
        raise RuntimeError(f"No verified captured {region} profile is available for {item_name}.")
    patches = {region: [(rel, offset, original) for rel, offset, original, captured in profile[region]]}
    captured = {region: profile[region][0][3]}
    return _captured_colour_apply(game_root, _captured_custom_colour_state_file(item_name),
                                  patches, captured, {region: colour}, item_name)


def _captured_custom_colour_restore(game_root, item_name, region=None):
    profile = _CAPTURED_CUSTOM_COLOUR_PROFILES.get(item_name, {})
    patches = {key: [(rel, offset, original) for rel, offset, original, captured in entries]
               for key, entries in profile.items()}
    return _captured_colour_restore(game_root, _captured_custom_colour_state_file(item_name),
                                    item_name, patches, region)


def _exo_suit_restore_colours(game_root, region=None):
    return _captured_colour_restore(game_root, _EXO_SUIT_STATE, "Exo Suit", _EXO_SUIT_PATCHES, region)


def _compound_bow_apply_colours(game_root, colours):
    return _captured_colour_apply(game_root, _COMPOUND_BOW_STATE, _COMPOUND_BOW_PATCHES, _WEAPON_CAPTURED_COLOURS, colours, "Compound Bow")


def _compound_bow_restore_colours(game_root, region=None):
    return _captured_colour_restore(game_root, _COMPOUND_BOW_STATE, "Compound Bow",
                                    _COMPOUND_BOW_PATCHES, region)


def _fabricated_sniper_apply_colours(game_root, colours):
    return _captured_colour_apply(game_root, _FABRICATED_SNIPER_STATE, _FABRICATED_SNIPER_PATCHES, _WEAPON_CAPTURED_COLOURS, colours, "Fabricated Sniper")


def _fabricated_sniper_restore_colours(game_root, region=None):
    return _captured_colour_restore(game_root, _FABRICATED_SNIPER_STATE, "Fabricated Sniper",
                                    _FABRICATED_SNIPER_PATCHES, region)
