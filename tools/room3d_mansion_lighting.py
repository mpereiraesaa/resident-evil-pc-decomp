#!/usr/bin/env python3
"""Resolve authored mansion light profiles and the fixtures already in room readings.

Profiles describe lighting, never geometry. Source storeys and return visits share
one physical profile with an explicit Y translation. Source references remain in
the exported provenance so a missing/extra lamp cannot be hidden by a room count.
"""
from pathlib import Path
import copy
import json
import math
import tomllib

from room3d_modern_lighting import MAX_LIGHTS, raise_lamps


def deep_merge(base, overlay):
    result = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_profile(path, chain=()):
    path = Path(path).resolve()
    if path in chain:
        raise ValueError('cyclic lighting profile inheritance')
    data = tomllib.loads(path.read_text())
    parent = data.pop('inherit', None)
    if parent:
        if Path(parent).name != parent:
            raise ValueError('profile inheritance must name a sibling')
        data = deep_merge(load_profile(path.with_name(parent+'.toml'), (*chain, path)), data)
    return data


def profile_path(directory, room):
    room = room.upper()
    direct = Path(directory)/(room[:-1]+'0.toml')
    if direct.exists():
        return direct
    if room[4] in '67':
        room = room[:4]+str(int(room[4])-5)+room[5:]
    return Path(directory)/(room[:-1]+'0.toml')


def sconce_emitters(entry, wall_point, inward):
    """Actual bulb/flame centres for supported built fixtures, in world units."""
    x,y,z=wall_point;dx,_,dz=inward
    if entry.get('style')=='twin_globe':
        scale=float(entry.get('scale',1))
        return [[x+(dx*270-dz*side*270)*scale,y-228*scale,
                 z+(dz*270+dx*side*270)*scale] for side in (-1,1)]
    if entry.get('style') not in (None,'','bare_candles'):
        return None
    sides=(-1,0,1) if entry.get('candles',3)==3 else (0,)
    return [[x+dx*300-dz*side*240,y-(340 if side==0 else 220),
             z+dz*300+dx*side*240] for side in sides]


def sphere_samples(sphere,count=16):
    """Conserved quadrature inside an opal globe, not additional fixtures."""
    if not isinstance(count,int) or not 1<=count<=MAX_LIGHTS:
        raise ValueError('invalid sphere sample count')
    x,y,z,radius=sphere
    if not all(math.isfinite(v) for v in sphere) or radius<=0:
        raise ValueError('invalid emitter sphere')
    result=[]
    for k in range(count):
        vertical=1-2*(k+.5)/count
        ring=math.sqrt(max(0,1-vertical*vertical));angle=k*math.pi*(3-math.sqrt(5))
        radius_inside=radius*.85
        result.append([x+radius_inside*ring*math.cos(angle),y+radius_inside*vertical,
                       z+radius_inside*ring*math.sin(angle)])
    return result


def window_rectangle(entry, wall_point, inward):
    """The actual rect-window glass plane, eight units towards its room.

    Match Builder.windows: recessed glazing is at -recess+40; flush glazing
    is at +30. The legacy point source at +400 remains the default.
    """
    if entry.get('kind') != 'rect':
        return None
    half = float(entry.get('half', 1200))
    height = float(entry.get('height', 2400))
    depth = float(entry.get('recess', 0))
    if not all(math.isfinite(v) for v in (half, height, depth)) or half <= 0 or height <= 0 or depth < 0:
        raise ValueError('invalid rectangular window dimensions')
    offset = 48 - depth if depth else 38
    return dict(centre=[float(v)+float(d)*offset for v,d in zip(wall_point,inward)],
                across=[float(inward[2]),0.0,-float(inward[0])],
                up=[0.0,-1.0,0.0],half_width=half,half_height=height/2)


def rectangle_samples(rectangle, count=16):
    """Equal-area midpoint quadrature, with one conserved parent energy."""
    if not isinstance(count, int) or not 1 <= count <= MAX_LIGHTS or math.isqrt(count)**2 != count:
        raise ValueError('rectangle sample count must be a square in 1..64')
    c, u, v = (rectangle[key] for key in ('centre','across','up'))
    hw, hh = rectangle['half_width'], rectangle['half_height']
    if (any(len(axis) != 3 for axis in (c,u,v)) or
        not all(math.isfinite(x) for x in (*c,*u,*v,hw,hh)) or hw <= 0 or hh <= 0 or
        abs(sum(x*x for x in u)-1) > 1e-5 or abs(sum(x*x for x in v)-1) > 1e-5 or
        abs(sum(a*b for a,b in zip(u,v))) > 1e-5):
        raise ValueError('invalid rectangular emitter frame')
    side = math.isqrt(count)
    return [[c[k]+u[k]*hw*(2*(x+.5)/side-1)+v[k]*hh*(2*(y+.5)/side-1)
             for k in range(3)] for y in range(side) for x in range(side)]


