import ctypes
import ctypes as C
import os
import sys
import threading
import time
from ctypes import wintypes as W
from pathlib import Path

from .macros import (
    LIMIT,
    MOUSE_DOWN,
    MOUSE_MESSAGES,
)


user32 = ctypes.windll.user32 if sys.platform == "win32" else None


# _POINT groups the state and behavior for this part of Nexora.
class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


# Cursor pos; delegates to _POINT, GetCursorPos, byref.
def cursor_pos():
    pt = _POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


# Set cursor pos.
def set_cursor_pos(x, y):
    return bool(user32.SetCursorPos(int(x), int(y)))


# Parse hotkey.
def parse_hotkey(text):
    bits = text.upper().replace('CONTROL', 'CTRL').split('+')
    if not bits or any(not bit for bit in bits): raise ValueError('Choose a complete hotkey.')
    mods, seen = 0, set()
    mapping = {'CTRL': 2, 'ALT': 1, 'SHIFT': 4, 'META': 8, 'WIN': 8}
    for bit in bits[:-1]:
        if bit not in mapping or bit in seen: raise ValueError('Invalid hotkey modifiers.')
        mods |= mapping[bit]; seen.add(bit)
    key = bits[-1]
    if len(key) == 1 and key.isascii() and key.isalnum(): vk = ord(key)
    elif key.startswith('F') and key[1:].isdigit() and 1 <= int(key[1:]) <= 24: vk = 111 + int(key[1:])
    else:
        vk = {'SPACE': 32, 'PAUSE': 19, 'INSERT': 45, 'DELETE': 46, 'HOME': 36,
              'END': 35, 'PGUP': 33, 'PGDOWN': 34, 'SCROLLLOCK': 145}.get(key)
        if vk is None: raise ValueError('Use a letter, number, function key or navigation key.')
    return mods, vk


# Hotkeys groups the state and behavior for this part of Nexora.
class Hotkeys:
    # Initialize Hotkeys, its stored state, and its existing connections.
    def __init__(self, bindings, callback):
        self.bindings, self.callback = bindings, callback
        self.stop, self.ready = threading.Event(), threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    # Run; delegates to WinDLL, items, parse_hotkey.
    def run(self):
        installed = []
        try:
            user = C.WinDLL('user32', use_last_error=True)
            user.RegisterHotKey.argtypes = [W.HWND, C.c_int, W.UINT, W.UINT]
            user.UnregisterHotKey.argtypes = [W.HWND, C.c_int]
            actions = {}
            for index, (action, text) in enumerate(self.bindings.items(), 1):
                mods, vk = parse_hotkey(text)
                if not user.RegisterHotKey(None, index, mods | 0x4000, vk):
                    raise RuntimeError(f'{text} is already in use. Choose another macro hotkey.')
                installed.append(index); actions[index] = action
            self.ready.set()
            msg = W.MSG()
            while not self.stop.is_set():
                while user.PeekMessageW(C.byref(msg), None, 0, 0, 1):
                    if msg.message == 0x312 and msg.wParam in actions:
                        self.callback(actions[msg.wParam])
                self.stop.wait(.01)
        except Exception as exc: self.error = str(exc)
        finally:
            self.ready.set()
            for index in installed: user.UnregisterHotKey(None, index)

    # Close; delegates to is_alive, join.
    def close(self):
        self.stop.set()
        if self.thread.is_alive(): self.thread.join(1)


