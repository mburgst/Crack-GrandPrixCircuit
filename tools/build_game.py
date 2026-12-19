"""Build initial regional native Krill/Dali candidates from preserved originals.

Original Huffman resource decoding remains in the original CM for this first
integration. Sector score I/O is explicitly unqualified until its bridge lands.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ACME = ROOT / 'third_party/acme/acme.exe'
VICE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
PROFILE = ROOT / 'build/loader/game-native-profile'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(command, cwd):
    p = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True,
                       text=True, timeout=180)
    if p.returncode:
        raise RuntimeError(p.stdout+p.stderr)
    return p.stdout+p.stderr


def labels(path):
    return {name:int(value,16) for name,value in re.findall(
        r'(?m)^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)', path.read_text())}


def exact_ascii_directory(disk, filenames):
    """c1541 CLI PETSCII conversion is bypassed explicitly and audited."""
    data=bytearray(disk.read_bytes())
    counts=[21]*17+[19]*7+[18]*6+[17]*5
    track,sector=18,1;index=0;visited=set();entries=[]
    while track:
        assert (track,sector) not in visited
        visited.add((track,sector))
        offset=(sum(counts[:track-1])+sector)*256
        for slot in range(8):
            base=offset+slot*32
            if data[base+2]&7:
                name=filenames[index];assert len(name)<=16
                data[base+5:base+21]=name.ljust(16,b'\xa0')
                entries.append({'index':index,'bytes_hex':name.hex(),'track':track,'sector':sector,'slot':slot})
                index+=1
        track,sector=data[offset],data[offset+1]
    assert index==len(filenames),(index,len(filenames))
    disk.write_bytes(data)
    return entries


def filename_hash(name):
    """Exact r194 FNAMEHASH for the configured two-byte name cap."""
    name=name[:2]
    accumulator=y=index=len(name)
    carry=1
    while index:
        temporary=accumulator
        total=y+name[index-1]+carry
        y=accumulator=total&255
        carry=int(total>255)
        total=accumulator+temporary+carry
        accumulator=total&255
        carry=int(total>255)
        index-=1
    return accumulator|(y<<8)


def audit_filename_hashes(names):
    seen={};rows=[]
    for name in names:
        value=filename_hash(name)
        assert value not in seen,('Krill two-byte filename hash collision',seen.get(value),name,hex(value))
        seen[value]=name
        rows.append({'name_hex':name.hex(),'hash':value})
    return {'status':'pass','filename_cap':2,'entries':rows,'all_unique':True}


def build(region, profile=PROFILE, legacy=False, audio='original', score=True, clock=False, revision='05', out_root=None, score_root=None):
    if audio != 'original' or clock:
        raise RuntimeError('Music/replay alterations are withdrawn by user instruction; original audio only.')
    label=region+('' if audio=='original' and not clock else ('-8580' if audio!='original' else '-original')+('-ntsc-title-clock' if clock else ''))
    out = (Path(out_root).resolve() if out_root else ROOT / 'build/game') / label
    out.mkdir(parents=True, exist_ok=True)
    resources = json.loads((ROOT / 'analysis/extracted' / region / 'resources.json').read_text())
    loader = json.loads((profile / 'manifest.json').read_text())
    assert loader['settings']['LOAD_VIA_KERNAL_FALLBACK'] == 0
    assert loader['artifacts']['resident.prg']['load_address'] == 0x0500
    assert loader['artifacts']['resident.prg']['end_exclusive'] <= 0x0780
    assert len(resources['files']) == 41
    symbols = loader['symbols']
    files=list(resources['files'])
    score_root = Path(score_root or ROOT/'build/score').resolve()
    if score and not legacy:
        score_manifest=json.loads((score_root/'manifest.json').read_text())
        score_data=(score_root/'score.prg').read_bytes()
        assert sha(score_data)==score_manifest['score_prg_sha256']
        files.append({'name':'SP','path':str((score_root/'score.prg').relative_to(ROOT)),'sha256':sha(score_data),
                      'load':int.from_bytes(score_data[:2],'little'),'end':score_manifest['end_exclusive']})
    constants = {'LoaderZp': loader['zero_page']['first'],
                 'LoaderZpBytes': loader['zero_page']['last']-loader['zero_page']['first']+1,
                 'LoaderOffset': symbols['loadaddroffslo'],
                 'KrillLoadCompd': symbols['loadcompd'], 'KrillInstall': symbols['install'],
                 'Metadata': 0x0780, 'MetadataBytes': len(files)*6}
    if score and not legacy: constants['ScoreEntry'] = score_manifest['entry']
    (out / 'game-symbols.inc').write_text(''.join('%s = $%x\n' % row for row in constants.items()))
    shutil.copyfile(ROOT / 'src/loader/game-adapter.asm', out / 'game-adapter.asm')
    if score and not legacy:
        with (out/'game-adapter.asm').open('a') as stream:
            stream.write('\n'+(ROOT/'src/score/thunk.asm').read_text())
            stream.write('\n!if * > $0500 { !error "Score thunk overlaps loader" }\n')
    shutil.copyfile(ROOT / 'src/loader/boot.asm', out / 'boot.asm')
    (out / 'adapter.log').write_text(run([ACME, '-f', 'plain', '-o', 'adapter.bin',
        '-l', 'adapter.labels', 'game-adapter.asm'], out))
    adapter_symbols = labels(out / 'adapter.labels')
    with (out/'game-symbols.inc').open('a') as stream:
        stream.write('FatalBrk = $%x\n'%adapter_symbols['FatalBrk'])
    raw = bytearray((ROOT / 'analysis/native/pal-original-loader-02/ram.bin').read_bytes()[0x300:0x356])
    def jump(addr, target):
        raw[addr-0x300:addr-0x300+3] = b'\x4c'+target.to_bytes(2,'little')
    jump(0x300, adapter_symbols['GameLoad'])
    jump(0x303, adapter_symbols['GameLoadTo'])
    jump(0x306, adapter_symbols['ScoreRead' if score and not legacy else 'SectorUnqualified'])
    jump(0x309, adapter_symbols['ScoreWrite' if score and not legacy else 'SectorUnqualified'])
    # The old drive-poll/BRK targets lived in the replaced original loader.
    raw[0x32c-0x300:0x32c-0x300+3] = bytes.fromhex('205503')
    raw[0x335-0x300:0x335-0x300+3] = b'\x20'+adapter_symbols['FatalBrk'].to_bytes(2,'little')
    runtime = bytearray(0x600)
    runtime[:len(raw)] = raw
    adapter = (out / 'adapter.bin').read_bytes()
    runtime[0x56:0x56+len(adapter)] = adapter
    resident = (profile / 'resident.prg').read_bytes()
    assert sha(resident) == loader['artifacts']['resident.prg']['sha256']
    runtime[0x200:0x200+len(resident)-2] = resident[2:]
    metadata = bytearray()
    packed = []
    dali = ROOT / loader['dali']['path']
    assert sha(dali.read_bytes()) == loader['dali']['sha256']
    expanded_names={'TI','CR','PA','D1','D2','D3','GR','C1','C2','C3'}|{'P'+str(i) for i in range(10)}|{'T'+str(i) for i in range(1,9)}
    delta_names={'GR','C1','C2','C3'}|{'T'+str(i) for i in range(1,9)}
    for row in files:
        original = ROOT / row['path']
        data = original.read_bytes()
        assert sha(data) == row['sha256']
        filename = row['name']
        patches=[]
        if not legacy and filename in expanded_names:
            original=ROOT/'analysis/extracted'/region/('unpacked-delta' if filename in delta_names else 'unpacked')/(filename+'.prg')
            data=original.read_bytes()
        if not legacy and filename=='TI' and (audio!='original' or clock):
            audio_source='TI-'+('boost' if audio!='original' else 'original')+('-ntsc-clock' if clock and region=='pal' else '')+'.prg'
            original=ROOT/'build/audio'/region/audio_source;data=original.read_bytes()
        load=int.from_bytes(data[:2],'little');end=load+len(data)-2
        if not legacy and filename=='CM':
            modified=bytearray(data)
            for address in (0x0922,0x0926):
                offset=address-load+2;before=modified[offset:offset+3]
                modified[offset:offset+3]=bytes.fromhex('4c0009')
                patches.append({'address':address,'before':before.hex(),'after':'4c0009','reason':'Dali already expands original Huffman resource'})
            data=bytes(modified)
        source=out/(filename+'.source.prg');source.write_bytes(data)
        metadata += filename.encode('ascii')+load.to_bytes(2,'little')+end.to_bytes(2,'little')
        target = out / (filename+'.dali.prg')
        (out / (filename+'.packer.log')).write_text(run([dali, '-o', target, source], out))
        packed.append({'name': filename, 'source_sha256': row['sha256'], 'source_bytes':len(data),
                       'bytes':target.stat().st_size, 'sha256':sha(target.read_bytes()),
                       'load':load, 'end':end,'actual_input_path':str(source.relative_to(ROOT)),
                       'actual_input_sha256':sha(data),'patches':patches})
    assert len(metadata) == len(files)*6 and len(metadata)<=255
    runtime[0x480:0x480+len(metadata)] = metadata
    (out / 'runtime.bin').write_bytes(runtime)
    shutil.copyfile(profile / 'install.prg', out / 'install.prg')
    (out / 'boot.log').write_text(run([ACME, '-f', 'cbm', '-o', 'boot.prg',
        '-l', 'boot.labels', 'boot.asm'], out))
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    suffix='candidate02' if legacy else audio+('-ntsc-title-clock' if clock else '')+'-candidate'+revision
    disk = dist / ('GrandPrixCircuit-Krill-Dali-'+region.upper()+'-'+suffix+'.d64')
    command = [VICE.with_name('c1541.exe'), '-format', 'grand prix,gp', 'd64', disk,
               '-write', out / 'boot.prg', 'boot']
    for row in packed:
        command += ['-write', out / (row['name']+'.dali.prg'), row['name']]
    score_files=[]
    if score and not legacy:
        for sector in range(21):
            name='H'+'0123456789ABCDEFGHIJK'[sector]
            path=score_root/region/(name+'.prg')
            assert path.is_file(),path
            command+=['-write',path,name]
            score_files.append({'name':name,'path':str(path.relative_to(ROOT)),'sha256':sha(path.read_bytes())})
    (out / 'disk.log').write_text(run(command, out))
    filenames=[b'BOOT']+[r['name'].encode('ascii') for r in packed+score_files]
    directory=exact_ascii_directory(disk,filenames)
    hash_audit=audit_filename_hashes(filenames)
    report = {'status':'first regional native candidate; game and score I/O qualification pending',
              'region':region,'original_source_sha256':resources['source_sha256'],
              'disk':str(disk.relative_to(ROOT)),'disk_sha256':sha(disk.read_bytes()),
              'resources':packed,'resource_input_bytes':sum(r['source_bytes'] for r in packed),
              'preserved_source_resource_bytes':sum(row['bytes'] for row in resources['files']),
              'dali_resource_bytes':sum(r['bytes'] for r in packed),
              'adapter_bytes':len(adapter),'adapter_symbols':adapter_symbols,
              'loader_manifest_sha256':sha((profile/'manifest.json').read_bytes()),
              'runtime_sha256':sha(runtime),'boot_bytes':(out/'boot.prg').stat().st_size,
              'directory_names':directory,
              'filename_hash_audit':hash_audit,
              'expanded_dali':not legacy,'audio_mode':audio,'pal_ntsc_title_clock':clock,
              'score_files':score_files,'score_transport_compiled':score and not legacy,
              'score_root':str(score_root.relative_to(ROOT)),
              'protection_scope':'Original loader replaced; no claim of protection removed until source audit confirms it',
              'limits':['Native Krill only; no KERNAL fallback','Score workspace/save qualification separate',
                        'Complete gameplay qualification pending']+(['8580 boost mutes SID voice3; explicit two-voice-plus-digi arrangement'] if audio!='original' else [])}
    (out / 'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region', choices=('pal','ntsc','both'), default='both')
    p.add_argument('--loader', type=Path, default=PROFILE)
    p.add_argument('--legacy',action='store_true')
    p.add_argument('--no-score',action='store_true')
    p.add_argument('--audio',choices=('original','8580-2voice-boost'),default='original')
    p.add_argument('--pal-ntsc-title-clock',action='store_true')
    p.add_argument('--revision',default='05')
    p.add_argument('--out-root',type=Path,help='Isolated regional output directory')
    p.add_argument('--score-root',type=Path,help='Qualified score transport and seed directory')
    a = p.parse_args()
    for region in ('pal','ntsc') if a.region == 'both' else (a.region,):
        result = build(region, a.loader,a.legacy,a.audio,not a.no_score,a.pal_ntsc_title_clock,a.revision,a.out_root,a.score_root)
        print(json.dumps({k:v for k,v in result.items() if k not in ('resources','adapter_symbols','directory_names','score_files','filename_hash_audit')},indent=2))