def collect_sources(reading, rdt, chandelier_sources="legacy"):
    if chandelier_sources not in ("legacy", "geometry"):
        raise ValueError("unknown chandelier source mode")
    # Use the actual builder's wall resolver and fixture placements. Building
    # the geometry/textures is unnecessary, and the caller's reading is untouched.
    from room3d_reading import Builder, SIDES
    builder = Builder(copy.deepcopy(reading), Path(rdt))
    refs = [('light',i,entry,None) for i,entry in enumerate(reading.get('light',[]))]
    for kind in ['sconce','wall_lamp']:
        refs.extend((kind,i,entry,None) for i,entry in enumerate(reading.get(kind,[])))
    for i,entry in enumerate(reading.get('chandelier',[])):
        refs.extend(('chandelier',i,entry,j) for j in range(entry.get('globes',4)))
    refs.extend(('object',i,entry,None) for i,entry in enumerate(reading.get('object',[])) if entry.get('kind')=='lamp')
    for kind in ['lamp_post','window']:
        refs.extend((kind,i,entry,None) for i,entry in enumerate(reading.get(kind,[])))
    if len(refs) != len(builder.rig.lights):
        raise ValueError('builder fixture schema changed: update the lighting source mapping')
    sources=[]
    for (kind,index,entry,part),light in zip(refs,builder.rig.lights):
        at,color,strength,reach,wall,spill=light
        source=dict(ref=f'{kind}.{index}'+(f'.bulb.{part}' if part is not None else ''),
                    kind=kind,at=list(at),color=list(color),strength=strength,reach=reach,
                    level=entry.get('level',0))
        if kind == 'object':
            builder._level=entry.get('level',0)
            source['at'][1]=entry.get('base',builder._level_floor())-entry.get('height',650)+100
            if entry.get('style')=='table':
                source['emitter_sphere']=[source['at'][0],entry.get('base',builder._level_floor())-entry.get('height',500)+210,source['at'][2],40.0]
        if kind in ['sconce','wall_lamp','window']:
            # Geometry honours each fixture's level; the old baked-light loop
            # always resolved implicit wall lines on level zero. Resolve the
            # line at the actual fixture level so spill follows the built lamp.
            builder._level=entry.get('level',0)
            side=entry['wall'];inward=SIDES[side]
            centre=(entry.get('sill',-8000)-entry.get('height',3000)/2,entry['at']) if kind=='window' else entry['at']
            x,y,z=builder._wall_point(side,centre,entry.get('line'))
            offset=400 if kind=='window' else 420 if kind=='sconce' else 260
            source['at']=[x+inward[0]*offset,y+(150 if kind=='wall_lamp' else 0),z+inward[2]*offset]
            source['inward']=list(inward)
            source['wall_plane']=[x,y,z]
            if kind=='window' and entry.get('kind')=='rect':
                rect_centre=(entry['sill']-entry.get('height',2400)/2,entry['at'])
                point=builder._wall_point(side,rect_centre,entry.get('line'))
                source['emitter_rectangle']=window_rectangle(entry,point,inward)
            if kind=='wall_lamp' and entry.get('style')=='gas_globe':
                scale=float(entry.get('scale',1))
                source['emitter_sphere']=[x+inward[0]*208*scale,y-186*scale,
                                          z+inward[2]*208*scale,75*scale]
            if kind=='sconce':
                positions=sconce_emitters(entry,[x,y,z],inward)
                if positions is not None:source['emitter_positions']=positions
        sources.append(source)
    if chandelier_sources == "geometry":
        for index,entry in enumerate(reading.get('chandelier',[])):
            if entry.get('style') != 'candle':
                continue
            group=[source for source in sources if source['ref'].startswith(f'chandelier.{index}.bulb.')]
            if not group:
                raise ValueError('candle chandelier has no legacy energy reference')
            count=entry.get('arms',entry.get('globes',5))
            if not isinstance(count,int) or count < 1 or count > MAX_LIGHTS:
                raise ValueError('invalid candle chandelier arm count')
            # Match candle_chandelier: half-step arm angles; flame centre y-22.
            # Frosted shades sit on the pan at y+160 and reach y-102.
            y=entry['y']+(23 if entry.get('shades') else -22)
            radius=entry.get('radius',260);cx,cz=entry['at']
            energy=sum(source['strength'] for source in group)
            replacements=[]
            for arm in range(count):
                angle=math.tau*(arm+.5)/count+entry.get('phase',0)
                source=copy.deepcopy(group[0])
                source.update(ref=f'chandelier.{index}.bulb.{arm}',
                              at=[cx+radius*math.cos(angle),y,cz+radius*math.sin(angle)],
                              strength=energy/count,placement='candle_chandelier geometry')
                if entry.get('shades'):
                    # Inside candle_chandelier's frosted hexagonal frustum.
                    # Its centre is y+23; 64 units fits within every face.
                    source['emitter_sphere']=[*source['at'],64.0]
                replacements.append(source)
            first=sources.index(group[0]);sources[first:first+len(group)]=replacements
    return sources


