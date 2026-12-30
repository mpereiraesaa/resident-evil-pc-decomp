#!/usr/bin/env python3
"""Export an explicit modern light rig beside an existing room OBJ.

Never changes room geometry or its navigation fingerprint. Storeys/return visits
use the same physical rig, translated by --dy, rather than separate art direction.
"""
from pathlib import Path
import argparse, math, tomllib


MAX_LIGHTS = 64
GAIN, GAIN_FROM = 'lamp_gain ', 'lamp_gain_from '


def lamp_gain(text):
    """How much stronger than authored a rig's own lamps are (1 when it says nothing)."""
    for line in text.splitlines():
        if line.startswith(GAIN):
            return float(line[len(GAIN):])
    return 1.0


def raise_lamps(text, gain, foreign=None):
    """Set the gain of an encoded rig; the authored strengths in it never change.

    `foreign` is (first light, gain) for the lamps of a room joined by a stair:
    they burn as brightly here as in their own room, or the light would jump
    where the stair changes rooms.

    The game applies it (ModernLighting.h): every lamp is that much stronger and
    the ambient takes the light the walls give back. A room that is too dark has
    weak lamps against a fixed blue haze, which a higher exposure would brighten.
    """
    number = lambda value: format(float(value), '.9g')
    for value in (gain, *(foreign[1:] if foreign else ())):
        if not math.isfinite(value) or not 1 <= value <= 8:
            raise ValueError('lamp_gain must be within 1..8')
    text = ''.join(line+'\n' for line in text.splitlines() if not line.startswith((GAIN, GAIN_FROM)))
    if gain != 1:
        text += GAIN+number(gain)+'\n'
    if foreign and foreign[1] != 1:
        text += f'{GAIN_FROM}{foreign[0]} {number(foreign[1])}\n'
    return text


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
        static_shadow=light.get('static_shadow',True)
        if type(static_shadow) is not bool:
            raise ValueError('static_shadow must be a boolean')
        if not static_shadow:
            lines.append('static_shadow '+numbers([i,0]))
        if 'direction' in light:
            d=light['direction'];length=math.sqrt(sum(v*v for v in d))
            if length < 1e-6: raise ValueError('zero spot direction')
            lines.append('spot '+numbers([i,*[v/length for v in d],light['cone']]))
    used_cameras=set()
    for mode in profile.get('camera_override', []):
        cameras=mode.get('cameras', [])
        if not cameras or len(set(cameras)) != len(cameras) or any(
                type(c) is not int or c < 0 or c >= 32 or c in used_cameras for c in cameras):
            raise ValueError('camera override requires unique camera ids in 0..31')
        if 'ambient' in mode and (len(mode['ambient']) != 3 or
                any(not 0 <= float(v) <= 1 for v in mode['ambient'])):
            raise ValueError('camera ambient range')
        if 'exposure' in mode and not .1 <= float(mode['exposure']) <= 8:
            raise ValueError('camera exposure range')
        if 'shade' in mode and not 0 <= float(mode['shade']) <= 1:
            raise ValueError('camera shade range')
        scales={}
        for ref,value in mode.get('light_scale', {}).items():
            scale=float(value)
            if not 0 <= scale <= 4: raise ValueError('camera light scale range')
            indices=[i for i,light in enumerate(lights)
                     if ref in (light.get('ref'),light.get('fixture_ref'))]
            if not indices: raise ValueError(f'unknown camera light fixture: {ref}')
            for i in indices:
                if i in scales: raise ValueError(f'duplicate camera light: {ref}')
                scales[i]=scale
        for camera in cameras:
            used_cameras.add(camera)
            if 'ambient' in mode: lines.append('camera_ambient '+numbers([camera,*mode['ambient']]))
            if 'exposure' in mode: lines.append('camera_exposure '+numbers([camera,mode['exposure']]))
            if 'shade' in mode: lines.append('camera_shade '+numbers([camera,mode['shade']]))
            for i,scale in sorted(scales.items()):
                lines.append('camera_light '+numbers([camera,i,scale]))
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
