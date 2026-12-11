import math
import time


# Mouse-hook message pairs used to match presses with their releases.
MOUSE_DOWN = {0x201: 0x202, 0x204: 0x205, 0x207: 0x208, 0x20B: 0x20C}


MOUSE_MESSAGES = {0x200, *MOUSE_DOWN, *MOUSE_DOWN.values(), 0x20A, 0x20E}


# Maximum recorded macro event count used by the existing macro code.
LIMIT = 100000


# Validate macro.
def validate_macro(value):
    if not isinstance(value, dict) or value.get('version') != 1:
        raise ValueError('Unsupported macro file.')
    if not isinstance(value.get('name'), str) or not 1 <= len(value['name'].strip()) <= 80:
        raise ValueError('Enter a macro name (1–80 characters).')
    if not isinstance(value.get('target'), str) or not 1 <= len(value['target']) <= 260:
        raise ValueError('The macro has no target application.')
    events = value.get('events')
    if not isinstance(events, list) or not 1 <= len(events) <= LIMIT:
        raise ValueError('The macro needs 1–100,000 input events.')
    previous, keys, buttons = 0.0, set(), set()
    for e in events:
        if not isinstance(e, dict): raise ValueError('Invalid input event.')
        t = e.get('t')
        if type(t) not in (float, int) or not math.isfinite(t) or not previous <= t <= 600:
            raise ValueError('Invalid macro timing (maximum 10 minutes).')
        previous = t
        if e.get('kind') == 'key':
            if (type(e.get('vk')) is not int or not 1 <= e['vk'] <= 255
                    or type(e.get('scan')) is not int or not 0 <= e['scan'] <= 65535
                    or type(e.get('extended')) is not bool or type(e.get('down')) is not bool):
                raise ValueError('Invalid keyboard input.')
            token = (e['vk'], e['scan'], e['extended'])
            if e['down']: keys.add(token)
            elif token not in keys: raise ValueError('A key release has no matching press.')
            else: keys.remove(token)
        elif e.get('kind') == 'mouse':
            if type(e.get('message')) is not int or e['message'] not in MOUSE_MESSAGES:
                raise ValueError('Unsupported mouse input.')
            for axis in ('x', 'y'):
                if type(e.get(axis)) not in (int, float) or not math.isfinite(e[axis]) or not 0 <= e[axis] < 1:
                    raise ValueError('A mouse position is outside the target window.')
            if type(e.get('data')) is not int or not 0 <= e['data'] <= 0xFFFFFFFF:
                raise ValueError('Invalid mouse data.')
            message = e['message']
            button = (message if message in MOUSE_DOWN else message - 1, e['data'] >> 16 if message in (0x20B, 0x20C) else 0)
            if message in (0x20B, 0x20C) and button[1] not in (1, 2):
                raise ValueError('Invalid side mouse button.')
            if message in MOUSE_DOWN: buttons.add(button)
            elif message in MOUSE_DOWN.values():
                if button not in buttons: raise ValueError('A mouse release has no matching press.')
                buttons.remove(button)
        else: raise ValueError('Unsupported macro action.')
    if keys or buttons: raise ValueError('The macro ends with held inputs. Record it again.')
    return value


# Wait active; delegates to clock, is_set, InterruptedError.
def wait_active(seconds, adapter, stop, clock=time.perf_counter):
    deadline = clock() + seconds
    while True:
        if stop.is_set(): raise InterruptedError('Stopped.')
        if not adapter.focused(): raise InterruptedError('Stopped: target window lost focus or changed size.')
        remaining = deadline - clock()
        if remaining <= 0: return
        stop.wait(min(.01, remaining))


# Playback: refresh the displayed controls; notify the connected callbacks.
def playback(macro, adapter, stop, repeats=1, speed=1.0, gap=0, update=lambda _: None, clock=time.perf_counter):
    validate_macro(macro)
    if type(repeats) is not int or not 0 <= repeats <= 9999 or not .25 <= speed <= 4 or not 0 <= gap <= 60:
        raise ValueError('Invalid playback settings.')
    cycles = 0
    try:
        while repeats == 0 or cycles < repeats:
            update('Playing — loop ' + str(cycles + 1))
            start = clock()
            for event in macro['events']:
                wait_active(max(0, start + event['t'] / speed - clock()), adapter, stop, clock)
                adapter.emit(event)
            adapter.release()
            cycles += 1
            if repeats == 0 or cycles < repeats: wait_active(gap, adapter, stop, clock)
        return cycles
    finally: adapter.release()
