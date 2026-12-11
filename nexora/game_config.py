import os
import re
import tempfile
from pathlib import Path


# The inventory-opening-delay option only changes these two values in the
# Engine.Engine section. Restores patch these values back and preserve the rest
# of BaseEngine.ini, since other Nexora features and user settings share the file.
_INVENTORY_DELAY_KEYS = ('InitialButtonRepeatDelay', 'ButtonRepeatDelay')


_INVENTORY_DELAY_APPLIED_VALUE = '0.000001'


def _inventory_delay_decode(raw):
    if raw.startswith(b'\xff\xfe') or raw.startswith(b'\xfe\xff'):
        return raw.decode('utf-16'), 'utf-16'
    if raw.startswith(b'\xef\xbb\xbf'):
        return raw.decode('utf-8-sig'), 'utf-8-sig'
    try:
        return raw.decode('utf-8'), 'utf-8'
    except UnicodeDecodeError:
        return raw.decode('cp1252'), 'cp1252'


def _inventory_delay_positions(text):
    lines = text.splitlines(keepends=True)
    # ARK's BaseEngine.ini uses the class-qualified section name. Accept the
    # older short spelling too, but require exactly one matching section so we
    # never patch an ambiguous block.
    section_pattern = re.compile(
        r'^\s*\[\s*(?:/Script/)?Engine\.Engine\s*\]\s*(?:[;#].*)?(?:\r?\n)?$',
        re.I,
    )
    sections = [i for i, line in enumerate(lines) if section_pattern.match(line)]
    if len(sections) != 1:
        raise RuntimeError('BaseEngine.ini must contain exactly one [/Script/Engine.Engine] section.')
    start = sections[0] + 1
    end = next((i for i in range(start, len(lines))
                if re.match(r'^\s*\[[^\]]+\]', lines[i])), len(lines))
    positions = {}
    for key in _INVENTORY_DELAY_KEYS:
        matches = []
        pattern = re.compile(r'^\s*' + re.escape(key) + r'\s*=', re.I)
        for index in range(start, end):
            if not pattern.match(lines[index]):
                continue
            clean = lines[index].rstrip('\r\n')
            match = re.match(r'^\s*' + re.escape(key) + r'\s*=\s*(.*)$', clean, re.I)
            rhs = match.group(1) if match else ''
            comment_at = min((position for position in (rhs.find(';'), rhs.find('#')) if position >= 0), default=len(rhs))
            value = rhs[:comment_at].strip()
            if not value:
                raise RuntimeError(f'{key} has no value in [Engine.Engine].')
            matches.append((index, value))
        if len(matches) != 1:
            raise RuntimeError(f'Expected exactly one {key} setting in [Engine.Engine].')
        positions[key] = matches[0]
    return lines, positions


def _inventory_delay_values(text):
    _lines, positions = _inventory_delay_positions(text)
    return {key: positions[key][1] for key in _INVENTORY_DELAY_KEYS}


def _inventory_delay_replace(text, values):
    lines, positions = _inventory_delay_positions(text)
    for key in _INVENTORY_DELAY_KEYS:
        index, _old = positions[key]
        line = lines[index]
        newline = '\r\n' if line.endswith('\r\n') else ('\n' if line.endswith('\n') else '')
        content = line[:-len(newline)] if newline else line
        match = re.match(r'^([ \t]*' + re.escape(key) + r'[ \t]*=[ \t]*)(.*)$', content, re.I)
        rhs = match.group(2)
        comment_at = min((position for position in (rhs.find(';'), rhs.find('#')) if position >= 0), default=len(rhs))
        before_comment, comment = rhs[:comment_at], rhs[comment_at:]
        trailing = before_comment[len(before_comment.rstrip(' \t')):]
        lines[index] = match.group(1) + str(values[key]) + trailing + comment + newline
    return ''.join(lines)


def _inventory_delay_atomic_write(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', prefix=path.name + '.', suffix='.tmp',
                                         dir=str(path.parent), delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(str(temporary), str(path))
    finally:
        if temporary is not None and temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass
