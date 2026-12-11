import ctypes
import importlib
import subprocess
import sys
import time

from .assets import (
    CACHE_ROOT,
)

from .config import (
    IS_PACKAGED,
    LAUNCHER_PATH,
)


try:
    import vgamepad as vg
    VGAMEPAD_ERROR = None
except Exception as e:  # driver missing, not on Windows, etc.
    vg = None
    VGAMEPAD_ERROR = str(e)


# Use vgamepad's own Windows setup hook to install its bundled ViGEmBus MSI.
def _ensure_vigem_via_vgamepad():
    """Use vgamepad's own Windows setup hook to install its bundled ViGEmBus MSI."""
    try:
        if IS_PACKAGED:
            # PyInstaller sets sys._MEIPASS; Nuitka does not.  In both
            # standalone packagers __file__ points into the extracted bundle.
            bundle_root = LAUNCHER_PATH.parent
            msi = bundle_root / "vgamepad" / "win" / "vigem" / "install" / "x64" / "ViGEmBusSetup_x64.msi"
            if not msi.is_file():
                return False, "The bundled ViGEmBus installer could not be found."
            result = subprocess.run(
                ["msiexec.exe", "/i", str(msi), "/passive", "/norestart"],
                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600,
                creationflags=0x08000000)
            if result.returncode not in (0, 3010, 1641):
                return False, (result.stderr or result.stdout or f"msiexec returned {result.returncode}")[-900:]
            return True, ""
        command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                   "--force-reinstall", "--no-deps", "--no-binary=:all:", "vgamepad"]
        result = subprocess.run(command, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=600,
                                creationflags=0x08000000)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "pip returned an error")[-900:]
            return False, detail
        importlib.invalidate_caches()
        return True, ""
    except Exception as exc:
        return False, str(exc)


# Track whether virtual-controller setup needs a Windows restart.
VGAMEPAD_RESTART = False          # True when the driver is installed and only a PC restart is missing


# Approximate time this Windows session started; changes after a restart.
def _boot_stamp():
    """Approximate time this Windows session started; changes after a restart."""
    return time.time() - ctypes.windll.kernel32.GetTickCount64() / 1000.0


# Read restart marker.
def _read_restart_marker():
    """(boot stamp when marked, number of install attempts) or None."""
    try:
        parts = (CACHE_ROOT / "vigem_restart_pending.txt").read_text().split()
        return float(parts[0]), (int(parts[1]) if len(parts) > 1 else 1), (parts[2] != "0" if len(parts) > 2 else True)
    except (OSError, ValueError, IndexError):
        return None


# 'pending' = driver installed this Windows session (restart still needed),
def _restart_marker_state():
    """'pending' = driver installed this Windows session (restart still needed),
    'stale' = it was installed before a restart and still doesn't work, 'none' = never marked."""
    marker = _read_restart_marker()
    if marker is None:
        return "none"
    return "pending" if abs(_boot_stamp() - marker[0]) < 180 else "stale"


# Save the driver-install restart marker and its attempt state.
def _mark_restart_needed(attempts=1, ok=True):
    try:
        CACHE_ROOT.mkdir(parents=True, exist_ok=True)
        (CACHE_ROOT / "vigem_restart_pending.txt").write_text(f"{_boot_stamp()} {attempts} {1 if ok else 0}")
    except OSError:
        pass


# Load vgamepad.
def _load_vgamepad():
    """(Re)try `import vgamepad`. It fails with VIGEM_ERROR_BUS_NOT_FOUND while the driver is missing."""
    global vg, VGAMEPAD_ERROR, VGAMEPAD_RESTART
    for name in [m for m in sys.modules if m == "vgamepad" or m.startswith("vgamepad.")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    try:
        import vgamepad as _vg
        vg, VGAMEPAD_ERROR, VGAMEPAD_RESTART = _vg, None, False
        try:
            (CACHE_ROOT / "vigem_restart_pending.txt").unlink()
        except OSError:
            pass
        return True
    except Exception as exc:
        vg, VGAMEPAD_ERROR = None, str(exc)
        return False


VIGEM_HELP = ("\n\nStill failing after the install: open Device Manager > System devices and look for "
              "'Nefarius Virtual Gamepad Emulation Bus'. If it's missing or has a warning icon, Windows is "
              "blocking the driver (check Windows Security > Device security > Core isolation > Memory integrity).")


# Run a subprocess with captured output and no visible console window.
def _run_quiet(args, timeout=90):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, creationflags=0x08000000)
        return (r.stdout or "") + (r.stderr or "")
    except Exception:
        return ""


