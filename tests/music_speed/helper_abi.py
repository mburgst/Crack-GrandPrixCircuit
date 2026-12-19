"""Bounded emitted-helper ABI and caller/NMI review.

The helper is executed by py65, not reimplemented by the fixture. Native CIA
timing and analog output are outside this test. Real dispatcher paths are
executed up to the helper entry to check that prior sample playback is stopped.
"""
import argparse
import hashlib
import json
from pathlib import Path

from py65.devices.mpu6502 import MPU

ROOT = Path(__file__).resolve().parents[2]
SHA = lambda data: hashlib.sha256(data).hexdigest()
REAL_FLAGS = 0xcf  # N,V,D,I,Z,C; PHP/PLP's synthetic B/U bits are not CPU state.


class Memory(list):
    def __init__(self):
        super().__init__([0]*65536)
        self.writes = []

    def __setitem__(self, address, value):
        if isinstance(address, int):
            self.writes.append((address, value))
        super().__setitem__(address, value)


def load_prg(memory, path):
    raw = path.read_bytes()
    address = int.from_bytes(raw[:2], 'little')
    memory[address:address+len(raw)-2] = raw[2:]
    return raw


def execute_until(cpu, target, limit=10000):
    instructions = 0
    while cpu.pc != target:
        assert cpu.memory[cpu.pc] != 0, ('Unexpected BRK', hex(cpu.pc))
        cpu.step()
        instructions += 1
        assert instructions <= limit, ('Instruction bound', hex(cpu.pc))
    return instructions


def native_preconditions():
    result = []
    build_path = ROOT/'build/music-speed-release/build-report.json'
    image_hashes = set()
    if build_path.exists():
        image_hashes = {row['sha256'] for row in json.loads(build_path.read_text())['media'].values()}
    for path in (ROOT/'analysis/music-speed-validation').glob('*/report.json'):
        evidence = json.loads(path.read_text())
        if not isinstance(evidence, dict) or evidence.get('status') not in ('pass', 'passed'):
            continue
        if evidence.get('source_sha256') not in image_hashes:
            continue
        for state in evidence.get('music_init_preconditions', []):
            assert state['cia2_cra']&1 == 0
            timer_b_running = bool(state['cia2_crb']&1)
            if timer_b_running:
                assert state['vector_fffa'] == '2b0b'
                original_cm = (ROOT/'analysis/extracted/pal/resources/CM.prg').read_bytes()
                cm_start = int.from_bytes(original_cm[:2], 'little')
                assert original_cm[2+0x0b2b-cm_start] == 0x40
            result.append({'report': str(path.relative_to(ROOT)), 'report_sha256': SHA(path.read_bytes()),
                           'old_sample_nmi_quiescent': True,
                           'timer_b_running_with_original_bare_rti_vector': timer_b_running, **state})
    return result


def attach_native_preconditions(report):
    states = native_preconditions()
    report['real_call_site_audit']['native_init_preconditions'] = states
    report['real_call_site_audit']['first_start_native_quiescence_observed'] = any(
        state['header'] == 0x215b and state['a1'] == 0 and state.get('observed_at') == 'helper-entry-1230'
        for state in states)
    report['real_call_site_audit']['post_race_bare_rti_native_observed'] = any(
        state['a1'] == 0 and state['timer_b_running_with_original_bare_rti_vector'] for state in states)
    report['real_call_site_audit']['condition'] = (
        'Prior-song transitions with A1!=0 execute the original stop routine, masking all CIA2 sources '
        'and stopping sample timer A before the helper. First bootstrap with A1=0 has both timers stopped. '
        'Post-race TI reload can have A1=0 and timer B running; observed FFFA=$0B2B points to original '
        'bare RTI ($40), so this NMI cannot read or alter the copied pitch/sample tables.')
    return report


