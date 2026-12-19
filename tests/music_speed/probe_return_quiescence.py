"""Continue owned native driving snapshot to inspect the original return ABI."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys

SHA = lambda b: hashlib.sha256(b).hexdigest()
SOURCE = ROOT/'analysis/music-speed-validation/final-gameplay-universal-pal-ntsc'
OUT = ROOT/'analysis/music-speed-validation/return-quiescence-probe-02'
OUT.mkdir(parents=True, exist_ok=False)
disk = SOURCE/'working.d81'
snapshot = SOURCE/'driving.vsf'
before = SHA(disk.read_bytes())
report = {'status': 'running', 'scope': 'Native input continuation from owned unchanged driving snapshot; no C64 RAM/register edits.',
          'parent_report': str(SOURCE/'report.json'), 'parent_report_sha256': SHA((SOURCE/'report.json').read_bytes()),
          'snapshot': str(snapshot), 'snapshot_sha256': SHA(snapshot.read_bytes()), 'image_sha256': before}
v = HiddenViceBinary(Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe'), OUT/'vice.log', machine='pal',
                     extra_cli=['-drive8type', '1581', '-drive8truedrive', '-8', str(disk)])
try:
    with v:
        v.restore(snapshot)
        v.checkpoint(0x1230, stop=True)
        report['input'] = set_keys(v, OUT, 'return-to-menu', ['RUN_STOP'])
        pc = v.run_instructions(50000)
        report['release_input'] = set_keys(v, OUT, 'release-return-to-menu')
        if pc != 0x1230:
            v.resume_until(0x1230, 120)
        regs = v.registers()
        report.update(registers=regs, header=regs['X'] | regs['Y'] << 8,
                      cia2_cra=v.memory(0xdd0e, 0xdd0e, 'io')[0],
                      cia2_crb=v.memory(0xdd0f, 0xdd0f, 'io')[0],
                      a1=v.memory(0xa1, 0xa1)[0], vector_fffa=v.memory(0xfffa, 0xfffb).hex())
        # Snapshot BEFORE any ICR read, because reading ICR acknowledges events.
        v.snapshot(OUT/'helper-entry.vsf')
        (OUT/'helper-entry-ram.bin').write_bytes(v.memory(0, 65535))
        v.screenshot(OUT/'helper-entry.png')
        report['helper_snapshot_sha256'] = SHA((OUT/'helper-entry.vsf').read_bytes())
        report['status'] = 'captured'
except Exception as error:
    report.update(status='failed', error=repr(error))
    raise
finally:
    report['closure'] = v.close()
    report['private_disk_unchanged'] = SHA(disk.read_bytes()) == before
    (OUT/'report.json').write_text(json.dumps(report, indent=2)+'\n')
print(json.dumps(report, indent=2))
