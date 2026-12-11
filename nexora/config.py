import os
import sys
from pathlib import Path


LAUNCHER_PATH = Path(__file__).resolve().parent.parent / "Nexora.pyw"
IS_PACKAGED = getattr(sys, "frozen", False) or "__compiled__" in globals()

# Resolve shipped assets relative to this source file or the packaged application directory.
def _application_directory_candidates():
    """Find the actual folder holding Nexora's shipped files in source and builds."""
    candidates = []
    if IS_PACKAGED:
        try:
            candidates.append(Path(sys.executable).resolve().parent)
        except (OSError, RuntimeError):
            pass
        try:
            candidates.append(Path(__compiled__.containing_dir).resolve())
        except (NameError, AttributeError, OSError, RuntimeError):
            pass
        try:
            candidates.append(Path(getattr(sys, "_MEIPASS")).resolve())
        except (AttributeError, TypeError, OSError, RuntimeError):
            pass
    try:
        candidates.append(LAUNCHER_PATH.parent)
    except (NameError, OSError, RuntimeError):
        pass
    unique = []
    seen = set()
    for candidate in candidates:
        key = str(candidate).casefold()
        if key not in seen:
            unique.append(candidate)
            seen.add(key)
    return tuple(unique) or (Path.cwd(),)


def _resolve_application_directory():
    """Prefer the executable folder that contains the shipped Nexora assets."""
    candidates = _application_directory_candidates()
    for candidate in candidates:
        if (candidate / "Nexora.assets").is_file():
            return candidate
    for candidate in candidates:
        if (candidate / "Nexora Logo.png").is_file() or (candidate / "Nexora.ico").is_file():
            return candidate
    return candidates[0]


APP_DIR = _resolve_application_directory()


# Keep per-user app data separate from the installation folder.
LOCAL_APP_DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))


APP_DATA_DIR = LOCAL_APP_DATA_DIR / "Nexora"


ROAMING_APP_DATA_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))


NEXORA_ROAMING_DIR = ROAMING_APP_DATA_DIR / "Nexora"


NEXORA_SETTINGS_FILE = NEXORA_ROAMING_DIR / "settings.ini"


NEXORA_CONFIG_DIR = NEXORA_ROAMING_DIR / "configs"


NEXORA_CONFIG_FILE = NEXORA_CONFIG_DIR / "nexora_config.json"


LEGACY_APP_DATA_ROOT = LOCAL_APP_DATA_DIR / "ARKTool"


LEGACY_CACHE_ROOT = LOCAL_APP_DATA_DIR / "ArkGamepad"


# Legacy cache location, kept only to clean duplicate files from older versions.
APP_IMAGE_DIR = APP_DATA_DIR / "IMGS"


