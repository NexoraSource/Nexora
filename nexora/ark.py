import ctypes
import struct
import subprocess
import time
from pathlib import Path

from .assets import (
    CACHE_ROOT,
)

from .steam import (
    _steam_libraries,
)

from .windows_input import (
    user32,
)


# Read foreground title.
def get_foreground_title() -> str:
    if user32 is None:
        return ""
    hwnd = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


# True when ARK is found by its process path or a matching visible window.
def any_window_matches(titles) -> bool:
    """True when ARK is found by its process path or a matching visible window."""
    return bool(ark_running_processes() or find_ark_windows(titles))


ARK_SE_APP_ID = "346110"      # ARK: Survival Evolved (Steam)


# ARK: Survival Evolved stores local single-player saves in a separate
# SavedArksLocal folder for each official map. The Island's base folder is
# also used for Workshop maps; Genesis 2's directory uses the shorter Gen2 name.
# Map identifiers and their corresponding local single-player save folders.
ARK_LOCAL_MAPS = {
    "TheIsland": ("SavedArksLocal", ("TheIsland",)),
    "TheCenter": ("TheCenterSavedArksLocal", ("TheCenter",)),
    "ScorchedEarth_P": ("ScorchedEarth_PSavedArksLocal", ("ScorchedEarth_P",)),
    "Ragnarok": ("RagnarokSavedArksLocal", ("Ragnarok",)),
    "Aberration_P": ("Aberration_PSavedArksLocal", ("Aberration_P",)),
    "Extinction": ("ExtinctionSavedArksLocal", ("Extinction",)),
    "Valguero_P": ("Valguero_PSavedArksLocal", ("Valguero_P",)),
    "Genesis": ("GenesisSavedArksLocal", ("Genesis",)),
    "CrystalIsles": ("CrystalIslesSavedArksLocal", ("CrystalIsles",)),
    "Genesis2": ("Gen2SavedArksLocal", ("Genesis2", "Gen2")),
    "LostIsland": ("LostIslandSavedArksLocal", ("LostIsland",)),
    "Fjordur": ("FjordurSavedArksLocal", ("Fjordur",)),
}


# Find ARK windows.
def find_ark_windows(titles):
    """[(hwnd, pid, title)] for visible windows whose title contains one of `titles`."""
    if user32 is None or not titles:
        return []
    found = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    # Cb; delegates to IsWindowVisible, GetWindowTextLengthW, create_unicode_buffer.
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                t = buf.value
                if any(x in t.lower() for x in titles):
                    pid = ctypes.c_ulong(0)
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    found.append((hwnd, pid.value, t))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return found


# Executable names recognized by the game-process discovery helpers.
ARK_GAME_EXECUTABLES = ("shootergame.exe", "arkascended.exe")


# Identify ARK by its executable and install layout, never by folder layout alone.
def _ark_game_install_root(image_path):
    """Identify ARK by its executable and install layout, never by folder layout alone."""
    executable = Path(image_path)
    if executable.name.casefold() not in ARK_GAME_EXECUTABLES:
        return None
    parents = executable.parents
    if (len(parents) > 3 and parents[0].name.casefold() == "win64"
            and parents[1].name.casefold() == "binaries"
            and parents[2].name.casefold() == "shootergame"):
        return parents[3]
    return None


# Return the install folder for a matching running ARK process, if readable.
def ark_window_install_root(titles):
    """Return the install folder for a matching running ARK process, if readable."""
    kernel32 = ctypes.windll.kernel32
    open_process = kernel32.OpenProcess
    open_process.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
    open_process.restype = ctypes.c_void_p
    query_image = kernel32.QueryFullProcessImageNameW
    query_image.argtypes = (ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p,
                            ctypes.POINTER(ctypes.c_ulong))
    query_image.restype = ctypes.c_int
    for _hwnd, pid, _title in find_ark_windows(titles):
        handle = open_process(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            continue
        try:
            image = ctypes.create_unicode_buffer(32768)
            size = ctypes.c_ulong(len(image))
            if query_image(handle, 0, image, ctypes.byref(size)):
                root = _ark_game_install_root(image.value)
                if root is not None:
                    return root
        except Exception:
            pass
        finally:
            kernel32.CloseHandle(handle)
    return None


# Return ARK game processes, optionally restricted to exact executable names.
def ark_running_processes(executable_names=None):
    """Return ARK game processes, optionally restricted to exact executable names."""
    allowed = {name.casefold() for name in (ARK_GAME_EXECUTABLES if executable_names is None else executable_names)}
    processes = []
    try:
        kernel32 = ctypes.windll.kernel32
        from ctypes import wintypes

        # PROCESSENTRY32W groups the state and behavior for this part of Nexora.
        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

        kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
        kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
        kernel32.Process32FirstW.argtypes = (ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W))
        kernel32.Process32NextW.argtypes = (ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W))
        kernel32.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.QueryFullProcessImageNameW.argtypes = (ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p,
                                                        ctypes.POINTER(ctypes.c_ulong))
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)       # TH32CS_SNAPPROCESS
        if not snap or snap == ctypes.c_void_p(-1).value:
            return processes
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                if entry.szExeFile.casefold() not in allowed:
                    ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
                    continue
                handle = kernel32.OpenProcess(0x1000, False, entry.th32ProcessID)
                if handle:
                    try:
                        image = ctypes.create_unicode_buffer(32768)
                        size = ctypes.c_ulong(len(image))
                        if kernel32.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(size)):
                            root = _ark_game_install_root(image.value)
                            if root is not None:
                                processes.append((entry.th32ProcessID, root))
                    finally:
                        kernel32.CloseHandle(handle)
                ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snap)
    except Exception:
        pass
    return list(dict.fromkeys(processes))


