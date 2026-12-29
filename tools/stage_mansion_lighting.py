#!/usr/bin/env python3
"""Freeze mansion geometry/materials and attach complete authored light profiles.

The destination is isolated QA/deployment data. Texture bytes are copied once
into a content-addressed store, then linked within this owned snapshot. Nothing
is linked to mutable play-folder files. OBJ bytes/navigation hashes are retained.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import sys
from room3d_mansion_lighting import export_profile,profile_path
from verify_mansion_lighting import room_variants


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
    return h.hexdigest()


def freeze_file(source,destination,store=None):
    source,destination=Path(source),Path(destination);digest=sha(source)
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists():
        if sha(destination)!=digest:raise ValueError(f'conflicting frozen dependency: {destination}')
        return digest
    if store is not None:
        store.mkdir(parents=True,exist_ok=True);cached=store/(digest+source.suffix)
        if not cached.exists():
            temp=cached.with_suffix(cached.suffix+'.tmp');shutil.copy2(source,temp)
            if sha(temp)!=digest or sha(source)!=digest:raise ValueError('source changed while freezing')
            temp.replace(cached)
        os.link(cached,destination)
    else:
        shutil.copy2(source,destination)
        if sha(destination)!=digest:raise ValueError('source changed while freezing')
    return digest


def freeze_mesh(source,destination,store):
    source,destination=Path(source),Path(destination)
    record={'mesh_sha256':freeze_file(source,destination),'materials':{},'sidecars':{}}
    for ext in ['.proj','.cameras','.stairs','.layout']:
        p=source.with_suffix(ext)
        if p.exists():record['sidecars'][ext]=freeze_file(p,destination.with_suffix(ext))
    for line in source.read_text().splitlines():
        if not line.startswith('mtllib '):continue
        name=line[7:]
        if Path(name).name!=name or '\\' in name:raise ValueError('unsafe material path')
        material=source.parent/name;record['materials'][name]=freeze_file(material,destination.parent/name)
        for entry in material.read_text().splitlines():
            if not entry.startswith('map_Kd '):continue
            texture=entry[7:]
            if Path(texture).name!=texture or '\\' in texture:raise ValueError('unsafe texture path')
            record['materials'][texture]=freeze_file(source.parent/texture,destination.parent/texture,store)
    if sha(source)!=record['mesh_sha256']:raise ValueError('mesh changed while freezing dependencies')
    return record


def main():
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-mods',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--assets',type=Path,required=True)
    p.add_argument('--readings',type=Path,default=root/'room3d/readings')
    p.add_argument('--profiles',type=Path,default=root/'room3d/lighting')
    p.add_argument('--rooms',nargs='*')
    p.add_argument('--override',action='append',default=[],metavar='ROOM=OBJ')
    args=p.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    overrides={}
    for entry in args.override:
        room,path=entry.split('=',1);overrides[room.upper()]=Path(path)
    sources=[r.stem for r in sorted(args.profiles.glob('ROOM*.toml'))]
    rooms=args.rooms or list(dict.fromkeys(name for room in sources
                                          for name in room_variants(room) if name.endswith('0')))
    records=[]
    for room in rooms:
        stage=int(room[4]);source=args.source_mods/f'Stage{stage}'/(room.lower()+'.obj')
        source=overrides.get(room.upper(),source)
        if not source.exists():raise ValueError(f'missing mesh {room}')
        for variant in [0,1]:
            name=room[:-1]+str(variant);original=source if room.upper() in overrides else source.with_name(name.lower()+'.obj')
            dst=out/'mods'/f'Stage{stage}'/(name.lower()+'.obj')
            record=freeze_mesh(original,dst,out/'textures')
            profile=profile_path(args.profiles,name)
            rig=export_profile(profile,args.readings,args.assets,dst.with_suffix('.lights'))
            record.update(room=name,lights=rig['exported_lights'],profile=str(profile),lights_sha256=sha(dst.with_suffix('.lights')),source_mesh=str(original.resolve()))
            records.append(record)
            if variant==0:
                # The runtime runner takes its first mesh from this flat fixture.
                freeze_mesh(dst,out/'built'/room.lower()/(room.lower()+'.obj'),out/'textures')
                shutil.copy2(dst.with_suffix('.lights'),out/'built'/room.lower()/(room.lower()+'.lights'))
        print(room,rig['exported_lights'],'sources; model and material bytes frozen',flush=True)
    (out/'snapshot.json').write_text(json.dumps(dict(schema=1,rooms=records,geometry_mutated=False,status='staged_uninstalled_pending_native_review'),indent=2)+'\n')

if __name__=='__main__':main()
