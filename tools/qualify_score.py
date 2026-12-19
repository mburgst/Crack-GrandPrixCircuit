"""Native score-file fixtures; not a claim of live game/menu qualification."""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import subprocess
import shutil
from hidden_vice import HiddenViceBinary
from build_game import exact_ascii_directory

ROOT=Path(__file__).resolve().parents[1]
VICE=Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')
PROFILE=ROOT/'build/loader/game-native-profile'

def sha(data): return hashlib.sha256(data).hexdigest()

def disk_files(raw):
    is_d81=len(raw)==819200
    counts=[40]*80 if is_d81 else [21]*17+[19]*7+[18]*6+[17]*5
    def sector(t,s):
        at=(sum(counts[:t-1])+s)*256
        return raw[at:at+256]
    t,s=sector(40 if is_d81 else 18,0)[:2]
    result={}
    while t:
        block=sector(t,s)
        t,s=block[:2]
        for at in range(0,256,32):
            entry=block[at:at+32]
            if not entry[2]&7:continue
            name=entry[5:21].rstrip(b'\xa0').decode('latin1')
            ft,fs=entry[3:5]
            payload=bytearray()
            seen=set()
            while ft:
                assert (ft,fs) not in seen
                seen.add((ft,fs))
                data=sector(ft,fs)
                payload.extend(data[2:] if data[0] else data[2:data[1]+1])
                ft,fs=data[:2]
            result[name]=bytes(payload)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region',choices=['pal','ntsc'],default='pal')
    p.add_argument('--write-protect',action='store_true')
    p.add_argument('--run',required=True)
    p.add_argument('--image',type=Path)
    p.add_argument('--drive-type',type=int,choices=[1541,1581],default=1541)
    p.add_argument('--namespace',type=lambda s:int(s,0),default=0x48)
    p.add_argument('--score-prg',type=Path)
    p.add_argument('--score-root',type=Path,default=ROOT/'build/score',
                   help='Score manifest and default PRG directory; legacy layout remains the default.')
    a=p.parse_args()
    folder=ROOT/'analysis/native'/a.run
    folder.mkdir(parents=True,exist_ok=False)
    backend=json.loads((PROFILE/'manifest.json').read_text())
    score_root=a.score_root.resolve()
    score=json.loads((score_root/'manifest.json').read_text())
    boot=bytearray(0x903-0x801)
    boot[:12]=bytes.fromhex('0b080a009e32333034000000')
    boot[0x900-0x801:]=bytes.fromhex('4c0009')
    (folder/'boot.prg').write_bytes(b'\x01\x08'+boot)
    disk=folder/('working.d81' if a.drive_type==1581 else 'working.d64')
    files=score['regional_score_files'][a.region]['files']
    if a.image:
        shutil.copyfile(a.image,disk)
    else:
        assert a.drive_type==1541 and a.namespace==0x48
        command=[VICE.with_name('c1541.exe'),'-format','score,gp','d64',disk,'-write',folder/'boot.prg','boot']
        for row in files: command+=['-write',ROOT/row['path'],row['filename']]
        result=subprocess.run(list(map(str,command)),cwd=folder,capture_output=True,text=True,timeout=120)
        (folder/'disk.log').write_text(result.stdout+result.stderr)
        assert result.returncode==0
        exact_ascii_directory(disk,[b'BOOT']+[row['filename'].encode() for row in files])
    before_disk=disk.read_bytes()
    expected_files=disk_files(before_disk)
    source_hash=sha(a.image.read_bytes()) if a.image else None
    report={'scope':__doc__,'region':a.region,'write_protected':a.write_protect,'drive_type':a.drive_type,'namespace_byte':a.namespace,
            'source_image':str(a.image) if a.image else None,'source_image_sha256':source_hash,
            'fixture_start':'RAM boot stub plus real native loader install' if a.image else 'BASIC LOAD from private fixture disk',
            'score_manifest':str((score_root/'manifest.json').relative_to(ROOT)),
            'score_manifest_sha256':sha((score_root/'manifest.json').read_bytes()),
            'allows_pa_cache_bit3_clear':bool(score.get('invalidates_pa_cache',False)),
            'zero_page_scope':'Exact restoration except $9d bit3 clears only when declared by the score manifest.',
            'rows':[],'status':'running'}
    def save(): (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    extra=['-speed','0','-drive8type',str(a.drive_type),'-drive8truedrive','-8',str(disk),'+autostart-handle-tde']
    if a.write_protect: extra+=['-attach8ro']
    v=HiddenViceBinary(VICE,folder/'vice.log',machine=a.region,extra_cli=extra)
    try:
        with v:
            v.resume_until(0xa474,30)
            if a.image:
                v.write(0x801,boot)
                v.write(0x2d,struct.pack('<HHH',0x80d,0x80d,0x80d))
                v.key_buffer(b'RUN\r')
            else:v.key_buffer(b'LOAD"BOOT",8,1\rRUN\r')
            v.resume_until(0x900,60)
            for name in ['resident.prg','install.prg']:
                data=(PROFILE/name).read_bytes()
                v.write(int.from_bytes(data[:2],'little'),data[2:])
            v.write(0x830,bytes.fromhex('4c3008'))
            v.write(0xba,b'\x08')
            v.write(1,b'\x37')
            v.set_registers(A=0,X=0,Y=0,FL=0x24,SP=0xff)
            v.call(backend['symbols']['install'],0x830,120)
            assert v.registers()['A']==0 and not v.registers()['FL']&1
            for address,data in [(0xdc0d,b'\x7f'),(0xdd0d,b'\x7f'),(0xd01a,b'\0'),(0xd015,b'\0'),(0xd011,b'\x0b')]:
                v.write(address,data,'io')
            v.memory(0xdc0d,0xdc0d,'io')
            v.memory(0xdd0d,0xdd0d,'io')
            v.write(1,b'\x35')
            plugin=a.score_prg or score_root/'score.prg'
            data=plugin.read_bytes()
            report['score_prg_sha256']=sha(data)
            assert data[score['symbols']['ScoreName']-score['base']+2]==a.namespace
            v.write(score['base'],data[2:])
            v.write(0x300,bytes((i*41+9)&255 for i in range(256)))
            def operation(kind,sector,wanted=None):
                if wanted is not None:v.write(0x200,wanted)
                v.write(4,b'\0\x02')
                if score.get('invalidates_pa_cache',False):
                    v.write(0x9d,bytes([v.memory(0x9d,0x9d)[0]|8]))
                old_zp=v.memory(2,255)
                expected_zp=bytearray(old_zp)
                if score.get('invalidates_pa_cache',False):expected_zp[0x9d-2]&=0xf7
                old_page3=v.memory(0x300,0x3ff)
                controls=[v.memory(addr,addr,'io')[0] for addr in [0xdc0e,0xdc0f,0xdd0e,0xdd0f]]
                v.set_registers(A=kind,X=sector,Y=1,FL=0x24)
                try:
                    v.call(score['entry'],0x830,120)
                except BaseException:
                    report['failure_registers']=v.registers()
                    report['drive_register_response_hex']=v.request(0x31,b'\x01').hex()
                    body=v.request(0x01,struct.pack('<BHHBH',0,0,0x1fff,1,0))
                    (folder/'drive-failure.bin').write_bytes(body[2:])
                    (folder/'host-failure.bin').write_bytes(v.memory(0,0xffff))
                    v.snapshot(folder/'failure.vsf')
                    save()
                    raise
                regs=v.registers()
                actual=v.memory(0x200,0x2ff)
                new_zp=v.memory(2,255)
                row={'kind':'read' if kind==0 else 'write','sector':sector,'status':regs['A'],'carry':bool(regs['FL']&1),
                     'zero_page_preserved':new_zp==expected_zp,'page0300_preserved':v.memory(0x300,0x3ff)==old_page3,
                     'pa_cache_before':old_zp[0x9d-2],'pa_cache_after':new_zp[0x9d-2],
                     'pa_cache_bit3_seeded':bool(score.get('invalidates_pa_cache',False)),
                     'timer_controls_preserved':[v.memory(addr,addr,'io')[0] for addr in [0xdc0e,0xdc0f,0xdd0e,0xdd0f]]==controls,
                     'actual_payload_sha256':sha(actual),'wanted_ram_preserved':wanted is None or actual==wanted}
                report['rows'].append(row);save()
                assert row['zero_page_preserved'] and row['page0300_preserved'] and row['timer_controls_preserved'] and row['wanted_ram_preserved'],row
                return row,actual
            for sector in [0,8,15,20]:
                filename=chr(a.namespace)+files[sector]['filename'][1:]
                expected=expected_files[filename][2:]
                row,actual=operation(0,sector)
                assert not row['carry'] and row['status']==0 and actual==expected,row
                wanted=bytes(x^((sector+37)&255) for x in expected)
                row,actual=operation(1,sector,wanted)
                assert row['carry']==a.write_protect,row
                assert (row['status']!=0) if a.write_protect else (row['status']==0),row
                row,actual=operation(0,sector)
                assert not row['carry'] and actual==(expected if a.write_protect else wanted),row
                if not a.write_protect:expected_files[filename]=b'\x00\x02'+wanted
            report['status']='pass'
            v.snapshot(folder/'final.vsf')
    except BaseException as error:
        report['status']='fail';report['error']=repr(error);save()
        raise
    finally:
        report['closure']=v.close()
        report['disk_unchanged_when_protected']=not a.write_protect or disk.read_bytes()==before_disk
        report['all_disk_files_exact']=disk_files(disk.read_bytes())==expected_files
        report['source_image_unchanged']=not a.image or sha(a.image.read_bytes())==source_hash
        save()
    assert report['disk_unchanged_when_protected'] and report['all_disk_files_exact']
    assert report['source_image_unchanged'] and report['closure']['process_closed']
    print(json.dumps(report,indent=2))

if __name__=='__main__': main()