def calibrate(profile, sources):
    result=[];fixture_index=0
    for source in sources:
        ref=source['ref'];kind=source['kind']
        settings=deep_merge(profile,profile.get('kind',{}).get(kind,{}))
        override=profile.get('override',{}).get(ref,{})
        if override.get('enabled',True) is False:
            continue
        settings=deep_merge(settings,override)
        at=[float(v) for v in source['at']]
        offset=settings.get('offset',[0,0,0]);at=[v+float(d) for v,d in zip(at,offset)]
        color=list(settings.get('color',source['color']))
        tint=settings.get('tint',[1,1,1]);color=[float(v)*float(t) for v,t in zip(color,tint)]
        light=dict(ref=ref,kind=kind,at=at,color=color,
                   range=float(settings.get('range',max(settings['fixture_min_reach'],source['reach']*settings['fixture_reach_scale']))),
                   intensity=float(settings.get('intensity',source['strength']*settings['fixture_intensity'])),
                   radius=float(settings.get('radius',settings['fixture_radius'])),
                   flicker=float(settings.get('flicker',settings['fixture_flicker'])),
                   phase=float(settings.get('phase',fixture_index*1.618)),
                   static_shadow=settings.get('static_shadow',True))
        if kind=='window' and 'inward' in source and settings.get('spot',True):
            light['direction']=[source['inward'][0],settings.get('downward',.35),source['inward'][2]]
            light['cone']=settings.get('cone',.2)
        if 'direction' in settings:
            light['direction']=settings['direction'];light['cone']=settings.get('cone',.2)
        mode=settings.get('emitters','point')
        if mode not in ('point','geometry','sphere','rectangle'):
            raise ValueError(f'unknown emitter mode for {ref}: {mode}')
        if mode!='point':
            if mode=='rectangle':
                if 'emitter_rectangle' not in source:
                    raise ValueError(f'no rectangular window geometry for {ref}')
                positions=rectangle_samples(source['emitter_rectangle'],settings.get('samples',16))
            elif mode=='sphere':
                if 'emitter_sphere' not in source:
                    raise ValueError(f'no emitter sphere geometry for {ref}')
                positions=sphere_samples(source['emitter_sphere'],settings.get('samples',16))
            else:positions=source.get('emitter_positions')
            if not positions:
                raise ValueError(f'no physical emitter geometry for {ref}')
            for index,position in enumerate(positions):
                child=copy.deepcopy(light)
                child.update(ref=f'{ref}.sample.{index}' if mode in ('sphere','rectangle') else f'{ref}.bulb.{index}',fixture_ref=ref,
                             at=[float(v)+float(d) for v,d in zip(position,offset)],
                             intensity=light['intensity']/len(positions))
                result.append(child)
        else:
            result.append(light)
        fixture_index+=1
    unknown=set(profile.get('override',{}))-{s['ref']for s in sources}
    if unknown:
        raise ValueError(f'unknown fixture overrides: {sorted(unknown)}')
    result.extend(copy.deepcopy(profile.get('light',[])))
    if not 1<=len(result)<=MAX_LIGHTS:
        raise ValueError(f'profile has {len(result)} sources; expected 1..{MAX_LIGHTS}')
    return result


def encode_resolved(profile, lights, dy=0):
    from room3d_modern_lighting import encode
    # The explicit exporter is also used by earlier profiles; pass already
    # calibrated records through it without multiplying the strengths again.
    resolved=dict(profile,light=lights)
    text=encode(resolved,{},float(profile.get('shift_y',0))+dy)
    return raise_lamps(text,float(profile.get('lamp_gain',1)))


def resolve_profile(path, readings, assets):
    from room3d_reading import load_reading
    profile=load_profile(path);source=profile['source']
    reading=load_reading(Path(readings)/(source+'.toml'))
    rdt=Path(assets)/'USA'/f'Stage{source[4]}'/(source+'.RDT')
    sources=collect_sources(reading,rdt,profile.get("chandelier_sources","legacy"))
    return profile,sources,calibrate(profile,sources)


def export_profile(path, readings, assets, out, dy=0):
    profile,sources,lights=resolve_profile(path,readings,assets)
    text=encode_resolved(profile,lights,dy)
    out=Path(out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(text)
    record=dict(profile=str(Path(path).resolve()),source=profile['source'],shift_y=profile.get('shift_y',0)+dy,
                physical_sources=sources,exported_sources=lights,exported_lights=len(lights))
    if profile.get('camera_override'):
        record['camera_overrides']=profile['camera_override']
    out.with_suffix('.lighting.json').write_text(json.dumps(record,indent=2)+'\n')
    return record


def main():
    import argparse
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('room');p.add_argument('--profiles',type=Path,default=root/'room3d/lighting')
    p.add_argument('--readings',type=Path,default=root/'room3d/readings')
    p.add_argument('--assets',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args();record=export_profile(profile_path(args.profiles,args.room),args.readings,args.assets,args.out)
    print(f"{args.room}: {record['exported_lights']} physical light sources -> {args.out}")

if __name__=='__main__':main()
