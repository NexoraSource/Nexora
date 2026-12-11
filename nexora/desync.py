import base64
import ctypes
import os
import subprocess
import threading
import time
from pathlib import Path

from .config import (
    APP_DATA_DIR,
)


# Windows Firewall connection block (used by the Desync page)
# ----------------------------------------------------------------------------
# One elevated PowerShell helper is started once and kept running. Nexora is
# already elevated (see the UAC relaunch near the top), so the helper inherits
# that and no second prompt appears. Each hotkey press is just one short line
# sent to the helper, so there is no PowerShell start-up delay.
#   1. Prepare:     the helper creates an outbound and an inbound Block rule for
#                   every ARK executable found (ARK 1, ARK 2, ...), all DISABLED.
#   2. Block:       the helper enables the rules and checks Windows' ACTIVE
#                   firewall policy; Nexora only reports "blocked" once Windows
#                   shows every rule on.
#   3. Unblock:     the helper disables the same rules and checks again. The
#                   rules stay available for the next toggle.
#   4. Close Nexora:  the helper removes the rules it created. It also does so if
#                   Nexora crashes, because its input pipe closes. A flag file
#                   lets the next launch clear rules left by a power cut.
# ============================================================================
_FW_GROUP = "Nexora Desync"


_FW_FLAG = APP_DATA_DIR / "nexora-desync-active.flag"


_FW_PROFILE_NAMES = {"domainauthenticated": "Domain", "private": "Private", "public": "Public"}


_FW_MAX_EXES = 8


def _fw_powershell_exe():
    root = os.environ.get("SystemRoot", r"C:\Windows")
    candidate = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(candidate) if candidate.is_file() else "powershell.exe"