# Install folders of running ARK processes, independent of window titles.
def ark_running_install_roots():
    """Install folders of running ARK processes, independent of window titles."""
    return list(dict.fromkeys(root for _pid, root in ark_running_processes()))


# Close ARK.
def close_ark(titles, graceful_wait=20.0) -> bool:
    """Close ARK and wait for both its windows and game processes to exit."""
    wins = find_ark_windows(titles)
    initial_pids = {pid for pid, _root in ark_running_processes()}
    initial_pids.update(pid for _hwnd, pid, _title in wins)
    for hwnd, _pid, _t in wins:
        try:
            user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)   # WM_CLOSE
        except Exception:
            pass

    # Check whether the ARK processes targeted by the close request are still running.
    def still_running():
        return bool(find_ark_windows(titles) or ark_running_processes())

    end = time.monotonic() + graceful_wait
    while time.monotonic() < end:
        if not still_running():
            break
        time.sleep(0.25)
    else:
        kill_pids = initial_pids | {pid for pid, _root in ark_running_processes()}
        kill_pids.update(pid for _hwnd, pid, _title in find_ark_windows(titles))
        for pid in kill_pids:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           capture_output=True, creationflags=0x08000000)
    end = time.monotonic() + 15
    while time.monotonic() < end and still_running():
        time.sleep(0.25)
    # Require a stable exit window before touching the INI or asking Steam to relaunch.
    if still_running():
        return False
    for _ in range(3):
        time.sleep(1.0)
        if still_running():
            return False
    time.sleep(2.0)               # let Steam finish updating its running state and release file handles
    return not still_running()


# Local UDP ports owned by the given process ids (Windows IP Helper API).
def _udp_ports_for_pids(pids):
    """Local UDP ports owned by the given process ids (Windows IP Helper API)."""
    import socket
    try:
        iphlpapi = ctypes.windll.iphlpapi
        size = ctypes.c_ulong(0)
        iphlpapi.GetExtendedUdpTable(None, ctypes.byref(size), False, 2, 1, 0)   # AF_INET, UDP_TABLE_OWNER_PID
        buf = ctypes.create_string_buffer(size.value + 4096)
        size = ctypes.c_ulong(len(buf))
        if iphlpapi.GetExtendedUdpTable(buf, ctypes.byref(size), False, 2, 1, 0) != 0:
            return set()
        count = struct.unpack_from("<I", buf, 0)[0]
        ports = set()
        for i in range(count):
            _addr, port, pid = struct.unpack_from("<III", buf, 4 + i * 12)
            if pid in pids:
                ports.add(socket.ntohs(port & 0xFFFF))
        return ports
    except Exception:
        return set()


# BaseDeviceProfiles.ini inside one Steam library, or None.
def _ini_in_library(lib):
    """BaseDeviceProfiles.ini inside one Steam library, or None."""
    import re
    names = []
    try:
        manifest = (lib / "steamapps" / f"appmanifest_{ARK_SE_APP_ID}.acf").read_text(
            encoding="utf-8", errors="ignore")
        m = re.search(r'"installdir"\s+"([^"]+)"', manifest)
        if m:
            names.append(m.group(1))
    except OSError:
        pass
    names.append("ARK")
    for name in names:
        ini = lib / "steamapps" / "common" / name / "Engine" / "Config" / "BaseDeviceProfiles.ini"
        try:
            if ini.is_file():
                return ini
        except OSError:
            pass
    return None


# Find ARK INI.
def find_ark_ini():
    """Locate ARK's BaseDeviceProfiles.ini automatically. Returns a Path or None."""
    seen = set()
    for lib in _steam_libraries():
        key = str(lib).casefold()
        if key in seen:
            continue
        seen.add(key)
        found = _ini_in_library(lib)
        if found:
            return found
    # fallback: common library folders on every drive
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        for sub in ("SteamLibrary", "Steam", "Games/SteamLibrary", "Games/Steam",
                    "Program Files (x86)/Steam", "Program Files/Steam"):
            found = _ini_in_library(Path(f"{letter}:/") / sub)
            if found:
                return found
    return None


# ---- Logo -------------------------------------------------------------------
# Cached logo image; logo helpers also support the bundled/fallback version.
LOGO_CACHE = CACHE_ROOT / "logo.png"
