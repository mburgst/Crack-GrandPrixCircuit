"""Create a universal PAL/NTSC, original/optional-boost native 1581 D81.

Regional candidate disks and source captures are read-only inputs. Directory
names are explicitly assigned byte-for-byte after c1541 writes placeholders.
"""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import argparse
from build_game import audit_filename_hashes

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/universal'
ACME=ROOT/'third_party/acme/acme.exe'
C1541=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\c1541.exe')


def sha(data):return hashlib.sha256(data).hexdigest()


def run(command):
    p=subprocess.run(list(map(str,command)),cwd=OUT,capture_output=True,text=True,timeout=180)
    if p.returncode:raise RuntimeError(p.stdout+p.stderr)
    return p.stdout+p.stderr


def patch_boot(region,boost,source,manifest,adapter_template=None):
    data=bytearray(source.read_bytes());load=int.from_bytes(data[:2],'little')
    symbols=manifest['adapter_symbols'];name=symbols['FileName']
    runtime=0x2c00;helper=0x356+manifest['adapter_bytes']
    needle=bytes([0xa2,name&255,0xa0,name>>8])
    template=adapter_template if adapter_template is not None else (ROOT/'build/game'/region/'adapter.bin').read_bytes()
    assert template.count(needle)==1
    hook=0x356+template.index(needle);ret=hook+4
    def absolute(op,address):return bytes([op,address&255,address>>8])
    code=bytearray()
    if boost:
        # If the looked-up metadata name is TI, change only its transport name.
        code+=absolute(0xad,name)+bytes([0xc9,0x54,0xd0,12])
        code+=absolute(0xad,name+1)+bytes([0xc9,0x49,0xd0,5,0xa9,0x42])+absolute(0x8d,name+1)
    if region=='ntsc':code+=absolute(0xad,name)+bytes([0x09,0x80])+absolute(0x8d,name)
    code+=needle+absolute(0x4c,ret)
    assert helper+len(code)<=0x500,(hex(helper),len(code))
    def patch(address,payload):
        offset=runtime-load+2+address-0x300
        before=bytes(data[offset:offset+len(payload)])
        data[offset:offset+len(payload)]=payload
        return {'runtime_address':address,'before_hex':before.hex(),'after_hex':payload.hex()}
    edits=[]
    if region=='ntsc' or boost:
        edits.append(patch(hook,absolute(0x4c,helper)+b'\xea'))
        edits.append(patch(helper,code))
    return bytes(data),{'region':region,'boost':boost,'hook':hook,'helper':helper,
                        'helper_bytes':len(code) if edits else 0,'source_sha256':sha(source.read_bytes()),'edits':edits}


def directory(disk,files):
    data=bytearray(disk.read_bytes());track,sector=40,3;index=0;visited=set();rows=[]
    def offset(t,s):
        assert 1<=t<=80 and 0<=s<40,(t,s)
        return ((t-1)*40+s)*256
    while track:
        assert (track,sector) not in visited;visited.add((track,sector));base=offset(track,sector)
        for slot in range(8):
            entry=base+slot*32
            if not (data[entry+2]&7):continue
            row=files[index];name=bytes.fromhex(row['name_hex'])
            data[entry+5:entry+21]=name.ljust(16,b'\xa0')
            t,s=data[entry+3],data[entry+4];payload=bytearray();chain=set()
            while t:
                assert (t,s) not in chain;chain.add((t,s));pos=offset(t,s)
                nt,ns=data[pos],data[pos+1]
                payload+=data[pos+2:pos+256] if nt else data[pos+2:pos+1+ns]
                t,s=nt,ns
            expected=(ROOT/row['path']).read_bytes()
            assert bytes(payload)==expected,row
            rows.append({'name_hex':name.hex(),'payload_sha256':sha(payload),
                         'bytes':len(payload),'exact':True,'directory_track':track,'directory_sector':sector,'slot':slot})
            index+=1
        track,sector=data[base],data[base+1]
    assert index==len(files)
    disk.write_bytes(data)
    return rows


