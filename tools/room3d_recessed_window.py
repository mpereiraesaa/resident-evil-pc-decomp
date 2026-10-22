"""Proposed recessed-window builder adapter; not imported by production tools.
Port-only authoring feature; no original binary counterpart. All heights except
`sill` are relative so existing storey inheritance moves the complete assembly.
"""
import math
import numpy as np


def dimensions(window):
    defaults = dict(half=1300, sill=-7250, height=3875, arch_rise=900,
                    recess=250, frame_width=800, frame_rise=1700,
                    frame_drop=450, frame_depth=20, sash_width=70,
                    mullion_width=110, transom_width=80, sash_depth=65)
    values = {}
    for key, default in defaults.items():
        v = window.get(key, default)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f'recessed arch {key} must be finite')
        if key != 'sill' and v <= 0:
            raise ValueError(f'recessed arch {key} must be positive')
        values[key] = float(v)
    if values['arch_rise'] >= values['height']:
        raise ValueError('recessed arch rise must be less than height')
    if values['frame_rise'] < values['arch_rise']:
        raise ValueError('recessed arch outer rise cannot be smaller than inner rise')
    if values['sash_width'] >= min(values['half'], values['arch_rise']):
        raise ValueError('recessed arch sash must fit the aperture')
    transoms = window.get('transoms', [.244, .432, .626, .817])
    if (not isinstance(transoms, (list, tuple)) or any(
            isinstance(f, bool) or not isinstance(f, (int, float)) or
            not math.isfinite(f) or not 0 < f < 1 for f in transoms)):
        raise ValueError('recessed arch transoms need finite fractions between zero and one')
    values['transoms'] = tuple(sorted(set(float(f) for f in transoms)))
    return values


def opening(builder, window):
    p = dimensions(window)
    side, along = window['wall'], window['at']
    line = window.get('line', builder._wall_line(side, along))
    return side, line, along-p['half'], along+p['half'], p['sill'], p['sill']-p['height']


