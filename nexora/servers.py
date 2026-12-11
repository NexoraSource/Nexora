import time
from pathlib import Path

from .steam import (
    _steam_favorites_file,
)


# Parse A2S info.
def _parse_a2s_info(data):
    """Read server name and player counts from a Source A2S_INFO response."""
    if len(data) < 6 or data[4:5] != b"I":
        return None
    cursor = 6
    strings = []
    for _ in range(4):  # server name, map, folder, game
        stop = data.find(b"\x00", cursor)
        if stop < 0:
            return None
        strings.append(data[cursor:stop].decode("utf-8", "ignore").strip())
        cursor = stop + 1
    # App ID (2 bytes), player count, max players, bot count.
    if len(data) <= cursor + 4:
        return None
    players, maximum = data[cursor + 2], data[cursor + 3]
    return strings[0], players, maximum


# Query a server endpoint for its Steam A2S server information.
def a2s_server_info(host, port, wait=3.0, extra_ports=(), preferred_port=None):
    """Query A2S_INFO for server name and public player counts.

    When Steam identifies this instance's query port, query only that endpoint so
    another ARK server sharing the same IP cannot supply its count.
    """
    import socket
    request = b"\xff\xff\xff\xffTSource Engine Query\x00"
    ip = socket.gethostbyname(host)
    if preferred_port is not None:
        ports = [int(preferred_port)]
    else:
        ports = list(dict.fromkeys([*extra_ports, port, port + 1, port - 1, port + 2, port - 2, port + 3,
                                    port + 4, port + 5, port + 10,
                                    *range(27015, 27051), *range(7777, 7790), *range(27000, 27400),
                                    *range(port - 20, port + 21)]))
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.4)
    try:
        try:
            sock.ioctl(socket.SIO_UDP_CONNRESET, False)
        except Exception:
            pass
        for query_port in ports:
            try:
                sock.sendto(request, (ip, query_port))
            except OSError:
                pass
        end = time.monotonic() + wait
        while time.monotonic() < end:
            try:
                data, sender = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except ConnectionResetError:
                continue
            except OSError:
                break
            if preferred_port is not None and sender[1] != int(preferred_port):
                continue
            kind = data[4:5]
            if kind == b"A" and len(data) >= 9:
                sock.sendto(request + data[5:9], sender)
            elif kind == b"I":
                info = _parse_a2s_info(data)
                if info is not None:
                    return info
    finally:
        sock.close()
    return None


# Query a server endpoint for the connected-player count.
def a2s_player_count(host, query_port, wait=2.0):
    """Count players from A2S_PLAYER (the real list). ARK's A2S_INFO count is unreliable."""
    import socket
    request = b"\xff\xff\xff\xffU"
    addr = (socket.gethostbyname(host), int(query_port))
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.4)
    try:
        try:
            sock.ioctl(socket.SIO_UDP_CONNRESET, False)
        except Exception:
            pass
        sock.sendto(request + b"\xff\xff\xff\xff", addr)
        end = time.monotonic() + wait
        challenged = False
        while time.monotonic() < end:
            try:
                data, sender = sock.recvfrom(4096)
            except (socket.timeout, ConnectionResetError):
                continue
            except OSError:
                return None
            if sender[1] != addr[1]:
                continue
            kind = data[4:5]
            if kind == b"A" and len(data) >= 9 and not challenged:
                sock.sendto(request + data[5:9], addr)
                challenged = True
            elif kind == b"D" and len(data) >= 6:
                count, pos, named = data[5], 6, 0
                for _ in range(count):
                    if pos >= len(data):
                        break
                    pos += 1                                  # index byte
                    stop = data.find(b"\x00", pos)
                    if stop < 0:
                        break
                    if data[pos:stop].strip():
                        named += 1
                    pos = stop + 1 + 8                        # score + duration
                return named
    finally:
        sock.close()
    return None


