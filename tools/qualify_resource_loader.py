"""Cold-boot then verify every file through the actual game's Krill adapter."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from hidden_vice import HiddenViceBinary

ROOT = Path(__file__).resolve().parents[1]
VICE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--region', choices=['pal','ntsc'], default='pal')
    p.add_argument('--boost', action='store_true')
    p.add_argument('--universal', action='store_true',help='Test the universal1581 image and namespace/cache wrapping.')
    p.add_argument('--run', required=True)
    p.add_argument('--manifest', type=Path, help='Explicit regional resource contract for an isolated successor')
    p.add_argument('--universal-manifest', type=Path, help='Explicit universal transport contract')
    p.add_argument('--menu-key', help='Explicit ASCII menu choice for a successor UI')
    a = p.parse_args()
    variant = a.region+('-8580' if a.boost else '')
    manifest = json.loads((a.manifest or ROOT/'build'/'game'/variant/'manifest.json').read_text())
    universal=json.loads((a.universal_manifest or ROOT/'build/universal/manifest.json').read_text()) if a.universal else None
    source = ROOT/(universal['disk'] if universal else manifest['disk'])
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    out = ROOT/'analysis'/'native'/a.run
    out.mkdir(parents=True, exist_ok=False)
    disk = out/('working.d81' if universal else 'working.d64')
    shutil.copyfile(source, disk)
    original = json.loads((ROOT/'analysis'/'extracted'/a.region/'resources.json').read_text())
    rows = manifest['resources'] if 'actual_input_path' in manifest['resources'][0] else original['files']
    if universal:
        rows=[dict(row) for row in rows]
        for row in rows:
            if row['name']=='SP' and a.region=='ntsc':
                contract=next(item for item in universal['files'] if item['role']=='ntsc resource SP')
                row['actual_input_path']=contract['decoded_input_path']
                row['actual_input_sha256']=contract['decoded_input_sha256']
    report = {'region':a.region,'universal':a.universal,'boost':a.boost,'menu_key':a.menu_key,'image_sha256':before,'scope':'Synthetic callers through the cold-installed game adapter; not gameplay', 'cases':[]}
    v = HiddenViceBinary(VICE, out/'vice.log', machine=a.region,
                         extra_cli=['-drive8type','1581' if universal else '1541','-drive8truedrive','+autostart-handle-tde','-8',str(disk)])
    try:
        with v:
            v.autostart(disk)
            menu_contract = universal or manifest
            labels = menu_contract.get('menu_labels', {})
            automatic_ntsc = a.region == 'ntsc' and menu_contract.get('ntsc_machine_choice') == 'original-ntsc'
            if (universal or labels) and not automatic_ntsc:
                v.resume_until(labels.get('MenuWait', 0xc01d),timeout=45)
                v.key_buffer(a.menu_key.encode('ascii') if a.menu_key else b'2' if a.boost else b'\r')
            v.resume_until(0x0300, timeout=45)
            v.screenshot(out/'installed.png')
            gr=next(row for row in rows if row['name']=='GR')
            sequence=([gr]+rows) if universal else rows
            def check_load(row,phase):
                expected = (ROOT/row.get('actual_input_path',row.get('path'))).read_bytes()
                address = row['load']
                assert int.from_bytes(expected[:2],'little')==address
                if row.get('actual_input_sha256'):
                    assert hashlib.sha256(expected).hexdigest()==row['actual_input_sha256']
                pattern = bytes((i*17+3)&255 for i in range(21))
                v.write(0xe0, pattern)
                v.write(1,b'\x35',bank='cpu')
                v.write(address,bytes(byte^255 for byte in expected[2:]))
                v.set_registers(A=0,X=ord(row['name'][0]),Y=ord(row['name'][1]),SP=0xfd,FL=0x24)
                v.call(0x0300, timeout=30)
                actual = v.memory(address,row['end']-1)
                regs = v.registers()
                checks = {'bytes_exact':actual==expected[2:], 'zp_preserved':v.memory(0xe0,0xf4)==pattern,
                          'stack_balanced':regs['SP']==0xfd,'carry_clear':not(regs['FL']&1),
                          'start_abi':v.memory(0x109,0x10a)==address.to_bytes(2,'little'),
                          'end_abi':v.memory(4,5)==row['end'].to_bytes(2,'little')}
                report['cases'].append({'name':row['name'],'phase':phase,'bytes':len(actual),'checks':checks,
                                        'sha256':hashlib.sha256(actual).hexdigest()})
                assert all(checks.values()),report['cases'][-1]
                if len(report['cases']) % 10 == 0:
                    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
                    print(variant,len(report['cases']),'exact loads',flush=True)
            for index,row in enumerate(sequence):
                check_load(row,'first-request-GR' if universal and index==0 else 'all-resources')
            if universal:
                # Load the other region's SP transport directly through native
                # Krill. Its directory position forces the88-entry cache window
                # to cross namespaces before the final public GR request.
                other='ntsc' if a.region=='pal' else 'pal'
                transport=next(item for item in universal['files'] if item['role']==other+' resource SP')
                name=bytes.fromhex(transport['name_hex'])
                packed=(ROOT/transport['path']).read_bytes();destination=int.from_bytes(packed[:2],'little')
                backend=json.loads((ROOT/'build/loader/game-native-profile/manifest.json').read_text())
                v.write(0x880,name+b'\0')
                v.write(1,b'\x35',bank='cpu')
                bus=v.memory(0xdd00,0xdd00,'io')[0]
                v.write(0xdd00,bytes([bus&3]),'io')
                v.write(destination,bytes(byte^255 for byte in packed[2:]))
                v.set_registers(X=0x80,Y=0x08,SP=0xfd,FL=0x24)
                v.call(backend['symbols']['loadraw'],timeout=30)
                regs=v.registers();actual=v.memory(destination,destination+len(packed)-3)
                report['foreign_namespace_cache_wrap']={'namespace':other,'name_hex':name.hex(),
                    'raw_bytes_exact':actual==packed[2:],'carry_clear':not(regs['FL']&1)}
                assert all(value for key,value in report['foreign_namespace_cache_wrap'].items() if key in ['raw_bytes_exact','carry_clear'])
                check_load(gr,'after-cache-window-wrap-GR')
            # Exercise the original load-to ABI separately, away from the resident.
            small = next(r for r in original['files'] if r['name']=='S1')
            expected = (ROOT/small['path']).read_bytes()[2:]
            v.write(4,(0xa800).to_bytes(2,'little'))
            v.set_registers(A=0,X=ord('S'),Y=ord('1'),SP=0xfd,FL=0x24)
            v.call(0x0303,timeout=30)
            report['relocated_load_exact'] = v.memory(0xa800,0xa800+len(expected)-1)==expected
            assert report['relocated_load_exact']
            v.assert_hidden()
            report['passed'] = True
            print(variant,len(rows),'exact adapter loads + relocated load PASS',flush=True)
    except Exception as error:
        report.update(passed=False,error=repr(error))
        raise
    finally:
        report['closure'] = v.close()
        report['source_unchanged'] = hashlib.sha256(source.read_bytes()).hexdigest()==before
        (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
