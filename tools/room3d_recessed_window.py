"""Proposed recessed-window builder adapter; not imported by production tools.
Port-only authoring feature; no original binary counterpart. All heights except
`sill` are relative so existing storey inheritance moves the complete assembly.
"""
import math
import numpy as np


def dimensions(window):
    defaults = dict(half=1300, sill=-7250, height=3875, arch_rise=900,
                    recess=250, frame_width=800, frame_rise=1700,
                    frame_drop=450, frame_depth=20, outer_border=220, sash_width=70,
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
    clearance = min(values['frame_width'], values['frame_rise']-values['arch_rise'], values['frame_drop'])
    if values['outer_border'] >= clearance:
        raise ValueError('recessed arch outer border must leave positive stone lining on every side')
    if values['mullion_width'] >= 2*values['half'] or values['transom_width'] >= values['height']:
        raise ValueError('recessed arch glazing bars must fit inside the aperture')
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
    outer_material = builder.use(window.get('outer_frame', 'wood'))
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

    segments = 32  # The broad casing's silhouette stays smooth at close camera distance.
    def curve(rx, ry):
        return [(rx*math.cos(math.pi*i/segments), spring-ry*math.sin(math.pi*i/segments)) for i in range(segments+1)]

    inner = curve(half, p['arch_rise'])
    # The original has a dark outer moulding around the pale stone lining.
    # Keep its relief shallow and model the bevels instead of painting a
    # broad dark arch/shadow into the glazing image.
    def outline(rx, ry, bottom):
        return [(-rx,bottom),(rx,bottom),*curve(rx,ry)]
    aperture = outline(half,p['arch_rise'],sill)
    border = p['outer_border']
    bevel = min(30., border/4)
    profile = [(0.,0.),(bevel,front),(border-bevel,front),(border,front/2)]
    rings = [([point(u,y,depth)for u,y in outline(outer_half-inset,p['frame_rise']-inset,outer_sill-inset)],depth)
             for inset,depth in profile]
    for (a,_),(b,_) in zip(rings,rings[1:]):
        for i in range(len(a)):
            j=(i+1)%len(a)
            face([a[i],a[j],b[j],b[i]],outer_material,normal)
    stone_ring = [point(u,y,front/2)for u,y in aperture]
    outer_ring = rings[-1][0]
    for i in range(len(aperture)):
        j=(i+1)%len(aperture)
        face([outer_ring[i],outer_ring[j],stone_ring[j],stone_ring[i]],frame,normal)
        u0,y0=aperture[i];u1,y1=aperture[j]
        toward=point(0,(spring+sill)/2,back)-point((u0+u1)/2,(y0+y1)/2,back)
        face([stone_ring[i],stone_ring[j],point(u1,y1,back),point(u0,y0,back)],reveal,toward)
    # Restore the rectangle-minus-ellipse shell spandrels at the wall plane.
    for (u0,y0),(u1,y1) in zip(inner,inner[1:]):
        face([point(u0,top,0),point(u1,top,0),point(u1,y1,0),point(u0,y0,0)],plaster,normal)

    if builder.reading.get('static_paint') and window.get('art'):
        eu = (1,0,0) if side in ('north','south') else (0,0,1)
        glass = builder._art_leaf(tuple(point(-half,sill,back)), eu, (0,-1,0), 2*half, height, window, window.get('glass','glass'))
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
    for i in range(segments):
        ends=[]
        for depth in [sash_front,sash_back]:
            ends.append([point(*inner[i],depth),point(*inner[i+1],depth),point(*rim[i+1],depth),point(*rim[i],depth)])
        a,b = ends; inside=np.mean(np.array(a+b),axis=0)
        for pts in [a,b,[a[0],b[0],b[1],a[1]],[a[3],a[2],b[2],b[3]]]:
            mesh.poly_away([tuple(pt)for pt in pts],sash,tuple(inside))
        if i==0:mesh.poly_away([tuple(pt)for pt in [a[0],a[3],b[3],b[0]]],sash,tuple(inside))
        if i==segments-1:mesh.poly_away([tuple(pt)for pt in [a[1],b[1],b[2],a[2]]],sash,tuple(inside))

    mesh.set_group(previous_group)
