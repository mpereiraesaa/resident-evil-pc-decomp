#!/usr/bin/env python3
"""Build navigation for the exact current room meshes, leaving geometry untouched.

Requires all 28 USA stair-room/character mesh names, in StageN/roomNNNC.obj or
roomNNNC/roomNNNC.obj form. Adapted heights, original portal bindings and safe
destination landings are exported as a separate asset mod. Re-run after a room
export changes. The runtime checks each OBJ fingerprint before using its profile.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile
from adapt_stair_navigation import adapt, point, fingerprint
from check_stair_mesh_surfaces import walk_surfaces, floor_heights
from export_stair_navigation import ROOMS
from inventory_stair_connections import inventory


def mesh_path(root,name):
    for path in (root/f'Stage{name[4]}'/(name+'.obj'),root/name/(name+'.obj')):
        if path.is_file():return path
    raise ValueError(f'Missing exact runtime mesh: {name}.obj')


def safe_landing(grid,position):
    x,y,z=position
    for dx,dz in ((0,0),(-500,0),(500,0),(0,-500),(0,500),(-350,-350),(-350,350),(350,-350),(350,350)):
        heights=floor_heights(grid,x+dx,z+dz)
        if not any(abs(h-y)<=200 for h in heights):return False
    return True


def closest_landing(grid,ramps,original):
    choices=[]
    for a,b,width in ramps:
        length2=(b[0]-a[0])**2+(b[2]-a[2])**2
        t=max(0,min(1,((original[0]-a[0])*(b[0]-a[0])+(original[2]-a[2])*(b[2]-a[2]))/length2))
        for f in (0,t,0.5,1):
            p=point(a,b,f)
            if abs(p[1]-original[1])<=650 and safe_landing(grid,p):
                distance=math.hypot(p[0]-original[0],p[2]-original[2])
                if distance<=6000:choices.append((distance+abs(p[1]-original[1]),p))
    if not choices:raise ValueError(f'No supported destination landing near {original}')
    return min(choices)[1]


def build(assets,meshes,profiles,output):
    if output.exists():raise ValueError('Choose a fresh output directory')
    rdts={p.stem.lower():p for p in assets.rglob('*') if p.suffix.lower()=='.rdt'}
    planned=[]
    for room in ROOMS:
        base=('1' if room[0]=='6' else '2' if room[0]=='7' else room[0])+room[1:]
        for character in range(2):
            name=f'room{room}{character}'
            if name not in rdts:raise ValueError(f'Missing original RDT: {name}')
            planned.append((name,mesh_path(meshes,name),profiles/f'room{base}0.stairs',rdts[name]))
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=output.name+'.staging-',dir=output.parent) as temp:
        staging=Path(temp);records={};cache={};grids={}
        for name,mesh,hint,rdt in planned:
            mesh_hash=hashlib.sha256(mesh.read_bytes()).hexdigest()
            key=(mesh_hash,hashlib.sha256(hint.read_bytes()).hexdigest())
            target=staging/f'Stage{name[4]}'/(name+'.stairs')
            if key not in cache:
                result=adapt(mesh,hint,target)
                cache[key]=(target.read_text(),result)
            else:
                target.parent.mkdir(parents=True,exist_ok=True);target.write_text(cache[key][0])
            ramps=[];portals=[];arrivals={}
            for line in target.read_text().splitlines():
                fields=line.split()
                if not fields:continue
                if fields[0]=='ramp':
                    v=list(map(float,fields[1:]));ramps.append((v[:3],v[3:6],v[6]))
                elif fields[0]=='portal':portals.append(int(fields[1]))
                elif fields[0]=='arrival':arrivals[int(fields[1])]=list(map(float,fields[2:]))
            doors=[d for d in inventory(rdt) if d['kind']=='door']
            if set(portals)!={d['slot'] for d in doors}:raise ValueError(f'{name}: original stair bindings differ from route hints')
            records[name]=dict(target=target,mesh=mesh,mesh_hash=mesh_hash,ramps=ramps,
                               arrivals=arrivals,doors=doors,adaptation=cache[key][1],rdt=rdt)
        manifest=[]
        for name,r in records.items():
            changes=[];dependencies=[]
            for door in r['doors']:
                stage=door['destinationStage']
                if int(name[4])>=6 and stage<=2:stage+=5
                destination=f'room{stage:x}{door["destinationRoom"]:02x}{name[-1]}'
                if destination not in records:raise ValueError(f'{name}: missing connected mesh {destination}')
                d=records[destination];key=d['mesh_hash']
                dependencies.append(dict(slot=door['slot'],stage=stage,room=door['destinationRoom'],
                                         variant=int(name[-1]),mesh_fnv1a32=f"{fingerprint(d['mesh'].read_bytes()):08x}",
                                         mesh_sha256=key))
                if key not in grids:grids[key]=walk_surfaces(d['mesh'])
                selected=r['arrivals'].get(door['slot'],door['arrival'])
                position=list(selected[:3]);heading=int(selected[3])
                if not safe_landing(grids[key],position):
                    replacement=closest_landing(grids[key],d['ramps'],position)
                    r['arrivals'][door['slot']]=replacement+[heading]
                    changes.append(dict(slot=door['slot'],destination=destination,
                                        original=position,position=replacement))
            lines=[line for line in r['target'].read_text().splitlines() if not line.startswith('arrival ')]
            lines[0]='RE1STAIRS 3'
            for d in dependencies:
                lines.append(f"destination {d['slot']} {d['stage']} {d['room']:02x} {d['variant']} {d['mesh_fnv1a32']}")
            for slot,v in sorted(r['arrivals'].items()):
                lines.append(f'arrival {slot} '+' '.join(f'{n:.3f}' for n in v[:3])+f' {int(v[3])}')
            r['target'].write_text('\n'.join(lines)+'\n')
            manifest.append(dict(room=name,file=r['target'].relative_to(staging).as_posix(),
                                 mesh_sha256=r['mesh_hash'],
                                 source_hint=next(h.name for n,m,h,d in planned if n==name),
                                 source_hint_sha256=next(hashlib.sha256(h.read_bytes()).hexdigest() for n,m,h,d in planned if n==name),
                                 profile_sha256=hashlib.sha256(r['target'].read_bytes()).hexdigest(),
                                 rdt_sha256=hashlib.sha256(r['rdt'].read_bytes()).hexdigest(),
                                 door_records=r['doors'],destination_meshes=dependencies,landing_changes=changes,
                                 surface_samples=r['adaptation']['samples'],
                                 maximum_surface_error=r['adaptation']['maximum_nearest_error']))
        report=dict(scope='Geometry support and original bindings; runtime traversal remains a separate check.',profiles=manifest)
        (staging/'navigation-manifest.json').write_text(json.dumps(report,indent=2)+'\n')
        (staging/'README.txt').write_text('Separate navigation mod. Add this directory to [Assets] Mods alongside the matching room mesh mod.\nEnable modern camera mode. Rebuild navigation after geometry changes; mismatched OBJ fingerprints retain original stairs.\n')
        staging.rename(output)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('assets','meshes','out'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--profiles',type=Path,default=Path(__file__).resolve().parents[1]/'tests/fixtures/modern-gameplay')
    a=p.parse_args()
    try:r=build(a.assets.resolve(),a.meshes.resolve(),a.profiles.resolve(),a.out.resolve())
    except (ValueError,OSError) as e:p.exit(1,str(e)+'\n')
    print(f'Built {len(r["profiles"])} mesh-bound navigation profiles at {a.out}')
