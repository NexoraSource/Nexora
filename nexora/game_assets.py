import base64
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path
from pathlib import PurePosixPath

from .asset_colours import (
    _ensure_ark_closed,
    _mgc_hash_file,
    _mgc_json_write,
    _validate_game_root,
)

from .assets import (
    CACHE_ROOT,
)

from .config import (
    APP_DATA_DIR,
)

from .media import (
    ASF_HEADER,
    MEDIA_VIDEO_EXTENSIONS,
    media_gamma_image,
)

from .settings import (
    _local_recovery_path,
)

from .scope_restore_data import (
    RESTORE_FILES as NOSCOPE_RESTORE_FILES,
    restore_file_data as _noscope_restore_file_data,
)


# ---------------------------------------------------------------------------
# Glitched textures: every change is backed up first so it can be put back.
# ---------------------------------------------------------------------------
# Original game assets kept for the visual Apply/Restore features.
TEXTURE_BACKUP_DIR = CACHE_ROOT / "texture_backups"


# Related Unreal asset extensions considered by texture-file operations.
TEXTURE_EXTS = (".uasset", ".uexp", ".ubulk", ".uptnl")


# key, title, description, folder (under ARK\\ShooterGame\\Content), rule
#   rule "not_hud"   -> every file except HUD_* (keeps inventory icons)
#   rule "colorize"  -> only files with "colorize" in the name
#   rule ("names", [...]) -> exactly these assets
#   rule ("files", [...]) -> exactly these filenames, including extensions
#   rule "textures"  -> only files starting with T_ (textures, keeps meshes/materials)
#   rule "all"       -> every file in the folder
# Visual change definitions: identifier, display text, relative folder, and matching rule.
GLITCH_ITEMS = [
    ("flak", "Flak", "Removes the colorization textures. HUD_ icons stay.",
     r"PrimalEarth\Human\Male\Outfits\Metal\Colorization", "not_hud"),
    ("exo", "Exo", "Removes all the Exo suit textures. The meshes stay.",
     r"PrimalEarth\Human\Male\Outfits\TekGen2\Textures", "not_hud"),
    ("tekarmor", "TEK Armor", "Removes the 10 listed TEK armor colorization textures.",
     r"PrimalEarth\Human\Male\Outfits\Tek\Colorization",
     ("files", [
         "tek_armor_gloves_Colorize_d.uasset", "tek_armor_gloves_Colorize_m.uasset",
         "tek_armor_helmet_Colorize_d.uasset", "tek_armor_helmet_Colorize_m.uasset",
         "tek_armor_pants_Colorize_d.uasset", "tek_armor_pants_Colorize_m.uasset",
         "tek_armor_shirt_Colorize_d.uasset", "tek_armor_shirt_Colorize_m.uasset",
         "tek_armor_shoes_Colorize_d.uasset", "tek_armor_shoes_Colorize_m.uasset",
     ])),
    ("tekshield", "TEK Shield", "Removes the 2 listed TEK Shield colorization textures.",
     r"PrimalEarth\TekTier\TekShield",
     ("files", ["T_TekShield_Colorize_d.uasset", "T_TekShield_Colorize_m.uasset"])),
    ("riotshield", "Riot Shield", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponRiotShieldTransparent",
     ("files", ["T_TransparentRiotShield_Colorization_d.uasset", "T_TransparentRiotShield_Colorization_m.uasset"])),
    ("c4", "C4", "Removes the colorization files. HUD data stays.",
     r"PrimalEarth\WeaponC4\Colorization", "not_hud"),
    ("sniper", "Fabricated Sniper", "Removes the 2 Colorize textures.",
     r"PrimalEarth\WeaponMachinedSniper", "colorize"),
    ("tekbow", "TEK Bow", "Removes 4 textures. The sight textures stay.",
     r"Genesis2\Weapons\TekBow\Textures",
     ("names", ["T_TekBow_Colorized_BC", "T_TekBow_Colorized_Mask",
                "T_TekBow_Layered", "T_TekBow_N"])),
    ("compbow", "Compound Bow", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponCompoundBow\Textures",
     ("files", ["T_CompoundBow_Colorize_d.uasset", "T_CompoundBow_Colorize_m.uasset"])),
    ("crossbow", "Crossbow", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponCrossbow\Textures",
     ("files", ["Crossbow_Colorize_d.uasset", "Crossbow_Colorize_m.uasset"])),
    ("harpoon", "Harpoon Gun", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponHarpoon\Textures",
     ("files", ["harpoon_Colorize_d.uasset", "harpoon_Colorize_m.uasset"])),
    ("rocketlauncher", "Rocket Launcher", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\Test_Henrique\RocketLauncher\Textures",
     ("files", ["T_RocketLauncher_Colorize_d.uasset", "T_RocketLauncher_Colorize_m.uasset"])),
    ("shotgun", "Shotgun", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponMachinedShotgun",
     ("files", ["T_shotgunMachined_Colorize_d.uasset", "T_shotgunMachined_Colorize_m.uasset"])),
    ("metalaxe", "Metal Axe", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponMetalAxe",
     ("files", ["MetalAxe_Colorize_d.uasset", "MetalAxe_Colorize_m.uasset"])),
    ("metalpick", "Metal Pick", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponMetalPick",
     ("files", ["MetalPick_colorize_d.uasset", "MetalPick_colorize_m.uasset"])),
    ("metalsickle", "Metal Sickle", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponMetalSickle",
     ("files", ["HUD_Scythe_Colorize_d.uasset", "HUD_Scythe_Colorize_m.uasset"])),
    ("longneck", "Longneck Rifle", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponOneShotRifle\Textures",
     ("files", ["SSR_colorize_d.uasset", "SSR_colorize_m.uasset"])),
    ("tekrifle", "TEK Rifle", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\WeaponTekRifle\Textures",
     ("files", ["T_TekRifle_Colorize_d.uasset", "T_TekRifle_Colorize_m.uasset"])),
    ("teksword", "TEK Sword", "Removes the 2 listed colorization textures.",
     r"PrimalEarth\TekTier\TekSword",
     ("files", ["T_TekSword_Colorize_d.uasset", "T_TekSword_Colorize_m.uasset"])),
    ("megtek", "Meg Tek Saddle", "Removes the 2 listed saddle colorization textures.",
     r"PrimalEarth\TekTier\Tek_Megalodon_Saddle",
     ("files", ["tek_megalodon_saddle_Colorize_m.uasset", "tek_megalodon_saddle_Colorize_d.uasset"])),
    ("mosatek", "Mosa Tek Saddle", "Removes the 2 listed saddle colorization textures.",
     r"PrimalEarth\TekTier\Tek_Mosasaurus_Saddle",
     ("files", ["T_tek_mosa_saddle_Colorize_d.uasset", "T_tek_mosa_saddle_Colorize_m.uasset"])),
    ("rextek", "Rex Tek Saddle", "Removes the 2 listed saddle colorization textures.",
     r"PrimalEarth\TekTier\tek_rex_saddle",
     ("files", ["tek_rex_saddle_Colorize_d.uasset", "tek_rex_saddle_Colorize_m.uasset"])),
    ("tapetek", "Tape Tek Saddle", "Removes the 2 listed saddle colorization textures.",
     r"PrimalEarth\TekTier\Tek_Tapejara_Saddle",
     ("files", ["T_TapejaraTekSaddle_Colorize_d.uasset", "T_TapejaraTekSaddle_Colorize_m.uasset"])),
    ("heavyturret", "Heavy Turret", "Removes the 3 Heavy Turret textures. Rig and MIC files stay.",
     r"PrimalEarth\WeaponTurret\HeavyTurret",
     ("names", ["T_HeavyTurret_D", "T_HeavyTurret_Layered", "T_HeavyTurret_N"])),
    ("tekturret", "TEK Turret", "Removes the 2 TEK Turret colour textures. Everything else stays.",
     r"PrimalEarth\TekTier\tek_turret",
     ("names", ["tek_turret_Colorize_d", "tek_turret_Colorize_m"])),
    ("inventory", "Inventory UI", "Removes every inventory texture for the custom UI look.",
     r"PrimalEarth\UI\Inventory\Textures", "all"),
    # Potato Graphics / No Water have their own pages under Visuals. A path starting with
    # "Engine\\" is relative to the ARK folder; every other path is under ShooterGame\Content.
    ("potato_a", "Potato Graphics (weight map)", "Removes the weight map placeholder texture.",
     r"Engine\Content\EngineMaterials",
     ("files", ["WeightMapPlaceholderTexture.uasset"])),
    ("potato_b", "Potato Graphics (engine resources)", "Removes the default engine textures.",
     r"Engine\Content\EngineResources",
     ("files", ["DefaultTexture.uasset", "DefaultTextureCube.uasset"])),
    ("nowater", "No Water", "Removes the soft-edge gradient textures that draw fog and water effects.",
     r"PrimalEarth\Effects\Textures\Generic",
     ("files", ["SoftEdgeGradient_Linear.uasset", "SoftEdgeGradient.uasset"])),
    ("flatmaterials", "Flat Materials", "Removes only DefaultDiffuse; restores from backup.",
     r"Engine\Content\EngineMaterials", ("files", ["DefaultDiffuse.uasset"])),
    ("noscope", "No Scope", "Removes the black scope frame from scope and holo sights.",
     r"PrimalEarth\UI",
     ("files", ["T_ScopeHUD.uasset", "T_ScopeHUD_Holo.uasset"])),
]


# Resolve the selected relative game-asset folder inside the ARK installation.
def _glitch_folder(root, rel):
    parts = Path(rel.replace("\\", "/"))
    if rel.casefold().startswith("engine\\"):
        return root / parts
    return root / "ShooterGame" / "Content" / parts


