#!/usr/bin/env python3
"""Compare authored walk corridors with walkable surfaces in an exported OBJ.

Samples the centre and two sides of every ramp at <=200 world-unit intervals.
This verifies nearby floor support, not collision clearance, visual fidelity,
portal bindings, or runtime behavior. No external Python dependencies.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path


def walk_surfaces(path):
    vertices, grid = [], {}
    cell = 512
    walk_group = True # bare OBJ files have no group labels
    with path.open() as stream:
        for line in stream:
            fields = line.split()
            if not fields:
                continue
            if fields[0] == 'v':
                vertices.append(tuple(float(v) for v in fields[1:4]))
            elif fields[0] == 'g':
                walk_group = any(v.startswith(('floor','stair','gallery','landing')) for v in fields[1:])
            elif fields[0] == 'f' and walk_group:
                ids = [int(v.split('/')[0]) for v in fields[1:]]
                points = [vertices[v-1 if v > 0 else v] for v in ids]
                for i in range(1, len(points)-1):
                    a, b, c = points[0], points[i], points[i+1]
                    u, v = [b[k]-a[k] for k in range(3)], [c[k]-a[k] for k in range(3)]
                    n = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
                    length = math.sqrt(sum(k*k for k in n))
                    # Engine space is Y-down. Only upward-facing support;
                    # a ceiling or the underside of a gallery is not a floor.
                    if not length or -n[1] / length < 0.7:
                        continue
                    tri = (a, b, c, n)
                    xs, zs = [p[0] for p in (a,b,c)], [p[2] for p in (a,b,c)]
                    for x in range(math.floor(min(xs)/cell), math.floor(max(xs)/cell)+1):
                        for z in range(math.floor(min(zs)/cell), math.floor(max(zs)/cell)+1):
                            grid.setdefault((x,z), []).append(tri)
    return grid


def floor_heights(grid, x, z):
    found = []
    for a,b,c,n in grid.get((math.floor(x/512),math.floor(z/512)), ()):
        # Barycentric containment in the horizontal plane, either winding.
        d = (b[2]-c[2])*(a[0]-c[0])+(c[0]-b[0])*(a[2]-c[2])
        if abs(d)<1e-8:
            continue
        u = ((b[2]-c[2])*(x-c[0])+(c[0]-b[0])*(z-c[2]))/d
        v = ((c[2]-a[2])*(x-c[0])+(a[0]-c[0])*(z-c[2]))/d
        if u>=-1e-5 and v>=-1e-5 and u+v<=1.00001:
            found.append(a[1]-(n[0]*(x-a[0])+n[2]*(z-a[2]))/n[1])
    return found


def check(mesh, profile, tolerance=200):
    grid = walk_surfaces(mesh)
    samples, missing, maximum = 0, [], 0
    for line_number, line in enumerate(profile.read_text().splitlines(), 1):
        if not line.startswith('ramp '):
            continue
        ax,ay,az,bx,by,bz,width = map(float, line.split()[1:])
        length = math.hypot(bx-ax,bz-az)
        count = max(1,math.ceil(length/200))
        side_x,side_z = -(bz-az)/length,(bx-ax)/length
        for i in range(count+1):
            t=i/count
            for across in (-0.85,0,0.85):
                x,y,z = ax+(bx-ax)*t+side_x*width*across,ay+(by-ay)*t,az+(bz-az)*t+side_z*width*across
                candidates=floor_heights(grid,x,z)
                delta=min((abs(h-y) for h in candidates),default=None)
                samples+=1
                if delta is not None:
                    maximum=max(maximum,delta)
                if delta is None or delta>tolerance:
                    missing.append(dict(line=line_number,position=[round(x,2),round(y,2),round(z,2)],nearest_error=None if delta is None else round(delta,2)))
    return dict(scope='Sampled walkable floor support only; collision and runtime checks are separate.',
                mesh=str(mesh),profile=str(profile),mesh_sha256=hashlib.sha256(mesh.read_bytes()).hexdigest(),
                profile_sha256=hashlib.sha256(profile.read_bytes()).hexdigest(),
                samples=samples,unsupported=len(missing),maximum_nearest_error=round(maximum,2),
                tolerance=tolerance,failures=missing,passed=samples>0 and not missing)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mesh',type=Path,required=True)
    p.add_argument('--profile',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--tolerance',type=float,default=200)
    a=p.parse_args()
    result=check(a.mesh,a.profile,a.tolerance)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2)+'\n')
    print(f'{result["samples"]} samples, {result["unsupported"]} unsupported, maximum error {result["maximum_nearest_error"]}; {a.out}')
    raise SystemExit(0 if result['passed'] else 1)
