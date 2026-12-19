"""Audit candidate03's native first-track UI, driving, and music lifecycle receipts."""
from pathlib import Path
import hashlib
import json
from PIL import Image, ImageChops

ROOT=Path(__file__).resolve().parents[1]
NATIVE=ROOT/'analysis/native'
SHA=lambda b:hashlib.sha256(b).hexdigest()


def report(run):
    folder=NATIVE/run
    path=folder/'report.json'
    data=json.loads(path.read_text())
    assert data['source_unchanged'] and data['closure']['process_closed'],run
    assert SHA(Path(data['source']).read_bytes())==data['source_sha256'],run
    if data.get('restored_native_snapshot'):
        snapshot=Path(data['restored_native_snapshot'])
        if not snapshot.is_absolute():snapshot=(ROOT.parent if snapshot.parts[0]==ROOT.name else ROOT)/snapshot
        assert SHA(snapshot.read_bytes())==data['restored_native_snapshot_sha256'],run
    for item in data['inputs']:
        if 'keys' in item:assert item['only_keyboard_module_changed']
    return folder,data,SHA(path.read_bytes())


def capture(run,label):
    folder,data,_=report(run)
    item=next(x for x in data['captures'] if x['label']==label)
    raw=(folder/(label+'.bin')).read_bytes()
    assert SHA(raw)==item['ram_sha256']
    return {'run':run,'label':label,'source_sha256':data['source_sha256'],
            'ram_sha256':SHA(raw),'snapshot_sha256':SHA((folder/(label+'.vsf')).read_bytes()),
            'png_sha256':SHA((folder/(label+'.png')).read_bytes()),
            'png':str((folder/(label+'.png')).relative_to(ROOT)),
            'registers':item['registers'],'state':item['menu_state'],
            'speed_state':item['speed_zp7e'],'clock_state':item['clock_zp1b1c'],
            'nmi_vector':int.from_bytes(raw[0xfffa:0xfffc],'little'),
            'irq_vector':int.from_bytes(raw[0xfffe:0x10000],'little'),
            'ui_music_flags':item['music_mute_flags']},raw


def compare_images(first,second):
    a=Image.open(ROOT/first['png']).convert('RGB')
    b=Image.open(ROOT/second['png']).convert('RGB')
    assert a.size==b.size
    count=sum(x!=y for x,y in zip(a.getdata(),b.getdata()))
    return {'first':first['png'],'second':second['png'],'dimensions':list(a.size),
            'different_rgb_pixels':count,'difference_bounds':ImageChops.difference(a,b).getbbox(),
            'first_sha256':first['png_sha256'],'second_sha256':second['png_sha256']}


def main():
    definitions=[
        ('pal','original',0,['gameplay-pal-original-c03-01','gameplay-pal-original-c03-02'],
         ('gameplay-pal-original-c03-02','cockpit'),('gameplay-pal-original-c03-02','driving-accelerate'),
         ('gameplay-pal-original-c03-02','returned-menu')),
        ('ntsc','original',0,['gameplay-ntsc-original-c03-02','gameplay-ntsc-original-c03-03','gameplay-ntsc-original-c03-04'],
         ('gameplay-ntsc-original-c03-04','race-before-input'),('gameplay-ntsc-original-c03-04','driving-accelerate'),
         ('gameplay-ntsc-original-c03-04','returned-setup-stable')),
        ('ntsc','boost',1,['gameplay-ntsc-boost-c03-01','gameplay-ntsc-boost-c03-02','gameplay-ntsc-boost-c03-03'],
         ('gameplay-ntsc-boost-c03-02','race-before-input'),('gameplay-ntsc-boost-c03-02','driving-accelerate-held'),
         ('gameplay-ntsc-boost-c03-02','return-to-setup'))]
    cases=[]
    for region,mode,sid,runs,before_ref,drive_ref,return_ref in definitions:
        receipts=[]
        for run in runs:
            folder,data,hash_value=report(run)
            receipts.append({'path':str((folder/'report.json').relative_to(ROOT)),'sha256':hash_value,
                             'status':data['status'],'source_sha256':data['source_sha256'],
                             'restored_native_snapshot':data.get('restored_native_snapshot')})
        before,_=capture(*before_ref);driving,_=capture(*drive_ref);returned,return_raw=capture(*return_ref)
        assert driving['speed_state']>before['speed_state']
        assert driving['clock_state']!=before['clock_state']
        assert driving['nmi_vector']==(0x0b2b if region=='pal' else 0x0b2d)
        assert driving['irq_vector']==(0x59e2 if region=='pal' else 0x59c5)
        assert returned['nmi_vector'] in (0x3600,0x363b)
        assert returned['ui_music_flags']==('000001' if mode=='boost' else '000000')
        entry=0x2e56 if region=='pal' else 0x2e54
        assert return_raw[entry:entry+3]==(bytes.fromhex('8d7c2c') if region=='pal' else bytes.fromhex('8d7a2c'))
        cases.append({'region':region,'mode':mode,'sid_model':sid,'status':'first-track-driving-return-observed',
                      'game_mode':'Practice' if region=='pal' else 'Single Race qualifying',
                      'receipts':receipts,'before_input':before,'driving':driving,'returned_ui':returned})
    original_menu,_=capture('gameplay-ntsc-original-c03-02','intro-held')
    boost_menu,_=capture('gameplay-ntsc-boost-c03-01','game-type-stable')
    menu_comparison=compare_images(original_menu,boost_menu)
    assert menu_comparison['different_rgb_pixels']==0
    original_entry,original_ram=capture('gameplay-ntsc-original-c03-03','race-main-entry')
    boost_entry,boost_ram=capture('gameplay-ntsc-boost-c03-01','race-main-entry')
    assert original_ram[0x1509:0x733b]==boost_ram[0x1509:0x733b]
    assert original_ram[0x14a0:0x1509]==boost_ram[0x14a0:0x1509]
    summary={'status':'candidate03-first-track-driving-return-observed','cases':cases,
             'visual_comparison':menu_comparison,
             'ntsc_game_entry_comparison':{'original':original_entry,'boost':boost_entry,
                  'code_data_range':'1509-733A','configuration_range':'14A0-1508','ranges_identical':True},
             'input_sequence':'Native SPACE selects game type, Brazil, Ferrari; wait for GP entry; I accelerates; RUN/STOP returns to setup.',
             'fixture_note':'A first NTSC helper joyport-2 monitor input request returned error $01; native continuation restored its earlier untouched keyboard-input checkpoint. No RAM/register progression edits.',
             'limitations':['Candidate03 hashes only; later candidates require their own checks.',
                            'Single first-track driving and UI return, not a full lap or championship.',
                            'PAL boost was not exercised in this gameplay report.',
                            'The separately discovered candidate03 saver stack issue is outside these gameplay observations.',
                            'Game-stage music lifecycle uses native vectors/flags; PCM sound-quality evidence is in the separate audio component suite.',
                            'Native VICE evidence, not physical C64 or SID qualification.']}
    path=NATIVE/'GAMEPLAY-CANDIDATE03-SUMMARY.json'
    path.write_text(json.dumps(summary,indent=2)+'\n')
    print('Verified first-track gameplay cases:',[(c['region'],c['mode']) for c in cases],flush=True)
    print('NTSC full-menu RGB differences:',menu_comparison['different_rgb_pixels'],flush=True)


if __name__=='__main__':
    main()