# ...\ARK\Engine\Config\BaseDeviceProfiles.ini -> ...\ARK
def _ark_root_from_ini(ini_path):
    """...\\ARK\\Engine\\Config\\BaseDeviceProfiles.ini -> ...\\ARK"""
    try:
        root = Path(str(ini_path).strip().strip('"')).parents[2]
        return root if (root / "ShooterGame").is_dir() else None
    except (IndexError, OSError):
        return None


# Files that would be removed for one item (empty list if the folder is missing).
def _glitch_targets(root, item):
    """Files that would be removed for one item (empty list if the folder is missing)."""
    _key, _t, _d, rel, rule = item
    folder = _glitch_folder(root, rel)
    if not folder.is_dir():
        return []
    found = []
    walk = os.walk(folder) if rule in ("colorize", "all") else [(str(folder), [], os.listdir(folder))]
    for base, _dirs, files in walk:
        for name in files:
            f = Path(base) / name
            if not f.is_file():
                continue
            stem = f.stem
            low = stem.casefold()
            if rule == "not_hud":
                ok = not low.startswith("hud_")
            elif rule == "colorize":
                ok = "colorize" in low and f.suffix.casefold() in TEXTURE_EXTS
            elif rule == "textures":
                ok = low.startswith("t_") and f.suffix.casefold() in TEXTURE_EXTS
            elif rule == "all":
                ok = True
            elif rule[0] == "files":
                ok = name.casefold() in {n.casefold() for n in rule[1]}
            else:
                ok = low in {n.casefold() for n in rule[1]}
            if ok:
                found.append(f)
    return found


# Return the backup location associated with an asset-change key.
def _backup_paths(key):
    base = TEXTURE_BACKUP_DIR / key
    return base / "files", base / "manifest.json"


# Relative paths recorded in the item's backup manifest (empty if none).
def _glitch_targets_backup(item):
    """Relative paths recorded in the item's backup manifest (empty if none)."""
    _files, manifest = _backup_paths(item[0])
    try:
        return json.loads(manifest.read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError):
        return []


def _noscope_target_paths(root):
    folder = Path(root) / "ShooterGame" / "Content" / "PrimalEarth" / "UI"
    return [folder / name for name in NOSCOPE_RESTORE_FILES]


def _noscope_missing_paths(root):
    return [path for path in _noscope_target_paths(root) if not path.is_file()]


def restore_noscope_assets(root):
    """Restore a normal backup, or recover a scope removed by an older build."""
    item = next(entry for entry in GLITCH_ITEMS if entry[0] == "noscope")
    if glitch_is_applied(root, item):
        return restore_glitch(root, item)
    missing = _noscope_missing_paths(root)
    if not missing:
        return True, "Both scope files are already present."
    try:
        for destination in missing:
            data = _noscope_restore_file_data(destination.name)
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.name + ".nexora.tmp")
            temporary.write_bytes(data)
            if temporary.stat().st_size != len(data):
                temporary.unlink(missing_ok=True)
                return False, f"Couldn't verify the restored copy of {destination.name}."
            temporary.replace(destination)
    except (OSError, RuntimeError) as exc:
        return False, f"Couldn't restore the scope files: {exc}"
    return True, f"Restored {len(missing)} scope file(s). Restart ARK to load the original scope."


# True while the item's files are removed and a backup exists.
def glitch_is_applied(root, item):
    """True while the item's files are removed and a backup exists."""
    _files, manifest = _backup_paths(item[0])
    try:
        rels = json.loads(manifest.read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError):
        return False
    # if the game re-downloaded the originals (Steam verify) the glitch is gone
    return any(not (root / r).exists() for r in rels)


# Apply glitch.
def apply_glitch(root, item):
    """Back the files up, then delete them. Returns (ok, message)."""
    key = item[0]
    _key, _title, _desc, rel_folder, rule = item
    folder = _glitch_folder(root, rel_folder)
    targets = _glitch_targets(root, item)
    if not targets and not (rule == "all" and folder.is_dir()):
        return False, "Nothing to remove: the folder wasn't found or is already empty."
    files_dir, manifest = _backup_paths(key)
    rels = []
    try:
        for f in targets:
            rel = f.relative_to(root)
            dest = files_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)
            if dest.stat().st_size != f.stat().st_size:
                return False, f"Backup of {f.name} failed, so nothing was deleted."
            rels.append(str(rel))
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({"files": rels}), encoding="utf-8")
        if rule == "all":
            # The complete directory is the intended Inventory UI glitch. All
            # files (including nested assets) have been backed up above first.
            shutil.rmtree(folder)
        else:
            for f in targets:
                f.unlink()
    except OSError as exc:
        return False, f"{exc}\n\nClose ARK and try again. Your backup is safe."
    return True, f"Removed {len(targets)} file(s). A backup was saved."


# Restore glitch.
def restore_glitch(root, item):
    """Copy the backed-up files back. Returns (ok, message)."""
    files_dir, manifest = _backup_paths(item[0])
    try:
        rels = json.loads(manifest.read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError):
        return False, "No backup was found for this one."
    try:
        for r in rels:
            src = files_dir / r
            if not src.is_file():
                return False, f"Backup file missing: {Path(r).name}"
            dest = root / r
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        shutil.rmtree(manifest.parent, ignore_errors=True)
    except OSError as exc:
        return False, f"{exc}\n\nClose ARK and try again."
    return True, f"Restored {len(rels)} file(s)."


# ---------------------------------------------------------------------------
# Custom sky (based on the ARK Custom Sky Injector by t1m).
# numpy + Pillow are only needed here, so they are imported lazily.
# ---------------------------------------------------------------------------
# Backup folder for original sky assets, used by the sky restore helper.
SKY_BACKUP_DIR = TEXTURE_BACKUP_DIR / "_sky"


# Filename fragments used to discover supported sky textures.
SKY_NAME_PARTS = ("SimpleSky_0", "SimpleSky_1", "SimpleSky_2", "SE_SimpleSky", "T_EXT_SimpleSky",
                  "T_EXT_Sky_Wastleland_Cloud_Frame", "SimpleSky_Bog", "SimpleSky_Snow",
                  "SimpleSky_Ocean", "SimpleSky_Volcano")


SKY_RAIN_NAMES = ("SimpleSky_Rain.uasset", "SimpleSky_Bog_Rain.uasset", "SimpleSky_Snow_Rain.uasset",
                  "SimpleSky_Ocean_Rain.uasset", "SimpleSky_Volcano_Rain.uasset", "T_EXT_SimpleSky_Rain.uasset")


SKY_MOD_TEXTURE = Path("Mods") / "3371620674" / "Assets" / "Textures" / "blue-sky-with-white-clouds.uasset"


# Check whether the optional image-processing dependencies can be imported.
def sky_deps_ok():
    try:
        import numpy, PIL  # noqa: F401
        return True
    except ImportError:
        return False


# Check whether a filename matches the supported sky-texture patterns.
def _is_sky_file(name, extra=()):
    if not name.endswith(".uasset"):
        return False
    return any(x in name for x in SKY_NAME_PARTS + tuple(extra)) or name in SKY_RAIN_NAMES


# Find sky files.
def find_sky_files(content):
    out = []
    for base, _dirs, files in os.walk(content):
        for f in files:
            if _is_sky_file(f):
                out.append(os.path.join(base, f))
    return out


# Everything restore may touch (a superset of what inject patches).
def all_sky_files(content):
    """Everything restore may touch (a superset of what inject patches)."""
    out = []
    for base, _dirs, files in os.walk(content):
        for f in files:
            if _is_sky_file(f, ("Gen2_Sky_",)):
                out.append(os.path.join(base, f))
    mod = Path(content) / SKY_MOD_TEXTURE
    if mod.exists():
        out.append(str(mod))
    return out


# Calculate where the original copy of a sky texture is stored.
def _sky_backup_path(content, path):
    rel = os.path.relpath(path, content)
    return SKY_BACKUP_DIR / (rel.replace("\\", "_").replace("/", "_") + ".bak")


# Pack RGB channels into the 16-bit RGB565 texture representation.
def _to_rgb565(np, rgb):
    r = np.round(np.clip(rgb[:, 0], 0, 255) * 31.0 / 255).astype(np.uint16)
    g = np.round(np.clip(rgb[:, 1], 0, 255) * 63.0 / 255).astype(np.uint16)
    b = np.round(np.clip(rgb[:, 2], 0, 255) * 31.0 / 255).astype(np.uint16)
    return (r << 11) | (g << 5) | b


# Expand a packed RGB565 color into separate RGB channels.
def _from_rgb565(np, c):
    r = ((c >> 11) & 0x1F).astype(np.float32) * (255.0 / 31)
    g = ((c >> 5) & 0x3F).astype(np.float32) * (255.0 / 63)
    b = (c & 0x1F).astype(np.float32) * (255.0 / 31)
    return np.stack([r, g, b], axis=1)


