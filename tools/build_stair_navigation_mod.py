#!/usr/bin/env python3
"""Build navigation for the exact current room meshes, leaving geometry untouched.

Requires connected USA stair-room/character mesh names, in StageN/roomNNNC.obj or
roomNNNC/roomNNNC.obj form. Adapted heights, original portal bindings and safe
destination landings are exported as a separate asset mod. Re-run after a room
export changes. The runtime checks each OBJ fingerprint before using its profile.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
from pathlib import Path
import tempfile
from collections import Counter
from adapt_stair_navigation import adapt, point, fingerprint, seam_fields
from check_stair_mesh_surfaces import walk_surfaces, floor_heights
from export_stair_navigation import ROOMS
from inventory_stair_connections import inventory


def seam_geometry(mesh, dy=0, sign=1, x=0, z=0):
    """Whole physical mesh, preserving face winding, in a shared frame."""
    vertices=[];faces=Counter()
    for line in mesh.read_text().splitlines():
        fields=line.split()
        if not fields:continue
        if fields[0]=='v':
            p=list(map(float,fields[1:4]));p=[sign*p[0]+x,p[1]+dy,sign*p[2]+z]
            if len(p)!=3 or not all(math.isfinite(v)for v in p):raise ValueError('Non-finite seam geometry')
            vertices.append(tuple(round(v,4)for v in p))
        elif fields[0]=='f':
            ids=[int(s.split('/')[0])for s in fields[1:]]
            face=tuple(vertices[i-1 if i>0 else i]for i in ids)
            if len(face)<3:raise ValueError('Invalid seam face')
            faces[min(face[i:]+face[:i]for i in range(len(face)))]+=1
    if not faces:raise ValueError('Empty seam geometry')
    return faces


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


def connected_rooms(assets, rooms):
    """Include both ends of every requested stair connection, for both actors."""
    selected={room.lower() for room in (rooms or ROOMS)}
    unknown=selected-set(ROOMS)
    if unknown:raise ValueError(f'Unknown stair rooms: {sorted(unknown)}')
    rdts={p.stem.lower():p for p in assets.rglob('*') if p.suffix.lower()=='.rdt'}
    pending=list(selected)
    while pending:
        room=pending.pop()
        for character in range(2):
            name=f'room{room}{character}'
            if name not in rdts:raise ValueError(f'Missing original RDT: {name}')
            rdt=rdts[name]
            for door in inventory(rdt):
                if door['kind']!='door':continue
                stage=door['destinationStage']
                if int(room[0])>=6 and stage<=2:stage+=5
                destination=f'{stage:x}{door["destinationRoom"]:02x}'
                if destination not in ROOMS:raise ValueError(f'{room}: unknown connected stair room {destination}')
                if destination not in selected:
                    selected.add(destination);pending.append(destination)
    return sorted(selected)


def build(assets,meshes,profiles,output,rooms=None):
    if output.exists():raise ValueError('Choose a fresh output directory')
    rdts={p.stem.lower():p for p in assets.rglob('*') if p.suffix.lower()=='.rdt'}
    planned=[]
    for room in connected_rooms(assets,rooms):
        base=('1' if room[0]=='6' else '2' if room[0]=='7' else room[0])+room[1:]
        for character in range(2):
            name=f'room{room}{character}'
            if name not in rdts:raise ValueError(f'Missing original RDT: {name}')
            if profiles is None:
                root=Path(__file__).resolve().parents[1]
                hint=root/'room3d/stairs'/f'room{base}0.stairs'
                if not hint.is_file():hint=root/'tests/fixtures/modern-gameplay'/hint.name
            else:hint=profiles/f'room{base}0.stairs'
            planned.append((name,mesh_path(meshes,name),hint,rdts[name]))
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=output.name+'.staging-',dir=output.parent) as temp:
        staging=Path(temp);records={};cache={};grids={}
        for name,mesh,hint,rdt in planned:
            mesh_hash=hashlib.sha256(mesh.read_bytes()).hexdigest()
            key=(mesh_hash,hashlib.sha256(hint.read_bytes()).hexdigest())
            target=staging/f'Stage{name[4]}'/(name+'.stairs')
            if key not in cache:
                try:result=adapt(mesh,hint,target)
                except ValueError as e:raise ValueError(f'{name}: {e}') from e
                cache[key]=(target.read_text(),result)
            else:
                target.parent.mkdir(parents=True,exist_ok=True);target.write_text(cache[key][0])
            ramps=[];portals=[];arrivals={};seams={}
            for line in target.read_text().splitlines():
                fields=line.split()
                if not fields:continue
                if fields[0]=='ramp':
                    v=list(map(float,fields[1:]));ramps.append((v[:3],v[3:6],v[6]))
                elif fields[0]=='portal':portals.append(int(fields[1]))
                elif fields[0]=='arrival':arrivals[int(fields[1])]=list(map(float,fields[2:]))
                elif fields[0]=='seam':slot,*seams_to=seam_fields(fields);seams[slot]=tuple(seams_to)
            doors=[d for d in inventory(rdt) if d['kind']=='door']
            if set(portals)!={d['slot'] for d in doors}:raise ValueError(f'{name}: original stair bindings differ from route hints')
            records[name]=dict(target=target,mesh=mesh,mesh_hash=mesh_hash,ramps=ramps,
                               arrivals=arrivals,seams=seams,doors=doors,adaptation=cache[key][1],rdt=rdt)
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
                if door['slot']in r['seams']:
                    seam=r['seams'][door['slot']]
                    if seam_geometry(r['mesh'],*seam)!=seam_geometry(d['mesh']):
                        raise ValueError(f'{name}: seam does not preserve the complete destination model after the shift {seam}')
                    continue
                if key not in grids:grids[key]=walk_surfaces(d['mesh'])
                selected=r['arrivals'].get(door['slot'],door['arrival'])
                position=list(selected[:3]);heading=int(selected[3])
                if not safe_landing(grids[key],position):
                    replacement=closest_landing(grids[key],d['ramps'],position)
                    r['arrivals'][door['slot']]=replacement+[heading]
                    changes.append(dict(slot=door['slot'],destination=destination,
                                        original=position,position=replacement))
            lines=[line for line in r['target'].read_text().splitlines() if not line.startswith('arrival ')]
            lines[0]='RE1STAIRS 4'if r['seams']else 'RE1STAIRS 3'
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


def publish(output, meshes, report):
    """Check the complete mesh set again before replacing any installed profile."""
    for profile in report['profiles']:
        mesh=mesh_path(meshes,profile['room'])
        if hashlib.sha256(mesh.read_bytes()).hexdigest()!=profile['mesh_sha256']:
            raise ValueError(f'{profile["room"]}: mesh changed during navigation export; rebuild it')
        if not (meshes/Path(profile['file']).parent).is_dir():
            raise ValueError('Installation requires a StageN mesh layout')
    codes=sorted({p['room'][4:7] for p in report['profiles']})
    files={p['file']:p['file'] for p in report['profiles']}
    files['navigation-manifest.json']='stairs-navigation-'+'-'.join(codes)+'.json'
    with tempfile.TemporaryDirectory(prefix='.stairs-install-',dir=meshes) as temp:
        staging=Path(temp)
        for source,target in files.items():
            path=staging/target;path.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(output/source,path)
        for target in files.values():os.replace(staging/target,meshes/target)


def refresh(assets, meshes, rooms, profiles=None):
    """Rebuild a connected set after mesh installation; publish only on success."""
    with tempfile.TemporaryDirectory(prefix='.stairs-',dir=meshes) as temp:
        output=Path(temp)/'navigation'
        report=build(assets,meshes,profiles,output,rooms)
        publish(output,meshes,report)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('assets','meshes','out'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--profiles',type=Path,help='Override route hints; default prefers current room3d/stairs hints, then development fixtures.')
    p.add_argument('--rooms',nargs='+',help='Room codes, e.g. 106 606. Connected destinations and both characters are included.')
    p.add_argument('--install',action='store_true',help='Install the validated profiles into --meshes after export (StageN layout).')
    a=p.parse_args()
    try:
        r=build(a.assets.resolve(),a.meshes.resolve(),a.profiles.resolve() if a.profiles else None,a.out.resolve(),a.rooms)
        if a.install:publish(a.out.resolve(),a.meshes.resolve(),r)
    except (ValueError,OSError) as e:p.exit(1,str(e)+'\n')
    print(f'Built {len(r["profiles"])} mesh-bound navigation profiles at {a.out}')
