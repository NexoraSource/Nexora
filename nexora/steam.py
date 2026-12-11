import os
import shutil
import time
from pathlib import Path

from .settings import (
    _local_recovery_path,
)


# Every Steam library folder we can discover (registry + libraryfolders.vdf).
def _steam_libraries():
    """Every Steam library folder we can discover (registry + libraryfolders.vdf)."""
    import re
    roots = []
    try:
        import winreg
        for hive, sub, name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, sub) as key:
                    roots.append(Path(winreg.QueryValueEx(key, name)[0]))
            except OSError:
                pass
    except Exception:
        pass
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(var)
        if base:
            roots.append(Path(base) / "Steam")
    libs = []
    for root in roots:
        libs.append(root)
        try:
            text = (root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'"path"\s+"([^"]+)"', text):
                libs.append(Path(m.group(1).replace("\\\\", "\\")))
        except OSError:
            pass
    return libs


# Start a game through Steam and let Steam apply its saved launch options.
def ark_launch_url(app_id):
    """Start a game through Steam and let Steam apply its saved launch options."""
    # Forwarding LaunchOptions in the steam:// URL makes Steam show a security
    # prompt about custom arguments on every launch. Steam already applies the
    # options saved in the game's Properties when launched without URL args.
    return f"steam://run/{app_id}"


# Extract server addresses from pasted text and separate invalid entries.
def _parse_bulk_ark_servers(text):
    """Extract valid IPv4:port endpoints from arbitrary pasted text.

    Server names, emoji, Markdown links, and other surrounding text are ignored.
    """
    import ipaddress
    import re
    servers, invalid, seen = [], [], set()
    address_re = re.compile(r"(?<![A-Za-z0-9_.])(\d{1,3}(?:\.\d{1,3}){3})\s*:\s*(\d{1,5})(?!\d)")
    for raw in text.splitlines():
        for match in address_re.finditer(raw):
            host, port = match.groups()
            port_number = int(port)
            try:
                ipaddress.IPv4Address(host)
            except ValueError:
                invalid.append(match.group(0).strip())
                continue
            if not 1 <= port_number <= 65535:
                invalid.append(match.group(0).strip())
                continue
            address = f"{host}:{port_number}"
            if address not in seen:
                seen.add(address)
                servers.append(address)
    return servers, invalid


# Find the active Steam account's server-browser favorites file.
def _steam_favorites_file():
    """Find the active Steam account's server-browser favorites file."""
    import re
    roots = []
    try:
        import winreg
        for hive, sub, name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, sub) as key:
                    roots.append(Path(winreg.QueryValueEx(key, name)[0]))
            except OSError:
                pass
    except Exception:
        pass
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(var)
        if base:
            roots.append(Path(base) / "Steam")
    visited = set()
    for root in roots:
        root = Path(root)
        if str(root).casefold() in visited:
            continue
        visited.add(str(root).casefold())
        userdata = root / "userdata"
        if not userdata.is_dir():
            continue
        login = root / "config" / "loginusers.vdf"
        try:
            login_text = login.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            login_text = ""
        # Steam userdata folder names are the low 32 bits of the SteamID64.
        accounts = re.findall(r'"(\d{17})"\s*\{([^{}]*)\}', login_text)
        preferred = []
        for steam_id, fields in accounts:
            if re.search(r'"(?:MostRecent|AutoLogin)"\s+"1"', fields, re.I):
                preferred.append(str(int(steam_id) & 0xFFFFFFFF))
        for account_id in preferred:
            candidate = userdata / account_id / "7" / "remote" / "serverbrowser_hist.vdf"
            if candidate.is_file():
                return candidate
            if (userdata / account_id).is_dir():
                return candidate
        files = list(userdata.glob("*/7/remote/serverbrowser_hist.vdf"))
        if files:
            return max(files, key=lambda path: path.stat().st_mtime)
    return None


# Find a VDF block's closing brace, ignoring braces inside quoted strings.
def _vdf_matching_brace(text, open_index):
    """Find a VDF block's closing brace, ignoring braces inside quoted strings."""
    depth = 0
    quoted = escaped = False
    for index in range(open_index, len(text)):
        char = text[index]
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
            continue
        if char == '"':
            quoted = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    return -1


# Merge parsed server addresses into the Steam favorites file.
def _add_steam_favorites(addresses):
    """Append new ARK query endpoints to Steam's existing favorites list."""
    import re
    path = _steam_favorites_file()
    if path is None:
        return [], [], "Steam account favorites file was not found. Open Steam and sign in first."
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            content = path.read_text(encoding="utf-8", errors="replace")
        else:
            content = '"Filters"\n{\n\t"favorites"\n\t{\n\t}\n}\n'
        favorite_match = re.search(r'"favorites"\s*\{', content, re.I)
        if not favorite_match:
            return [], [], "Steam favorites section was not found in its server list."
        open_index = content.find("{", favorite_match.start(), favorite_match.end())
        close_index = _vdf_matching_brace(content, open_index)
        if close_index < 0:
            return [], [], "Steam's favorites file is malformed; it was left unchanged."
        body = content[open_index + 1:close_index]
        existing = {item.strip().casefold() for item in re.findall(
            r'"address"\s+"([^"\r\n]+)"', body, re.I)}
        numeric_ids = [int(value) for value in re.findall(r'^\s*"(\d+)"\s*\{', body, re.M)]
        next_id = max(numeric_ids, default=0) + 1
        to_add = [address for address in addresses if address.casefold() not in existing]
        skipped = [address for address in addresses if address.casefold() in existing]
        if not to_add:
            return [], skipped, "These servers are already in Steam favorites."
        newline = "\r\n" if "\r\n" in content else "\n"
        blocks = []
        timestamp = str(int(time.time()))
        for address in to_add:
            blocks.append(
                f'\t\t"{next_id}"{newline}\t\t{{{newline}'
                f'\t\t\t"name"\t\t"{address}"{newline}'
                f'\t\t\t"address"\t\t"{address}"{newline}'
                f'\t\t\t"LastPlayed"\t\t"{timestamp}"{newline}'
                f'\t\t\t"appid"\t\t"0"{newline}'
                f'\t\t\t"accountid"\t\t"0"{newline}'
                f'\t\t}}'
            )
            next_id += 1
        addition = newline + (newline.join(blocks)) + newline + "\t"
        updated = content[:close_index] + addition + content[close_index:]
        backup = _local_recovery_path('01', path) / 'original.bin'
        if path.is_file() and not backup.exists():
            backup.parent.mkdir(parents=True, exist_ok=True)
            legacy = path.with_suffix(path.suffix + ".arktool.bak")
            shutil.copy2(legacy if legacy.is_file() else path, backup)
        temp = path.with_suffix(path.suffix + ".arktool.tmp")
        temp.write_text(updated, encoding="utf-8", newline="")
        os.replace(temp, path)
        return to_add, skipped, ""
    except OSError as exc:
        return [], [], f"Couldn't update Steam favorites: {exc}"
