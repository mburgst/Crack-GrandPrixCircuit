"""Build native Krill transient score transport and original-sector data files."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
CC=ROOT/'third_party/cc65/bin'

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def number(value):
    return int(value[1:],16) if value.startswith('$') else int(value,0)


def layout_receipt(path,base,end,backup):
    """Record range exclusions; execution/asset-lifetime proof stays separate."""
    clients=[]
    sample_tables=[]
    for region in ('pal','ntsc'):
        for name in ('TI','P4','P8','P9'):
            source=ROOT/'analysis/extracted'/region/'unpacked'/(name+'.prg')
            data=source.read_bytes();start=int.from_bytes(data[:2],'little')
            stop=start+len(data)-2
            overlaps=[]
            for label,lo,hi in (('score-plugin',base,end),('drive-backup',backup,backup+0x800)):
                if start<hi and lo<stop:
                    overlaps.append({'workspace':label,'start':max(start,lo),'end_exclusive':min(stop,hi)})
            clients.append({'region':region,'resource':name,'source':str(source.relative_to(ROOT)),
                            'source_sha256':sha(source),'load':start,'end_exclusive':stop,'overlaps':overlaps})
        samples_source=ROOT/'analysis/extracted'/region/'unpacked/P5.prg'
        sample_data=samples_source.read_bytes()
        samples_load=int.from_bytes(sample_data[:2],'little')
        for tune,name,header in (('intro','TI',0x215b if region=='pal' else 0x2159),
                                 ('menu','TI',0x280a if region=='pal' else 0x2808),
                                 ('podium','P9',0x3bcf)):
            source=ROOT/'analysis/extracted'/region/'unpacked'/(name+'.prg')
            data=source.read_bytes();load=int.from_bytes(data[:2],'little')
            offset=2+header-load
            table=int.from_bytes(data[offset+2:offset+4],'little')
            at=2+table-load;raw_records=data[at:at+6*8]
            assert len(raw_records)==6*8
            banks=[]
            for index in range(6):
                record=raw_records[index*8:index*8+8]
                sample_start=int.from_bytes(record[:2],'little')
                sample_end=int.from_bytes(record[2:4],'little')
                assert samples_load<=sample_start<sample_end<=samples_load+len(sample_data)-2
                assert not (sample_start<end and base<sample_end)
                assert not (sample_start<backup+0x800 and backup<sample_end)
                payload=sample_data[2+sample_start-samples_load:2+sample_end-samples_load]
                banks.append({'index':index,'start':sample_start,'end_exclusive':sample_end,
                              'record_hex':record.hex(),'sample_bytes_sha256':hashlib.sha256(payload).hexdigest()})
            sample_tables.append({'region':region,'tune':tune,'header':header,'table':table,
                                  'table_source':str(source.relative_to(ROOT)),'table_source_sha256':sha(source),
                                  'sample_source':str(samples_source.relative_to(ROOT)),
                                  'sample_source_sha256':sha(samples_source),'banks':banks})
    report={'status':'no_overlap_with_listed_resources' if not any(r['overlaps'] for r in clients) else 'overlaps_detected',
            'score_plugin':{'load':base,'end_exclusive':end},
            'drive_backup':{'load':backup,'end_exclusive':backup+0x800},
            'listed_resources':clients,
            'original_sample_tables':sample_tables,
            'all_original_digi_banks_outside_workspace':True,
            'limits':['Range exclusions alone do not qualify asset lifetimes, active rendering or indirect callers.',
                      'Native sector-call guards and natural scene/save/reload tests remain required.']}
    path=Path(path).resolve();path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2)+'\n')
    return {'path':str(path.relative_to(ROOT)),'sha256':sha(path),'status':report['status']}

def execute(args,cwd,logs):
    p=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,text=True,timeout=120)
    logs.append(subprocess.list2cmdline(list(map(str,args)))+'\n'+p.stdout+p.stderr)
    (cwd/'commands.log').write_text('\n'.join(logs))
    if p.returncode: raise RuntimeError(logs[-1])

def build(backend=None,out=None,base=0x4000,backup=0x5000,zp=0xa0,fix1581cache=True,layout_report=None,fix1581writeprot=False):
    assert 0<=base<backup and backup+0x800<=0x10000, 'Invalid transient workspace range'
    backend=Path(backend or ROOT/'build/loader/game-native-profile').resolve()
    out=Path(out or ROOT/'build/score').resolve()
    out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((backend/'manifest.json').read_text())
    assert manifest['settings']['LOAD_VIA_KERNAL_FALLBACK']==0
    symbols=manifest['symbols']
    src=backend/'work/loader/src'
    source=src/'save.s'
    code=source.read_text()
    edits=[]
    for family in [41,71,81]:
        name=f'loadfile{family}'
        if name not in symbols: continue
        pattern=rf'(?m)^(\s*\.org )\$([0-9a-fA-F]+)(; {name})\s*$'
        match=re.search(pattern,code)
        assert match,name
        target=symbols[name]
        new=match[1]+f'${target:04x}'+match[3]
        code,n=re.subn(pattern,lambda m:new,code)
        assert n==1
        if int(match[2],16)!=target: edits.append({'symbol':name,'before':match[0],'after':new})
    if fix1581cache:
        before='notonfd:\n            ldx #0\n            stx NUMBLOCKS'
        after='''notonfd:
            ; Altered r194 saver: the custom receiver at $1fd7 overwrites
            ; the end of the 1581 ROM physical-track cache. Discard that
            ; cache before any write can flush receiver bytes to disk.
            lda FD2K4K_F
            cmp #'f'
            beq cachevalidfd
            lda #0
            sta $87; 1581 ROM DIRTY: discard the injected receive stub
            lda #$80
            sta $95; 1581 ROM CACHETRK: force the next physical refill
cachevalidfd:
            ldx #0
            stx NUMBLOCKS'''
        assert code.count(before)==1
        code=code.replace(before,after)
        edits.append({'symbol':'1581-ROM-cache-after-custom-upload','before':before,'after':after,
                      'reason':'CUSTOMRECEIVE81 aliases the ROM cache. Discard DIRTY($87) and invalidate CACHETRK($95) using Commodore Reset_ctl semantics before saver reads/writes.',
                      'primary_source':'https://www.zimmers.net/anonftp/pub/cbm/src/drives/1581-rom-source.zip'})
        before='            bcc aftfindfil\n            bcs filenotfnd; jmp'
        after='            bcc aftfindfil\n            jmp filenotfnd; cache fix extends the conditional branch range'
        assert code.count(before)==1
        code=code.replace(before,after)
        edits.append({'symbol':'1581-save-error-long-branch','before':before,'after':after,
                      'reason':'The cache invalidation extends the distant error target beyond branch range; preserve the same conditional behavior.'})
        before='            .word drvsaver81 + 4; entry'
        after='            .word drvsaver81 + 5; entry'
        assert code.count(before)==1
        code=code.replace(before,after)
        edits.append({'symbol':'1581-save-upload-entry-after-long-branch','before':before,'after':after,
                      'reason':'Initial BCC/JMP pair is five bytes; enter the upload initialization after both filename-lookup return branches.'})
        before='saverexit:  lda #CLK_OUT | DATA_OUT\n            sta CIA_PRB\n            sei\n\nzpbuffer = returnrun + returnend - return'
        after='''saverexit:  lda #CLK_OUT | DATA_OUT
            sta CIA_PRB
            sei
            ; Early errors have installed the loader watchdog IRQ vector.
            ; Restore the ROM controller vector before dcodinit81 captures it.
            jsr initcntr81

zpbuffer = returnrun + returnend - return'''
        assert code.count(before)==1
        code=code.replace(before,after)
        edits.append({'symbol':'1581-save-restore-controller-IRQ-on-early-error','before':before,'after':after,
                      'reason':'Write-protected/file-missing exits have not called the ROM controller after initwdog81. Restore its saved IRQ vector before dcodinit81 records sysirqvbuf; otherwise the next disk read enters loader uninstall.'})
    if fix1581writeprot:     # candidate22
        before='''            lda #WRITE_PROTECT
            and CIA_PRB
            beq writeprot

dosave:'''
        after='''            lda #WRITE_PROTECT
            and CIA_PRB
            bne dosave
            jsr swapzp81; back to the system zeropage, as findfile81 does on every other path
            jmp writeprot

dosave:'''
        assert code.count(before)==1
        code=code.replace(before,after)
        edits.append({'symbol':'1581-save-write-protect-zeropage-swap','before':before,'after':after,
                      'reason':'The saver swaps to the loader zeropage on entry; findfile81 swaps back before every other exit. The write-protect exit skipped it, so after the loader returned the drive ROM ran with the loader zeropage (job codes and job track/sector table) and every later load hung.'})
        before='SENDVALUE         = $1b'
        after='SENDVALUE         = BLOCKSIZE; not $1b, the ROM job track of buffer 8'
        assert code.count(before)==1
        code=code.replace(before,after)
        edits.append({'symbol':'1581-save-status-send-register','before':before,'after':after,
                      'reason':'DRIVESENDBYTE leaves its register 0. $1b is the job track of buffer 8 that the loader reads when its motor-off path refills the track cache; on the error exits no write sets it again. BLOCKSIZE is set only after the send.'})
    (out/'save-configured.s').write_text(code)
    common=[CC/'ca65.exe','--cpu','6502X','-g','-t','c64','-D','PLATFORM=64',
            '-I',src,'-I',backend/'work/shared','-I',backend/'work/loader/include','-D','EXTCONFIGPATH','-I',backend]
    logs=[]
    score_defines=['-D',f'SCOREBASE={base}','-D',f'SCOREBACKUP={backup}']
    for name,path,defines in [('score',ROOT/'src/score/score.s',score_defines+['-D','SCOREINVALIDATEPA=0']),
                              ('save',out/'save-configured.s',[]),('customdrivecode',src/'customdrivecode.s',[])]:
        execute(common+defines+['-o',out/(name+'.o'),path],out,logs)
    link=(backend/'link.cfg').read_text()
    link=re.sub(r'file\s*=\s*"([^\"]+)"',lambda m:'file="'+Path(m[1]).name+'"',link)
    link=re.sub(r'(MEMORY\s*\{)',lambda m:m[1]+f'\n PLUGINZP: start=${zp:02x}, size=${0xe0-zp:02x};\n PLUGINRAM: start=${base-2:04x}, size=${backup-base+2:x}, file="score.prg";',link,count=1)
    link=re.sub(r'(SEGMENTS\s*\{)',r'\1\n DISKIO_PLUGIN_ZP: load=PLUGINZP, type=zp;\n DISKIO_PLUGIN: load=PLUGINRAM;',link,count=1)
    (out/'score-link.cfg').write_text(link)
    objects=[out/'score.o',out/'save.o',out/'customdrivecode.o',backend/'resident.o',backend/'install.o']
    link_command=[CC/'ld65.exe','-C',out/'score-link.cfg','-m',out/'score.map','-Ln',out/'score.lbl',*objects]
    execute(link_command,out,logs)
    first_raw=(out/'score.prg').read_bytes()
    (out/'score-no-pa-cache.prg').write_bytes(first_raw)
    pa_sources=[]
    for region in ('pal','ntsc'):
        source=ROOT/'analysis/extracted'/region/'unpacked/PA.prg'
        data=source.read_bytes();pa_start=int.from_bytes(data[:2],'little');pa_end=pa_start+len(data)-2
        assert (pa_start,pa_end)==(0x6400,0x7fdc)
        precedent=ROOT/'analysis/extracted'/region/'unpacked/P0.prg'
        p0=precedent.read_bytes();p0_start=int.from_bytes(p0[:2],'little')
        assert p0[2+0x3bd2-p0_start:2+0x3bd8-p0_start]==bytes.fromhex('a59d29f7859d')
        pa_sources.append({'region':region,'pa_source':str(source.relative_to(ROOT)),
                           'pa_sha256':sha(source),'load':pa_start,'end_exclusive':pa_end,
                           'precedent_source':str(precedent.relative_to(ROOT)),
                           'precedent_sha256':sha(precedent),'precedent_address':0x3bd2,
                           'precedent_bytes':'a59d29f7859d'})
    invalidates_pa_cache=(base<pa_end and pa_start<base+len(first_raw)-2 or
                          backup<pa_end and pa_start<backup+0x800)
    if invalidates_pa_cache:
        execute(common+score_defines+['-D','SCOREINVALIDATEPA=1','-o',out/'score.o',ROOT/'src/score/score.s'],out,logs)
        execute(link_command,out,logs)
    exported={name:int(value,16) for value,name in re.findall(r'^al\s+([0-9a-fA-F]+)\s+\.(\S+)',(out/'score.lbl').read_text(),re.M)}
    raw=(out/'score.prg').read_bytes()
    assert int.from_bytes(raw[:2],'little')==base and exported['ScoreSector']==base
    assert base+len(raw)-2<=backup
    assert exported['plugin_zp_last']<0xe0
    assert sha(out/'resident.prg')==sha(backend/'resident.prg'),'Linking score changed native resident'
    dali=ROOT/manifest['dali']['path']
    execute([dali,'-o',out/'SP.dali.prg',out/'score.prg'],out,logs)
    file_reports={}
    for region in ['pal','ntsc']:
        diagnostic=ROOT/'analysis/extracted'/region/'logical-diagnostic-with-errors.d64'
        original=diagnostic.read_bytes()
        target=out/region
        target.mkdir(exist_ok=True)
        files=[]
        for sector in range(21):
            name='H'+('0123456789ABCDEFGHIJK'[sector])
            payload=original[sector*256:(sector+1)*256]
            assert original[683*256+sector]==1
            path=target/(name+'.prg')
            path.write_bytes(b'\x00\x02'+payload)
            files.append({'filename':name,'path':str(path.relative_to(ROOT)),'sector':[1,sector],'load':0x200,'payload_bytes':256,'file_bytes':258,'sha256':sha(path)})
        file_reports[region]={'source':str(diagnostic.relative_to(ROOT)),'source_sha256':sha(diagnostic),'files':files}
    report={'status':'native transient transport compiled; game workspace and save-path qualification pending',
            'base':base,'bytes':len(raw)-2,'end_exclusive':base+len(raw)-2,'drive_backup':backup,'drive_backup_bytes':0x800,
            'entry':base,'parameters':'A=0 read/1write; X=sector0..20; Y=track1; $04/$05=256byte buffer',
            'score_prg_sha256':sha(out/'score.prg'),'compressed_sp':{'path':str((out/'SP.dali.prg').relative_to(ROOT)),'sha256':sha(out/'SP.dali.prg')},
            'plugin_zp':{'first':zp,'last':exported['plugin_zp_last']},'loader_config_sha256':sha(backend/'loaderconfig.inc'),
            'source_files':[{'path':str(p.relative_to(ROOT)),'sha256':sha(p)} for p in [ROOT/'src/score/score.s',src/'save.s',src/'customdrivecode.s']],
            'source_edits':edits,'symbols':exported,'regional_score_files':file_reports,
            'invalidates_pa_cache':invalidates_pa_cache,
            'without_pa_cache_prg':{'path':str((out/'score-no-pa-cache.prg').relative_to(ROOT)),
                                    'sha256':sha(out/'score-no-pa-cache.prg')},
            'pa_cache_policy':{'flag':'SCOREINVALIDATEPA','zero_page':0x9d,'clear_mask':0x08,
                               'and_mask':0xf7,'when':'After game ZP restore, before timer/IRQ/NMI restoration',
                               'selection':'Enabled only when actual plugin or backup range overlaps original PA',
                               'source_precedent':pa_sources},
            'limits':[f'Transient ${base:04x}-${base+len(raw)-3:04x} plugin and ${backup:04x}-${backup+0x7ff:04x} backup require live scene/asset-lifetime qualification.',
                      'Native Krill only; no KERNAL fallback or incompatible-device writes.',
                      'Original source media never written; generated files receive user scores.']}
    if layout_report is not None:
        report['layout_receipt']=layout_receipt(layout_report,base,base+len(raw)-2,backup)
    (out/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--base',type=number,default=0x4000,
                   help='Transient plugin load/entry address; accepts 0x6000 or $6000.')
    p.add_argument('--backup',type=number,default=0x5000,
                   help='Start of the 2048-byte drive-code backup workspace.')
    p.add_argument('--layout-report',type=Path,
                   help='Write explicit TI/P4/P8/P9 resource range exclusions (not a lifecycle proof).')
    p.add_argument('--fix-1581-writeprot',action='store_true',
                   help='candidate22: 1581 write-protect exit zeropage swap and status send register.')
    p.add_argument('--fix-1581-cache',action=argparse.BooleanOptionalAction,default=True,
                   help='Apply qualified 1581 cache and error-recovery fixes (default enabled; --no-fix-1581-cache is legacy research only).')
    a=p.parse_args()
    report=build(a.backend,a.out,base=a.base,backup=a.backup,
                 fix1581cache=a.fix_1581_cache,layout_report=a.layout_report,fix1581writeprot=a.fix_1581_writeprot)
    print(json.dumps({k:v for k,v in report.items() if k not in ['symbols','regional_score_files']},indent=2))
