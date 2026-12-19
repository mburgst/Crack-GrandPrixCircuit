"""Derive original drive/bootstrap evidence and independently check extraction."""
from pathlib import Path
import hashlib
import json
from py65.disassembler import Disassembler
from py65.devices.mpu6502 import MPU

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis'/'raw-captures'

def digest(data): return hashlib.sha256(data).hexdigest()

def disassemble(memory,start,end,path):
    m=MPU()
    m.memory[:]=memory
    d=Disassembler(m)
    lines=[]
    at=start
    while at<=end:
        size,text=d.instruction_at(at)
        lines.append(f'{at:04x}  {bytes(memory[at:at+size]).hex():6}  {text}')
        at+=size
    path.write_text('\n'.join(lines)+'\n')

def mapped_boot(region):
    path=ROOT/'analysis'/'extracted'/region/'files'/'00-GP.prg'
    prg=path.read_bytes()
    assert prg[:2]==b'\x2b\x00'
    raw=prg[2:]
    memory=bytearray(65536)
    memory[0x2b:0xc2]=raw[:0xc2-0x2b]
    tail=raw[0xc2-0x2b:]
    memory[0x20bf:0x20bf+len(tail)]=tail
    assert memory[0x20d2]==0x20
    bootstrap=int.from_bytes(memory[0x20d3:0x20d5],'little')
    delta=bootstrap-0x266e
    assert delta in [0,-15]
    assert memory[bootstrap:bootstrap+4]==b'\xa2\x01\xa0\xe5'
    (OUT/f'boot-{region}-mapped.bin').write_bytes(memory)
    xor_key=memory[0x2d]
    for at in range(0x2686+delta,0x27a1+delta): memory[at]^=xor_key
    assert memory[0x26d4+delta:0x26da+delta]==b'M-R\xfe\xff\x01'
    assert memory[0x2748+delta:0x274c+delta]==b'\xb1\x04\x45\x2f'
    (OUT/f'boot-{region}-xor1.bin').write_bytes(memory)
    drive_key=memory[0x2f]
    drive=bytearray(65536)
    code=bytes(value^drive_key for value in memory[0x21e5+delta:0x2668+delta])
    drive[0x300:0x300+len(code)]=code
    assert drive[0x300:0x303]==b'\x4c\xe1\x06'
    assert drive[0x309:0x30c]==b'\x20\xb6\x06'
    (OUT/f'drive-{region}-decoded.bin').write_bytes(drive)
    disassemble(memory,bootstrap,0x27a0+delta,OUT/f'bootstrap-{region}.disassembly.txt')
    disassemble(drive,0x300,0x782,OUT/f'drive-{region}.disassembly.txt')
    return {'region':region,'boot_path':str(path.relative_to(ROOT)),'boot_sha256':digest(prg),
            'bootstrap_entry':bootstrap,'bootstrap_xor_key':xor_key,'drive_xor_key':drive_key,'drive_code_bytes':len(code),'drive_code_sha256':digest(code),
            'mapping':'Original PRG loads $002b..$00c1 then overwritten KERNAL LOAD pointer redirects remainder to $20bf.',
            'rom_guard':{'command_hex':memory[0x26d4+delta:0x26da+delta].hex(),'expected_byte':0x67,'failure':'JMP ($fffc) reset'},
            'drive_layout_check':{'entry':0x6e1,'track':21,'sector':0,'record_pairs':17,
                                  'fields':'Two alternating tuples: span low count Y, high count $0d, edge data bytes.',
                                  'failure':'Drive job $0f; initializer repeats seek+execute until job $01.'}}

def independent_extract(region):
    base=ROOT/'analysis'/'extracted'/region
    data=(base/'logical-diagnostic-with-errors.d64').read_bytes()
    offset={}
    count=0
    for track in range(1,36):
        for sector in range(21 if track<=17 else 19 if track<=24 else 18 if track<=30 else 17):
            offset[track,sector]=count*256
            count+=1
    assert len(data)==683*257 and data[683*256:]==bytes([1])*683
    def block(key): return data[offset[key]:offset[key]+256]
    directory=block((18,2))
    assert directory[:3]==b'\x00\x00\x6f'
    manifest=json.loads((base/'resources.json').read_text())
    expected={file['name']:file for file in manifest['files']}
    ownership={}
    checked=[]
    for at in range(3,252,4):
        track,sector,c1,c2=directory[at:at+4]
        if not track: continue
        name=bytes([c1,c2]).decode('ascii')
        result=bytearray()
        chain=[]
        while track:
            key=(track,sector)
            assert key not in chain and key not in ownership
            ownership[key]=name
            chain.append(key)
            part=block(key)
            result.extend(part[2:] if part[0] else part[2:part[1]+1])
            track,sector=part[:2]
        expected_file=expected.pop(name)
        assert digest(result)==expected_file['sha256']
        assert bytes(result)==(ROOT/expected_file['path']).read_bytes()
        checked.append({'name':name,'bytes':len(result),'sha256':digest(result),'chain':chain})
    assert not expected and len(checked)==41
    dos=json.loads((base/'audit.json').read_text())['files']
    overlaps=[key for file in dos for key in map(tuple,file['chain']) if key in ownership]
    assert not overlaps
    return {'region':region,'resources_checked':len(checked),'payload_bytes':sum(x['bytes']-2 for x in checked),
            'resource_chain_sectors':len(ownership),'shared_resource_sectors':0,'dos_boot_overlap':overlaps,'files':checked}

def main():
    evidence=[mapped_boot(region) for region in ['pal','ntsc']]
    extraction=[independent_extract(region) for region in ['pal','ntsc','pal-alt','ntsc-alt']]
    report={'tool_sha256':digest(Path(__file__).read_bytes()),'bootstrap_evidence':evidence,'independent_extraction':extraction,
            'regional_drive_bytes_identical':evidence[0]['drive_code_sha256']==evidence[1]['drive_code_sha256']}
    (OUT/'protection-audit.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'bootstrap_evidence':evidence,'independent_extraction':[{k:v for k,v in x.items() if k!='files'} for x in extraction],
                      'regional_drive_bytes_identical':report['regional_drive_bytes_identical']},indent=2))

if __name__=='__main__': main()
