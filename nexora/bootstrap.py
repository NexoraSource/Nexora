import ctypes
import faulthandler
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

from .config import (
    IS_PACKAGED,
    LAUNCHER_PATH,
)


# Startup diagnostics are written to a local temporary log, including silent .pyw failures.
_STARTUP_LOG = Path(os.environ.get("TEMP", tempfile.gettempdir())) / "Nexora-startup.log"

def _startup_log(stage: str, error=None):
    try:
        detail = ""
        if error is not None:
            detail = "\n" + "".join(traceback.format_exception(type(error), error, error.__traceback__))
        with _STARTUP_LOG.open("a", encoding="utf-8") as stream:
            stream.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {stage}{detail}\n")
    except Exception:
        pass


# Record an exception raised during startup and show its log location.
def _early_excepthook(exc_type, exc, tb):
    _startup_log("Unhandled startup error", exc)
    try:
        ctypes.windll.user32.MessageBoxW(0, "Nexora stopped while starting. Details were saved to:\n\n"
                                         + str(_STARTUP_LOG), "Nexora - startup error", 0x10)
    except Exception:
        pass

def _fatal(msg: str):
    """Show an error box even when there is no console."""
    try:
        ctypes.windll.user32.MessageBoxW(0, msg, "Nexora", 0x10)
    except Exception:
        pass

REQUIRED_PACKAGES = (            # (import name, pip name)
    ("PyQt6", "PyQt6"), ("keyboard", "keyboard"), ("vgamepad", "vgamepad"),
    ("numpy", "numpy"), ("PIL", "Pillow"), ("pytesseract", "pytesseract"),
)


# Check required Python imports and install missing packages for source runs.
def _ensure_packages():
    missing = [pip for mod, pip in REQUIRED_PACKAGES if importlib.util.find_spec(mod) is None]
    if not missing:
        return
    if IS_PACKAGED:
        _fatal("This packaged build is missing required components: " + ", ".join(missing) +
               ". Rebuild or reinstall the application.")
        sys.exit(1)
    ctypes.windll.user32.MessageBoxW(
        0, "Nexora needs to install: " + ", ".join(missing) + ".\n\n"
           "Click OK and wait. This can take a minute or two, and the app opens by itself afterwards.",
        "Nexora - first-time setup", 0x40)
    last_error = ""
    source_options = ["--no-binary=vgamepad"] if "vgamepad" in missing else []
    for attempt in (missing, ["--user", *missing]):
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                            *source_options, *attempt],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           creationflags=0x08000000)         # no console window
        if r.returncode == 0:
            break
        last_error = (r.stderr or r.stdout or "")[-600:]
    importlib.invalidate_caches()
    still = [pip for mod, pip in REQUIRED_PACKAGES if importlib.util.find_spec(mod) is None]
    if still:
        _fatal("Couldn't install: " + ", ".join(still) + ".\n\n" + last_error +
               "\nCheck your internet connection, then open the tool again.")
        sys.exit(1)

def main() -> None:
    with _STARTUP_LOG.open("a", encoding="utf-8") as fault_stream:
        faulthandler.enable(file=fault_stream, all_threads=True)
        try:
            _start()
        finally:
            faulthandler.disable()


def _start() -> None:
    sys.excepthook = _early_excepthook

    _startup_log("Process started: " + str(sys.argv[0] if sys.argv else "(no script argument)"))

    if sys.platform != "win32":
        _fatal("This only works on Windows.")
        sys.exit(1)

    # A Python script cannot carry its own Windows execution-level manifest. Ask
    # Windows to relaunch it through UAC instead. Packaged builds already request
    # elevation in their executable manifest, so they pass this check directly.
    try:
        _is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception as _admin_check_error:
        _startup_log("Could not check administrator status", _admin_check_error)
        _fatal("Nexora could not check whether it has administrator rights.")
        sys.exit(1)

    if not _is_admin:
        _script_path = LAUNCHER_PATH
        _arguments = subprocess.list2cmdline([str(_script_path), *sys.argv[1:]])
        _shell_execute = ctypes.windll.shell32.ShellExecuteW
        _shell_execute.argtypes = (
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
            ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int,
        )
        _shell_execute.restype = ctypes.c_void_p
        _elevation_result = _shell_execute(
            None, "runas", sys.executable, _arguments, str(_script_path.parent), 1
        )
        if _elevation_result and _elevation_result > 32:
            sys.exit(0)
        if _elevation_result == 5:  # The user declined or cancelled the UAC prompt.
            sys.exit(0)
        _fatal(f"Nexora could not restart with administrator rights (Windows error {_elevation_result}).")
        sys.exit(1)

    _startup_log("Checking required packages")
    _ensure_packages()
    _startup_log("Required packages available")

    from .ui import run

    _startup_log("Running as main script")
    run()