# Measure the round-trip time for a Steam server query.
def a2s_ping(host, query_port, wait=1.5):
    """Measure the Steam/A2S UDP round trip used by the game server.

    Many ARK hosts block normal ICMP ping while their query port remains reachable.
    """
    import socket
    request = b"\xff\xff\xff\xffTSource Engine Query\x00"
    addr = (socket.gethostbyname(host), int(query_port))
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.3)
    started = time.monotonic()
    try:
        try:
            sock.ioctl(socket.SIO_UDP_CONNRESET, False)
        except Exception:
            pass
        sock.sendto(request, addr)
        deadline = started + wait
        challenged = False
        while time.monotonic() < deadline:
            try:
                data, sender = sock.recvfrom(4096)
            except (socket.timeout, ConnectionResetError):
                continue
            except OSError:
                return None
            if sender[0] != addr[0] or sender[1] != addr[1]:
                continue
            kind = data[4:5]
            if kind == b"A" and len(data) >= 9 and not challenged:
                sock.sendto(request + data[5:9], addr)
                challenged = True
            elif kind == b"I":
                return max(1, round((time.monotonic() - started) * 1000))
    finally:
        sock.close()
    return None


# Name Steam's server browser saved for this IP (favorites/history), or None.
def steam_query_endpoints(ip):
    """No external server directory is queried in the source edition."""
    return []


def steam_favorites_name(ip):
    """Name Steam's server browser saved for this IP (favorites/history), or None."""
    import re
    try:
        folder = _steam_favorites_file()
        if folder is None:
            return None
        base = Path(folder).parent
        files = [f for f in base.glob("serverbrowser*.vdf")]
    except Exception:
        return None
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for block in re.findall(r'\{([^{}]*)\}', text):
            addr = re.search(r'"(?:address|addr)"\s+"([^"]+)"', block, re.I)
            name = re.search(r'"name"\s+"([^"]+)"', block, re.I)
            if addr and name and addr.group(1).split(":")[0] == ip:
                found = name.group(1).strip()
                if found and not re.fullmatch(r"[\d.]+(?::\d+)?", found):   # skip "name" that is just the IP
                    return found
    return None


def battlemetrics_server_name(ip, port):
    """No external server directory is queried in the source edition."""
    return None


# Describe the CURRENT ARK session from the tail of ShooterGame.log.
def ark_session_text(log, name_lookup=None):
    """Describe the CURRENT ARK session from the tail of ShooterGame.log.

    Only text after the most recent connect/travel line is used, so an old server name
    or single-player marker can't override where you are now."""
    import re
    starts = [m.start() for m in re.finditer(r"(?im)^.*LogNet:\s*Browse:", log)]
    seg = log[starts[-1]:] if starts else log
    load_map = r"(?im)LogLoad:\s*LoadMap:\s*(?:[^\s/]+:\d+)?(?:/Game/Maps/)?([^?\s/]+)"
    maps = re.findall(load_map, seg) or re.findall(load_map, log)
    map_name = maps[-1].removesuffix("_Persistent") if maps else ""
    suffix = f" · {map_name}" if map_name else ""

    browse = re.search(r"(?im)LogNet:\s*Browse:\s*([^\r\n]+)", seg)
    target = browse.group(1).strip() if browse else ""
    host = re.match(r"^((?:steam\.)?[A-Za-z0-9][A-Za-z0-9.\-]*)(?::(\d+))?/", target)
    online = bool(host) and not target.lower().startswith("/game/")
    low = seg.lower()
    local = (not online) and (bool(target) or any(
        t in low for t in ("?listen", "standalone", "singleplayer", "single player")))

    if online:
        names = re.findall(r"(?im)(?:SessionName|Session Name|Server Name)\s*[=:]\s*([^\r\n?]+)", seg)
        for name in reversed(names):
            name = name.strip().strip('"')
            if name and name.lower() not in ("none", "unknown"):
                return name[:80]
        address = host.group(1) + (f":{host.group(2)}" if host.group(2) else "")
        if name_lookup and host.group(2) and not host.group(1).startswith("steam."):
            found = name_lookup(address)
            if found:
                return found[:80]
        return f"Server {address}"[:80] + suffix
    if local:
        return "Single-player" + suffix
    if re.search(r"(?im)LogNet:\s*Join succeeded", seg):
        return "Online server" + suffix
    if map_name:
        # A loaded map without an online Browse target is a local ARK session.
        return "Single-player" + suffix
    return "Session not identified"