def bare_rti_nmi_check(manifest_path):
    """Inject the observed original bare-RTI NMI at sensitive helper boundaries."""
    manifest = json.loads(manifest_path.read_text())
    memory = Memory()
    load_prg(memory, ROOT/manifest['output_path'])
    load_prg(memory, ROOT/manifest['cm_path'])
    assert memory[0x0b2b] == 0x40
    memory[0xfffa:0xfffc] = bytes.fromhex('2b0b')
    cpu = MPU(memory=memory)
    entry = manifest['helper_symbols']['IntroClockInit']
    restore = manifest['helper_symbols']['RestoreCaller']
    memory[0x400:0x403] = bytes([0x20, entry&255, entry>>8])
    common_points = [entry] + list(range(entry+3, entry+11)) + list(range(restore, restore+7))
    cases = 0
    for header in [manifest['intro_header'], manifest['menu_header']]:
        copy = manifest['helper_symbols']['NtscCopy' if header == manifest['intro_header'] else 'PalCopy']
        points = common_points + [copy, copy+3, copy+6, copy+7, copy+9]
        for flags in [0, 0xcf]:
            for point in points:
                cpu.pc, cpu.sp, cpu.a, cpu.x, cpu.y, cpu.p = 0x400, 0xe0, 0xa6, header&255, header>>8, flags|0x20
                injected = False
                instructions = 0
                while cpu.pc != 0x403:
                    if cpu.pc == point and not injected:
                        before = (cpu.pc, cpu.a, cpu.x, cpu.y, cpu.sp, cpu.p&REAL_FLAGS)
                        cpu.nmi()
                        assert cpu.pc == 0x0b2b
                        cpu.step()  # Execute the actual original $40 RTI.
                        assert (cpu.pc, cpu.a, cpu.x, cpu.y, cpu.sp, cpu.p&REAL_FLAGS) == before
                        injected = True
                    cpu.step()
                    instructions += 1
                    assert instructions < 10000
                assert injected, hex(point)
                assert (cpu.a, cpu.x, cpu.y, cpu.sp, cpu.p&REAL_FLAGS) == (0xa6, header&255, header>>8, 0xe0, flags)
                assert memory[0x2c7c] == 0xa6
                expected = bytes.fromhex(manifest['ntsc_tables_hex'] if header == manifest['intro_header'] else manifest['original_tables_hex'])
                assert bytes(memory[manifest['table_start']:manifest['table_start']+manifest['table_bytes']]) == expected
                cases += 1
    return {'status': 'pass', 'cases': cases, 'vector': '0B2B', 'actual_original_opcode': '40',
            'scope': 'Offline instruction-boundary injection of the observed bare-RTI NMI; no CIA timer scheduling claim'}