def _fw_is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# The helper's program. It reads one command per line from stdin and answers on
# stdout. Commands:  <id>|PREPARE|<base64 of exe paths, one per line>
#                    <id>|SET|True or False        <id>|CLEAN
# Every answer ends with  @@<id>|OK  or  @@<id>|ERR|<message>.
_FW_HELPER_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch {}
$group = 'Nexora Desync'
$global:ruleNames = @()
function Send([string]$text) { [Console]::Out.WriteLine($text); [Console]::Out.Flush() }
function Remove-Rules {
    Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
}
function Report([string]$want) {
    $deadline = (Get-Date).AddSeconds(3)
    do {
        $rows = @(); $settled = $true
        $active = @{}
        if ($global:ruleNames.Count -gt 0) {
            Get-NetFirewallRule -PolicyStore ActiveStore -Name $global:ruleNames -ErrorAction SilentlyContinue |
                ForEach-Object { $active[$_.Name] = [string]$_.Enabled }
        }
        foreach ($r in @(Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue)) {
            $a = if ($active.ContainsKey($r.Name)) { $active[$r.Name] } else { 'Absent' }
            $rows += ('R|{0}|{1}|{2}|{3}|{4}' -f $r.Name, [string]$r.Enabled, [string]$r.Action, [string]$r.Direction, $a)
            if ($want -eq 'True') { if ($a -ne 'True') { $settled = $false } }
            elseif ($want -eq 'False') { if ($a -eq 'True') { $settled = $false } }
        }
        if (-not $settled) { Start-Sleep -Milliseconds 100 }
    } while (-not $settled -and (Get-Date) -lt $deadline)
    foreach ($row in $rows) { Send $row }
}
# Load the firewall module now so the first real command is quick.
$null = Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue
Send 'READY'
while ($true) {
    $line = [Console]::In.ReadLine()
    if ($null -eq $line) { break }
    $p = $line.Split('|')
    if ($p.Count -lt 2) { continue }
    $id = $p[0]
    try {
        switch ($p[1]) {
            'PREPARE' {
                $encoded = $p[2]
                $text = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded))
                $paths = @($text.Split("`n") | Where-Object { $_ })
                Remove-Rules
                $global:ruleNames = @()
                $i = 1
                foreach ($path in $paths) {
                    foreach ($d in 'Outbound', 'Inbound') {
                        $name = 'NexoraDesync-{0}-{1}' -f $i, $d
                        $null = New-NetFirewallRule -Name $name -DisplayName ('Nexora Desync ARK {0} {1}' -f $i, $d) -Group $group -Direction $d -Action Block -Program $path -Profile Any -Enabled False
                        $global:ruleNames += $name
                    }
                    $i++
                }
                foreach ($c in @(Get-NetConnectionProfile -ErrorAction SilentlyContinue)) { Send ('C|' + [string]$c.NetworkCategory) }
                foreach ($f in @(Get-NetFirewallProfile)) { Send ('P|{0}|{1}' -f $f.Name, [string]$f.Enabled) }
                Report 'None'
                Send ('@@' + $id + '|OK')
            }
            'SET' {
                if ($global:ruleNames.Count -eq 0) { throw 'The firewall rules are missing.' }
                $want = $p[2]
                if ($want -eq 'True') { Set-NetFirewallRule -Name $global:ruleNames -Enabled True }
                else { Set-NetFirewallRule -Name $global:ruleNames -Enabled False }
                Report $want
                Send ('@@' + $id + '|OK')
            }
            'CLEAN' {
                Remove-Rules
                $global:ruleNames = @()
                Send ('@@' + $id + '|OK')
            }
            default { Send ('@@' + $id + '|ERR|Unknown command') }
        }
    } catch {
        Send ('@@' + $id + '|ERR|' + ($_.Exception.Message -replace '[\r\n]+', ' '))
    }
}
# Nexora closed (or crashed): remove the rules.
Remove-Rules
'''


def _fw_oneshot_cleanup():
    """Slow fallback: remove the rules with a throw-away PowerShell (used only if the helper is gone)."""
    script = ("Get-NetFirewallRule -Group '" + _FW_GROUP + "' -ErrorAction SilentlyContinue"
              " | Remove-NetFirewallRule -ErrorAction SilentlyContinue")
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        subprocess.run([_fw_powershell_exe(), "-NoLogo", "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
                       capture_output=True, timeout=45, stdin=subprocess.DEVNULL,
                       creationflags=0x08000000)
        return True
    except Exception:
        return False


# The long-running elevated PowerShell helper and its line protocol.
class _FirewallShell:
    def __init__(self, command=None):
        self._command = command
        self._proc = None
        self._lines = None
        self._next_id = 0

    @property
    def alive(self):
        return self._proc is not None and self._proc.poll() is None

    def _read_loop(self, proc, lines):
        try:
            for raw in iter(proc.stdout.readline, b""):
                lines.put(raw.decode("utf-8", "replace").rstrip("\r\n"))
        except (OSError, ValueError):
            pass
        lines.put(None)

    def start(self, timeout=25):
        import queue
        if self.alive:
            return True, ""
        command = self._command
        if command is None:
            encoded = base64.b64encode(_FW_HELPER_SCRIPT.encode("utf-16-le")).decode("ascii")
            command = [_fw_powershell_exe(), "-NoLogo", "-NoProfile", "-NonInteractive",
                       "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded]
        try:
            self._proc = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=0x08000000, bufsize=0)  # CREATE_NO_WINDOW
        except OSError as exc:
            self._proc = None
            return False, "Could not start PowerShell: " + str(exc)
        self._lines = queue.Queue()
        threading.Thread(target=self._read_loop, args=(self._proc, self._lines),
                         daemon=True, name="nexora-fw-reader").start()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                line = self._lines.get(timeout=0.25)
            except queue.Empty:
                continue
            if line is None:
                break
            if line.strip() == "READY":
                return True, ""
        self.close()
        return False, "The firewall helper did not start."

    def request(self, command, argument="", timeout=20):
        """Send one command. Returns (ok, lines, error); lines are the answer lines before the final marker."""
        import queue
        if not self.alive:
            return False, [], "The firewall helper is not running."
        self._next_id += 1
        ident = str(self._next_id)
        try:
            self._proc.stdin.write((ident + "|" + command + "|" + argument + "\n").encode("utf-8"))
            self._proc.stdin.flush()
        except (OSError, ValueError):
            return False, [], "The firewall helper stopped responding."
        marker = "@@" + ident + "|"
        collected = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                line = self._lines.get(timeout=0.25)
            except queue.Empty:
                continue
            if line is None:
                return False, collected, "The firewall helper stopped."
            if line.startswith(marker):
                result = line[len(marker):]
                if result.startswith("OK"):
                    return True, collected, ""
                return False, collected, result[4:] if result.startswith("ERR|") else result
            collected.append(line)
        return False, collected, "Windows took too long to answer."

    def close(self, wait=6):
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            proc.stdin.close()  # The helper sees end-of-input, removes the rules and exits.
        except (OSError, ValueError):
            pass
        try:
            proc.wait(timeout=wait)
        except Exception:
            try:
                proc.kill()
            except OSError:
                pass


def _fw_parse(lines):
    report = {"rules": [], "categories": [], "profiles": {}}
    for raw in lines:
        line = raw.strip()
        if line.startswith("R|"):
            parts = line.split("|")
            if len(parts) >= 6:
                report["rules"].append(tuple(parts[1:6]))
        elif line.startswith("C|"):
            report["categories"].append(line[2:].strip())
        elif line.startswith("P|"):
            parts = line.split("|")
            if len(parts) >= 3:
                report["profiles"][parts[1].strip()] = parts[2].strip()
    return report


def _fw_profile_problem(report):
    for category in report["categories"]:
        profile = _FW_PROFILE_NAMES.get(category.casefold())
        if profile and report["profiles"].get(profile, "True").casefold() == "false":
            return f"Windows Firewall is turned off for the {profile} network profile, so it cannot block anything."
    return ""


def _fw_evaluate(report, expected_rules, blocked):
    """(ok, message): do Windows' own readings show the wanted state?"""
    rules = report["rules"]
    if not rules or len(rules) < expected_rules:
        return False, "Some of the firewall rules are missing."
    for _name, persisted, action, _direction, active in rules:
        if blocked:
            if action.casefold() != "block":
                return False, "A firewall rule is not set to Block."
            if persisted.casefold() != "true" or active.casefold() != "true":
                return False, "Windows has not applied the block."
        else:
            if persisted.casefold() != "false" or active.casefold() == "true":
                return False, "Windows is still applying the block."
    return True, ""


# Creates, enables, verifies and removes the firewall rules through the helper.
class ConnectionBlocker:
    def __init__(self, shell=None, is_admin=_fw_is_admin, flag_path=None, oneshot_cleanup=_fw_oneshot_cleanup):
        self._shell = shell if shell is not None else _FirewallShell()
        self._is_admin = is_admin
        self._oneshot_cleanup = oneshot_cleanup
        self._flag = Path(flag_path) if flag_path else _FW_FLAG
        self._lock = threading.RLock()
        self._paths = ()
        self._profile_problem = ""
        self._ready = False
        self._blocked = False
        self._touched = False

    @property
    def ready(self):
        return self._ready and self._shell.alive

    @property
    def blocked(self):
        return self._blocked

    def _write_flag(self):
        try:
            self._flag.parent.mkdir(parents=True, exist_ok=True)
            self._flag.write_text("blocked", encoding="utf-8")
        except OSError:
            pass

    def _remove_flag(self):
        try:
            self._flag.unlink()
        except OSError:
            pass

    def _prepare_locked(self, paths):
        paths = tuple(paths)[:_FW_MAX_EXES]
        if not paths:
            return False, "ARK's executable was not found."
        if not self._is_admin():
            return False, "Nexora needs administrator rights to change Windows Firewall."
        if self._ready and self._shell.alive and paths == self._paths:
            return True, "Firewall rules are ready."
        self._touched = True
        self._ready = False
        ok, error = self._shell.start()
        if not ok:
            return False, error
        argument = base64.b64encode("\n".join(paths).encode("utf-8")).decode("ascii")
        ok, lines, error = self._shell.request("PREPARE", argument, timeout=40)
        if not ok:
            return False, "Could not create the firewall rules: " + error
        report = _fw_parse(lines)
        if len(report["rules"]) < len(paths) * 2:
            return False, "Windows did not keep the new firewall rules."
        self._profile_problem = _fw_profile_problem(report)
        self._paths = paths
        self._ready = True
        self._blocked = False
        return True, f"Prepared {len(paths) * 2} block rules for {len(paths)} game file(s). They stay off until you block."

    def _apply(self, blocked):
        ok, lines, error = self._shell.request("SET", "True" if blocked else "False")
        if not ok:
            return False, error
        ok, message = _fw_evaluate(_fw_parse(lines), len(self._paths) * 2, blocked)
        if ok and blocked and self._profile_problem:
            return False, self._profile_problem
        return ok, message

    def prepare(self, paths):
        with self._lock:
            return self._prepare_locked(paths)

    def block(self, paths):
        with self._lock:
            ok, message = self._prepare_locked(paths)
            if not ok:
                return False, message
            self._write_flag()
            ok, message = self._apply(True)
            if ok:
                self._blocked = True
                return True, "Connection blocked. Windows confirmed the rules are active."
            lifted, _ = self._apply(False)  # Never leave a half-applied block behind.
            if lifted:
                self._remove_flag()
            return False, "The block was not applied: " + message

    def unblock(self):
        with self._lock:
            if not self._ready or not self._shell.alive:
                ok, message = self.cleanup()
                return ok, "Connection restored." if ok else message
            ok, message = self._apply(False)
            if ok:
                self._blocked = False
                self._remove_flag()
                return True, "Connection restored. Windows confirmed the block is lifted."
            return False, "Could not confirm the block was lifted: " + message + " Press the hotkey again to retry."

    def cleanup(self):
        """Remove every rule Nexora created and stop the helper. Safe to call at any time."""
        with self._lock:
            if self._shell.alive:
                self._shell.request("CLEAN", "", timeout=15)
                self._shell.close()
            elif self._touched or self._flag.exists():
                self._oneshot_cleanup()
            self._ready = False
            self._blocked = False
            self._paths = ()
            self._remove_flag()
            return True, ""

    def recover(self):
        """If an earlier run left the block on (crash, power cut), remove it in the background."""
        if not self._flag.exists():
            return

        with self._lock:
            self._oneshot_cleanup()
            self._remove_flag()
