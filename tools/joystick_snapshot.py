"""Emulated joystick input via VICE JOYSTICK1.2 snapshots; no game-state edits.

The two-byte input value is documented in VICE joyport/joystick.c. Callers must
confirm the selected module drives the intended port in the installed VICE.
https://github.com/VICE-Team/svn-mirror/blob/main/vice/src/joyport/joystick.c
"""
import hashlib
import struct


def set_joystick(vice, folder, tag, module, value):
    assert module in (0,1) and 0 <= value <= 31
    before=folder/(tag+'-before.vsf');after=folder/(tag+'-joystick.vsf')
    vice.snapshot(before);original=before.read_bytes();data=bytearray(original)
    name=('JOYSTICK'+str(module)).encode();marker=name+bytes(16-len(name))
    at=data.find(marker)
    assert at>=0 and data.find(marker,at+1)<0
    assert data[at+16:at+18]==b'\1\2'
    assert struct.unpack_from('<I',data,at+18)[0]==24
    struct.pack_into('<H',data,at+22,value)
    assert data[:at+22]==original[:at+22] and data[at+24:]==original[at+24:]
    after.write_bytes(data);vice.restore(after)
    return dict(module='JOYSTICK'+str(module)+'1.2',value=value,only_joystick_module_changed=True,
                before_sha256=hashlib.sha256(original).hexdigest(),
                input_snapshot_sha256=hashlib.sha256(data).hexdigest())
