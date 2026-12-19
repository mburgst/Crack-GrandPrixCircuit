"""Native KERNAL LOAD error/retry on disposable candidate09 images.

The bad disk changes one directory name only; the good disk is a byte-exact
working copy. The monitor's documented attach command simulates disk exchange.
Game RAM, CPU registers and SID/music code are never patched by this fixture.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import socket
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'))
from hidden_vice import HiddenViceBinary
from keyboard_snapshot import set_keys
from qualify_music_speed import advance, expected_timing, timing_state, selected_row
from verify_release import files as disk_files

EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
SHA = lambda b: hashlib.sha256(b).hexdigest()


def reserve_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


def rename_bootstrap(data, wanted):
    data = bytearray(data)
    track, sector = 40, 3
    seen, changes = set(), []
    while track:
        assert (track, sector) not in seen
        seen.add((track, sector))
        at = ((track-1)*40+sector)*256
        for slot in range(8):
            entry = at+slot*32
            name = bytes(data[entry+5:entry+21]).rstrip(b'\xa0')
            if data[entry+2] & 7 and name == wanted:
                old = data[entry+5]
                data[entry+5] = 0x5a
                changes.append({'offset': entry+5, 'before': old, 'after': 0x5a})
        track, sector = data[at], data[at+1]
    assert len(changes) == 1
    return bytes(data), changes


def command_text(port, command, folder):
    # VICE monitor manual: attach "filename" device. Unlike autostart this
    # exchanges media without resetting or loading/changing C64 RAM.
    chunks = []
    with socket.create_connection(('127.0.0.1', port), 10) as client:
        client.settimeout(.25)
        client.sendall((command+'\n').encode('utf-8'))
        until = time.monotonic()+10
        while time.monotonic() < until:
            try:
                data = client.recv(65536)
            except socket.timeout:
                if chunks: break
                continue
            if not data: break
            chunks.append(data)
    text = b''.join(chunks).decode('utf-8', 'replace')
    (folder/'disk-exchange-monitor.txt').write_text(command+'\n'+text)
    assert text and 'ERROR' not in text.upper(), text
    return text


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region', choices=['pal', 'ntsc'], required=True)
    p.add_argument('--run', required=True)
    args = p.parse_args()
    manifest_path = ROOT/'build/candidate09/release/universal/manifest.json'
    manifest = json.loads(manifest_path.read_text())
    source = ROOT/manifest['disk']
    original = source.read_bytes()
    folder = ROOT/'analysis/candidate09'/args.run
    folder.mkdir(parents=True, exist_ok=False)
    good, bad = folder/'good.d81', folder/'bad0.d81'
    shutil.copyfile(source, good)
    selected = b'PX' if args.region == 'pal' else b'NB'
    modified, changes = rename_bootstrap(original, selected)
    bad.write_bytes(modified)
    valid_files, bad_files = disk_files(good), disk_files(bad)
    assert bad_files.pop(b'Z'+selected[1:]) == valid_files.pop(selected)
    assert bad_files == valid_files
    labels = manifest['menu_labels']
    report = {'status': 'running', 'region': args.region, 'source': str(source.relative_to(ROOT)),
              'image_sha256': SHA(original), 'selected_bootstrap': selected.decode(),
              'bad_image_sha256': SHA(modified), 'induced_directory_changes': changes,
              'scope': 'Native cold boot, real missing-file LOAD failure, GETIN input and disk exchange; no game RAM/register writes.',
              'failures': [], 'gates': []}
    text_port = reserve_port()
    v = HiddenViceBinary(EXE, folder/'vice.log', machine=args.region, sid_model=0,
        extra_cli=['-drive8type', '1581', '-drive8truedrive', '+autostart-handle-tde',
                   '-8', str(bad), '-remotemonitor', '-remotemonitoraddress',
                   'ip4://127.0.0.1:'+str(text_port)])
    def save():
        (folder/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    def name():
        return v.memory(labels['BootstrapName'], labels['BootstrapName']+1).decode('ascii')
    try:
        save()
        with v:
            v.autostart(bad)
            prompt = v.checkpoint(labels['MenuWait'], stop=False)
            load_cp = v.checkpoint(labels['LoadBootstrap'], stop=False)
            if args.region == 'pal':
                v.resume_until(labels['MenuWait'], 120)
                v.key_buffer(b'2')
            for number in (1, 2):
                v.resume_until(labels['UniversalLoadError'], 180)
                regs = v.registers()
                assert regs['FL'] & 1, regs
                assert name() == selected.decode()
                report['failures'].append({'number': number, 'registers': regs,
                                           'bootstrap': name(), 'carry_set': True})
                save()
                v.resume_until(labels['RetryWait'], 30)
                advance(v, 20000)
                v.snapshot(folder/('failure-'+str(number)+'.vsf'))
                v.screenshot(folder/('failure-'+str(number)+'.png'))
                if number == 1:
                    v.key_buffer(b'12\x85\x86')
                    advance(v, 100000)
                    assert name() == selected.decode()
                    assert v.checkpoint_info(load_cp)['hits'] == 1
                    v.key_buffer(b'\r')
            # The user inserts the intact working disk and presses Return.
            report['disk_exchange'] = command_text(text_port, 'attach "'+str(good.resolve())+'" 8', folder)
            assert name() == selected.decode()
            report['retry_input'] = set_keys(v, folder, 'retry-after-exchange-down', ['RETURN'])
            v.resume_until(labels['LoadBootstrap'], 30)
            report['bootstrap_after_exchange'] = name()
            assert name() == selected.decode()
            report['retry_release'] = set_keys(v, folder, 'retry-after-exchange-up')
            save()
            for address, resource_name in ((0x6007, 'CM'), (0x150b if args.region == 'pal' else 0x1509, 'TI')):
                transport = b'CB' if args.region == 'pal' and resource_name == 'CM' else b'TB' if args.region == 'pal' else bytes([ord(resource_name[0])|128, ord(resource_name[1])])
                row = selected_row(manifest, transport)
                raw = (ROOT/row['decoded_input_path']).read_bytes()
                start = int.from_bytes(raw[:2], 'little')
                v.resume_until(address, 180)
                actual = v.memory(start, start+len(raw)-3)
                assert actual == raw[2:]
                report['gates'].append({'resource': resource_name, 'name_hex': transport.hex(),
                                        'exact': True, 'sha256': SHA(actual)})
            report['pal_prompt_hits'] = v.checkpoint_info(prompt)['hits']
            assert (report['pal_prompt_hits'] > 0) == (args.region == 'pal')
            v.delete_checkpoint(prompt)
            report['load_attempts'] = v.checkpoint_info(load_cp)['hits']
            assert report['load_attempts'] == 3
            v.delete_checkpoint(load_cp)
            v.resume_until(0x2e56 if args.region == 'pal' else 0x2e54, 60)
            advance(v, 200000)
            actual_timing = timing_state(v, args.region)
            assert actual_timing == expected_timing(args.region, 'ntsc')
            report['intro_timing_exact'] = True
            advance(v, 2000000)
            v.snapshot(folder/'intro-after-retry.vsf')
            v.screenshot(folder/'intro-after-retry.png')
            report['status'] = 'pass'
            report['command_line'] = v.command_line
    except BaseException as error:
        report.update(status='failed', error=repr(error))
        if v.sock:
            try:
                report['failure_registers'] = v.registers()
                report['failure_bootstrap'] = name()
                report['failure_load_attempts'] = v.checkpoint_info(load_cp)['hits']
                v.snapshot(folder/'failure-final.vsf')
                v.screenshot(folder/'failure-final.png')
            except BaseException as diagnostic_error:
                report['diagnostic_error'] = repr(diagnostic_error)
        raise
    finally:
        report['closure'] = v.close()
        report['source_unchanged'] = source.read_bytes() == original
        save()
    print(json.dumps({'status': report['status'], 'region': args.region,
                      'load_attempts': report['load_attempts'], 'source_unchanged': report['source_unchanged']}, indent=2))


if __name__ == '__main__':
    main()