def run(manifest_path):
    manifest = json.loads(manifest_path.read_text())
    helper_path = ROOT/manifest['helper_path']
    helper = helper_path.read_bytes()
    assert SHA(helper) == manifest['helper_sha256']
    memory = Memory()
    ti = load_prg(memory, ROOT/manifest['output_path'])
    cm = load_prg(memory, ROOT/manifest['cm_path'])
    assert SHA(ti) == manifest['output_sha256'] and SHA(cm) == manifest['cm_sha256']
    helper_start = manifest['helper_address']
    assert bytes(memory[helper_start:helper_start+len(helper)-2]) == helper[2:]
    assert bytes(memory[manifest['hook_address']:manifest['hook_address']+3]) == bytes.fromhex('203012')
    symbols = manifest['helper_symbols']
    entry = symbols['IntroClockInit']
    applied = symbols['AppliedMode']
    table_start = manifest['table_start']
    table_bytes = manifest['table_bytes']
    original = bytes.fromhex(manifest['original_tables_hex'])
    selected = bytes.fromhex(manifest['ntsc_tables_hex'])
    assert len(original) == len(selected) == table_bytes
    tempo_hi, tempo_lo = manifest['tempo_operand_addresses']
    cpu = MPU(memory=memory)
    memory[0x400:0x403] = bytes([0x20, entry&255, entry>>8])
    allowed = set(range(table_start, table_start+table_bytes)) | {0x2c7c, tempo_hi, tempo_lo, applied}
    allowed |= set(range(0x100, 0x200))
    cases = 0
    cycles = []
    headers = [manifest['intro_header'], manifest['menu_header'], manifest['podium_header'],
               manifest['intro_header']-1, manifest['intro_header']+1, 0x205b, 0x225b, 0, 0xffff]
    flag_patterns = [0, 0xcf, 1, 2, 4, 8, 0x40, 0x80, 9, 0xc6]

    def one(header, accumulator, flags, stack, seed=True):
        nonlocal cases
        if seed:
            memory[table_start:table_start+table_bytes] = [0xa5]*table_bytes
            memory[tempo_hi] = 0xa5
            memory[tempo_lo] = 0xa5
            memory[applied] = 0xa5
            memory[0x2c7c] = 0xa5
        cpu.a, cpu.x, cpu.y = accumulator, header&255, header>>8
        cpu.p, cpu.sp, cpu.pc = flags|0x20, stack, 0x400
        before = cpu.processorCycles
        memory.writes.clear()
        instructions = execute_until(cpu, 0x403)
        assert (cpu.a, cpu.x, cpu.y, cpu.sp) == (accumulator, header&255, header>>8, stack)
        assert cpu.p&REAL_FLAGS == flags&REAL_FLAGS, (header, flags, cpu.p)
        assert memory[0x2c7c] == accumulator
        active = header == manifest['intro_header']
        assert bytes(memory[table_start:table_start+table_bytes]) == (selected if active else original)
        tempo = manifest['tempo_latch_selected'] if active else manifest['tempo_latch_original']
        assert memory[tempo_hi]*256+memory[tempo_lo] == tempo
        assert memory[applied] == int(active)
        assert all(address in allowed for address, value in memory.writes), memory.writes
        assert memory.writes[2] == (0x2c7c, accumulator), 'Original STA must precede helper flag/register changes'
        cases += 1
        cycles.append(cpu.processorCycles-before)
        return instructions

    for header in headers:
        for accumulator in (0, 1, 0x7f, 0x80, 0xff):
            for flags in flag_patterns:
                for stack in (0x20, 0xf0):
                    one(header, accumulator, flags, stack)
    sequence = [manifest['intro_header'], manifest['menu_header'], manifest['intro_header'],
                manifest['podium_header'], manifest['menu_header'], manifest['intro_header'], 0x215a]
    for index, header in enumerate(sequence):
        one(header, index, 0xcf if index&1 else 0, 0xe0, seed=False)

    lookup_cases = 0
    if 'GetFrequencyLow' in symbols and 'GetFrequencyHigh' in symbols:
        special = manifest['fixed_noise_frequency']
        rhythm_at = 0x3743+special['table_y']
        rhythm_before = bytes(memory[rhythm_at:rhythm_at+2])
        for active in (0, 1):
            memory[applied] = active
            memory[table_start:table_start+table_bytes] = selected if active else original
            for high in (False, True):
                lookup = symbols['GetFrequencyHigh' if high else 'GetFrequencyLow']
                memory[0x400:0x403] = bytes([0x20, lookup&255, lookup>>8])
                for index in range(256):
                    expected = memory[0x3743+int(high)+index]
                    if active and index == special['table_y']:
                        expected = (special['selected_word'] >> (8*int(high))) & 255
                    for flags in (0, 0xcf, 9, 0xc6):
                        cpu.pc, cpu.sp, cpu.a, cpu.x, cpu.y, cpu.p = 0x400, 0xf0, 0xa5, 0x56, index, flags|0x20
                        memory.writes.clear()
                        execute_until(cpu, 0x403, limit=50)
                        expected_flags = (flags & (REAL_FLAGS & ~0x82)) | (expected & 0x80) | (2 if expected == 0 else 0)
                        assert (cpu.a, cpu.x, cpu.y, cpu.sp) == (expected, 0x56, index, 0xf0)
                        assert cpu.p&REAL_FLAGS == expected_flags
                        assert all(0x100 <= address < 0x200 for address, value in memory.writes)
                        lookup_cases += 1
        assert bytes(memory[rhythm_at:rhythm_at+2]) == rhythm_before

    # Execute the actual original dispatcher, stop function, and call instruction
    # until entry of the replacement helper. The fixture does not execute the
    # helper while pretending an old sample NMI is safe to leave active.
    dispatcher_cases = []
    for previous, following in [(1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2)]:
        memory[0x400:0x403] = bytes.fromhex('205516')
        memory[0xa1], memory[0xa2], memory[0x147f] = previous, following, 1
        memory[0xdd0e], memory[0xdd0f] = 0x11, 0
        cpu.pc, cpu.sp, cpu.p = 0x400, 0xf0, 0x20
        memory.writes.clear()
        count = execute_until(cpu, entry)
        writes = [(address, value) for address, value in memory.writes if address in (0xdd0d, 0xdd0e)]
        assert (0xdd0d, 0x7f) in writes and (0xdd0e, 0) in writes
        assert writes.index((0xdd0d, 0x7f)) < writes.index((0xdd0e, 0))
        assert memory[0xdd0e]&1 == 0
        assert cpu.x | cpu.y<<8 == {1: manifest['intro_header'], 2: manifest['menu_header'], 3: manifest['podium_header']}[following]
        dispatcher_cases.append({'previous_song': previous, 'next_song': following,
                                 'instructions_to_helper': count, 'cia2_mask_then_stop_writes': writes,
                                 'cia2_timer_a_stopped_before_helper': True})

    # Raw direct-call patterns are exceptionally sparse here. Record every hit
    # and bind the identified actual TI call to its original dispatch routine.
    direct_calls = []
    build = json.loads((ROOT/'build/original-game/pal/manifest.json').read_text())
    for row in build['resources']:
        if row['name'] == 'SP':
            continue
        raw = (ROOT/row['actual_input_path']).read_bytes()
        start = int.from_bytes(raw[:2], 'little')
        for opcode in (0x20, 0x4c):
            needle = bytes([opcode, 0x56, 0x2e])
            offset = 0
            while True:
                position = raw.find(needle, offset)
                if position < 0:
                    break
                direct_calls.append({'resource': row['name'], 'address': start+position-2, 'opcode': opcode})
                offset = position+1
    assert direct_calls == [{'resource': 'TI', 'address': 0x167b, 'opcode': 0x20}]
    boot_source = (ROOT/'src/loader/boot.asm').read_text()
    assert 'sta $dc0d\n    sta $dd0d\n    lda $dc0d\n    lda $dd0d' in boot_source
    report = {'status': 'pass', 'helper_path': str(helper_path.relative_to(ROOT)),
              'helper_sha256': SHA(helper), 'helper_bytes': len(helper)-2,
              'manifest_sha256': SHA(manifest_path.read_bytes()),
              'abi_cases': cases, 'original_sta_reproduced': True,
              'frequency_lookup_cases': lookup_cases, 'frequency_lookups_preserve_original_lda_semantics': lookup_cases > 0,
              'aliased_duration_word_unchanged': lookup_cases > 0,
              'registers_and_real_processor_flags_preserved': True,
              'only_intro_header_selects_ntsc': True, 'other_headers_restore_pal': True,
              'repeated_sequence_headers': sequence, 'unexpected_memory_writes': False,
              'helper_cycles_with_jsr_rts': {'minimum': min(cycles), 'maximum': max(cycles)},
              'real_call_site_audit': {'direct_init_calls': direct_calls, 'transition_cases': dispatcher_cases,
                                     'bootstrap_masks_and_drains_cia2_nmi': True,
                                     'native_init_preconditions': [],
                                     'condition': 'First start with A1=0 relies on bootstrap/loader CIA2 quiescence; later starts execute the original stop routine first.'},
              'limits': ['Offline emitted-6502 execution, not native CIA scheduling or analog output.',
                         'SEI masks IRQ only; helper correctness relies on old sample NMI being stopped before entry.',
                         'Direct-call scan does not prove absence of arbitrary self-modified or indirect entry points.']}
    return attach_native_preconditions(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=ROOT/'build/music-speed/ntsc-clock/manifest.json')
    parser.add_argument('--out', type=Path, default=ROOT/'analysis/music-speed-helper-review.json')
    parser.add_argument('--refresh-native-only', action='store_true',
                        help='Append final native CIA preconditions without repeating an unchanged helper audit')
    parser.add_argument('--append-bare-rti-check', action='store_true',
                        help='Add only the new post-race bare-RTI NMI injection cases to an existing unchanged-helper audit')
    args = parser.parse_args()
    if args.refresh_native_only or args.append_bare_rti_check:
        report = json.loads(args.out.read_text())
        manifest = json.loads(args.manifest.read_text())
        assert report['helper_sha256'] == SHA((ROOT/manifest['helper_path']).read_bytes())
        report = attach_native_preconditions(report)
        if args.append_bare_rti_check:
            report['post_race_bare_rti_injection'] = bare_rti_nmi_check(args.manifest)
    else:
        report = run(args.manifest)
    args.out.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({key: value for key, value in report.items() if key != 'real_call_site_audit'}, indent=2))


if __name__ == '__main__':
    main()
