"""Capture SID-writing original game state without editing its code or data."""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import time

from hidden_vice import HiddenViceBinary

ROOT = Path(__file__).resolve().parents[1]
EXE = Path(r'C:\C64\Tools\GTK3VICE-3.10-win64\bin\x64sc.exe')


def stop(v, timeout=120):
    deadline = time.monotonic() + timeout
    while True:
        if v.events:
            response, body = v.events.pop(0)
        else:
            response, error, _, body = v.receive(deadline)
            if error:
                raise RuntimeError((response, error))
        if response == 0x61:
            raise RuntimeError('CPU JAM at '+hex(struct.unpack_from('<H', body)[0]))
        if response == 0x62:
            return struct.unpack_from('<H', body)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--machine', choices=['pal','ntsc'], default='ntsc')
    parser.add_argument('--model', type=int, choices=[0,1], default=0)
    parser.add_argument('--image', type=Path)
    parser.add_argument('--events', type=int, default=32)
    parser.add_argument('--restore', type=Path)
    parser.add_argument('--tag', default='')
    parser.add_argument('--watch', type=lambda s:int(s,16), default=0xd418)
    args = parser.parse_args()
    image = args.image or ROOT/'original/c64pp'/f'grand_prix_circuit[accolade_1988]({args.machine})(!).g64'
    out = ROOT/'analysis/audio-original'/(f'{args.machine}-{6581 if args.model==0 else 8580}'+args.tag)
    out.mkdir(parents=True,exist_ok=True)
    report = {'image':str(image),'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),
              'machine':args.machine,'sid_model':args.model,'status':'running','events':[],
              'scope':'Unmodified original disk, native emulator SID store checkpoints; no game patch.'}
    (out/'report.json').write_text(json.dumps(report,indent=2))
    try:
        with HiddenViceBinary(EXE,out/'vice.log',machine=args.machine,sid_model=args.model,
                              extra_cli=['-drive8type','1541','-drive8truedrive','-8',str(image)]) as v:
            v.resume_until(0xa474,timeout=60)
            if args.restore:
                v.restore(args.restore)
            else:
                v.autostart(image)
            ident=v.checkpoint(args.watch,args.watch,stop=True,operation=2)
            for index in range(args.events):
                v.events.clear()
                v.request(0xaa)
                pc=stop(v)
                row={'index':index,'pc':pc,'registers':v.registers()}
                report['events'].append(row)
                if index in (0,args.events-1):
                    raw=v.memory(0,0xffff,'ram')
                    path=out/f'event-{index:04d}-ram.bin';path.write_bytes(raw)
                    row['ram_file']=path.name;row['ram_sha256']=hashlib.sha256(raw).hexdigest()
                    v.snapshot(out/f'event-{index:04d}.vsf')
                print(args.machine,index,hex(pc),flush=True)
                (out/'report.json').write_text(json.dumps(report,indent=2))
            v.delete_checkpoint(ident)
            v.screenshot(out/'last.png')
            report['command_line']=v.command_line
        report['status']='captured'
    except Exception as error:
        report['status']='failed';report['error']=repr(error)
        raise
    finally:
        (out/'report.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
