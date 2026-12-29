#!/usr/bin/env python3
"""Inventory stair door records and height actions from shipped RDT command blocks.

Usage: python3 tools/inventory_stair_connections.py ASSETS/USA --out report.json
Reads initialization command streams. Does not interpret event bytecode or
choose conditional branches; each entry retains its script/offset provenance.
"""
import argparse
import json
import struct
from pathlib import Path
from mine_room_scd import CMDS as LEGACY_CMDS
CMDS=dict(LEGACY_CMDS)
# cmd_omodel_set (0x00461ac0), CmdFunctions.cpp: advances 0x1c bytes.
CMDS[0x1f]=('omodel_set',27)
# cmd_model_tint_set (0x00431b10) consumes eight single bytes.
CMDS[0x34]=('model_tint_set',7)
# cmd_room_lights_set (0x00432110): header, three lights, ambient colour.
CMDS[0x46]=('room_lights_set',43)

def command_width(data, offset):
    op=data[offset]
    # Variable-sized commands, from the local CmdFunctions.cpp dispatchers.
    if op==0x28:
        sub=data[offset+3]
        if sub==1:return 8
        if sub in (6,8):return 4
        if sub in (0,2,3,5,9,10):return 6
        raise ValueError(f'unsupported enemy property {sub:x} at {offset:x}')
    if op==0x33:
        sub=data[offset+1]
        if sub in (0,4,6,7):return 2
        if sub in (1,3,5,8,9,10):return 4
        raise ValueError(f'unsupported player property {sub:x} at {offset:x}')
    return CMDS[op][1]+1


def inventory(path):
    data=path.read_bytes()
    if len(data)<0x6c:
        if len(data)==4:return [] # shipped placeholder RDT, no header/scripts
        raise ValueError(f'{path}: truncated header')
    pointers=struct.unpack_from('<3I',data,0x60)
    found=[]
    for label,start,end in [('init',pointers[0],pointers[1])]:
        if not (0<start<=end<=len(data)):continue
        p=start
        while p+2<=end:
            size=struct.unpack_from('<H',data,p)[0]
            if not size:break
            stop=p+size
            if stop>end or size<2:raise ValueError(f'{path}: invalid block {p:x}')
            q=p+2
            while q<stop:
                op=data[q]
                if op not in CMDS:raise ValueError(f'{path}: unknown opcode {op:x} at {q:x}')
                width=command_width(data,q)
                if q+width>stop:raise ValueError(f'{path}: truncated command {q:x}')
                if op==0x0c and data[q+12] in range(22,26):
                    r=q+2
                    x,z,w,h=struct.unpack_from('<4H',data,r)
                    dest=data[r+13];stage=int(path.stem[4])
                    found.append(dict(kind='door',file=path.name,script=label,offset=q,slot=data[q+1],
                        zone=[x,z,w,h],direction=data[r+8],sound=data[r+9],type=data[r+10],
                        camera=data[r+11],lock=data[r+12],destination=dest,
                        destinationStage=stage if dest<32 else dest//32,
                        destinationRoom=dest&31,arrival=list(struct.unpack_from('<HhHH',data,r+14))))
                elif op==0x0d and data[q+10]==0x11:
                    found.append(dict(kind='height',file=path.name,script=label,offset=q,
                                      raw=data[q+1:q+18].hex()))
                q+=width
            p=stop
    return found

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('assets',type=Path);a.add_argument('--out',type=Path,required=True)
    args=a.parse_args();entries=[];errors=[]
    for path in sorted(args.assets.glob('Stage*/*')):
        if path.suffix.lower()=='.rdt':
            try:entries.extend(inventory(path))
            except ValueError as e:errors.append(str(e))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(dict(entries=entries,decodeErrors=errors),indent=2)+'\n')
    doors=[e for e in entries if e['kind']=='door']
    print(f'{len(doors)} stair door records, {len(entries)-len(doors)} height actions, {len(errors)} decode errors; {args.out}')
