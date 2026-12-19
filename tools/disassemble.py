"""Small linear 6502 disassembly aid; output is not code/data classification."""
import argparse
from pathlib import Path
from py65.disassembler import Disassembler
from py65.devices.mpu6502 import MPU
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('file',type=Path)
p.add_argument('start',type=lambda s:int(s,16))
p.add_argument('end',type=lambda s:int(s,16))
p.add_argument('--load',type=lambda s:int(s,16),default=0)
p.add_argument('--prg',action='store_true')
a=p.parse_args();raw=a.file.read_bytes()
if a.prg:a.load=int.from_bytes(raw[:2],'little');raw=raw[2:]
m=MPU();m.memory[a.load:a.load+len(raw)]=raw;d=Disassembler(m)
addr=a.start
while addr<=a.end:
    size,text=d.instruction_at(addr)
    print(f'{addr:04x}  {bytes(m.memory[addr:addr+size]).hex():6}  {text}')
    addr+=size
