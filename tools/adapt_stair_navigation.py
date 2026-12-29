#!/usr/bin/env python3
"""Fit separate walk profiles to a room OBJ without changing room geometry.

The input supplies route corridors and original portal slots. Heights come
from upward-facing mesh surfaces near the hinted floor, then are smoothed
over one tread. Unsupported end extensions are trimmed; moved routes require
new route hints. The generated file is checked independently before delivery.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from check_stair_mesh_surfaces import walk_surfaces, floor_heights, check


def point(a,b,t):
    return [a[k]+(b[k]-a[k])*t for k in range(3)]


def fingerprint(data):
    value=2166136261
    for byte in data:value=((value^byte)*16777619)&0xffffffff
    return value


def seam_fields(fields):
    """`seam slot dy [shifted|turned x z]` -> slot, dy, sign, x, z: the
    destination's (X, Z) = sign * this room's + (x, z), Y + dy."""
    if len(fields) not in (3,6) or (len(fields)==6 and fields[3] not in ('shifted','turned')):raise ValueError()
    sign,x,z=(1,0,0) if len(fields)==3 else (-1 if fields[3]=='turned' else 1,int(fields[4]),int(fields[5]))
    if max(abs(x),abs(z))>65535:raise ValueError()
    return int(fields[1]),float(fields[2]),sign,x,z


def seam_line(slot,seam):
    dy,sign,x,z=seam
    return f'seam {slot} {dy:g}'+('' if (sign,x,z)==(1,0,0) else f" {'turned' if sign<0 else 'shifted'} {x} {z}")


def support(grid,x,z,hint,highest=False):
    candidates=[h for h in floor_heights(grid,x,z) if abs(h-hint)<=1600]
    # A ground foundation may continue below visible stair treads. Select
    # the highest structural walk face in the hinted floor's height band.
    if not candidates:return None
    return min(candidates) if highest else min(candidates,key=lambda h:(abs(h-hint),h))


def adapt(mesh, profile, output):
    grid=walk_surfaces(mesh)
    ramps=[];portals=[];arrivals=[];seams={};details=[];node_heights={};junctions={}
    lines=profile.read_text().splitlines();flight_nodes=set()
    for line in lines:
        if line.startswith('ramp '):
            v=list(map(float,line.split()[1:]))
            if abs(v[1]-v[4])>=1:flight_nodes.update((tuple(v[:3]),tuple(v[3:6])))
    for number,line in enumerate(lines,1):
        fields=line.split()
        if not fields:continue
        if fields[0]=='portal':portals.append(list(map(float,fields[1:])))
        elif fields[0]=='arrival':arrivals.append(line)
        elif fields[0]=='seam':
            try:
                slot,dy,sign,x,z=seam_fields(fields)
                if not 0<=slot<24 or not math.isfinite(dy)or abs(dy)>65535 or slot in seams:raise ValueError()
            except ValueError as e:raise ValueError(f'Invalid or duplicate seam on line {number}')from e
            seams[slot]=(dy,sign,x,z)
        elif fields[0]=='ramp':
            values=list(map(float,fields[1:]));a,b,width=values[:3],values[3:6],values[6]
            original_a,original_b=list(a),list(b)
            length=math.hypot(b[0]-a[0],b[2]-a[2]);count=max(1,math.ceil(length/100))
            side=(-(b[2]-a[2])/length,(b[0]-a[0])/length)
            samples=[]
            for i in range(count+1):
                t=i/count;p=point(a,b,t);y=support(grid,p[0],p[2],p[1],abs(a[1]-b[1])>=1)
                samples.append((t,p,y))
            valid=[i for i,s in enumerate(samples) if s[2] is not None]
            if not valid:
                raise ValueError(f'No floor support for route line {number}')
            lo,hi=valid[0],valid[-1]
            if any(samples[i][2] is None for i in range(lo,hi+1)):
                raise ValueError(f'Internal floor gap on route line {number}; refresh its route hints')
            if (hi-lo)*length/count<100:
                details.append(dict(line=number,removed='Unsupported end extension'))
                continue
            # Keep the supplied centre corridor if possible. A narrow landing
            # may expose a well at one side; only reduce its usable width when
            # both sides actually have floor support throughout the corridor.
            fitted_width=None
            for proposed in (width,width*0.75,width*0.5,100):
                if proposed<100:continue
                good=True
                for i in range(lo,hi+1):
                    _,p,h=samples[i]
                    for sign in (-1,1):
                        x,z=p[0]+side[0]*proposed*0.85*sign,p[2]+side[1]*proposed*0.85*sign
                        height=support(grid,x,z,h)
                        if height is None or abs(height-h)>200:good=False;break
                    if not good:break
                if good:fitted_width=proposed;break
            lateral=0
            if fitted_width is None and abs(a[1]-b[1])<1:
                # Relocate a flat landing away from a newly exposed stairwell.
                # Keep a 500-unit body clearance beyond the usable corridor.
                for shift in [s*direction for s in range(100,1001,100) for direction in (1,-1)]:
                    good=True
                    for _,p,h in samples[lo:hi+1]:
                        for offset in (0,-width-500,width+500):
                            height=support(grid,p[0]+side[0]*(shift+offset),p[2]+side[1]*(shift+offset),h)
                            if height is None or abs(height-h)>200:good=False;break
                        if not good:break
                    if good:lateral=shift;fitted_width=width;break
                if fitted_width is not None:
                    for _,p,_ in samples:
                        p[0]+=side[0]*lateral;p[2]+=side[1]*lateral
            if fitted_width is None:
                raise ValueError(f'Route line {number} needs lateral re-authoring; no supported corridor')
            smoothed=[]
            for i in range(lo,hi+1):
                t,p,h=samples[i]
                if i not in (lo,hi):
                    neighbors=[samples[k][2] for k in range(max(lo,i-2),min(hi,i+2)+1)]
                    h=sum(neighbors)/len(neighbors)
                else:
                    original=original_a if i==0 else original_b if i==count else None
                    key=tuple(original) if original is not None else None
                    if key in node_heights:h=node_heights[key]
                    else:
                        axis=((b[0]-a[0])/length,(b[2]-a[2])/length)
                        near=[support(grid,p[0]+axis[0]*d,p[2]+axis[1]*d,p[1],key in flight_nodes) for d in (-100,100)]
                        near=[v for v in near if v is not None]
                        if near:h=sum(near)/len(near)
                        if key is not None:node_heights[key]=h
                smoothed.append([p[0],h,p[2]])
            # Join short samples into >=100-unit pieces accepted by the game.
            # Preserve every curve sample at approximately 200-unit spacing.
            ids=list(range(0,len(smoothed)-1,2))+[len(smoothed)-1]
            # A flat hall still receives all dense support/width samples above,
            # but collinear equal-height capsules have exactly the same union
            # as one capsule. Keep scarce runtime segments for actual stairs.
            if (abs(a[1]-b[1])<1 and
                    max(p[1] for p in smoothed)-min(p[1] for p in smoothed)<0.0005):
                ids=[0,len(smoothed)-1]
            if len(ids)>2 and math.dist([smoothed[ids[-1]][0],smoothed[ids[-1]][2]],
                                      [smoothed[ids[-2]][0],smoothed[ids[-2]][2]])<100:
                ids.pop(-2)
            for i,j in zip(ids,ids[1:]):ramps.append((smoothed[i],smoothed[j],fitted_width))
            if lo==0:junctions.setdefault(tuple(original_a),[]).append((smoothed[0],fitted_width))
            if hi==count:junctions.setdefault(tuple(original_b),[]).append((smoothed[-1],fitted_width))
            details.append(dict(line=number,old_width=width,width=fitted_width,
                                lateral_shift=lateral,
                                retained_range=[samples[lo][0],samples[hi][0]],
                                height_start=smoothed[0][1],height_end=smoothed[-1][1]))
    for views in junctions.values():
        for (a,wa),(b,wb) in zip(views,views[1:]):
            if math.hypot(a[0]-b[0],a[2]-b[2])>=100:ramps.append((a,b,min(wa,wb)))
    if not ramps:raise ValueError('No supported navigation remains')
    if not set(seams)<={int(p[0])for p in portals}or set(seams)&{int(s.split()[1])for s in arrivals}:
        raise ValueError('Seam must name a portal without a fixed arrival')
    mesh_fingerprint=fingerprint(mesh.read_bytes())
    out=['RE1STAIRS 4'if seams else 'RE1STAIRS 2',f'mesh_fnv1a32 {mesh_fingerprint:08x}',
         '# Adapted from upward-facing walk surfaces; original portal slots retained.']
    for a,b,w in ramps:out.append('ramp '+' '.join(f'{v:.3f}' for v in a+b+[w]))
    for slot,x,y,z,radius in portals:
        choices=[]
        for a,b,w in ramps:
            length2=(b[0]-a[0])**2+(b[2]-a[2])**2
            t=max(0,min(1,((x-a[0])*(b[0]-a[0])+(z-a[2])*(b[2]-a[2]))/length2))
            p=point(a,b,t);horizontal=math.hypot(p[0]-x,p[2]-z)
            choices.append((horizontal+abs(p[1]-y)*0.25,horizontal,p))
        _,horizontal,p=min(choices)
        if horizontal>1500:raise ValueError(f'Portal {int(slot)} no longer connects to its route')
        if horizontal>100:radius=min(radius,150)
        out.append(f'portal {int(slot)} '+' '.join(f'{v:.3f}' for v in p+[radius]))
    out.extend(arrivals)
    out.extend(seam_line(slot,seam)for slot,seam in sorted(seams.items()))
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text('\n'.join(out)+'\n')
    report=check(mesh,output)
    report.update(source_profile_sha256=hashlib.sha256(profile.read_bytes()).hexdigest(),
                  mesh_fnv1a32=f'{mesh_fingerprint:08x}',adaptation=details)
    output.with_suffix('.adaptation.json').write_text(json.dumps(report,indent=2)+'\n')
    if not report['passed']:
        output.unlink()
        raise ValueError(f'Adapted corridor failed {report["unsupported"]} surface samples; see adaptation report')
    if len(ramps)>256:output.unlink();raise ValueError('Adapted route exceeds 256 segments')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('mesh','profile','out'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():p.error('--out must be a new file')
    try:r=adapt(a.mesh,a.profile,a.out)
    except (ValueError,OSError) as e:p.exit(1,str(e)+'\n')
    print(f'{r["samples"]} support samples passed; {a.out}')