# ---- Defaults (editable in the app, saved between runs) -------------------
# Default console-command text used by the graphics command editor.
GRAPHICS_CONSOLE_DEFAULT = """foliage.DensityScale 0 | grass.DensityScale 0 | r.SkeletalMeshLODBias 10000 | r.DetailMode 0 | r.RefractionQuality 0 | r.SSR 0 | r.SceneColorFormat 0 | r.DetailMode 0 | r.TranslucencyVolumeBlur 0 | r.GroundClutterQuality 0 | r.SSR.Quality 0 | r.SSS.Scale 0 | r.SSS.SampleSet 0 | r.HFShadowQuality 0 | r.PostProcessAAQuality 0 | r.MSAA.CompositingSampleCount 0 | r.SkeletalMeshLODBias 1000 | r.ViewDistanceScale -7 | r.LightFunctionQuality 0 | r.ShadowQuality 0 | r.Shadow.CSM.MaxCascades 0 | r.Shadow.CSM.MaxFarCascades 0 | r.Shadow.AllowForegroundShadows 0 | r.Shadow.MaxResolution 0 | r.Shadow.RadiusThreshold 0 | r.Shadow.DistanceScale 0 | r.Shadow.CSM.TransitionScale 0 | r.DistanceFieldShadowing 0 | r.DistanceFieldShadowRaytraceDistance 0 | r.DistanceFieldAO 0 | r.oneframethreadlag 0 | r.MotionBlurQuality 0 | r.AmbientOcclusionSampleSetQuality 0 | r.AmbientOcclusionLevels 0 | r.AmbientOcclusionRadiusScale 0 | r.AmbientOcclusionFadeoutExponent 0 | r.AmbientOcclusion32BitPrecision 0 | r.DepthOfFieldQuality 0 | r.RenderTargetPoolMin 0 | r.LensFlareQuality 0 | r.SceneColorFringeQuality 0 | r.EyeAdaptationQuality 0 | r.BloomQuality 0 | r.FastBlurThreshold 0 | r.UpsampleQuality 0 | r.TonemapperQuality 0 | r.LightShaftQuality 0 | r.ScreenSpaceReflections 0 | r.Streaming.MipBias 100000 | r.MaxAnisotropy 8 | r.Streaming.PoolSize 0 | r.RefractionQuality 0 | r.SSR.Quality 0 | r.SceneColorFormat 0 | r.DetailMode 0 | r.TranslucencyVolumeBlur 0 | r.SSS.Scale 0 | r.SSS.SampleSet 0 | grass.enable 0 | r.ContactShadows 0 | r.DynamicGlobalIlluminationMethod 2 | r.Nanite.MaxPixelsPerEdge 4 | r.Shadow.CSM.MaxCascades 0 | r.ShadowQuality 0 | r.VolumetricCloud 0 | r.volumetricfog 0 | r.Water.SingleLayer.Reflection 0 | r.LandscapeLODBias 100000 | r.ParticleLODBias 10000 | r.MaterialQualityLevel 0 | r.TrueSkyQuality 0 | r.atmosphere 0 | r.lightshafts 0 | r.mapmaplodbias 9"""