# WindowsInput groups the state and behavior for this part of Nexora.
class WindowsInput:
    # Initialize WindowsInput, its stored state, and its existing connections.
    def __init__(self):
        self.user = C.WinDLL('user32', use_last_error=True)
        self.kernel = C.WinDLL('kernel32', use_last_error=True)
        self.user.GetForegroundWindow.restype = W.HWND
        self.user.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
        self.user.GetClientRect.argtypes = [W.HWND, C.POINTER(W.RECT)]
        self.user.ClientToScreen.argtypes = [W.HWND, C.POINTER(W.POINT)]
        self.kernel.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
        self.kernel.OpenProcess.restype = W.HANDLE
        self.kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
        self.kernel.CloseHandle.argtypes = [W.HANDLE]
        self.kernel.GetModuleHandleW.argtypes = [W.LPCWSTR]
        self.kernel.GetModuleHandleW.restype = W.HMODULE
        # MouseInput groups the state and behavior for this part of Nexora.
        class MouseInput(C.Structure):
            _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('data', W.DWORD), ('flags', W.DWORD), ('time', W.DWORD), ('extra', C.c_size_t)]
        # KeyInput groups the state and behavior for this part of Nexora.
        class KeyInput(C.Structure):
            _fields_ = [('vk', W.WORD), ('scan', W.WORD), ('flags', W.DWORD), ('time', W.DWORD), ('extra', C.c_size_t)]
        # Hardware groups the state and behavior for this part of Nexora.
        class Hardware(C.Structure):
            _fields_ = [('message', W.DWORD), ('low', W.WORD), ('high', W.WORD)]
        # Payload groups the state and behavior for this part of Nexora.
        class Payload(C.Union): _fields_ = [('mouse', MouseInput), ('key', KeyInput), ('hardware', Hardware)]
        # Input groups the state and behavior for this part of Nexora.
        class Input(C.Structure):
            _anonymous_ = ('payload',)
            _fields_ = [('type', W.DWORD), ('payload', Payload)]
        self.Input = Input
        self.user.SendInput.argtypes = [W.UINT, C.POINTER(Input), C.c_int]
        self.user.SendInput.restype = W.UINT
        self.held = []

    # Bounds now; delegates to RECT, POINT, GetClientRect.
    def bounds_now(self):
        rect, point = W.RECT(), W.POINT()
        if not self.user.GetClientRect(self.hwnd, C.byref(rect)) or not self.user.ClientToScreen(self.hwnd, C.byref(point)):
            raise RuntimeError('Cannot read the target window.')
        return point.x, point.y, rect.right, rect.bottom

    # Select; delegates to GetForegroundWindow, DWORD, GetWindowThreadProcessId.
    def select(self, ark_only, expected=''):
        self.hwnd = self.user.GetForegroundWindow()
        pid = W.DWORD(); self.user.GetWindowThreadProcessId(self.hwnd, C.byref(pid))
        if pid.value == os.getpid(): raise RuntimeError('Switch into the target application before the countdown ends.')
        handle = self.kernel.OpenProcess(0x1000, False, pid.value)
        try:
            buf, size = C.create_unicode_buffer(32768), W.DWORD(32768)
            if not handle or not self.kernel.QueryFullProcessImageNameW(handle, 0, buf, C.byref(size)):
                raise RuntimeError('Cannot identify the target application.')
            self.exe = Path(buf.value).name
        finally:
            if handle: self.kernel.CloseHandle(handle)
        if ark_only and self.exe.casefold() not in ('shootergame.exe', 'arkascended.exe'):
            raise RuntimeError('Focus ARK before starting, or turn off ARK only.')
        if expected and self.exe.casefold() != expected.casefold():
            raise RuntimeError('This macro was recorded in ' + expected + '. Focus that application first.')
        self.pid = pid.value
        self.bounds = self.bounds_now()
        if self.bounds[2] < 100 or self.bounds[3] < 100: raise RuntimeError('The target window is too small or minimised.')

    # Focused; delegates to GetForegroundWindow, DWORD, GetWindowThreadProcessId.
    def focused(self):
        if self.user.GetForegroundWindow() != self.hwnd: return False
        pid = W.DWORD(); self.user.GetWindowThreadProcessId(self.hwnd, C.byref(pid))
        return self.pid == pid.value and self.bounds_now() == self.bounds

    # Send; delegates to Input, SendInput, byref.
    def send(self, vk=0, scan=0, flags=0, mouse=False, data=0):
        value = self.Input(); value.type = 0 if mouse else 1
        if mouse: value.mouse.flags, value.mouse.data = flags, data
        else: value.key.vk, value.key.scan, value.key.flags = vk, scan, flags
        if self.user.SendInput(1, C.byref(value), C.sizeof(value)) != 1:
            raise RuntimeError('Windows blocked macro input. Check whether the target application is elevated.')

    # Emit; delegates to append, send, remove.
    def emit(self, event):
        if event['kind'] == 'key':
            token = ('key', event['vk'], event['scan'], event['extended'])
            down = event['down']; flags = (8 if event['scan'] else 0) | int(event['extended'])
            if down and token not in self.held: self.held.append(token)
            self.send(0 if event['scan'] else event['vk'], event['scan'], flags | (0 if down else 2))
            if not down and token in self.held: self.held.remove(token)
        else:
            message = event['message']
            if message not in MOUSE_DOWN.values():
                x, y, width, height = self.bounds
                if not self.user.SetCursorPos(x + min(width - 1, round(event['x'] * width)), y + min(height - 1, round(event['y'] * height))):
                    raise RuntimeError('Cannot position the mouse.')
            flags = {0x201: 2, 0x202: 4, 0x204: 8, 0x205: 16, 0x207: 32, 0x208: 64,
                     0x20A: 0x800, 0x20B: 0x80, 0x20C: 0x100, 0x20E: 0x1000}
            if message == 0x200: return
            data = (event['data'] >> 16) if message in (0x20B, 0x20C, 0x20A, 0x20E) else 0
            if message in (0x20A, 0x20E): data = C.c_int16(data).value & 0xFFFFFFFF
            token = ('mouse', message if message in MOUSE_DOWN else message - 1, data)
            if message in MOUSE_DOWN: self.held.append(token)
            self.send(flags=flags[message], mouse=True, data=data)
            if message in MOUSE_DOWN.values() and token in self.held: self.held.remove(token)

    # Release: notify the connected callbacks.
    def release(self):
        failures = []
        for token in list(reversed(self.held)):
            try:
                if token[0] == 'key':
                    _, vk, scan, extended = token
                    self.emit({'kind': 'key', 'vk': vk, 'scan': scan, 'extended': extended, 'down': False})
                else:
                    _, down, data = token
                    self.send(flags={0x201: 4, 0x204: 16, 0x207: 64, 0x20B: 0x100}[down], mouse=True, data=data)
                    self.held.remove(token)
            except Exception as exc: failures.append(str(exc))
        if failures: raise RuntimeError('Input release failed: ' + '; '.join(failures))


