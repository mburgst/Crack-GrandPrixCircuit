"""Bounded original-player CPU/state audit of the intro-only clock wrapper.

Calls the original music body at synthetic logical ticks. This proves state/
register behavior, not CIA cadence, analog output, or complete UI execution.
"""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

from py65.devices.mpu6502 import MPU
from build_music_speed import ROOT, PAL_CLOCK, NTSC_CLOCK

OUT = ROOT/'analysis/music-speed-audit'
SHA = lambda b: hashlib.sha256(b).hexdigest()


class Memory(list):
    def __init__(self, initial):
        super().__init__(initial)
        self.tick = -1
        self.pc = 0
        self.events = []
    def __setitem__(self, key, value):
        if isinstance(key, int) and (0xd400 <= key <= 0xd418 or key in (0xdc04, 0xdc05, 0xdd04, 0xdd05)):
            self.events.append((self.tick, self.pc, key, value))
        super().__setitem__(key, value)


def run(song, timed=False, ticks=6000, coverage_only=False):
    snapshot = ROOT/'analysis/audio-original/pal-6581-volume/event-0011-ram.bin'
    source = ROOT/('build/music-speed/ntsc-clock/TI.prg' if timed else 'analysis/extracted/pal/unpacked/TI.prg')
    raw = source.read_bytes()
    memory = Memory(snapshot.read_bytes())
    start = int.from_bytes(raw[:2], 'little')
    memory[start:start+len(raw)-2] = list(raw[2:])
    cm = (ROOT/'build/music-speed/ntsc-clock/CM-ntsc-intro.prg').read_bytes()
    cm_start = int.from_bytes(cm[:2], 'little')
    memory[cm_start:cm_start+len(cm)-2] = list(cm[2:])
    if song == 'podium':
        p9 = (ROOT/'analysis/extracted/pal/unpacked/P9.prg').read_bytes()
        address = int.from_bytes(p9[:2], 'little')
        memory[address:address+len(p9)-2] = list(p9[2:])
    m = MPU(memory=memory)
    inst = Counter()
    def execute(entry, call=True):
        m.sp = 0xf0
        if call:
            memory[0x1f0], memory[0x1ef] = 2, 0xfe
            m.sp = 0xee
        m.pc = entry
        count = 0
        while m.pc != 0x02ff:
            memory.pc = m.pc
            if m.pc == 0x3114:
                inst[('dynamic-tempo', m.a)] += 1
            if m.pc == 0x2f0f and memory.tick >= 0:
                inst[('original-song-restart', memory.tick)] += 1
            if m.pc == 0x318e:
                instrument = memory[0xfe] | memory[0xff]<<8
                inst[('instrument', instrument)] += 1
            assert memory[m.pc] != 0, (song, timed, memory.tick, hex(m.pc), 'BRK')
            m.step()
            count += 1
            assert count < 300000, (song, timed, memory.tick, hex(m.pc), 'Instruction bound')
    header = {'intro': 0x215b, 'menu': 0x280a, 'podium': 0x3bcf}[song]
    m.a, m.x, m.y, m.p = 0, header & 255, header >> 8, 0x24
    execute(0x2e56)
    memory[0x32c5:0x32c8] = [0x4c, 0xff, 0x02]
    frames = []
    seen_states = {}
    coverage = None
    for tick in range(ticks):
        memory.tick = tick
        if not memory[0xed] and not memory[0xee]:
            execute(0x367f)
        execute(0x2ffb, call=False)
        voices = []
        for voice in range(3):
            at = 0xd400+voice*7
            voices.append({'frequency': memory[at] | memory[at+1]<<8,
                           'pulse_width': memory[at+2] | (memory[at+3]&15)<<8,
                           'control': memory[at+4], 'ad': memory[at+5], 'sr': memory[at+6]})
        frame = {'voices': voices, 'engine': bytes(memory[0x2c77:0x2e56]).hex(),
                 'rhythm_zp': bytes(memory[0xed:0x100]).hex()}
        if not coverage_only:
            frames.append(frame)
        else:
            restarted = [tick_number for (kind, tick_number), count in inst.items() if kind == 'original-song-restart']
            if restarted:
                coverage = {'kind': 'original_DB_command_restarts_song', 'restart_tick': restarted[0],
                            'restart_entry': 0x2f0f, 'dispatcher': 0x30d6,
                            'note': 'Original DB command resets score pointers through the original song-init body'}
                break
            state = bytearray(memory[0x2c77:0x2e56])
            state[0x2e4e-0x2c77] &= 3
            state += bytes(memory[0xed:0x100])
            state += bytes(memory[a] for a in (0x36ce, 0x3611, 0x3612, 0x3655, 0x3667, 0x3670, 0x3675))
            key = SHA(state)
            if key in seen_states:
                coverage = {'kind': 'repeated_logical_state', 'first_tick': seen_states[key],
                            'repeat_tick': tick, 'period_ticks': tick-seen_states[key],
                            'state_sha256': key, 'music_running': memory[0x2c77] != 0}
                break
            seen_states[key] = tick
            if not memory[0x2c77]:
                coverage = {'kind': 'original_player_stop_command', 'tick': tick, 'state_sha256': key}
                break
    write_counts = Counter((address, value) for tick, pc, address, value in memory.events if tick >= 0 and address in (0xdc04, 0xdc05))
    instruments = []
    for (kind, address), count in inst.items():
        if kind != 'instrument':
            continue
        instruments.append({'address': address, 'hits': count, 'bytes': bytes(memory[address:address+32]).hex(),
                            'frequency_fields': {str(offset): memory[address+offset] | memory[address+offset+1]<<8
                                                 for offset in (17, 19, 21, 28)}})
    report = {'song': song, 'timed': timed, 'ticks': tick+1, 'requested_tick_bound': ticks, 'coverage': coverage, 'source_sha256': SHA(raw),
              'original_song_restart_ticks': [tick_number for (kind, tick_number), count in inst.items() if kind == 'original-song-restart'],
              'dynamic_tempo_events': [{'value': address, 'hits': count} for (kind, address), count in inst.items() if kind == 'dynamic-tempo'],
              'runtime_cia1_writes': [{'address': address, 'value': value, 'count': count} for (address, value), count in write_counts.items()],
              'instruments': instruments, 'events': memory.events, 'frames': frames}
    path = OUT/(song+('-timed' if timed else '-original')+('-coverage' if coverage_only else '')+'.json')
    path.write_text(json.dumps(report, indent=2)+'\n')
    print(song, timed, 'DONE', len(frames), 'DD', report['dynamic_tempo_events'], flush=True)
    return report


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    summaries = []
    for song in ('intro', 'menu', 'podium'):
        original = run(song)
        timed = run(song, True)
        max_error = 0
        frequency_differences = 0
        state_diff = 0
        mismatch_examples = []
        sounding_pulse_cents = []
        for tick, (old, new) in enumerate(zip(original['frames'], timed['frames'])):
            for index, (a, b) in enumerate(zip(old['voices'], new['voices'])):
                for field in ('pulse_width', 'control', 'ad', 'sr'):
                    assert a[field] == b[field], (song, tick, index, field, a, b)
                if song != 'intro':
                    assert a == b, (song, tick, index, 'Nonintro changed')
                else:
                    expected = round(a['frequency']*NTSC_CLOCK/PAL_CLOCK)
                    error = abs(b['frequency']-expected)
                    max_error = max(error, max_error)
                    frequency_differences += bool(error)
                    if a['control'] == 0x41 and a['frequency'] and b['frequency']:
                        sounding_pulse_cents.append(1200*math.log2(b['frequency']*PAL_CLOCK/(a['frequency']*NTSC_CLOCK)))
                    if error > 1 and len(mismatch_examples) < 20:
                        mismatch_examples.append({'tick': tick, 'voice': index, 'original': a['frequency'],
                                                  'timed': b['frequency'], 'scaled_expected': expected, 'error': error})
            if song != 'intro':
                assert old == new, (song, tick, 'Nonintro logical state changed')
            state_diff += old['engine'] != new['engine']
        if song == 'intro':
            assert max_error <= 3, ('Unexpected intro pitch conversion error', max_error)
        summaries.append({'song': song, 'ticks': original['ticks'], 'all_nonfrequency_sid_fields_exact': True,
                          'nonintro_frames_and_engine_exact': song != 'intro',
                          'dynamic_tempo_events': original['dynamic_tempo_events'],
                          'maximum_sid_frequency_error_from_exact_scaling': max_error,
                          'frequency_scaling_rounding_mismatches': frequency_differences,
                          'logical_engine_differing_frames': state_diff, 'frequency_mismatch_examples': mismatch_examples,
                          'maximum_absolute_sounding_pulse_error_cents': max(map(abs, sounding_pulse_cents), default=0),
                          'runtime_cia1_writes': original['runtime_cia1_writes'], 'instruments': original['instruments']})
    (OUT/'summary.json').write_text(json.dumps({'status': 'complete', 'scope': __doc__, 'cases': summaries}, indent=2)+'\n')
    print(json.dumps(summaries, indent=2))


if __name__ == '__main__':
    main()