# True/False whether Windows lists the ViGEm bus device; None if it couldn't be checked.
def _vigem_device_present():
    """True/False whether Windows lists the ViGEm bus device; None if it couldn't be checked."""
    import re
    out = _run_quiet(["pnputil", "/enum-devices", "/class", "System"])
    if not out.strip():
        return None
    return bool(re.search(r"vigem|nefarius", out, re.I))


# Detect ViGEmBus from its active Windows device or its driver-store package.
def _vigem_installed():
    """Detect ViGEmBus from its active Windows device or its driver-store package."""
    import re
    if _vigem_device_present() is True:
        return True
    out = _run_quiet(["pnputil", "/enum-drivers"])
    if re.search(r"vigembus|nefarius virtual gamepad", out, re.I):
        return True
    registry = _run_quiet(["reg", "query", r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", "/s"])
    return bool(re.search(r"nefarius virtual gamepad emulation bus driver", registry, re.I))


# Check the Windows memory-integrity setting used by driver troubleshooting.
def _memory_integrity_on():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity") as key:
            return bool(winreg.QueryValueEx(key, "Enabled")[0])
    except OSError:
        return False


# Ensure the vgamepad binding and its bundled ViGEmBus driver are available.
def _recover_vgamepad(force=False):
    """Ensure the vgamepad binding and its bundled ViGEmBus driver are available."""
    global VGAMEPAD_ERROR, VGAMEPAD_RESTART
    if vg is None:
        _load_vgamepad()
    first = VGAMEPAD_ERROR or ""
    driver_found = _vigem_installed()
    if not force and driver_found and vg is not None:
        VGAMEPAD_ERROR = None
        # Track whether virtual-controller setup needs a Windows restart.
        VGAMEPAD_RESTART = False
        return True
    if not force and driver_found:
        VGAMEPAD_ERROR = (first + "\nViGEmBus is already installed in Windows, so setup was skipped. "
                          "Restart Windows, or use 'Reinstall driver' if the controller still doesn't work.")
        return False
    if force:
        try:
            (CACHE_ROOT / "vigem_restart_pending.txt").unlink()
        except OSError:
            pass
    marker = _restart_marker_state()
    saved = _read_restart_marker()
    attempts = saved[1] if saved else 0
    if marker == "pending":                # already handled in this Windows session: don't touch anything
        # Track whether virtual-controller setup needs a Windows restart.
        VGAMEPAD_RESTART = bool(saved[2]) if saved else True
        if not VGAMEPAD_RESTART:
            VGAMEPAD_ERROR = first + "\nThe driver install failed earlier this session. Use 'Reinstall driver'." + VIGEM_HELP
        return False
    if attempts >= 2:                      # already tried twice: stop and explain instead of installing again
        VGAMEPAD_ERROR = first + VIGEM_HELP
        return False
    installed, err = _ensure_vigem_via_vgamepad()
    driver_found = _vigem_installed()
    if installed and driver_found and _load_vgamepad():
        return True
    present = _vigem_device_present()
    healthy = installed and driver_found
    _mark_restart_needed(attempts + 1, ok=healthy)
    if healthy:                            # Windows lists the driver: it may need a restart to start it
        # Track whether virtual-controller setup needs a Windows restart.
        VGAMEPAD_RESTART = True
        return False
    facts = [f"pip vgamepad install: {'completed' if installed else 'failed - ' + str(err)}",
             f"ViGEm device listed by Windows afterwards: {'no' if present is False else 'unknown' if present is None else 'yes'}",
             f"Driver package detected: {'yes' if driver_found else 'no'}",
             f"Memory integrity: {'ON' if _memory_integrity_on() else 'off'}"]
    VGAMEPAD_ERROR = (f"{first}\n" + "\n".join(facts) + VIGEM_HELP)
    return False
