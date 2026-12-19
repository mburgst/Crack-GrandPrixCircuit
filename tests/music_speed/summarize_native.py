"""Bind final native music-speed proofs to the exact current candidate08."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'analysis/music-speed-validation'
SHA = lambda b: hashlib.sha256(b).hexdigest()


def load(name):
    path = BASE/name/'report.json'
    data = json.loads(path.read_text())
    assert data['status'] == 'pass', (name, data.get('error'))
    assert data['closure']['process_closed']
    return path, data


def main():
    images = {name: json.loads((ROOT/'build/music-speed-release'/name/'manifest.json').read_text())
              for name in ('pal', 'ntsc', 'universal')}
    for image in images.values():
        assert SHA((ROOT/image['disk']).read_bytes()) == image['disk_sha256']
    patch = json.loads((ROOT/'build/music-speed/ntsc-clock/manifest.json').read_text())
    source_ti = SHA((ROOT/'build/music-speed/ntsc-clock/TI.prg').read_bytes())
    source_cm = SHA((ROOT/'build/music-speed/ntsc-clock/CM-ntsc-intro.prg').read_bytes())
    cases = []
    native_reports = {}
    for name, image, region, choice in [
        ('final-boot-regional-pal-pal', 'pal', 'pal', 'pal'),
        ('final-boot-regional-pal-ntsc', 'pal', 'pal', 'ntsc'),
        ('final-boot-universal-pal-pal', 'universal', 'pal', 'pal'),
        ('final-gameplay-universal-pal-ntsc-02', 'universal', 'pal', 'ntsc'),
        ('final-boot-universal-ntsc', 'universal', 'ntsc', 'ntsc')]:
        path, data = load(name)
        assert data['source_sha256'] == images[image]['disk_sha256']
        assert data['source_unchanged'] and data['region'] == region
        assert data['selected_intro_speed'] == choice
        assert all(r['exact'] for r in data['gates'])
        assert data['pal_prompt_hits'] > 0 if region == 'pal' else data['pal_prompt_hits'] == 0
        intro = next(r for r in data['captures'] if r['label'] == 'intro-selected-speed')
        assert intro['timing_matches_selected_speed'] and intro['mute_flags'] == '000000'
        if region == 'pal' and choice == 'ntsc':
            assert len(data['helper_entry_quiescence']) >= 1
            for entry in data['music_init_preconditions']:
                assert not entry['cia2_cra'] & 1
                if entry['cia2_crb'] & 1:
                    assert entry['vector_fffa'] == '2b0b' and entry['nmi_handler_first_four'].startswith('40')
                if entry['observed_at'] == 'helper-entry-1230' and 'table_copy_safe' in entry:
                    assert entry['table_copy_safe']
        native_reports[name] = data
        cases.append({'kind': 'gameplay' if 'gameplay' in name else 'boot', 'name': name,
                      'report': str(path.relative_to(ROOT)), 'report_sha256': SHA(path.read_bytes()),
                      'transport': 'regional' if image == 'pal' else 'universal', 'choice': choice,
                      'status': 'pass', 'image_sha256': data['source_sha256'],
                      'region': region, 'intro_speed': choice, 'pal_prompt_hits': data['pal_prompt_hits']})
    gameplay = native_reports['final-gameplay-universal-pal-ntsc-02']
    assert gameplay['menu_original_speed_observed']
    assert gameplay['race_entry_hits'] > 0 and gameplay['return_music_init_hits'] > 0
    driving = next(r for r in gameplay['captures'] if r['label'] == 'driving')
    assert driving['speed_zp7e'] > 2 and driving['menu_state'] == 0
    returned = next(r for r in gameplay['captures'] if r['label'] == 'returned-menu-original-speed')
    assert returned['timing_matches_selected_speed'] and returned['mute_flags'] == '000000'
    assert returned['timing']['tempo_latch'] == 0x4200 and returned['menu_state'] == 16
    components = []
    for name, region, choice in [('final-component-pal-original', 'pal', 'pal'),
                                 ('final-component-ntsc-original', 'ntsc', 'ntsc'),
                                 ('final-component-pal-ntsc-intro', 'pal', 'ntsc')]:
        path, data = load(name)
        assert data['region'] == region and data['choice'] == choice
        assert [r['song'] for r in data['songs']] == ['title', 'menu', 'title', 'tune3', 'menu']
        if name == 'final-component-pal-ntsc-intro':
            assert data['source_ti_sha256'] == source_ti and data['source_cm_sha256'] == source_cm
        else:
            assert data['source_ti_sha256'] == SHA((ROOT/'analysis/extracted'/region/'unpacked/TI.prg').read_bytes())
        for row in data['songs']:
            assert row['runtime_timing_exact'] and row['voice_mute_flags'] == '000000'
            assert abs(row['cia1_mean_cycles']-row['cia1_expected_cycles']) < 3
            assert abs(row['cia2_low_nibble_mean_cycles']-row['cia2_low_nibble_expected_cycles']) < 3
            if region == 'pal' and row['song'] != 'title':
                assert row['effective_speed'] == 'pal' and row['timing']['tempo_latch'] == 0x4200
        components.append({'name': name, 'path': str(path.relative_to(ROOT)), 'sha256': SHA(path.read_bytes()),
                           'status': 'pass', 'ti_sha256': data['source_ti_sha256'],
                           'cm_sha256': data['source_cm_sha256'],
                           'measurements': [{'song': r['song'], 'effective_speed': r['effective_speed'],
                                             'music_irq_hz': r['cia1_measured_hz'],
                                             'sample_low_nibble_cycles': r['cia2_low_nibble_mean_cycles'],
                                             'sample_expected_low_nibble_cycles': r['cia2_low_nibble_expected_cycles'],
                                             'active_sample_intervals': len(r['cia2_active_low_nibble_periods'])}
                                            for r in data['songs']]})
        cases.append({'kind': 'component', 'region': region, 'transport': 'component', 'choice': choice,
                      'report': str(path.relative_to(ROOT)), 'report_sha256': SHA(path.read_bytes()), 'status': 'pass'})
    build = json.loads((ROOT/'build/music-speed-release/build-report.json').read_text())
    helper_sha = SHA((ROOT/'build/music-speed/ntsc-clock/helper.prg').read_bytes())
    report = {'status': 'pass', 'scope': 'PAL-only intro speed/pitch selection; later music stays original.',
              'media': build['media'], 'assets': {'ti_sha256': source_ti, 'cm_sha256': source_cm, 'helper_sha256': helper_sha},
              'cases': cases, 'intro_only_restore_passed': True, 'ntsc_prompt_bypassed': True,
              'images': {name: {'path': value['disk'], 'sha256': value['disk_sha256']} for name, value in images.items()},
              'patched_pal_ti_sha256': source_ti, 'patched_pal_cm_sha256': source_cm,
              'native_boot_cases': [case for case in cases if case['kind'] != 'component'],
              'native_component_cases': components,
              'native_intro_to_menu_original_speed': True, 'native_race_reload_to_menu_original_speed': True,
              'native_ntsc_prompt_bypassed': True, 'pal_default_original_payloads_exact': True,
              'both_pal_transports_both_choices_pass': True,
              'original_caller_table_copy_preconditions': gameplay['music_init_preconditions'],
              'limitations': ['VICE execution is not physical C64/SID certification.',
                         'Clock conversion uses nearest representable CIA/SID values, not mathematically exact analog equality.',
                         'Rate measurements use explicit component callers and blank display; gameplay proof uses native loading and input.',
                         'The short first menu sample yields only one active interval; its rate estimate includes up to 2 cycles interrupt-entry jitter.',
                         'TimerB may run on race return; copy is safe only because timerA is off and original NMI handler is bareRTI.',
                         'First-track driving/return only; no complete championship.']}
    destination = BASE/'FINAL-QUALIFICATION.json'
    destination.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({'status': report['status'], 'native_boot_cases': len(native_reports),
                      'native_component_phases': sum(len(r['measurements']) for r in components),
                      'path': str(destination.relative_to(ROOT))}, indent=2))


if __name__ == '__main__':
    main()