# Record; delegates to WINFUNCTYPE, clock, SetWindowsHookExW.
def record(adapter, stop, excluded_vks=(), movement=True, clock=time.perf_counter):
    user, hooks, events = adapter.user, [], []
    callback_type = C.WINFUNCTYPE(C.c_ssize_t, C.c_int, W.WPARAM, W.LPARAM)
    user.SetWindowsHookExW.argtypes = [C.c_int, callback_type, W.HINSTANCE, W.DWORD]
    user.SetWindowsHookExW.restype = W.HANDLE
    user.CallNextHookEx.argtypes = [W.HANDLE, C.c_int, W.WPARAM, W.LPARAM]
    user.CallNextHookEx.restype = C.c_ssize_t
    user.UnhookWindowsHookEx.argtypes = [W.HANDLE]
    # Key groups the state and behavior for this part of Nexora.
    class Key(C.Structure):
        _fields_ = [('vk', W.DWORD), ('scan', W.DWORD), ('flags', W.DWORD), ('time', W.DWORD), ('extra', C.c_size_t)]
    # Mouse groups the state and behavior for this part of Nexora.
    class Mouse(C.Structure):
        _fields_ = [('pt', W.POINT), ('data', W.DWORD), ('flags', W.DWORD), ('time', W.DWORD), ('extra', C.c_size_t)]
    keys, buttons, error = {}, {}, []
    start, last_move = clock(), [0.0]
    # Append; delegates to append, clock.
    def append(kind, **values):
        events.append({'kind': kind, 't': min(600, round(clock() - start, 6)), **values})
        if len(events) >= LIMIT - 512 or clock() - start >= 600:
            stop.set()
    # Active; delegates to is_set, focused.
    def active():
        if stop.is_set(): return False
        if not adapter.focused(): stop.set(); return False
        return True
    # Key hook; delegates to active, cast, POINTER.
    @callback_type
    def key_hook(code, message, address):
        try:
            if code >= 0 and active():
                k = C.cast(address, C.POINTER(Key)).contents
                if not k.flags & 0x10 and k.vk not in excluded_vks and k.vk not in (91, 92):
                    down, token = message in (0x100, 0x104), (int(k.vk), int(k.scan), bool(k.flags & 1))
                    if down: keys[token] = True
                    elif token not in keys: return user.CallNextHookEx(None, code, message, address)
                    else: keys.pop(token)
                    append('key', vk=token[0], scan=token[1], extended=token[2], down=down)
        except Exception as exc: error.append(str(exc)); stop.set()
        return user.CallNextHookEx(None, code, message, address)
    # Mouse hook; delegates to active, cast, POINTER.
    @callback_type
    def mouse_hook(code, message, address):
        try:
            if code >= 0 and active() and message in MOUSE_MESSAGES:
                m = C.cast(address, C.POINTER(Mouse)).contents
                if not m.flags & 1:
                    left, top, width, height = adapter.bounds
                    x, y = (m.pt.x - left) / width, (m.pt.y - top) / height
                    if not 0 <= x < 1 or not 0 <= y < 1: return user.CallNextHookEx(None, code, message, address)
                    token = (message if message in MOUSE_DOWN else message - 1, int(m.data) >> 16 if message in (0x20B, 0x20C) else 0)
                    if message in MOUSE_DOWN: buttons[token] = (int(m.data), x, y)
                    elif message in MOUSE_DOWN.values():
                        if token not in buttons: return user.CallNextHookEx(None, code, message, address)
                        buttons.pop(token)
                    if message != 0x200 or (movement and clock() - last_move[0] >= .01):
                        if message == 0x200: last_move[0] = clock()
                        append('mouse', message=int(message), data=int(m.data), x=x, y=y)
        except Exception as exc: error.append(str(exc)); stop.set()
        return user.CallNextHookEx(None, code, message, address)
    try:
        for hook_id, callback in ((13, key_hook), (14, mouse_hook)):
            handle = user.SetWindowsHookExW(hook_id, callback, adapter.kernel.GetModuleHandleW(None), 0)
            if not handle: raise C.WinError(C.get_last_error())
            hooks.append(handle)
        msg = W.MSG()
        while active() and clock() - start < 600 and len(events) < LIMIT - 512:
            while user.PeekMessageW(C.byref(msg), None, 0, 0, 1):
                user.TranslateMessage(C.byref(msg)); user.DispatchMessageW(C.byref(msg))
            stop.wait(.005)
    finally:
        for handle in hooks: user.UnhookWindowsHookEx(handle)
    if error: raise RuntimeError(error[0])
    end = min(600, round(clock() - start, 6))
    for vk, scan, extended in keys:
        events.append({'kind': 'key', 't': end, 'vk': vk, 'scan': scan, 'extended': extended, 'down': False})
    for (down, _), (data, x, y) in buttons.items():
        events.append({'kind': 'mouse', 't': end, 'message': MOUSE_DOWN[down], 'data': data, 'x': x, 'y': y})
    return events
