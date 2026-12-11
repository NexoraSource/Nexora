"""Editable text for Nexora's menus.

Change any text between the quotes and restart Nexora. Nothing else needs touching.

 - Each feature is listed as   page_id: ("Name", "Description"),
   The page_id (the number) is how Nexora finds the feature, so leave it alone.
 - Each menu entry also controls its feature-page heading and description.
   Example: VISUALS[57] changes Colour Material on the card AND inside the page.
 - Names/descriptions are display text only. Renaming a feature will not break it.
 - Set a description to "" to hide it. If a line is deleted, Nexora falls back to its original text.
 - NAVIGATION edits navigation labels. PAGES edits the main screen headers.
 - PAGE_HEADERS edits standalone/nested page headings without a main menu entry.
 - Keep dictionary keys and page numbers unchanged; edit only the display values.
"""

# Automation page  (Automation)
AUTOMATION = {10: ('Auto Clicker', ''), 72: ('Omni Tool Exploits', ''), 0: ('Take All', '')}

# Scripts page  (Automation > Scripts)
SCRIPTS = {
    17: ('/download', ''),
    12: ('Anti AFK', ''),
    24: ('Auto Antidote', ''),
    68: ('Auto Crafter', ''),
    35: ('Auto Medbrew', ''),
    38: ('Auto Steak', ''),
    53: ('Auto Tek Jump', ''),
    49: ('Auto Tek Punch', ''),
    31: ('Auto Walk', ''),
    55: ('Console Commands', ''),
    22: ('Desync', ''),
    69: ('Exo Farm', ''),
    41: ('Fast TP', ''),
    23: ('Inventory Overcapper', ''),
    47: ('Macro Recorder', ''),
    16: ('Mammoth Drum', ''),
    18: ('Noglin', ''),
    15: ('Yuty Roar', ''),
}

# Visuals page  (Visuals)
VISUALS = {
    2: ('INI', ''),
    73: ('Visual Modifiers', ''),
    25: ('Deleted Texture Map', ''),
    70: ('Deleted Map Landscape', ''),
    51: ('Spyglass ESP', ''),
    54: ('Spyglass Settings', ''),
    71: ('Invisibility Disabler', ''),
    28: ('Classic Third Person Camera', ''),
    3: ('Glitched Textures', ''),
    6: ('Custom Sky', ''),
    40: ('Custom Loading Screen', ''),
    74: ('Custom Music', ''),
    20: ('Custom Inventory', ''),
    67: ('Inventory Opening Delay', ''),
    33: ('No Scope', ''),
    34: ('FOV & Sensitivity', ''),
    7: ('Custom Font', ''),
    30: ('Custom Names', ''),
    57: ('Colour Material', ''),
    59: ('Custom Colour', ''),
    58: ('Structure Collision', ''),
    32: ('Paints', ''),
}

# Overlays page  (Overlays)
OVERLAYS = {
    13: ('HUD Overlay', ''),
    21: ('Crosshair', ''),
}

# Group headings shown above each list:  "original": "what you want to show"
GROUPS = {
    'Graphics': '',
    'Camera': '',
    'Textures & look': '',
    'Customizable': '',
    'Paints': '',
    'On screen': '',
}

# Settings entries shown in the search results.  Left side = original name (leave it), right side = what you want shown.
SETTINGS = {
    'General settings':    ('General settings', 'Startup capture and ARK behaviour'),
    'Navigation position': ('Navigation position', 'Top or side navigation'),
    'Background tint':     ('Background tint', 'Background blur transparency'),
    'Custom colors':       ('Custom colors', 'Background panels accent'),
    'Start with Windows':  ('Start with Windows', 'Launch at sign in'),
    'Stream proof':        ('Stream proof', 'Hide from screen capture'),
    'Quit when ARK closes': ('Quit when ARK closes', 'Only ShooterGame.exe'),
    'Config':              ('Config', 'Import export reset saved settings'),
    'Profiles':            ('Profiles', 'Save and load tool settings and hotkeys'),
}

TEXT = {"switch_on": "On", "switch_off": "Off", "switch_restore": "Restore original", "switch_close_ark": "Close ARK!"}

# Big headers on the three main pages.
PAGES = {
    "automation": {"eyebrow": "SCRIPTS", "title": "Scripts",
                   "subtitle": "A focused directory for the ARK actions you use most.",
                   "directory": "SCRIPTS", "search": "Find a script…"},
    "visuals":    {"eyebrow": "VISUALS", "title": "Visual settings",
                   "subtitle": "All your visual tools in one place."},
    "overlays":   {"eyebrow": "OVERLAYS", "title": "On-screen tools",
                   "subtitle": "Configure the tools that remain visible while you play."},
}


# ---------------------------------------------------------------------------
# Lookup helpers used by the app (no need to edit below this line)
# ---------------------------------------------------------------------------
# MAIN NAVIGATION: edit the text on the right; keep the keys unchanged.
NAVIGATION = {
    "automation": "Scripts", "visuals": "Visuals", "overlays": "Overlays",
    "search": "Search", "settings": "Settings",
}