# Fallback options for first use; saved QSettings values take precedence when read.
DEFAULTS = {
    "game_titles": "ark: survival evolved, ark: survival ascended, arkascended",
    "trigger_key": "f",
    "toggle_hotkey": "",
    "dead_switch_hotkey": "",
    "menu_popup_hotkey": "",
    "auto_walk_hotkey": "",
    "auto_walk_forward_custom": "",
    "auto_walk_sprint_custom": "",
    "take_all_mode": "controller",
    "trigger_enabled": True,
    "hotkey_enabled": True,
    "activate_delay": 5,      # seconds
    "open_delay": 50,         # ms, active method's wait after the trigger key
    "open_delay_mouse": 400,  # ms
    "open_delay_controller": 50,  # ms
    "take_all_mouse_x": 878,  # position stored against a 1280 x 720 ARK client
    "take_all_mouse_y": 177,
    "take_all_mouse_set": False,
    "spam_duration": 1000,    # ms
    "tap_hold": 20,           # ms
    "tap_gap": 30,            # ms
    "always_on_top": False,
    "navigation_position": "side",
    "quit_with_ark": False,
    "hide_from_capture": False,
    "sky_image_path": "",
    "sky_flip": False,
    "sky_tile": 1,
    "sky_gamma": 1.0,
    "loading_screen_path": "",
    "media_output_folder": "",
    "fast_tp_hotkey": "",
    "fast_tp_open_key": "",
    "fast_tp_name": "QQQ",
    "fast_tp_enabled": True,
    "fast_tp_search_x": 320,
    "fast_tp_search_y": 616,
    "fast_tp_search_set": False,
    "fast_tp_tp_x": -1,
    "fast_tp_tp_y": -1,
    "fast_tp_tp_set": False,
    "fast_tp_button_x": -1,
    "fast_tp_button_y": -1,
    "fast_tp_button_set": False,
    "fast_tp_presets_json": "[]",
    "fast_tp_alternate": False,
    "fast_tp_alternate_a": "",
    "fast_tp_alternate_b": "",
    "fast_tp_next_preset": "",
    "clean_vision_commands": 'foliage.DensityScale 0 | grass.DensityScale 0 | r.SkeletalMeshLODBias 10000 | r.DetailMode 0 | r.RefractionQuality 0',
    "inventory_bg_image": "",
    "inventory_bg_mode": "image",
    "inventory_bg_opacity": 100,
    "inventory_bg_hide_hex": False,
    "inventory_bg_hide_scan": False,
    "deleted_map_landscape_island": False,
    "deleted_map_landscape_scorched_earth": False,
    "deleted_map_landscape_aberration": False,
    "deleted_map_landscape_extinction": False,
    "deleted_map_landscape_genesis": False,
    "deleted_map_landscape_genesis_2": False,
    "deleted_map_landscape_center": False,
    "deleted_map_landscape_ragnarok": False,
    "deleted_map_landscape_valguero": False,
    "deleted_map_landscape_crystal_isles": False,
    "deleted_map_landscape_fjordur": False,
    "crosshair_enabled": False,
    "crosshair_focus_only": True,
    "crosshair_monitor": 0,
    "crosshair_style": "Cross",
    "crosshair_png_path": "",
    "crosshair_png_size": 48.0,
    "crosshair_color": "#00ff99",
    "crosshair_outline_color": "#000000",
    "crosshair_size": 12.0,
    "crosshair_gap": 5.0,
    "crosshair_thickness": 2.0,
    "crosshair_dot_size": 3.0,
    "crosshair_circle_radius": 14.0,
    "crosshair_outline_px": 1.0,
    "crosshair_opacity": 100.0,
    "crosshair_offset_x": 0.0,
    "crosshair_offset_y": 0.0,
    "crosshair_outline": True,
    "crosshair_window_filter": "",
    "crosshair_auto_switch": False,
    "crosshair_presets": "{}",
    "crosshair_selected_preset": "Default",
    "crosshair_fine": False,
    "ark_start_options": "",
    "ac_h": 0, "ac_m": 0, "ac_s": 0, "ac_ms": 100,       # auto clicker interval
    "ac_hold": 5, "ac_predelay": 0,
    "ac_repeat": "until", "ac_count": 10,
    "ac_button": "left", "ac_type": "single",
    "ac_mode": "continuous", "ac_burst": 5, "ac_random": False,
    "ac_target": "cursor", "ac_x": 0, "ac_y": 0, "ac_points": "",
    "ac_hotkey": "", "ac_lockkey": "",
    "afk_key": "i", "afk_interval": 600, "afk_hotkey": "",
    "yuty_key": "c", "yuty_interval": 5000, "yuty_hotkey": "",
    "mammoth_interval": 700, "mammoth_hotkey": "",
    "download_command": "/download", "download_interval": 15000, "download_hotkey": "",
    "download_mode": "Repeat",
    "download_chat_key": "enter", "download_use_key": "e",
    "autocrafter_key": "a", "autocrafter_interval": 5000, "autocrafter_hotkey": "",
    "autocrafter_click_x": 0, "autocrafter_click_y": 0, "autocrafter_click_set": False,
"exo_mode": "Skin", "exo_hotkey": "", "exo_cycle_delay": 2000,
"exo_skin_interval": 5000, "exo_skin_piece_delay_ms": 500,
"exo_skin_drag_ms": 350,
"exo_skin_drag_speed": 9,
"exo_skin_modifier": "rightalt",
"exo_skin_focus_ms": 100, "exo_skin_item_hold_ms": 500, "exo_skin_drop_hold_ms": 50,
    "exo_open_key": "e", "exo_close_key": "esc", "exo_search_text": "exo",
"exo_gen_search_focus_ms": 500, "exo_gen_search_results_ms": 1000,
"exo_gen_transfer_ms": 500, "exo_gen_close_ms": 1000, "exo_gen_reopen_ms": 1500,
"exo_gen_cycle_interval_ms": 1000, "exo_gen_click_focus_ms": 200,
"exo_gen_click_hold_ms": 200,
    "exo_search_x": 0, "exo_search_y": 0, "exo_search_set": False,
    "exo_transfer_x": 0, "exo_transfer_y": 0, "exo_transfer_set": False,
    "exo_skin_drop_x": 0, "exo_skin_drop_y": 0, "exo_skin_drop_set": False,
    "exo_skin_parts": "Helmet,Chest,Gaunt,Legs,Boots", "exo_skin_positions": "{}",
    "medbrew_key": "8", "medbrew_interval": 5, "medbrew_hotkey": "",
    "medbrew_mode": "health", "medbrew_fixed_interval": 100,
    "medbrew_check_ms": 2000, "medbrew_below": 50, "medbrew_cooldown": 8,
    "medbrew_region": "", "medbrew_warn": False,
    "world_saves_source": "",
    "world_saves_source_map": "",
    "world_saves_destination_map": "",
    "noglin_threshold": 65, "noglin_interval": 400, "noglin_restore_scans": 3,
    "noglin_region": "", "noglin_reference": "", "noglin_console_key": "tab",
    "noglin_hotkey": "",
    "noglin_restore_fps": 60,
    "desync_duration": 30, "desync_hotkey": "",
    "overcap_hotkey": "", "overcap_k1": "1", "overcap_k2": "2", "overcap_k3": "3",
    "overcap_speed": 6, "overcap_start_delay": 5, "overcap_mode": "Shift",
    "overcap_x": 0, "overcap_y": 0, "overcap_slot_set": False,
    "overcap_drag_pos1_x": 0, "overcap_drag_pos1_y": 0, "overcap_drag_pos1_set": False,
    "overcap_drag_pos2_x": 0, "overcap_drag_pos2_y": 0, "overcap_drag_pos2_set": False,
    "antidote_key": "7", "antidote_hotkey": "", "antidote_check_ms": 2000,
    "antidote_below": 100, "antidote_cooldown": 8, "antidote_jitter": 0,
    "antidote_region": "", "antidote_warn": False, "antidote_pop_missing": True,
    "steak_key": "8", "steak_hotkey": "", "steak_mode": "timer", "steak_interval": 100,
    "steak_check_ms": 2000, "steak_below": 100, "steak_cooldown": 8, "steak_jitter": 0,
    "steak_region": "", "steak_warn": False, "steak_pop_missing": True,
    "tek_jump_hotkey": "", "tek_jump_inventory_key": "i", "tek_jump_equip_key": "e",
    "material_glow_color": "#0B1D5E",
    "material_glow_heavy_color": "#0B1D5E",
    "material_glow_tek_generator_color": "#0B1D5E",
    "custom_flak_region_1": "",
    "custom_flak_region_2": "",
    "custom_flak_region_3": "",
    "custom_flak_region_5": "",
    "custom_flak_region_6": "",
    "custom_teksuit_region_1": "",
    "custom_teksuit_region_2": "",
    "custom_teksuit_region_3": "",
    "custom_teksuit_region_4": "",
    "custom_teksuit_region_5": "",
    "custom_teksuit_region_6": "",
    "custom_exosuit_region_1": "",
    "custom_exosuit_region_2": "",
    "custom_exosuit_region_3": "",
    "custom_exosuit_region_4": "",
    "custom_exosuit_region_5": "",
    "custom_exosuit_region_6": "",
    "custom_compound_bow_region_1": "",
    "custom_compound_bow_region_2": "",
    "custom_compound_bow_region_3": "",
    "custom_compound_bow_region_4": "",
    "custom_compound_bow_region_5": "",
    "custom_compound_bow_region_6": "",
    "custom_fabricated_sniper_region_1": "",
    "custom_fabricated_sniper_region_2": "",
    "custom_fabricated_sniper_region_3": "",
    "custom_fabricated_sniper_region_4": "",
    "custom_fabricated_sniper_region_5": "",
    "custom_fabricated_sniper_region_6": "",
    "custom_teksuit_glow": "",
    "material_glow_tek_enabled": False,
    "material_glow_heavy_enabled": False,
    "material_glow_tek_generator_enabled": False,
    "material_glow_tek_color_set": False,
    "material_glow_heavy_color_set": False,
    "material_glow_tek_generator_color_set": False,
    "material_glow_female_character_color": "#FFFFFF",
    "material_glow_female_character_color_set": False,
    "material_glow_female_character_enabled": False,
    "material_glow_male_character_color": "#FFFFFF",
    "material_glow_male_character_color_set": False,
    "material_glow_male_character_enabled": False,
    "material_glow_astro_color": "#FFFFFF",
    "material_glow_astro_color_set": False,
    "material_glow_astro_enabled": False,
    "material_glow_bloodstalker_color": "#FFFFFF",
    "material_glow_bloodstalker_color_set": False,
    "material_glow_bloodstalker_enabled": False,
    "material_glow_desmodus_color": "#FFFFFF",
    "material_glow_desmodus_color_set": False,
    "material_glow_desmodus_enabled": False,
    "material_glow_noglin_color": "#FFFFFF",
    "material_glow_noglin_color_set": False,
    "material_glow_noglin_enabled": False,
    "material_glow_shadowmane_color": "#FFFFFF",
    "material_glow_shadowmane_color_set": False,
    "material_glow_shadowmane_enabled": False,
    "material_glow_wyvern_color": "#FFFFFF",
    "material_glow_wyvern_color_set": False,
    "material_glow_wyvern_enabled": False,
    "material_glow_dinopithecus_color": "#FFFFFF",
    "material_glow_dinopithecus_color_set": False,
    "material_glow_dinopithecus_enabled": False,
    "material_glow_giganotosaurus_color": "#FFFFFF",
    "material_glow_giganotosaurus_color_set": False,
    "material_glow_giganotosaurus_enabled": False,
    "material_glow_maewing_color": "#FFFFFF",
    "material_glow_maewing_color_set": False,
    "material_glow_maewing_enabled": False,
    "material_glow_mantis_color": "#FFFFFF",
    "material_glow_mantis_color_set": False,
    "material_glow_mantis_enabled": False,
    "material_glow_paraceratherium_color": "#FFFFFF",
    "material_glow_paraceratherium_color_set": False,
    "material_glow_paraceratherium_enabled": False,
    "material_glow_pelagornis_color": "#FFFFFF",
    "material_glow_pelagornis_color_set": False,
    "material_glow_pelagornis_enabled": False,
    "material_glow_pteranodon_color": "#FFFFFF",
    "material_glow_pteranodon_color_set": False,
    "material_glow_pteranodon_enabled": False,
    "material_glow_quetzal_color": "#FFFFFF",
    "material_glow_quetzal_color_set": False,
    "material_glow_quetzal_enabled": False,
    "material_glow_reaper_color": "#FFFFFF",
    "material_glow_reaper_color_set": False,
    "material_glow_reaper_enabled": False,
    "material_glow_rex_color": "#FFFFFF",
    "material_glow_rex_color_set": False,
    "material_glow_rex_enabled": False,
    "material_glow_snow_owl_color": "#FFFFFF",
    "material_glow_snow_owl_color_set": False,
    "material_glow_snow_owl_enabled": False,
    "material_glow_stryder_color": "#FFFFFF",
    "material_glow_stryder_color_set": False,
    "material_glow_stryder_enabled": False,
    "material_glow_tapejara_color": "#FFFFFF",
    "material_glow_tapejara_color_set": False,
    "material_glow_tapejara_enabled": False,
    "material_glow_therizinosaurus_color": "#FFFFFF",
    "material_glow_therizinosaurus_color_set": False,
    "material_glow_therizinosaurus_enabled": False,
    "material_glow_tusoteuthis_color": "#FFFFFF",
    "material_glow_tusoteuthis_color_set": False,
    "material_glow_tusoteuthis_enabled": False,
    "material_glow_voidwyrm_color": "#FFFFFF",
    "material_glow_voidwyrm_color_set": False,
    "material_glow_voidwyrm_enabled": False,
    "material_glow_yutyrannus_color": "#FFFFFF",
    "material_glow_yutyrannus_color_set": False,
    "material_glow_yutyrannus_enabled": False,
    "material_glow_auto_turrets_color": "#FFFFFF",
    "material_glow_auto_turrets_color_set": False,
    "material_glow_auto_turrets_enabled": False,
    "material_glow_cryoridge_color": "#FFFFFF",
    "material_glow_cryoridge_color_set": False,
    "material_glow_cryoridge_enabled": False,
    "material_glow_tek_dedicated_storage_color": "#FFFFFF",
    "material_glow_tek_dedicated_storage_color_set": False,
    "material_glow_tek_dedicated_storage_enabled": False,
    "material_glow_tek_force_color": "#FFFFFF",
    "material_glow_tek_force_color_set": False,
    "material_glow_tek_force_enabled": False,
    "material_glow_tek_rep_color": "#FFFFFF",
    "material_glow_tek_rep_color_set": False,
    "material_glow_tek_rep_enabled": False,
    "material_glow_tek_sensor_color": "#FFFFFF",
    "material_glow_tek_sensor_color_set": False,
    "material_glow_tek_sensor_enabled": False,
    "material_glow_tek_sleeping_pod_color": "#FFFFFF",
    "material_glow_tek_sleeping_pod_color_set": False,
    "material_glow_tek_sleeping_pod_enabled": False,
    "material_glow_tek_teleporter_color": "#FFFFFF",
    "material_glow_tek_teleporter_color_set": False,
    "material_glow_tek_teleporter_enabled": False,
    "material_glow_tek_trans_color": "#FFFFFF",
    "material_glow_tek_trans_color_set": False,
    "material_glow_tek_trans_enabled": False,
    "material_glow_vault_color": "#FFFFFF",
    "material_glow_vault_color_set": False,
    "material_glow_vault_enabled": False,
    "tek_jump_position_set": False, "tek_jump_x": .5, "tek_jump_y": .5,
    "tek_jump_space_gap": .05, "tek_jump_after_jump": .05, "tek_jump_inventory_wait": .15,
    "tek_jump_hover_wait": .05, "tek_jump_equip_wait": .05, "tek_jump_repeat_wait": .05,
    "auto_tek_punch_hotkey": "", "auto_tek_punch_mode": 0,
    "auto_tek_punch_build_input": "1", "auto_tek_punch_mouse_trigger": "middle",
    "auto_tek_no_shield_delay": 0.0, "auto_tek_no_shield_hold": 0.45,
    "auto_tek_no_shield_wait": 0.20, "auto_tek_no_shield_cancel": 0.01,
    "auto_tek_shield_delay": 0.0, "auto_tek_shield_hold": 0.45,
    "auto_tek_shield_wait": 0.25, "auto_tek_shield_cancel": 0.01,
    "hud_enabled": False,
    "private_sgp_brightness": 60,
    "hud_order": "time,session,game,server,ping,players,tool,scripts,alerts",
    "hud_off": "",
    "hud_monitor": 0,
    "hud_pos": "tr", "hud_alert_pos": "br",
    "hud_off_x": 16, "hud_off_y": 16,           # panel margin from its edge
    "hud_margin_x": 16, "hud_margin_y": 16,     # alert margin from its edge
    "hud_free_x": 40, "hud_free_y": 40,         # custom panel position set in Move Mode
    "hud_afree_x": 40, "hud_afree_y": 400,      # custom alert position set in Move Mode
    "hud_opacity": 95, "hud_scale": 100,
    "hud_compact": False, "hud_ark_only": False,
    "hud_server_max": 20,        # max length of the Server line
    "fps_presentmon_path": "",
    "ini_applied_preset": "",   # last INI preset that was applied successfully
    "ini_target_path": r"C:\Program Files (x86)\Steam\steamapps\common\ARK\Engine\Config\BaseDeviceProfiles.ini",
    "ini_relaunch_after_apply": True,
    "graphics_console_commands": GRAPHICS_CONSOLE_DEFAULT,
    "gui_bg_color": "#080808",
    "gui_panel_color": "#161616",
    "gui_accent_color": "#d8d8d8",
    "gui_background_blur": True,
    "gui_background_tint": 40,
    "config_auto_save": True,
        "config_file_path": str(NEXORA_CONFIG_FILE),
}


# Interval in milliseconds for the existing game-focus polling timer.
FOCUS_POLL_MS = 150


# Fallback INI path; the shared ARK selector can supply the actual installation.
INI_TARGET_DEFAULT = Path(r"C:\Program Files (x86)\Steam\steamapps\common\ARK\Engine\Config\BaseDeviceProfiles.ini")


# Displayed release label; persistent settings use their own stable identity.
APP_VERSION = "v1.0"


APP_TITLE = "Nexora v1.0"


# User-facing changelog shown by the release-notes dialog.
RELEASE_NOTES = (('New', ('Rebranded the tool as Nexora.', 'Added Auto Tek Punch and PNG crosshairs.', 'Added shareable tool profiles.')), ('Improved', ('Optimised the tool and video layout.', 'Improved automation hotkeys and stop controls.', 'Improved Controller Take All reliability.', 'Updated installer, icon and profile branding.')))


CHUNK_BYTES = 32 * 1024 * 1024


PROGRESS_INTERVAL = 256 * 1024 * 1024


