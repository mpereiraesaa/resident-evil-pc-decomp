#!/usr/bin/env python3
"""Export an explicit modern light rig beside an existing room OBJ.

Never changes room geometry or its navigation fingerprint. Storeys/return visits
use the same physical rig, translated by --dy, rather than separate art direction.
"""
from pathlib import Path
import argparse, math, tomllib


MAX_LIGHTS = 64

def encode(profile, reading, dy=0):
    def numbers(values):
        values=list(values)
        if not all(math.isfinite(float(x)) for x in values):
            raise ValueError('non-finite lighting value')
        return ' '.join(format(float(x), '.9g') for x in values)
    lines=['modern_lighting 1', 'ambient '+numbers(profile['ambient']),
           'exposure '+numbers([profile['exposure']]), 'fog '+numbers(profile['fog']),
           'effects '+numbers(profile['effects'])]
    lights=[]
    for i,light in enumerate(reading.get('light', [])):
        lights.append(dict(at=light['at'], color=light['color'],
            range=max(profile['fixture_min_reach'], light['reach']*profile['fixture_reach_scale']),
            intensity=light['strength']*profile['fixture_intensity'],
            radius=profile['fixture_radius'], flicker=profile['fixture_flicker'], phase=i*1.618))
    lights.extend(profile.get('light', []))
    if not 1 <= len(lights) <= MAX_LIGHTS:
        raise ValueError(f'a rig requires 1..{MAX_LIGHTS} lights; split the rig deliberately')
    for i,light in enumerate(lights):
        x,y,z=light['at']
        lines.append('light '+numbers([x,y+dy,z,light['range'],*light['color'],
            light['intensity'],light.get('flicker',0),light.get('phase',i*1.618),light['radius'],0]))
        if 'direction' in light:
            d=light['direction'];length=math.sqrt(sum(v*v for v in d))
            if length < 1e-6: raise ValueError('zero spot direction')
            lines.append('spot '+numbers([i,*[v/length for v in d],light['cone']]))
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile',type=Path)
    parser.add_argument('--out',type=Path,required=True,help='destination .lights path')
    parser.add_argument('--readings',type=Path,default=Path('room3d/readings'))
    parser.add_argument('--dy',type=float,default=0)
    parser.add_argument('--assets',type=Path,help='parent of USA, required for inherited mansion profiles')
    args=parser.parse_args()
    from room3d_reading import load_reading
    profile=tomllib.loads(args.profile.read_text())
    if 'inherit' in profile:
        if args.assets is None:
            parser.error('--assets is required for an inherited mansion profile')
        from room3d_mansion_lighting import export_profile
        export_profile(args.profile,args.readings,args.assets,args.out,args.dy)
        print(args.out)
        return
    text=encode(profile,load_reading(args.readings/(profile['source']+'.toml')),args.dy)
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(text)
    print(args.out)

if __name__=='__main__':main()