def main(revision='05'):
    raise RuntimeError('Dual-audio builds are withdrawn. Use build_original_audio_release.py for original music/replay only.')
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'files').mkdir(exist_ok=True)
    files=[]
    def add(name,data,role):
        assert name not in [bytes.fromhex(row['name_hex']) for row in files],name
        path=OUT/'files'/('f%03d.prg'%len(files));path.write_bytes(data)
        files.append({'name_hex':name.hex(),'path':str(path.relative_to(ROOT)),
                      'sha256':sha(data),'bytes':len(data),'role':role})
        return files[-1]
    shutil.copyfile(ROOT/'src/loader/universal-boot.asm',OUT/'universal-boot.asm')
    (OUT/'menu-assembly.log').write_text(run([ACME,'-f','cbm','-o','universal.prg','-l','universal.labels','universal-boot.asm']))
    add(b'BOOT',(OUT/'universal.prg').read_bytes(),'Visible universal audio choice and region detection')
    boot_patches=[]
    for region in ('pal','ntsc'):
        manifest=json.loads((ROOT/'build/game'/region/'manifest.json').read_text())
        for boost in (False,True):
            label=region+('-8580' if boost else '')
            source=ROOT/'build/game'/label/'boot.prg'
            boot,receipt=patch_boot(region,boost,source,manifest)
            bootstrap=(b'P' if region=='pal' else b'N')+(b'X' if boost else b'B')
            add(bootstrap,boot,region+' '+('8580 two-voice boost' if boost else 'original three-voice')+' regional bootstrap')
            boot_patches.append(receipt)
        for row in manifest['resources']:
            name=row['name'].encode('ascii');payload=(ROOT/'build/game'/region/(row['name']+'.dali.prg')).read_bytes()
            if row['name']=='SP' and region=='ntsc':
                score=json.loads((ROOT/'build/score/manifest.json').read_text())
                raw=bytearray((ROOT/'build/score/score.prg').read_bytes())
                at=score['symbols']['ScoreName']-int.from_bytes(raw[:2],'little')+2
                assert raw[at]==0x48;raw[at]=0xc8
                (OUT/'score-ntsc.prg').write_bytes(raw)
                loader=json.loads((ROOT/'build/loader/game-native-profile/manifest.json').read_text())
                packer=ROOT/loader['dali']['path']
                (OUT/'score-ntsc-packer.log').write_text(run([packer,'-o',OUT/'score-ntsc.dali.prg',OUT/'score-ntsc.prg']))
                payload=(OUT/'score-ntsc.dali.prg').read_bytes()
            if region=='ntsc':name=bytes([name[0]|0x80,name[1]])
            record=add(name,payload,region+' resource '+row['name'])
            decoded=(OUT/'score-ntsc.prg') if row['name']=='SP' and region=='ntsc' else ROOT/row['actual_input_path']
            record['decoded_input_path']=str(decoded.relative_to(ROOT))
            record['decoded_input_sha256']=sha(decoded.read_bytes())
        boost=(ROOT/'build/game'/(region+'-8580')/'TI.dali.prg').read_bytes()
        record=add(bytes([0xd4 if region=='ntsc' else 0x54,0x42]),boost,region+' optional boosted title')
        boost_manifest=json.loads((ROOT/'build/game'/(region+'-8580')/'manifest.json').read_text())
        title=next(row for row in boost_manifest['resources'] if row['name']=='TI')
        record['decoded_input_path']=title['actual_input_path']
        record['decoded_input_sha256']=title['actual_input_sha256']
        for char in '0123456789ABCDEFGHIJK':
            name=bytes([0xc8 if region=='ntsc' else 0x48,ord(char)])
            add(name,(ROOT/'build/score'/region/('H'+char+'.prg')).read_bytes(),region+' original score sector '+char)
    disk=ROOT/('dist/GrandPrixCircuit-Krill-Dali-Universal-candidate'+revision+'.d81')
    command=[C1541,'-format','grand prix,gp','d81',disk]
    for i,row in enumerate(files):command+=['-write',ROOT/row['path'],'f%03d'%i]
    (OUT/'disk.log').write_text(run(command))
    audit=directory(disk,files)
    hash_audit=audit_filename_hashes([bytes.fromhex(row['name_hex']) for row in files])
    report={'status':'universal native1581 candidate; native boot/game qualification separate',
            'disk':str(disk.relative_to(ROOT)),'disk_sha256':sha(disk.read_bytes()),
            'bytes':disk.stat().st_size,'files':files,'directory_payload_audit':audit,
            'boot_patches':boot_patches,'source_regions':['pal','ntsc'],
            'filename_hash_audit':hash_audit,
            'audio_modes':['original three SID voices plus digi','optional8580 boost: two SID voices plus digi'],
            'score_seeds':'Separate original regional sectors; NTSC SP uses high-bit H filenames',
            'limits':['Requires native1581/D81 drive support; regional D64s retain1541 support',
                      '8580 boost deliberately removes SID voice3 tonal part','No physical hardware qualification']}
    (OUT/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('files','directory_payload_audit','boot_patches','filename_hash_audit')},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision',default='05')
    args=parser.parse_args()
    main(args.revision)