# Encode image pixels into BC3/DXT5 texture blocks for the game asset.
def encode_bc3(np, Image, img_rgba, target_w, target_h):
    if img_rgba.size != (target_w, target_h):
        img_rgba = img_rgba.resize((target_w, target_h), Image.LANCZOS)
    arr = np.asarray(img_rgba, dtype=np.uint8)
    H, W = arr.shape[:2]
    bh, bw = H // 4, W // 4
    N = bh * bw
    blocks = arr.reshape(bh, 4, bw, 4, 4).transpose(0, 2, 1, 3, 4).reshape(N, 16, 4)
    rgb = blocks[:, :, :3].astype(np.float32)
    alpha = blocks[:, :, 3]
    a_hi = alpha.max(axis=1)
    a_lo = alpha.min(axis=1)
    a_hi_f = a_hi.astype(np.float32)
    a_lo_f = a_lo.astype(np.float32)
    alpha_lut = np.zeros((N, 8), dtype=np.float32)
    alpha_lut[:, 0] = a_hi_f
    alpha_lut[:, 1] = a_lo_f
    for k in range(1, 7):
        alpha_lut[:, k + 1] = a_hi_f * (7 - k) / 7 + a_lo_f * k / 7
    a_diff = np.abs(alpha.astype(np.float32)[:, :, None] - alpha_lut[:, None, :])
    a_idx = a_diff.argmin(axis=2).astype(np.uint64)
    alpha_bits = np.zeros(N, dtype=np.uint64)
    for i in range(16):
        alpha_bits |= (a_idx[:, i] & np.uint64(7)) << np.uint64(i * 3)
    mean = rgb.mean(axis=1, keepdims=True)
    centred = rgb - mean
    cov = np.einsum("npi,npj->nij", centred, centred) / 16.0
    v = np.ones((N, 3), dtype=np.float32)
    for _ in range(16):
        v = np.einsum("nij,nj->ni", cov, v)
        nrm = np.linalg.norm(v, axis=1, keepdims=True)
        v /= np.where(nrm > 1e-8, nrm, 1.0)
    proj = np.einsum("npi,ni->np", centred, v)
    n_idx = np.arange(N)
    ep_max = rgb[n_idx, proj.argmax(axis=1)]
    ep_min = rgb[n_idx, proj.argmin(axis=1)]
    c0 = _to_rgb565(np, ep_max)
    c1 = _to_rgb565(np, ep_min)
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    c1 = np.where((c0 == c1) & (c0 > 0), c0 - 1, c1)
    d0 = _from_rgb565(np, c0)
    d1 = _from_rgb565(np, c1)
    interp = np.stack([d0, d1, (2 * d0 + d1) / 3, (d0 + 2 * d1) / 3], axis=1)
    diffs = rgb[:, :, None, :] - interp[:, None, :, :]
    c_idx = (diffs ** 2).sum(axis=-1).argmin(axis=-1).astype(np.uint32)
    colour_bits = np.zeros(N, dtype=np.uint32)
    for i in range(16):
        colour_bits |= (c_idx[:, i] & np.uint32(3)) << np.uint32(i * 2)
    out = np.zeros((N, 16), dtype=np.uint8)
    out[:, 0] = a_hi
    out[:, 1] = a_lo
    for b in range(6):
        out[:, 2 + b] = (alpha_bits >> np.uint64(b * 8)) & np.uint64(0xFF)
    out[:, 8] = c0 & 0xFF
    out[:, 9] = (c0 >> 8) & 0xFF
    out[:, 10] = c1 & 0xFF
    out[:, 11] = (c1 >> 8) & 0xFF
    for b in range(4):
        out[:, 12 + b] = (colour_bits >> np.uint32(b * 8)) & np.uint32(0xFF)
    return out.tobytes()


# Resize and arrange the source image for the selected sky-texture dimensions.
def prepare_sky_image(Image, img, target_w, target_h, repeat):
    if repeat > 1:
        tw, th = target_w // repeat, target_h // repeat
        tile = img.resize((tw, th), Image.LANCZOS)
        canvas = Image.new("RGBA", (target_w, target_h))
        for ty in range(repeat):
            for tx in range(repeat):
                canvas.paste(tile, (tx * tw, ty * th))
        return canvas
    if img.size != (target_w, target_h):
        return img.resize((target_w, target_h), Image.LANCZOS)
    return img


# Read the DXT5 texture dimensions from the supported binary asset layout.
def _sky_dxt5_dims(raw):
    last, pos = -1, 0
    while True:
        o = raw.find(b"PF_DXT5", pos)
        if o < 0:
            break
        last, pos = o, o + 1
    if last < 0:
        return None, None
    chunk = raw[max(0, last - 120):last]
    valid = {64, 128, 256, 512, 1024, 2048, 4096, 8192}
    for j in range(len(chunk) - 8, -1, -4):
        w, h = struct.unpack_from("<ii", chunk, j)
        if w in valid and h in valid:
            return w, h
    return None, None


