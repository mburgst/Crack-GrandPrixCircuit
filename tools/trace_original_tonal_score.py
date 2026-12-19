"""Bounded offline execution of ORIGINAL TI tonal ticks for register-use audit.

This is a CPU/register trace, not SID analog/audio or cadence qualification.
The original tick body is called directly. A fixture-only final JMP replaces
the IRQ return, and sample command scheduling is advanced once per tick when
the original ED/EE rhythm counters both expire. Original files are read-only.
"""
from collections import Counter
import hashlib
import argparse
import json
from pathlib import Path
from py65.devices.mpu6502 import MPU

ROOT = Path(__file__).resolve().parents[1]


class Memory(list):
    def __init__(self, initial):
        super().__init__(initial)
        self.events = []
        self.tick = -1

    def __setitem__(self, key, value):
        if isinstance(key, int) and 0xd400 <= key <= 0xd418:
            self.events.append((self.tick, key, value))
        super().__setitem__(key, value)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(song, ticks=6000, experimental=False,version='v1'):
    # Original boot RAM supplies the original sample tables outside TI.
    snap = ROOT/'analysis/audio-original/ntsc-6581-volume/event-0023-ram.bin'
    original = ROOT/(f'build/audio-three-voice/pulse-complement-{version}/ntsc/TI-threevoice.prg' if experimental else 'analysis/extracted/ntsc/unpacked/TI.prg')
    raw = original.read_bytes()
    load = int.from_bytes(raw[:2], 'little')
    mem = Memory(snap.read_bytes())
    mem[load:load+len(raw)-2] = list(raw[2:])
    if song=='tune3':
        tune=(ROOT/'analysis/extracted/ntsc/unpacked/P9.prg').read_bytes()
        tune_load=int.from_bytes(tune[:2],'little')
        mem[tune_load:tune_load+len(tune)-2]=list(tune[2:])
    if experimental:
        helper=(ROOT/f'build/audio-three-voice/pulse-complement-{version}/helper.prg').read_bytes()
        address=int.from_bytes(helper[:2],'little')
        mem[address:address+len(helper)-2]=list(helper[2:])
        symbols=json.loads((ROOT/f'build/audio-three-voice/pulse-complement-{version}/ntsc/manifest.json').read_text())['helper_symbols']
    mapping_applied=False
    m = MPU(memory=mem)
    seen_ops = Counter()

    def execute(entry, call=True):
        nonlocal mapping_applied
        m.sp = 0xf0
        if call:
            m.memory[0x1f0] = 0x02
            m.memory[0x1ef] = 0xfe
            m.sp = 0xee
        m.pc = entry
        count = 0
        while m.pc != 0x02ff:
            if experimental:
                if m.pc==0x32d8:
                    mapping_applied=False
                elif (m.pc==symbols['HighX'] and m.x==14) or (m.pc==symbols['HighY'] and m.y==14):
                    mapping_applied=True
            opcode = m.memory[m.pc]
            if opcode == 0:
                raise AssertionError(('Unexpected BRK', hex(m.pc), mem.tick))
            seen_ops[opcode] += 1
            m.step()
            count += 1
            if count > 300000:
                raise AssertionError(('Tick instruction bound', hex(m.pc), mem.tick))
        return count

    header = {'title':0x2159,'menu':0x2808,'tune3':0x3bcf}[song]
    m.a, m.x, m.y, m.p = 0, header & 255, header >> 8, 0x24
    execute(0x2e54)
    # Tick tail normally restores registers and executes RTI.
    mem[0x32c3:0x32c6] = [0x4c, 0xff, 0x02]
    frames = []
    waveform_counts = [Counter() for _ in range(3)]
    pulse_bounds = [[4096, -1] for _ in range(3)]
    three_gate = 0
    first_three = None
    total_steps = 0
    tick_cycles=[]
    for tick in range(ticks):
        mem.tick = tick
        if not mem[0xed] and not mem[0xee]:
            total_steps += execute(0x367f)
        before_cycles=m.processorCycles
        total_steps += execute(0x2ff9, call=False)
        tick_cycles.append(m.processorCycles-before_cycles)
        row = []
        for voice in range(3):
            at = 0xd400+voice*7
            freq = mem[at] | mem[at+1] << 8
            pw = mem[at+2] | (mem[at+3] & 15) << 8
            ctrl = mem[at+4]
            waveform_counts[voice][f'{ctrl:02x}'] += 1
            if ctrl & 0x40:
                pulse_bounds[voice][0] = min(pulse_bounds[voice][0], pw)
                pulse_bounds[voice][1] = max(pulse_bounds[voice][1], pw)
            row.append({'frequency': freq, 'pulse_width': pw, 'control': ctrl,
                        'ad': mem[at+5], 'sr': mem[at+6]})
        all_gate = all(x['control'] & 1 and x['control'] & 0xf0 for x in row)
        if all_gate:
            three_gate += 1
            if first_three is None:
                first_three = {'tick': tick, 'voices': row,
                               'sample_counters_ed_ee': [mem[0xed], mem[0xee]]}
        frames.append({'tick': tick, 'voices': row, 'all_three_gate': all_gate,
                       'voice3_pw_mapping_applied':mapping_applied,
                       'digi_gate_ee': mem[0xee], 'filter_registers': mem[0xd415:0xd418],
                       'engine_state_sha256':sha(bytes(mem[0x2c75:0x2e54])+bytes(mem[0xed:0x100]))})
    out = ROOT/'analysis/three-voice-score'
    out.mkdir(parents=True, exist_ok=True)
    report = {'status': 'offline-register-trace-complete', 'song': song, 'ticks': ticks,
              'scope': 'Original tonal CPU body with synthetic ticks; register-use audit, not analog/audio/cadence qualification',
              'original_ti_sha256': sha(raw), 'boot_ram_sha256': sha(snap.read_bytes()),
              'fixture_patches': [{'address': 0x32c3, 'bytes': '4cff02', 'reason': 'Bounded IRQ-body return sentinel'}],
              'instruction_count': total_steps,
              'tick_cycles':{'minimum':min(tick_cycles),'maximum':max(tick_cycles),'mean':sum(tick_cycles)/len(tick_cycles)},
              'waveform_counts': [dict(c) for c in waveform_counts],
              'pulse_width_bounds_when_pulse': pulse_bounds,
              'all_three_gate_ticks': three_gate, 'first_all_three_gate': first_three,
              'filter_writes_after_init': [list(e) for e in mem.events if e[0] >= 0 and 0xd415 <= e[1] <= 0xd417],
              'sid_write_counts': {f'{k:04x}':v for k,v in Counter(e[1] for e in mem.events if e[0] >= 0).items()},
              'frames': frames}
    suffix=('-pulse' if version=='v1' else '-pulse-'+version) if experimental else ''
    (out/(song+suffix+'-register-trace.json')).write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k != 'frames'}, indent=2), flush=True)
    return report


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--version',choices=['v1','v2','v3'],default='v1')
    parser.add_argument('--reuse-baseline',action='store_true',help='Reuse saved original baseline traces with verified TIhash; execute every experimentaltick nativelyinpy65.')
    args=parser.parse_args();version=args.version
    comparisons=[]
    for song in ['title','menu','tune3']:
        if args.reuse_baseline:
            baseline=json.loads((ROOT/f'analysis/three-voice-score/{song}-register-trace.json').read_text())
            assert baseline['original_ti_sha256']==sha((ROOT/'analysis/extracted/ntsc/unpacked/TI.prg').read_bytes())
        else:baseline=run(song)
        changed=run(song,experimental=True,version=version)
        zero_pw=0
        for old,new in zip(baseline['frames'],changed['frames']):
            assert old['engine_state_sha256']==new['engine_state_sha256'],(song,old['tick'],'engine state')
            for voice in range(3):
                expected=dict(old['voices'][voice])
                if voice==2:
                    value=expected['pulse_width']
                    zero_pw+=int(value==0)
                    expected['pulse_width']=4095 if not value and version=='v3' and new['voice3_pw_mapping_applied'] else 4096-value if value and (version=='v1' or value<2048) else value
                assert new['voices'][voice]==expected,(song,old['tick'],voice,expected,new['voices'][voice])
        comparisons.append({'song':song,'ticks':baseline['ticks'],'all_original_engine_state_exact':True,
            'all_frequencies_control_adsr_exact':True,'voice0_voice1_pulse_widths_exact':True,
            'voice3_pulse_widths_exact_expected_mapping':True,'variant':version,
            'mapping':'nonzero complement' if version=='v1' else 'PW0->4095 after PW hook,1..2047->4096-PW,2048..4095 unchanged' if version=='v3' else 'complement only1..2047, preserve0and2048..4095','voice3_zero_pw_ticks':zero_pw,
            'baseline_cycles':baseline['tick_cycles'],'experimental_cycles':changed['tick_cycles']})
    suffix='' if version=='v1' else '-'+version
    (ROOT/f'analysis/three-voice-score/pulse{suffix}-register-comparison.json').write_text(json.dumps(comparisons,indent=2)+'\n')