# ADDITIONAL PAGE HEADINGS: pages without a main-menu card.
# Values are (heading, description). An empty description hides it.
# Main-menu pages use SCRIPTS / AUTOMATION / VISUALS / OVERLAYS above,
# so one edit updates their card, page heading, description and breadcrumb.
PAGE_HEADERS = {
    'ARK Compression': ('ARK Compression', 'Save disk space with Windows compression. ARK reads the assets normally. Close ARK and finish Steam updates first.'),
    'Armor': ('Armor', 'Pick the armor to glitch.'),
    'Clean Vision': ('Clean Vision', 'Console commands for clearer visibility.'),
    'Config': ('Config', 'Save a shareable JSON copy of your settings or load one from someone else.'),
    'Exo Suit': ('Exo Suit', 'Choose a suit part, then set its captured colour regions.'),
    'Flak Armor': ('Flak Armor', 'Set colours by region. Only captured Flak colour values are changed; shared ARK assets are patched at the known Flak locations.'),
    'Media Converter': ('Media Converter', 'Select files, convert them here, then use the result for your loading screen, sky or inventory.'),
    'Profiles': ('Profiles', 'Save and load tool settings and hotkeys.'),
    'Saddles': ('Saddles', 'Pick a TEK saddle to glitch.'),
    'Search Nexora': ('Search Nexora', 'Find tools and settings.'),
    'Settings': ('Settings', 'General options, hotkeys, configuration and profiles.'),
    'Structures': ('Structures', 'Pick the structure to glitch.'),
    'Tek Suit': ('Tek Suit', 'Choose a suit part, then set its captured colour regions.'),
    'Weapons': ('Weapons', 'Pick the weapon to glitch.'),
    'World Saves': ('World Saves', 'Choose a downloaded ZIP or save folder, then choose the map to replace. Existing local save data is backed up before it is replaced.'),
}

# Extra page IDs used by nested pages and search.
EXTRA_PAGES = {
    65: ("Save Settings", "Keep named backups of your ARK configuration and restore them when needed."),
    66: ("Start Options", "Keep your ARK launch options ready in Nexora."),
}

# Stable original titles link UI code to the editable entries above.
# Keep these keys/IDs unchanged when renaming a feature.
_PAGE_LINKS = {
    '/download': 17,
    'ARK Music': 74,
    'Anti-AFK': 12,
    'Auto Antidote': 24,
    'Auto Clicker': 10,
    'Auto Crafter': 68,
    'Auto Medbrew': 35,
    'Auto Steak': 38,
    'Auto Tek Jump': 53,
    'Auto Tek Punch': 49,
    'Auto Walk': 31,
    'Classic Third Person Camera': 28,
    'Colour Material': 57,
    'Console CMD': 55,
    'Crosshair': 21,
    'Crosshair Designer': 21,
    'Custom Colour': 59,
    'Custom Font': 7,
    'Custom Inventory': 20,
    'Custom Loading Screen': 40,
    'Custom Names': 30,
    'Custom Sky': 6,
    'Deleted Map Landscape': 70,
    'Deleted Texture Map': 25,
    'Desync': 22,
    'Exo': 69,
    'FOV & Sensitivity': 34,
    'Fast TP': 41,
    'Glitched Textures': 3,
    'HUD Overlay': 13,
    'INI': 2,
    'INI Changer': 2,
    'Inventory Opening Delay': 67,
    'Inventory Overcapper': 23,
    'Invisibility Disabler': 71,
    'Macro recorder': 47,
    'Mammoth Drum': 16,
    'No Scope': 33,
    'Noglin': 18,
    'Omni Tool Exploits': 72,
    'Paints': 32,
    'Save Settings': 65,
    'Spyglass ESP': 51,
    'Spyglass Settings': 54,
    'Start Options': 66,
    'Structure Collision': 58,
    'Take All': 0,
    'Visual Modifiers': 73,
    'Yuty Roar': 15,
}


def navigation(key: str, default: str = "") -> str:
    return NAVIGATION.get(key, default)


def page_text(original_title: str, default_description: str = "") -> tuple[str, str]:
    """Resolve both menu and feature-page wording from the same editable entry."""
    page_id = _PAGE_LINKS.get(original_title)
    if page_id is not None:
        return page_name(page_id, original_title), page_desc(page_id, default_description)
    return PAGE_HEADERS.get(original_title, (original_title, default_description))

_TABLES = {"automation": AUTOMATION, "scripts": SCRIPTS, "visuals": VISUALS, "overlays": OVERLAYS, "pages": EXTRA_PAGES}


def feature(table: str, page: int, name: str, desc: str):
    """Return (name, description) for one list entry, falling back to the original text."""
    entry = _TABLES.get(table, {}).get(page)
    return (entry[0], entry[1]) if entry else (name, desc)


def page_name(page: int, default: str = "") -> str:
    """Display name for a page id, whichever list it appears in."""
    for table in ("scripts", "automation", "visuals", "overlays", "pages"):
        entry = _TABLES[table].get(page)
        if entry:
            return entry[0]
    return default


def page_desc(page: int, default: str = "") -> str:
    for table in ("scripts", "automation", "visuals", "overlays", "pages"):
        entry = _TABLES[table].get(page)
        if entry:
            return entry[1]
    return default


def feature_any(page: int, name: str, desc: str):
    """Entry from the Visuals or Overlays list."""
    entry = VISUALS.get(page) or OVERLAYS.get(page)
    return (entry[0], entry[1]) if entry else (name, desc)


def group(title: str) -> str:
    return GROUPS.get(title, title)


def header(page: str, field: str, default: str) -> str:
    return PAGES.get(page, {}).get(field, default)


def setting(title: str, detail: str):
    entry = SETTINGS.get(title)
    return (entry[0], entry[1]) if entry else (title, detail)


def text(key: str, default: str = "") -> str:
    """Wording from the TEXT table above, falling back to the original text."""
    return TEXT.get(key, default) or default