def build(builder, window):
    from room3d_reading import SIDES
    p = dimensions(window)
    side, along = window['wall'], window['at']
    line = window.get('line', builder._wall_line(side, along))
    normal = np.asarray(SIDES[side], float)
    mesh = builder.mesh
    previous_group = mesh.group
    # Camera collision casts shell-only rays. The real opening must remain
    # solid to the camera even when its glazing is visually translucent.
    mesh.set_group("wall_window")
    frame = builder.use(window.get('frame', 'stone'))
    reveal = builder.use(window.get('reveal', window.get('frame', 'stone')))
    plaster = builder.use(window.get('wall_material', builder.reading.get('shell', {}).get('wall_material', 'plaster')))
    glass = builder.use(window.get('glass', 'glass'))
    sash = builder.use(window.get('sash', 'wood'))
    half, sill, height = p['half'], p['sill'], p['height']
    top, spring = sill-height, sill-height+p['arch_rise']
    front, back = p['frame_depth'], -p['recess']
    outer_half, outer_sill = half+p['frame_width'], sill+p['frame_drop']

    def point(u, y, depth):
        return np.asarray(builder._wall_point(side, (y, along+u), line), float)+normal*depth

    def face(points, material, n):
        clean = []
        for pt in points:
            if not clean or np.linalg.norm(pt-clean[-1]) > 1e-7:
                clean.append(np.asarray(pt))
        if len(clean) > 1 and np.linalg.norm(clean[0]-clean[-1]) < 1e-7:
            clean.pop()
        if len(clean) < 3:
            return
        area = sum((np.cross(clean[i]-clean[0], clean[i+1]-clean[0])
                    for i in range(1, len(clean)-1)), np.zeros(3))
        if np.linalg.norm(area) < 1e-7:
            return
        if area @ n < 0:
            clean.reverse()
        mesh.poly([tuple(pt) for pt in clean], material)

    def curve(rx, ry):
        return [(rx*math.cos(math.pi*i/20), spring-ry*math.sin(math.pi*i/20)) for i in range(21)]

    inner, outer = curve(half, p['arch_rise']), curve(outer_half, p['frame_rise'])
    for i in range(20):
        (u0,y0),(u1,y1) = inner[i:i+2]
        (v0,z0),(v1,z1) = outer[i:i+2]
        # Restore only the rectangle-minus-ellipse spandrel left by the shell's
        # rectangular opening. This prevents a black gap around the arch.
        face([point(u0,top,0),point(u1,top,0),point(u1,y1,0),point(u0,y0,0)], plaster, normal)
        face([point(u0,y0,front),point(u1,y1,front),point(v1,z1,front),point(v0,z0,front)], frame, normal)
        mid = point((u0+u1)/2, (y0+y1)/2, (front+back)/2)
        toward = point(0,(spring+sill)/2,(front+back)/2)-mid
        face([point(u0,y0,front),point(u1,y1,front),point(u1,y1,back),point(u0,y0,back)], reveal, toward)
        away = point((v0+v1)/2,(z0+z1)/2,0)-point(0,spring,0)
        face([point(v0,z0,front),point(v1,z1,front),point(v1,z1,0),point(v0,z0,0)], frame, away)
    for sign in [-1,1]:
        a,b = sign*half, sign*outer_half
        face([point(a,spring,front),point(b,spring,front),point(b,outer_sill,front),point(a,sill,front)], frame, normal)
        face([point(a,spring,front),point(a,sill,front),point(a,sill,back),point(a,spring,back)], reveal, point(0,sill,0)-point(a,sill,0))
        face([point(b,spring,front),point(b,outer_sill,front),point(b,outer_sill,0),point(b,spring,0)], frame, point(b,sill,0)-point(0,sill,0))
    face([point(-half,sill,front),point(half,sill,front),point(outer_half,outer_sill,front),point(-outer_half,outer_sill,front)], frame, normal)
    face([point(-half,sill,front),point(-half,sill,back),point(half,sill,back),point(half,sill,front)], reveal, np.array([0,-1,0]))
    face([point(-outer_half,outer_sill,front),point(outer_half,outer_sill,front),point(outer_half,outer_sill,0),point(-outer_half,outer_sill,0)], frame, np.array([0,1,0]))

    if builder.reading.get('static_paint') and window.get('art'):
        eu = (1,0,0) if side in ('north','south') else (0,0,1)
        glass = builder._art_leaf(tuple(point(-half,sill,back)), eu, (0,-1,0), 2*half, height, window, window.get('glass','glass'))
    aperture = [(-half,sill),(half,sill),*inner]
    face([point(u,y,back) for u,y in aperture], glass, normal)
    sash_front, sash_back = back+50, back+50-p['sash_depth']
    def box(u0,u1,y0,y1):
        builder._wall_box(side,line,u0,u1,y0,y1,sash_back,sash_front,sash,along=along)
    w = p['sash_width']
    box(-half,-half+w,spring,sill)
    box(half-w,half,spring,sill)
    box(-half,half,sill-w,sill)
    box(-p['mullion_width']/2,p['mullion_width']/2,top,sill)
    for f in p['transoms']:
        y = top+height*f
        y0,y1 = y-p['transom_width']/2,y+p['transom_width']/2
        rx = half
        if y0 < spring:
            rx = half*math.sqrt(max(0,1-((spring-y0)/p['arch_rise'])**2))
        if rx > 0:
            box(-rx,rx,max(top,y0),min(sill,y1))
    rim = curve(half-w,p['arch_rise']-w)
    for i in range(20):
        ends=[]
        for depth in [sash_front,sash_back]:
            ends.append([point(*inner[i],depth),point(*inner[i+1],depth),point(*rim[i+1],depth),point(*rim[i],depth)])
        a,b = ends; inside=np.mean(np.array(a+b),axis=0)
        for pts in [a,b,[a[0],b[0],b[1],a[1]],[a[3],a[2],b[2],b[3]]]:
            mesh.poly_away([tuple(pt)for pt in pts],sash,tuple(inside))
        if i==0:mesh.poly_away([tuple(pt)for pt in [a[0],a[3],b[3],b[0]]],sash,tuple(inside))
        if i==19:mesh.poly_away([tuple(pt)for pt in [a[1],b[1],b[2],a[2]]],sash,tuple(inside))

    mesh.set_group(previous_group)
