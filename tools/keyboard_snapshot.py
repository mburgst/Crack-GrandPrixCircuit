"""Set emulated keys through VICE's KEYBOARD snapshot module, without C64 RAM edits.

Format reference: VICE-Team/svn-mirror, vice/src/keyboard.c,
keyboard_snapshot_write_module/read_module (KEYBOARD version1.1).
https://github.com/VICE-Team/svn-mirror/blob/main/vice/src/keyboard.c
The binary monitor keyboard-feed command only fills the KERNAL text buffer.
This helper instead exercises native CIA keyboard-matrix reads. It is an
emulator input fixture, not a physical host-keyboard/hardware qualification.
"""
from pathlib import Path
import hashlib
import struct

KEYS = {'F1': (0, 4), 'F3': (0, 5), 'F5': (0, 6), 'F7': (0, 3),
        '1': (7, 0), '2': (7, 3), 'LEFT_ARROW': (7, 1),
        'COMMODORE': (7, 5), 'C=': (7, 5), 'S': (1, 5),
        'Y': (3, 1), 'N': (4, 7),
        'RUN_STOP': (7, 7), 'SPACE': (7, 4), 'D': (2, 2)}
KEYS.update({'RETURN':(0,1),'3':(1,0),'4':(1,3),'5':(2,0),'6':(2,3),
             '7':(3,0),'8':(3,3),'9':(4,0),'H':(3,5)})
KEYS.update({'B':(3,4),'V':(3,7),'R':(2,1),'E':(1,6)})
KEYS.update({'I':(4,1),'J':(4,2),'K':(4,5),'L':(5,2),
             'A':(1,2),'Z':(1,4),'T':(2,6),'F':(2,5),
             'LEFT_SHIFT':(1,7),'RIGHT_SHIFT':(6,4),
             'CURSOR_RIGHT':(0,2),'CURSOR_DOWN':(0,7)})
KEYS.update({'CURSOR_DOWN':(0,7),'CURSOR_RIGHT':(0,2),
             'LEFT_SHIFT':(1,7),'RIGHT_SHIFT':(6,4),
             'A':(1,2),'Z':(1,4)})
KEYS.update({'Q':(7,6),'W':(1,1),'G':(3,2),'X':(2,7),
             'C':(2,4),'U':(3,6),'O':(4,6),'P':(5,1),
             'M':(4,4),'0':(4,3),'DELETE':(0,0)})


def set_keys(vice, folder: Path, tag: str, names=()):
    before = folder / (tag + '-before.vsf')
    after = folder / (tag + '-keys.vsf')
    vice.snapshot(before)
    original = before.read_bytes()
    data = bytearray(original)
    marker = b'KEYBOARD' + bytes(8)
    at = data.find(marker)
    assert at >= 0 and data.find(marker, at + 1) < 0, 'Ambiguous/missing KEYBOARD module'
    assert data[at + 16:at + 18] == b'\1\1', 'Unsupported keyboard snapshot version'
    size = struct.unpack_from('<I', data, at + 18)[0]
    assert size == 118, ('Unexpected KEYBOARD module length', size)
    values = [0] * 24  # KBD_ROWS16 + KBD_COLS8, each encoded as a DWORD.
    for name in names:
        row, column = KEYS[name]
        values[row] |= 1 << column
        values[16 + column] |= 1 << row
    struct.pack_into('<24I', data, at + 22, *values)
    assert data[:at + 22] == original[:at + 22]
    assert data[at + size:] == original[at + size:]
    after.write_bytes(data)
    vice.restore(after)
    return dict(keys=list(names), module='KEYBOARD1.1',
                only_keyboard_module_changed=True,
                before_sha256=hashlib.sha256(original).hexdigest(),
                input_snapshot_sha256=hashlib.sha256(data).hexdigest())