# Locate the supported uncompressed BGRA8 texture metadata and pixel data.
def _sky_bgra8_info(raw):
    fmt = b"PF_B8G8R8A8\x00"
    o = raw.rfind(fmt)
    if o < 0x200:
        return None, None, None, None
    end = o + len(fmt)
    if end + 32 > len(raw):
        return None, None, None, None
    data_size = struct.unpack_from("<i", raw, end + 16)[0]
    data_off = struct.unpack_from("<q", raw, end + 24)[0]
    w = struct.unpack_from("<i", raw, o - 16)[0]
    h = struct.unpack_from("<i", raw, o - 12)[0]
    if not (w > 0 and h > 0 and w * h * 4 == data_size):
        side = round(math.sqrt(max(data_size, 0) / 4))
        if side > 0 and side * side * 4 == data_size:
            w = h = side
        else:
            return None, None, None, None
    if data_size <= 0:
        return None, None, None, None
    if data_off == 0:
        total, mw, mh = 0, w, h
        while True:
            total += mw * mh * 4
            if mw == 1 and mh == 1:
                break
            mw, mh = max(1, mw // 2), max(1, mh // 2)
        data_off = len(raw) - total
    if not (0 < data_off < len(raw)):
        return None, None, None, None
    return w, h, data_off, data_size


# custom loading screen: Movies; delegates to Path, is_dir, ValueError.
def _loading_movies(content):
    movies = Path(content) / 'Movies'
    if not movies.is_dir():
        raise ValueError('ARK Movies folder was not found. Select your ARK installation first.')
    return movies


# custom loading screen: Return files for the caller.
def _loading_files(movies):
    return sorted((p for p in Path(movies).iterdir() if p.is_file()
                   and p.stem.casefold() == 'loadingscreen'
                   and p.suffix.lower() in MEDIA_VIDEO_EXTENSIONS), key=lambda p: p.name)


# custom loading screen: Digest: refresh the displayed controls; read its input data.
def _loading_digest(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


# custom loading screen: Read manifest.
def _loading_read_manifest(backup):
    data = json.loads((backup / 'manifest.json').read_text(encoding='utf-8'))
    if data.get('version') != 1 or not isinstance(data.get('originals'), list):
        raise ValueError('The loading-screen backup manifest is invalid.')
    names = set()
    for item in data['originals']:
        name = item['name']
        if (not isinstance(name, str) or Path(name).name != name or '/' in name or '\\' in name
                or Path(name).stem.casefold() != 'loadingscreen'
                or Path(name).suffix.lower() not in MEDIA_VIDEO_EXTENSIONS
                or name.casefold() in names):
            raise ValueError('The loading-screen backup contains an invalid filename.')
        names.add(name.casefold())
        if _loading_digest(backup / name) != item['sha256']:
            raise ValueError(f'Loading-screen backup is missing or damaged: {name}')
    return data


def _loading_backup_path(movies, migrate=False):
    """Retain legacy recovery until a verified local copy is available."""
    backup = _local_recovery_path('02', movies)
    legacy = Path(movies) / '.nexora-loading-backup'
    if backup.exists() or not legacy.exists():
        return backup
    if not migrate:
        return legacy
    _loading_read_manifest(legacy)
    backup.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.recovery-', dir=backup.parent) as folder:
        staged = Path(folder) / 'originals'
        shutil.copytree(legacy, staged)
        _loading_read_manifest(staged)
        staged.rename(backup)
    # Public Nexora may still use the previous copy. Do not delete it here.
    return backup


# Stage all files before touching Movies, and roll back on write failure.
def _loading_replace_files(movies, replacements):
    """Stage all files before touching Movies, and roll back on write failure."""
    current = _loading_files(movies)
    with tempfile.TemporaryDirectory(prefix='.nexora-loading-', dir=movies) as temp:
        temp = Path(temp)
        old, new = temp / 'old', temp / 'new'
        old.mkdir(); new.mkdir()
        for path in current:
            shutil.copy2(path, old / path.name)
        for name, source in replacements:
            shutil.copy2(source, new / name)
        try:
            for path in current:
                path.unlink()
            for path in new.iterdir():
                destination = movies / path.name
                os.replace(path, destination)
                _loading_inherit_permissions(destination)
        except Exception as exc:
            try:
                for path in _loading_files(movies):
                    path.unlink()
                for path in old.iterdir():
                    shutil.copy2(path, movies / path.name)
            except Exception as rollback_error:
                raise RuntimeError(f'{exc}\nRollback failed: {rollback_error}. Original recovery copies have been retained.') from exc
            raise


def _loading_inherit_permissions(path):
    """Use the normal Movies-folder access rules for a newly installed video."""
    if os.name != 'nt':
        return
    result = subprocess.run(['icacls', str(path), '/reset'], capture_output=True,
                            text=True, creationflags=0x08000000)
    if result.returncode:
        raise RuntimeError('Could not set normal permissions on the loading video: ' + result.stderr.strip())


# Apply custom loading.
def apply_custom_loading(content, source):
    source = Path(source)
    if source.suffix.lower() != '.wmv':
        raise ValueError('Choose a WMV file, or convert your video first.')
    with source.open('rb') as handle:
        if handle.read(16) != ASF_HEADER:
            raise ValueError('This file is not a WMV/ASF video. Convert it with Media Converter first.')
    movies = _loading_movies(content)
    backup = _loading_backup_path(movies, migrate=True)
    if backup.exists():
        _loading_read_manifest(backup)
    else:
        backup.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.recovery-', dir=backup.parent) as folder:
            stage = Path(folder) / 'originals'
            stage.mkdir()
            originals = []
            for path in _loading_files(movies):
                copied = stage / path.name
                shutil.copy2(path, copied)
                originals.append({'name': path.name, 'sha256': _loading_digest(copied)})
            (stage / 'manifest.json').write_text(json.dumps({'version': 1, 'originals': originals}, indent=2), encoding='utf-8')
            stage.rename(backup)
    _loading_replace_files(movies, [('LoadingScreen.wmv', source)])
    return 'Custom loading screen applied. Restart ARK to see it. Originals are backed up.'


# Restore custom loading.
def restore_custom_loading(content):
    movies = _loading_movies(content)
    backup = _loading_backup_path(movies, migrate=True)
    data = _loading_read_manifest(backup)
    _loading_replace_files(movies, [(item['name'], backup / item['name']) for item in data['originals']])
    return 'Original loading screens restored. Restart ARK to see the change.'


# Repair normal access rules on the current loading screen.
def repair_loading_permissions(content):
    movies = _loading_movies(content)
    files = _loading_files(movies)
    if not files:
        raise RuntimeError('No loading-screen video was found in the ARK Movies folder.')
    for path in files:
        _loading_inherit_permissions(path)
    return 'Loading-screen permissions repaired. Start ARK and test it.'


# Apply custom sky.
def apply_custom_sky(content, image_path, flip, repeat, progress, gamma=1.0):
    """Patch every sky texture with the chosen image. Returns (ok, message)."""
    import numpy as np
    from PIL import Image
    content = str(content)
    from PIL import ImageOps
    with Image.open(image_path) as original:
        img = media_gamma_image(ImageOps.exif_transpose(original), gamma)
    if flip:
        img = img.transpose(Image.FLIP_TOP_BOTTOM)
    SKY_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    progress("Searching for sky textures...")
    files = sorted(find_sky_files(content))
    mod = Path(content) / SKY_MOD_TEXTURE
    if mod.exists():
        files.append(str(mod))
    if not files:
        return False, "No sky textures were found in this ARK install."
    cache, patched = {}, 0
    for i, path in enumerate(files, 1):
        progress(f"Patching {i}/{len(files)}: {os.path.basename(path)}")
        with open(path, "rb") as fh:
            raw = bytearray(fh.read())
        is_mod = path == str(mod)
        if is_mod:
            w, h, data_off, data_size = _sky_bgra8_info(bytes(raw))
            if w is None:
                continue
        else:
            w, h = _sky_dxt5_dims(bytes(raw))
            if w is None:
                continue
            data_size = w * h
            data_off = len(raw) - data_size - 4
            if data_off < 100:
                continue
        bak = _sky_backup_path(content, path)
        if not bak.exists():
            shutil.copy2(path, bak)        # only the first time, so the real original is kept
        if is_mod:
            arr = np.asarray(prepare_sky_image(Image, img, w, h, repeat), dtype=np.uint8)
            raw[data_off:data_off + data_size] = arr[:, :, [2, 1, 0, 3]].tobytes()
        else:
            if (w, h) not in cache:
                progress(f"Encoding {w}x{h} sky...")
                cache[(w, h)] = encode_bc3(np, Image, prepare_sky_image(Image, img, w, h, repeat), w, h)
            raw[data_off:data_off + data_size] = cache[(w, h)]
        with open(path, "wb") as fh:
            fh.write(raw)
        patched += 1
    if not patched:
        return False, "Found sky files but none could be patched."
    return True, f"Patched {patched} sky texture(s). Restart ARK to see your sky."


# Restore custom sky.
def restore_custom_sky(content):
    """Put the original sky textures back from the backups. Returns (ok, message)."""
    content = str(content)
    restored = 0
    for path in all_sky_files(content):
        bak = _sky_backup_path(content, path)
        if bak.exists():
            shutil.copy2(bak, path)
            restored += 1
    if not restored:
        return False, ("No sky backups were found, so the sky was never injected from this tool. "
                       "Use Steam > ARK > Properties > Local Files > Verify integrity to restore originals.")
    return True, f"Restored {restored} sky texture(s). Restart ARK."


# Custom Inventory texture/material support, integrated into Custom Sky.
INVENTORY_BG_BACKUP_DIR = TEXTURE_BACKUP_DIR / "_inventory_background"


# Game texture/material targets used for inventory background customization.
INVENTORY_BG_TARGETS = {
    "main": Path("PrimalEarth/UI/Inventory/Textures/FullBgAnim/Big_Background.uasset"),
    "hex": Path("PrimalEarth/UI/Inventory/Textures/FullBgAnim/T_UI_HexPack.uasset"),
    "scan": Path("PrimalEarth/UI/Inventory/Textures/PanelBgAnim/photoshop_scanlines_texture_overlay_by_sinner_pwa-d6uu408.uasset"),
    "material": Path("PrimalEarth/UI/PanelBackgroundAnimation.uasset"),
}


# inventory background: Return path for the caller.
def _inventory_bg_path(content, key):
    return Path(content) / INVENTORY_BG_TARGETS[key]


# inventory background: Backup; delegates to hexdigest, sha1, encode.
def _inventory_bg_backup(content, key):
    install_id = hashlib.sha1(str(Path(content).resolve()).casefold().encode("utf-8")).hexdigest()[:12]
    return INVENTORY_BG_BACKUP_DIR / install_id / f"{key}.uasset.bak"


# inventory background: Ensure backup; delegates to is_file, FileNotFoundError, _inventory_bg_backup.
def _inventory_bg_ensure_backup(content, path, key):
    if not path.is_file():
        raise FileNotFoundError(f"ARK inventory asset not found: {path}")
    backup = _inventory_bg_backup(content, key)
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        shutil.copy2(path, backup)
    return backup


# inventory background: Dims; delegates to find, unpack_from.
def _inventory_bg_dims(raw):
    last, pos = -1, 0
    while True:
        marker = raw.find(b"PF_DXT5", pos)
        if marker < 0:
            break
        last, pos = marker, marker + 1
    if last < 0:
        return None, None
    chunk = raw[max(0, last - 120):last]
    valid = {2 ** i for i in range(4, 14)}
    for offset in range(len(chunk) - 8, -1, -4):
        width, height = struct.unpack_from("<ii", chunk, offset)
        if width in valid and height in valid:
            return width, height
    return None, None


# inventory background: Mips; delegates to append.
def _inventory_bg_mips(width, height):
    levels = []
    while True:
        size = max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * 16
        levels.append((width, height, size))
        if width == 1 and height == 1:
            return levels
        width, height = max(1, width // 2), max(1, height // 2)


# Validate the cooked mip offsets before touching inventory texture data.
def _inventory_bg_locate_mips(raw, width, height):
    """Validate the cooked mip offsets before touching inventory texture data."""
    marker = raw.rfind(b"PF_DXT5\x00")
    if marker < 0:
        raise RuntimeError("No DXT5 pixel format marker found; refusing to patch this texture.")
    levels = _inventory_bg_mips(width, height)
    mw, mh, size = levels[0]
    header = struct.pack("<iii", 64, size, size)
    index = raw.find(header, marker + 8, marker + 8 + 512)
    if index < 0:
        raise RuntimeError("Unsupported inventory texture layout; refusing to patch it.")
    offset = struct.unpack_from("<q", raw, index + 12)[0]
    data_at = index + 20
    if offset != data_at or data_at + size + 8 > len(raw):
        raise RuntimeError("Inventory texture data offset did not validate; refusing to patch it.")
    if struct.unpack_from("<2i", raw, data_at + size) != (mw, mh):
        raise RuntimeError("Inventory mip dimensions did not validate; refusing to patch it.")
    mips = [(mw, mh, data_at, size)]
    pos = data_at + size + 8
    for mw, mh, size in levels[1:]:
        if pos + 24 + size + 8 > len(raw):
            break
        flags, count, on_disk = struct.unpack_from("<3i", raw, pos + 4)
        offset = struct.unpack_from("<q", raw, pos + 16)[0]
        if not (flags == 64 and count == size and on_disk == size and offset == pos + 24):
            break
        data_at = pos + 24
        if struct.unpack_from("<2i", raw, data_at + size) != (mw, mh):
            break
        mips.append((mw, mh, data_at, size))
        pos = data_at + size + 8
    return mips


# Write the inventory background state.
def _inventory_bg_write(path, raw):
    temp = Path(str(path) + ".arktool.tmp")
    temp.write_bytes(raw)
    temp.replace(path)


# inventory background: Patch texture: read its input data.
def _inventory_bg_patch_texture(content, image, key, np, Image, progress):
    path = _inventory_bg_path(content, key)
    raw = bytearray(path.read_bytes())
    width, height = _inventory_bg_dims(raw)
    if width is None:
        raise RuntimeError(f"Couldn't read dimensions from {path.name}.")
    mips = _inventory_bg_locate_mips(bytes(raw), width, height)
    _inventory_bg_ensure_backup(content, path, key)
    for mw, mh, offset, size in mips:
        bw, bh = max(1, (mw + 3) // 4), max(1, (mh + 3) // 4)
        block_image = image.resize((bw * 4, bh * 4), Image.LANCZOS)
        pixels = encode_bc3(np, Image, block_image, bw * 4, bh * 4)
        if len(pixels) != size:
            raise RuntimeError(f"Encoded size mismatch for {path.name}; refusing to write it.")
        raw[offset:offset + size] = pixels
    _inventory_bg_write(path, raw)
    progress(f"Updated {path.name} ({width}×{height}, {len(mips)} mip levels).")


# inventory background: Blank texture: read its input data.
def _inventory_bg_blank_texture(content, key, progress):
    path = _inventory_bg_path(content, key)
    raw = bytearray(path.read_bytes())
    width, height = _inventory_bg_dims(raw)
    if width is None:
        raise RuntimeError(f"Couldn't read dimensions from {path.name}.")
    mips = _inventory_bg_locate_mips(bytes(raw), width, height)
    _inventory_bg_ensure_backup(content, path, key)
    for _mw, _mh, offset, size in mips:
        raw[offset:offset + size] = bytes(size)
    _inventory_bg_write(path, raw)
    progress(f"Hidden: {path.name}.")


# inventory background: Names; delegates to unpack_from, endswith, all.
def _inventory_bg_names(raw):
    best = []
    for start in range(max(0, min(2048, len(raw) - 3))):
        count = struct.unpack_from("<i", raw, start)[0]
        if not (2 <= count <= 200):
            continue
        names, pos = [], start
        while pos + 4 < len(raw):
            length = struct.unpack_from("<i", raw, pos)[0]
            if not (1 <= length <= 200):
                break
            value = raw[pos + 4:pos + 4 + length]
            if len(value) != length or not value.endswith(b"\x00"):
                break
            body = value[:-1]
            if body and not all(32 <= byte < 127 for byte in body):
                break
            names.append(body.decode("ascii", errors="ignore"))
            pos += 4 + length
        if len(names) > len(best):
            best = names
    return best


# inventory background: Scalar sites; delegates to pack, index, find.
def _inventory_bg_scalar_sites(raw, names, parameter):
    if parameter not in names:
        return []
    pattern = struct.pack("<ii", names.index(parameter), 0)
    sites, pos = [], 0
    while True:
        found = raw.find(pattern, pos)
        if found < 0:
            return sites
        if found + 12 <= len(raw):
            value = struct.unpack_from("<f", raw, found + 8)[0]
            if 0.01 <= value <= 1.0:
                sites.append((found + 8, value))
        pos = found + 1


# inventory background: Patch opacity: read its input data.
def _inventory_bg_patch_opacity(content, factor, progress):
    path = _inventory_bg_path(content, "material")
    backup = _inventory_bg_ensure_backup(content, path, "material")
    raw = bytearray(backup.read_bytes())
    names = _inventory_bg_names(bytes(raw))
    sites_by_parameter = {}
    for parameter in ("MaxOpacity", "MinOpacity"):
        sites = _inventory_bg_scalar_sites(bytes(raw), names, parameter)
        if not sites:
            raise RuntimeError(f"Couldn't locate {parameter} in {path.name}; it was left unchanged.")
        sites_by_parameter[parameter] = sites
    for parameter, sites in sites_by_parameter.items():
        for offset, original in sites:
            struct.pack_into("<f", raw, offset, max(0.0, min(1.0, original * factor)))
        progress(f"Set {parameter}: {sites[0][1] * factor:.2f} of its original value.")
    _inventory_bg_write(path, raw)


# Apply inventory background.
def apply_inventory_background(content, mode, image_path, opacity, hide_hex, hide_scan, progress):
    import numpy as np
    from PIL import Image
    content = Path(content)
    for key in ("main", "material"):
        path = _inventory_bg_path(content, key)
        if not path.is_file():
            raise FileNotFoundError(f"Required inventory asset is missing: {path}")
    if mode == "image":
        image = Image.open(image_path).convert("RGBA")
        _inventory_bg_patch_texture(content, image, "main", np, Image, progress)
    else:
        backup = _inventory_bg_backup(content, "main")
        if backup.is_file():
            shutil.copy2(backup, _inventory_bg_path(content, "main"))
            progress("Restored the original background texture.")
    _inventory_bg_patch_opacity(content, max(0.0, min(1.0, opacity / 100.0)), progress)
    for key, hide in (("hex", hide_hex), ("scan", hide_scan)):
        path = _inventory_bg_path(content, key)
        if not path.is_file():
            continue
        backup = _inventory_bg_backup(content, key)
        if hide:
            _inventory_bg_blank_texture(content, key, progress)
        elif backup.is_file():
            shutil.copy2(backup, _inventory_bg_path(content, key))
            progress(f"Restored {key} overlay.")
    return "Applied inventory background settings. Restart ARK and open your inventory."


# Restore inventory background.
def restore_inventory_background(content):
    restored = 0
    for key in INVENTORY_BG_TARGETS:
        path, backup = _inventory_bg_path(content, key), _inventory_bg_backup(content, key)
        if backup.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup, path)
            restored += 1
    if not restored:
        return False, "No inventory background backups were found."
    return True, f"Restored {restored} original inventory asset(s). Restart ARK to see the change."


# ---------------------------------------------------------------------------
# Custom font (Chinese + Russian characters readable in-game, UI stays English).
# English localization files are copied over the zh-Hans-CN ones.
# ---------------------------------------------------------------------------
# ARK culture option required by the bundled font/localization approach.
FONT_LAUNCH_OPTION = "-culture=zh-Hans-CN"


FONT_FILES = ("ShooterGame.archive", "ShooterGame.locres")


FONT_BACKUP_DIR = TEXTURE_BACKUP_DIR / "_font"


# Item-name presets from the supplied ARK name-editor script, kept embedded so
# Custom Names works as part of Nexora without a separate Python/PyQt5 tool.
# Compressed embedded item-name presets, decoded when this section loads.
CUSTOM_NAMES_DEFAULTS = zlib.decompress(base64.b64decode(
    "eNqFWMuW4jgS3c9XaFm9qDoz58yqd7bBBhIyKUxWVvVO2EqsQbY8spQ01af/vSMk85BsqFWm44YUUjxuhIiiKCKrL5Mv+ZfVl39FURyRLTuQpGKdbjkrGMpikrKSKaq5bMj0T/nZhxO7JKOm0YLpDkWTcEUm5Aez0NRqL9l+z5u9laShsrgBM6seS+k2ngW6V2RuFWdM1Ezj9yLUvEBJRFJBvTMkMdlwqT1R4rTOBpKJU7l8Tx1+e+8kdTqeLHN6ns+SmVP0hXOneT3owmldBU/2knnFmSjxe+kUroIVWTFNxVUyiUiiTrKV5e/kr3//Tf76z98ojclrQ7uO1TvBSlhzQGFCpnWrT+cFKJr0+82oLip7hskUcNl1O3nEr5S8VbzF/zJQUq0Eby/h+qCtUDojeXvaC7CFX3Nwn6D434KsqaJFZTReffLUh9nuubQfG/4uLLZylz5KZY/0bD/XFe0YWfNOS4HSF5LSneIF1XCfvOEtU9cd1iSRdStNU55NfCVrU7efo8KmR15JvTcNAhuMAXi7UvLobpBDlChvOmoXbsmKN5AiZKK4sJZfXfor1tCSeXf/Bp4yHI654l3H3VHeyEYWB6Y9xe8k+S/ZsFpqRiZMy4ZqaYEfZCZrtPbaQC4f4XIK7dud/rB2t0ywViptN5pCsKmmrRGabI1SNmDTmMRUCPAUvQpTqHpWgrsEiRXDm6UxZD9khCJRo3kpbVzSBHxDS3kkuWaQmjl18UonjiZooxlDv6VTuNBPqkwH3pLH0h4nhcpWnJIErJ7wG0pBosmk4oKjYEamTWmUxO3tIeawp+AMQiINZlW6AEGhYdtYSV2h5InEDE65oNbEEi6nodbIlipNlT0cFIHpIICyvlzuGQwxtT9dBC8kNnvwecuEgFuAKIvIM8RlreT/GKSFDVcWQ2Bp2wqMwUxKLJMMfMLrFkz2aUOiupYInIslUspmWTYlUflBm+KakrERwgYgS8lUsJo505mXdZcNZ31q0Q8OZdmnGALz25xDweKcVnB8vBJYvEGfML8gi9Xefi5dRp9rMVuhM4l8h3KCKgfJzHUB8I7AipKKfOq0MhAH9RvCsTPPGuTXAZqQbxQz0Je6jEmlKtg7clMAu7bg8jOAUiBA+nEikdFyXCN7gDkfbhVtupprLCAfn/fnAnJwvcKHF31M7yo89ftz2uwhJ+7qLfuNfq3p+G4iDXAz/JHqXUFuBErP/Xa/UHshGZjTtyw+pra2Jt+AJgLga79yBNo4CmDcFoeP5f2ycXTrGBz4k4bReO0XjoLfgGMghe+d9a2H7574u3Msb2RHjYIuDaRDT4HSj7NjH6v9ASxUIWNX/fQzojSPrkrjCq6Qck256gIoOXfyMfDMNIng71C2gup3qepAadorvRSMNveUUijWwpjadkigUGSkQCUbU1lBo4dmH7h47qotZcB5JDctdqZAY34uqAc6i7676CMVhwB7Ol99FF3+ItPnq0sZ0raUIXfNn716uaP0coEZu+dXV1FLWpYh48zPNTUKbnowhgLYSaoCnpznLmNY0w2O5coqF4y1WHNrGa59PTeumAXQIrp2Kjs1XRrVDuzsMOC52cEKyGLyScGcIA0QOSwtKqCwhsI014XQfs+wcxXXbuzB9Q4asuJdIK1lw2EnuH+wHZKmypjwpf83YP+eia5gancXNeoeFHNoJvJPaJGeVNACaItRJQK5YTgzw4Al+E/s9bQdKmTMt9GPNaFuYmcCG7+BR7GDF5KKgRBID6cgpk4BxHVwh0TQQEfCZNl0OC/QLkT2jIoeiS2derBSpsVp+1mWJgjWFXyTmIa3kKLvCPTTD5mYTgcK1pOebMKoro5YZTOpmgBSdZBEsHWhFeRRESTXzdQVLhg/yxl4UUEyRov4shNMyMq/Y8p3WNi3EmiD/tapontc7iY1mHjDBElNs8c+Fjowg1cTJWNegjhJsOMf1fEZjMzguob5wc+kgOCTZwOl6p9u/EiZAc4/lsHdZrxkgWBfka8GqgGm1rUEIvFDNjM1NKQZ9DVP/GRf677qkrGiIrEIneBIciiZN3vp32RlNN0HrOFkvqWXXcdL8JUv5P7CF7WnkFZ4qVMduGHNhG95VAn+Z+oD6zunob7iNTa2kcj2Uz0NcmgDDx54Odg3w0A+ymwbehwa3kAOPuIvxMNUyGlTBgJ/UV5A8yTDON3Kh9HKK7gmOdeGD3F8jDj+7UaQgCxBePAFMLscRtI3h/d2sNSId+MrbSscKDzRawMOw9l7jFEG4JAkBoX9ZsepQCBOZFPBKDokvkgIO6DatzE+5z5pxXfwPkeoBYqIaQeO6WAcoziCB2hCVSO1Wx/h+BLifRpuqZDDvZ/AlzggwwQKGRWiULVlx4tKVyc4nDA7S4eB0ooBvckSNk9HDr+Cu9nxeytxfA7hDW3x4TlqfcMoPrWfsMhiqnYDha3ppGZGV9A3pic2xE/wWuyn/3Hz3z/DM66wr98WevjBYHO86kBDbjSMPt3Qe0rzd+j8+NqGzg0OHMcyJY++3RtQV9DvldHsAZ4I9uE7PVSAGnsEm8b+zHVfY8JaXXUPFWBglKeHp5iwDy7N410+IOEfboJvqwNMvQ+VZqbRDxXmdW2aRy5dSpwO7sIr2nX849EGa5wf78Pul7ZHvsgPJyGRRu5rQMkeHl4zx8noUVy/SX5r4cIieUEFC4ELAw2KvB8B8bcbdeu2e7yScsUGQphodnTfkZ3o30pXhEMnlvpsP7TSTzZwWd7aH7jPXBPW8xJmFW0zPbRt10C3p+engI+M7vYMD04BFE2+sUbecupa8g71Axu3VLWumJI19qJM2OYaaj1QkJBYE0UPMA3gpOx5KsdHQ2eKCl8bB+8iOTgPf+mH4yrNdoreYm3/A4h9pPBbftuCAf4TmxLyb+chJ3gkScGk/bX0c8DPW64haPCsHfjnlpK3SJ6Fl2s3jDxoVz+MtigASxiZb47zD1iBOL4="
)).decode("utf-8")


CUSTOM_NAMES_LAUNCH_OPTION = "-culture=cl"


CUSTOM_NAMES_BACKUP_DIR = TEXTURE_BACKUP_DIR / "_custom_names"


# Local editable item-name list used by the custom-name editor.
CUSTOM_NAMES_LIST_PATH = CACHE_ROOT / "custom_language.txt"


CUSTOM_NAMES_TRACKED_FILES = ("ShooterGame.locres", "ShooterGame.archive")


# localization/item names: Read string.
def _cn_read_string(data, offset):
    length, = struct.unpack_from("<i", data, offset)
    offset += 4
    if length == 0:
        return "", offset
    if length < 0:
        end = offset - 2 * length - 2
        return data[offset:end].decode("utf-16-le"), end + 2
    end = offset + length - 1
    return data[offset:end].decode("latin-1"), end + 1


# localization/item names: Write string.
def _cn_write_string(value):
    if not value:
        return struct.pack("<i", 0)
    encoded = value.encode("utf-16-le")
    return struct.pack("<i", -(len(encoded) // 2 + 1)) + encoded + b"\0\0"


# Decode the supported ARK localization file into its namespaces and strings.
def _cn_parse_locres(data):
    offset = 0
    namespace_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    output = []
    for _ in range(namespace_count):
        namespace, offset = _cn_read_string(data, offset)
        entry_count, = struct.unpack_from("<I", data, offset)
        offset += 4
        entries = []
        for _ in range(entry_count):
            key, offset = _cn_read_string(data, offset)
            source_hash, = struct.unpack_from("<I", data, offset)
            offset += 4
            value, offset = _cn_read_string(data, offset)
            entries.append([key, source_hash, value])
        output.append([namespace, entries])
    return output


# Encode the edited localization namespaces back into the supported binary format.
def _cn_build_locres(namespaces):
    chunks = [struct.pack("<I", len(namespaces))]
    for namespace, entries in namespaces:
        chunks.extend((_cn_write_string(namespace), struct.pack("<I", len(entries))))
        for key, source_hash, value in entries:
            chunks.extend((_cn_write_string(key), struct.pack("<I", source_hash), _cn_write_string(value)))
    return b"".join(chunks)


# localization/item names: Parse list.
def _cn_parse_list(text):
    output = []
    for line in text.splitlines():
        if line.startswith("These empty"):
            break
        if not line.strip() or line.strip().endswith(":"):
            continue
        # These trailing labels categorize list entries; they are not game text.
        line = re.sub(r"\s+\((?:structur|ressource|tribute)\)\s*$", "", line, flags=re.IGNORECASE)
        # These INX Flak variants are absent from the installed ARK localization.
        if re.match(r"^[A-Z]{4}\s+INX Flak (?:Leggings|Boots|Gauntlets|Chestpiece|Helmet)$", line, re.IGNORECASE):
            continue
        if line and line not in output:
            output.append(line)
    return output


# localization/item names: Make items; delegates to match, append, group.
def _cn_make_items(lines):
    items = []
    for line in lines:
        match = re.match(r"^([A-Z]{4}) (.*)$", line)
        items.append({"orig": line, "code": match.group(1) if match else "",
                      "name": match.group(2) if match else line,
                      "found": 0, "err": "", "changed": False})
    return items


# localization/item names: Load items.
def _cn_load_items(saved_text=None):
    """Load saved display names while preserving canonical game-name lookup keys."""
    items = _cn_make_items(_cn_parse_list(CUSTOM_NAMES_DEFAULTS))
    if not saved_text:
        return items
    saved = _cn_make_items(_cn_parse_list(saved_text))
    if len(saved) == len(items):
        # Nexora writes this list in a stable order, so merge edits by row.
        # Keep each default orig value as the key used to find the game entry.
        for item, saved_item in zip(items, saved):
            item["code"] = saved_item["code"]
            if saved_item["name"].strip():
                item["name"] = saved_item["name"]
            else:
                item["name"] = item["name"] or item["orig"]
        return items
    # Older or externally edited lists may differ in length; preserve edits
    # for rows whose four-letter shorthand still identifies a default entry.
    by_code = {}
    for item in items:
        if item["code"]:
            by_code.setdefault(item["code"].casefold(), []).append(item)
    used = set()
    extras = []
    for saved_item in saved:
        matches = by_code.get(saved_item["code"].casefold(), []) if saved_item["code"] else []
        target = next((candidate for candidate in matches if id(candidate) not in used), None)
        if target is None:
            extras.append(saved_item)
            continue
        used.add(id(target))
        target["code"] = saved_item["code"]
        if saved_item["name"].strip():
            target["name"] = saved_item["name"]
        else:
            target["name"] = target["name"] or target["orig"]
    return items + extras


# localization/item names: Return full for the caller.
def _cn_full(item):
    return (item["code"] + " " if item["code"] else "") + item["name"]


# localization/item names: Index; delegates to strip, match, group.
def _cn_index(locres, items):
    taken = {}
    if locres is None:
        return taken
    for item in items:
        item["found"] = 0
    own = {item["orig"].strip() for item in items}
    by_original = {item["orig"].strip(): item for item in items}
    all_values = [(namespace, value) for namespace, entries in locres for key, source_hash, value in entries]
    for namespace, value in all_values:
        normalized = value.strip()
        if normalized in by_original:
            by_original[normalized]["found"] += 1
    for item in items:
        if item["found"] or not item["name"]:
            continue
        original = item["orig"].strip()
        original_match = re.match(r"^(?:[A-Za-z]{4} )?(.*)$", original)
        lookup_name = original_match.group(1) if original_match else original
        pattern = re.compile(r"^(?:([A-Za-z]{4}) )?" + re.escape(lookup_name) + r"$")
        hits = {}
        for namespace, value in all_values:
            normalized = value.strip()
            match = pattern.match(normalized)
            if normalized not in own and match:
                hits.setdefault(normalized, (value, match))
        if len(hits) == 1:
            normalized, (value, match) = next(iter(hits.items()))
            item["orig"] = value
            item["code"] = match.group(1) or ""
            own.add(normalized)
            by_original[normalized] = item
            item["found"] = sum(1 for namespace, candidate in all_values
                                if candidate.strip() == normalized)
    for namespace, value in all_values:
        normalized = value.strip()
        if namespace == "Content" and normalized not in own:
            lowered = normalized.lower()
            taken[lowered] = taken.get(lowered, 0) + 1
    return taken


# localization/item names: Load applied names.
def _cn_load_applied_names(english_locres, custom_locres, items):
    """Read existing custom names from cl, matching entries by namespace and key."""
    if english_locres is None or custom_locres is None:
        return 0
    custom_values = {}
    for namespace, entries in custom_locres:
        for key, _source_hash, value in entries:
            custom_values.setdefault((namespace, key), []).append(value)
    loaded = 0
    for item in items:
        original = item["orig"].strip()
        candidates = set()
        for namespace, entries in english_locres:
            for key, _source_hash, value in entries:
                if value.strip() == original:
                    candidates.update(v for v in custom_values.get((namespace, key), [])
                                      if v.strip() != original)
        candidates = {value.strip() for value in candidates if value.strip()}
        if len(candidates) != 1:
            continue
        parsed = _cn_make_items([next(iter(candidates))])[0]
        item["code"] = parsed["code"]
        item["name"] = parsed["name"]
        loaded += 1
    return loaded


# localization/item names: Validate; delegates to lower, strip, _cn_full.
def _cn_validate(items, taken):
    counts = {}
    for item in items:
        lowered = _cn_full(item).strip().lower()
        counts[lowered] = counts.get(lowered, 0) + 1
    for item in items:
        full_name = _cn_full(item).strip()
        lowered = full_name.lower()
        item["changed"] = _cn_full(item) != item["orig"]
        item["err"] = ""
        if not full_name:
            item["err"] = "Empty name"
        elif counts[lowered] > 1:
            item["err"] = "Name is duplicated in this list"
        elif lowered in taken and item["changed"]:
            item["err"] = "Name is already used elsewhere in the game"


# Replace selected localized item names in the parsed localization data.
def _cn_apply_changes(locres, items):
    replacements = {item["orig"].strip(): _cn_full(item) for item in items
                    if item["changed"] and item["found"]}
    changed_entries = 0
    for namespace, entries in locres:
        for entry in entries:
            original = entry[2].strip()
            if original in replacements:
                entry[2] = replacements[original]
                changed_entries += 1
    return changed_entries


# localization/item names: Paths; delegates to Path.
def _cn_paths(root):
    game_localization = Path(root) / "ShooterGame" / "Content" / "Localization" / "Game"
    return game_localization / "en", game_localization / "cl"


# localization/item names: Return backup manifest for the caller.
def _cn_backup_manifest():
    return CUSTOM_NAMES_BACKUP_DIR / "manifest.json"


# localization/item names: Make backup: prepare or write its output data.
def _cn_make_backup(target_dir):
    manifest = _cn_backup_manifest()
    if manifest.exists():
        return
    CUSTOM_NAMES_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    existed = []
    for filename in CUSTOM_NAMES_TRACKED_FILES:
        original = target_dir / filename
        if original.is_file():
            shutil.copy2(original, CUSTOM_NAMES_BACKUP_DIR / filename)
            existed.append(filename)
    manifest.write_text(json.dumps({"existed": existed}), encoding="utf-8")


# localization/item names: Restore files.
def _cn_restore_files(root):
    manifest_path = _cn_backup_manifest()
    try:
        existed = set(json.loads(manifest_path.read_text(encoding="utf-8"))["existed"])
    except (OSError, ValueError, KeyError):
        return False, "No Custom Names backup exists yet."
    _english, target_dir = _cn_paths(root)
    try:
        for filename in CUSTOM_NAMES_TRACKED_FILES:
            target = target_dir / filename
            if filename in existed:
                shutil.copy2(CUSTOM_NAMES_BACKUP_DIR / filename, target)
            elif target.exists():
                target.unlink()
        manifest_path.unlink(missing_ok=True)
        shutil.rmtree(CUSTOM_NAMES_BACKUP_DIR, ignore_errors=True)
        try:
            target_dir.rmdir()
        except OSError:
            pass
    except OSError as exc:
        return False, f"Couldn't restore the original localization: {exc}"
    return True, "Original cl localization files restored."


# localization/item names: Apply to game.
def _cn_apply_to_game(root, items, locres):
    english_dir, target_dir = _cn_paths(root)
    english_locres = english_dir / "ShooterGame.locres"
    target_locres = target_dir / "ShooterGame.locres"
    if locres is None:
        source = english_locres
        if not source.is_file():
            return False, "Couldn't find ShooterGame.locres in either the en or cl localization folder.", None, 0
        try:
            locres = _cn_parse_locres(source.read_bytes())
        except (OSError, ValueError, struct.error, UnicodeError) as exc:
            return False, f"Couldn't read the .locres file: {exc}", None, 0
    taken = _cn_index(locres, items)
    _cn_validate(items, taken)
    errors = [item for item in items if item["err"]]
    if errors:
        return False, f"Fix {len(errors)} invalid or duplicate name(s) before applying.", locres, 0
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        _cn_make_backup(target_dir)
        archive_source = english_dir / "ShooterGame.archive"
        archive_target = target_dir / "ShooterGame.archive"
        if archive_source.is_file() and not archive_target.exists():
            shutil.copy2(archive_source, archive_target)
        changed_entries = _cn_apply_changes(locres, items)
        temp_path = target_locres.with_suffix(".locres.tmp")
        temp_path.write_bytes(_cn_build_locres(locres))
        os.replace(temp_path, target_locres)
    except (OSError, ValueError, struct.error) as exc:
        return False, f"Couldn't apply the custom names: {exc}\nClose ARK and try again.", locres, 0
    return True, f"Applied {changed_entries} translated entry/entries. Restart ARK with -culture=cl.", locres, changed_entries


# custom font: Dirs; delegates to Path.
def _font_dirs(root):
    loc = Path(root) / "ShooterGame" / "Content" / "Localization" / "Game"
    return loc / "en", loc / "zh-Hans-CN"


# custom font: Return manifest for the caller.
def _font_manifest():
    return FONT_BACKUP_DIR / "manifest.json"


# True while the zh-Hans-CN files are identical copies of the English ones.
def font_is_applied(root):
    """True while the zh-Hans-CN files are identical copies of the English ones."""
    import filecmp
    en, zh = _font_dirs(root)
    try:
        return all((en / n).is_file() and (zh / n).is_file()
                   and filecmp.cmp(en / n, zh / n, shallow=False) for n in FONT_FILES)
    except OSError:
        return False


# Apply font.
def apply_font(root):
    """Back up the zh-Hans-CN files, then copy the English ones over. Returns (ok, message)."""
    en, zh = _font_dirs(root)
    missing = [n for n in FONT_FILES if not (en / n).is_file()]
    if missing:
        return False, "Couldn't find in the English folder: " + ", ".join(missing)
    try:
        zh.mkdir(parents=True, exist_ok=True)
        manifest = _font_manifest()
        if not manifest.exists():          # first time only, so the real originals are kept
            FONT_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            had = []
            for n in FONT_FILES:
                if (zh / n).is_file():
                    shutil.copy2(zh / n, FONT_BACKUP_DIR / n)
                    had.append(n)
            manifest.write_text(json.dumps({"had": had}), encoding="utf-8")
        for n in FONT_FILES:
            shutil.copy2(en / n, zh / n)
    except OSError as exc:
        return False, f"{exc}\n\nClose ARK and try again."
    return True, "Font fix applied."


# Restore font.
def restore_font(root):
    """Put the original zh-Hans-CN files back. Returns (ok, message)."""
    _en, zh = _font_dirs(root)
    try:
        had = json.loads(_font_manifest().read_text(encoding="utf-8"))["had"]
    except (OSError, ValueError, KeyError):
        return False, "No backup was found, so the font fix was never applied from this tool."
    try:
        for n in FONT_FILES:
            if n in had:
                shutil.copy2(FONT_BACKUP_DIR / n, zh / n)
            elif (zh / n).is_file():
                (zh / n).unlink()
        shutil.rmtree(FONT_BACKUP_DIR, ignore_errors=True)
    except OSError as exc:
        return False, f"{exc}\n\nClose ARK and try again."
    return True, "Original files restored."


# Structure Collision data derived from verified original/modded capture pairs.
_STRUCTURE_COLLISION_PROFILES = json.loads(r'''{"tek_forcefield":{"label":"Tek Forcefield","files":[{"path":"ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset","size":1834178597,"shared":true,"original_sha256":"575d7b79dfd6b557bb0ee044166dbe29984491b08c65c9fc591d7e5dc6d3f634","modded_sha256":"e2cb087d4b4cd59dc69d886a28e5f0aebc90d0d6899529755983502afb5c8722","ranges":[[42829350,"4c","06"],[42834212,"01","00"],[42834239,"01","00"],[42834266,"01","00"],[1809711428,"01","00"],[1809711453,"01","00"],[1809711535,"f01e","8c1a"],[1810291522,"477300","8c1a01"],[1810291562,"98","96"],[1810292441,"477300","8c1a01"],[1810292481,"98","96"]]},{"path":"ShooterGame/Content/PrimalEarth/Structures/StorageBox_TekShield.uasset","size":109601,"shared":false,"original_sha256":"7683849500616ff33d43d3f378679655438c4723558271f159f6059b80dd6fa2","modded_sha256":"32f8555b55c90e7ca79cd0f4c798053507b8cd80b5572654447476e753babf88","ranges":[[3889,"426c6f636b416c6c4578636570745061776e73","4e6f436f6c6c6973696f6e0000000000000000"],[17087,"4f766572","4e6f436f"],[17092,"61704f6e6c795061776e73","6c6973696f6e0000000000"],[73517,"4c","06"],[78379,"01","00"],[78406,"01","00"],[78433,"01","00"],[106134,"01","00"],[106159,"01","00"]]}]},"metal_gates":{"label":"Metal Gates","files":[{"path":"ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset","size":884685917,"shared":true,"original_sha256":"d276069b1c37da2ce70285104fc407b3d85783bd58c3cea0ba802db4b2d4ac88","modded_sha256":"0a09ad279ab1c32d7814e832d5ce1a81526f913e5b9e60b5e7e19decdd3bed4f","ranges":[[2691493,"2a10","9e17"],[2692229,"2a10","9e17"]]},{"path":"ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Gate/SM_Gate_Door.uasset","size":272108,"shared":false,"original_sha256":"4320142590c89a1327f046232fae718314c7dc383e3486aff9d4bc5471ba57c0","modded_sha256":"3d32ad01d1ad3305198f5c29050ce872d8973f5c147967f3d5bc572172f5de20","ranges":[[1307,"07","13"]]},{"path":"ShooterGame/Content/PrimalEarth/Test_Efecto/Metal_Structures/Gate/gate_frame.uasset","size":542574,"shared":false,"original_sha256":"71b0f5c5d0e640b816aa87b497e388bb113c27cacc83f9e572e4677563ab6980","modded_sha256":"c1ae94c50a5c0f9faa7ca0ae84b6021a86ea45059809d4babb3ad96e18ec80e4","ranges":[[1232,"09","16"]]}]},"stone_gates":{"label":"Stone Gates","files":[{"path":"ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/MESHBUNDLE.uasset","size":884685917,"shared":true,"original_sha256":"d276069b1c37da2ce70285104fc407b3d85783bd58c3cea0ba802db4b2d4ac88","modded_sha256":"bcd4b1dc17c235bbc28acb79d37badb2da9cee3362cea33859ae247644591e59","ranges":[[2613736,"2a10","9e17"],[2614104,"2a10","9e17"]]},{"path":"ShooterGame/Content/PrimalEarth/Structures/Stone/Stone_GateDoor/SM_Stone_GateDoor.uasset","size":375840,"shared":false,"original_sha256":"75fc196094bf521d8ef52d4c9002bd07bd2023865ff9efa83c6775f98f24407b","modded_sha256":"6f7afcca654a588451aff808a8b2cf6218051c48ab18b45dba82ffd5b8df4864","ranges":[[1299,"07","13"]]},{"path":"ShooterGame/Content/PrimalEarth/Structures/Stone/Stone_GateFrame/SM_Stone_GateFrame.uasset","size":554817,"shared":false,"original_sha256":"ae355124abef219f29566ce6c5a47727fbe4dfc29d909b309ddc1b0646990741","modded_sha256":"0c12dd4f2916f3c05f0be03ff4acb94928a25d4911e276c6f96a3cc5c6c78831","ranges":[[1333,"09","15"]]}]}}''')


def _structure_collision_ranges(file_info):
    return [(int(offset), bytes.fromhex(original), bytes.fromhex(modified))
            for offset, original, modified in file_info["ranges"]]


def _structure_collision_probe_file(game_root, file_info):
    target = Path(game_root).joinpath(*PurePosixPath(file_info["path"]).parts)
    if not target.is_file():
        raise RuntimeError(f"ARK is missing {target.name}.")
    if target.stat().st_size != int(file_info["size"]):
        raise RuntimeError(f"{target.name} does not match the captured ARK asset size.")
    if not file_info["shared"]:
        digest = _mgc_hash_file(target)
        if digest == file_info["original_sha256"]:
            return "off"
        if digest == file_info["modded_sha256"]:
            return "on"
        raise RuntimeError(f"{target.name} does not match either verified capture. Verify ARK files first.")
    original_seen = modified_seen = False
    with target.open("rb") as stream:
        for offset, original, modified in _structure_collision_ranges(file_info):
            stream.seek(offset)
            current = stream.read(len(original))
            if len(current) != len(original):
                raise RuntimeError(f"Could not read the captured patch range in {target.name}.")
            for actual, before, after in zip(current, original, modified):
                if actual == before:
                    original_seen = True
                elif actual == after:
                    modified_seen = True
                else:
                    raise RuntimeError(
                        f"{target.name} has an unexpected value at offset 0x{offset:X}. "
                        "No file was changed. Verify ARK files first."
                    )
    if original_seen and modified_seen:
        return "partial"
    return "on" if modified_seen else "off"


def _structure_collision_state(game_root, item_id):
    profile = _STRUCTURE_COLLISION_PROFILES[item_id]
    states = [_structure_collision_probe_file(game_root, item) for item in profile["files"]]
    if all(state == "on" for state in states):
        return "on"
    if all(state == "off" for state in states):
        return "off"
    return "partial"


def _structure_collision_set(game_root, item_id, enabled):
    game_root = Path(game_root).resolve()
    if item_id not in _STRUCTURE_COLLISION_PROFILES:
        raise RuntimeError("This Structure Collision profile is not supported.")
    _validate_game_root(game_root)
    _ensure_ark_closed()
    profile = _STRUCTURE_COLLISION_PROFILES[item_id]
    snapshots = []
    for file_info in profile["files"]:
        current_state = _structure_collision_probe_file(game_root, file_info)
        target = game_root.joinpath(*PurePosixPath(file_info["path"]).parts)
        with target.open("rb") as stream:
            saved = []
            for offset, original, modified in _structure_collision_ranges(file_info):
                stream.seek(offset)
                saved.append((offset, stream.read(len(original))))
        snapshots.append((target, file_info, saved, current_state))
    desired = "on" if enabled else "off"
    if all(state == desired for _target, _info, _saved, state in snapshots):
        return desired
    changed = []
    try:
        for target, file_info, saved, _state in snapshots:
            changed.append((target, saved))
            with target.open("r+b") as stream:
                for offset, original, modified in _structure_collision_ranges(file_info):
                    stream.seek(offset)
                    stream.write(modified if enabled else original)
                stream.flush()
                os.fsync(stream.fileno())
        for _target, file_info, _saved, _state in snapshots:
            if _structure_collision_probe_file(game_root, file_info) != desired:
                raise RuntimeError(f"Could not verify the {profile['label']} change.")
        identity = hashlib.sha256(str(game_root).casefold().encode("utf-8")).hexdigest()[:20]
        state_path = APP_DATA_DIR / "StructureCollision" / identity / "state.json"
        state = {"ark_root": str(game_root), "items": {}}
        if state_path.is_file():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if Path(state.get("ark_root", "")).resolve() != game_root:
                raise RuntimeError("The saved Structure Collision state belongs to a different ARK folder.")
            state.setdefault("items", {})
        state["items"][item_id] = {"enabled": bool(enabled)}
        _mgc_json_write(state_path, state)
    except Exception:
        for target, saved in reversed(changed):
            try:
                with target.open("r+b") as stream:
                    for offset, data in saved:
                        stream.seek(offset)
                        stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
            except Exception:
                pass
        raise
    return desired


_TEK_RIFLE_SCOPE_FILES = [
    {
        "path": "ShooterGame/SeekFreeContent/PrimalEarth/CoreBlueprints/BASE_ExtraResourcesContainer.uasset",
        "size": 1834178597,
        "ranges": [[0x258CDD4, "c8d803", "000000"]],
        "shared": True,
    },
    {
        "path": "ShooterGame/Content/PrimalEarth/CoreBlueprints/Buffs/Buff_TekRifleScope.uasset",
        "size": 6349,
        "ranges": [[0x1641, "e2ffffff", "00000000"]],
        "shared": False,
    },
]


def _tek_rifle_scope_ranges(file_info):
    return [(int(offset), bytes.fromhex(original), bytes.fromhex(modified))
            for offset, original, modified in file_info["ranges"]]


def _tek_rifle_scope_read(game_root, file_info):
    target = Path(game_root).joinpath(*PurePosixPath(file_info["path"]).parts)
    if not target.is_file():
        raise RuntimeError(f"ARK is missing {target.name}.")
    if target.stat().st_size != int(file_info["size"]):
        raise RuntimeError(f"{target.name} does not match the captured ARK asset size. Verify ARK files first.")
    values = []
    with target.open("rb") as stream:
        for offset, original, modified in _tek_rifle_scope_ranges(file_info):
            stream.seek(offset)
            current = stream.read(len(original))
            if current not in (original, modified):
                raise RuntimeError(
                    f"{target.name} has an unexpected value at offset 0x{offset:X}. "
                    "No file was changed. Verify ARK files first."
                )
            values.append((target, offset, current, original, modified))
    return values


def _tek_rifle_scope_state(game_root):
    states = []
    for file_info in _TEK_RIFLE_SCOPE_FILES:
        values = _tek_rifle_scope_read(game_root, file_info)
        states.extend(current == modified for _target, _offset, current, _original, modified in values)
    if all(states):
        return "on"
    if not any(states):
        return "off"
    return "partial"


def _tek_rifle_scope_set(game_root, enabled):
    game_root = Path(game_root).resolve()
    if not (game_root / "ShooterGame").is_dir():
        raise RuntimeError("Select the ARK install folder in Nexora Settings first.")
    _ensure_ark_closed()
    snapshots = []
    for file_info in _TEK_RIFLE_SCOPE_FILES:
        snapshots.extend(_tek_rifle_scope_read(game_root, file_info))

    identity = hashlib.sha256(str(game_root).casefold().encode("utf-8")).hexdigest()[:20]
    backup_path = APP_DATA_DIR / "TekRifleScopeClear" / identity / "backup.json"
    if enabled and not backup_path.is_file():
        _mgc_json_write(backup_path, {
            "ark_root": str(game_root),
            "capture": r"D:\ARKCaptures\TEK SCOPE CLEAR",
            "note": "Range-only original values; the shared BASE asset is never copied or replaced.",
            "files": [{
                "path": info["path"],
                "size": info["size"],
                "ranges": [{"offset": offset, "original_hex": original.hex(), "clear_hex": modified.hex()}
                           for offset, original, modified in _tek_rifle_scope_ranges(info)],
            } for info in _TEK_RIFLE_SCOPE_FILES],
        })

    changed = []
    try:
        for target, offset, current, original, modified in snapshots:
            desired = modified if enabled else original
            if current == desired:
                continue
            changed.append((target, offset, current))
            with target.open("r+b") as stream:
                stream.seek(offset)
                stream.write(desired)
                stream.flush()
                os.fsync(stream.fileno())
        desired_state = "on" if enabled else "off"
        if _tek_rifle_scope_state(game_root) != desired_state:
            raise RuntimeError("The TEK Rifle scope change did not verify after writing.")
    except Exception:
        for target, offset, data in reversed(changed):
            try:
                with target.open("r+b") as stream:
                    stream.seek(offset)
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
            except OSError:
                pass
        raise
    return "Clear TEK Rifle scope applied. Restart ARK to load it." if enabled else "Original TEK Rifle scope assets restored. Restart ARK to load them."
