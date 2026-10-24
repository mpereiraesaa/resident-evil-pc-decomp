#!/usr/bin/env python3
"""Export a private lighting candidate from the morgue's visible emitters."""
import hashlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=W, text=True).strip()).parent
sys.path.insert(0, str(R / "tools"))
from pak_view import PakDecoder, find_tims, parse_tim
from room3d_mansion_lighting import export_profile


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def geometry(path):
    vertices, triangles, owners, materials = [], [], [], []
    owner = material = None
    for line in path.read_text().splitlines():
        if line.startswith('# obj '):
            owner = line.split()[2]
        elif line.startswith('v '):
            vertices.append(list(map(float, line.split()[1:4])))
        elif line.startswith('usemtl '):
            material = line.split()[1]
        elif line.startswith('f '):
            face = [int(token.split('/')[0]) - 1 for token in line.split()[1:]]
            for i in range(1, len(face) - 1):
                triangles.append([vertices[j] for j in (face[0], face[i], face[i + 1])])
                owners.append(owner)
                materials.append(material)
    return (np.asarray(triangles, np.float32).astype(np.float64),
            np.asarray(owners), np.asarray(materials))


def first_hit(triangles, origin, direction):
    o = np.asarray(origin, float)
    d = np.asarray(direction, float)
    e1 = triangles[:, 1] - triangles[:, 0]
    e2 = triangles[:, 2] - triangles[:, 0]
    h = np.cross(d, e2)
    det = np.einsum('ij,ij->i', e1, h)
    inv = np.divide(1., det, out=np.zeros_like(det), where=np.abs(det) > 1e-9)
    s = o - triangles[:, 0]
    u = inv * np.einsum('ij,ij->i', s, h)
    q = np.cross(s, e1)
    v = inv * (q @ d)
    depth = inv * np.einsum('ij,ij->i', e2, q)
    ids = np.flatnonzero((np.abs(det) > 1e-9) & (u >= -1e-8) & (v >= -1e-8)
                         & (u + v <= 1 + 1e-8) & (depth > 1e-8))
    if not len(ids):
        raise ValueError('No triangle hit')
    hit = int(ids[np.argmin(depth[ids])])
    return hit, float(depth[hit]), o + d * depth[hit]


def main():
    installed = R / "build/room3d-playtest/mods/Stage5"
    obj = installed / "room5070.obj"
    obj_sha = "d6dd8ed097c0ecf8e302f6fa1705e8969cd88a806fd803e06be3aadd8c839d60"
    assert sha(obj) == sha(installed / "room5071.obj") == obj_sha
    triangles, owners, materials = geometry(obj)
    samples, proofs = [], []

    def add(ref, fixture, kind, point, direction, material, color, intensity, reach, radius):
        origin = np.asarray(point, np.float32).astype(float)
        hit, gap, _ = first_hit(triangles, origin, direction)
        assert owners[hit] == fixture and materials[hit] == material and abs(gap - 2) < .002, (ref, owners[hit], materials[hit], gap)
        samples.append(dict(ref=ref, fixture_ref=fixture, kind=kind, at=origin.tolist(),
                            color=color, intensity=intensity, range=reach, radius=radius, flicker=0.0))
        proofs.append(dict(ref=ref, first_object=str(owners[hit]), first_material=str(materials[hit]),
                           first_distance=gap, triangle=hit))

    # Both bunk-room twin strips and the operating-room strip. The 2-unit
    # room-side points first hit each actual glowing tube, not its steel tray.
    for number, cx, low, high, intensity in ((66, 8000, 8400, 9800, .30),
                                              (67, 8000, 5800, 7200, .30),
                                              (80, 21500, 7300, 8700, .80)):
        ref = f"object.{number}"
        glow = triangles[(owners == ref) & (materials == "glow")]
        assert len(glow) == 120 and glow.min((0, 1))[2] == low and glow.max((0, 1))[2] == high
        for tube, x in enumerate((cx - 105, cx + 105)):
            for sample, fraction in enumerate((1 / 6, 1 / 2, 5 / 6)):
                z = low + (high - low) * fraction
                add(f"{ref}.tube.{tube}.{sample}", ref, "strip", (x, -4868, z), (0, -1, 0),
                    "glow", [.90, .96, 1.0] if number != 80 else [.86, 1.0, .92],
                    intensity, 8000, 35)

    for number, xlo, xhi, y, z, material, color, intensity in (
        (1, 11650, 12580, -4262, 1882, "glow.red", [1.0, .22, .15], .25),
        (3, 20720, 21680, -4275, 2272, "glow.green", [.35, 1.0, .52], .45),
    ):
        ref = f"object.{number}"
        lens = triangles[(owners == ref) & (materials == material)]
        assert len(lens) == 20
        for sample, fraction in enumerate((1 / 6, 1 / 2, 5 / 6)):
            x = xlo + (xhi - xlo) * fraction
            add(f"{ref}.lens.{sample}", ref, "sign", (x, y, z), (0, 0, -1),
                material, color, intensity, 5000 if number == 1 else 6000, 40)

    # The operating lamp has an opaque green head in the owner's mesh. Its
    # underside is a visible source in the original art; keep this weak until
    # the native comparison confirms the balance with the overhead strip.
    head = triangles[(owners == "object.70") & (materials == "steel.lamp")]
    assert len(head) == 92
    for number, (x, z) in enumerate(((24380, 7486), (24130, 7486), (24630, 7486),
                                     (24380, 7236), (24380, 7736))):
        add(f"object.70.underside.{number}", "object.70", "lamp", (x, -3398, z),
            (0, -1, 0), "steel.lamp", [.80, .96, .84], .08, 5000, 80)
    # The original operating view has a broad green wall wash beyond the
    # lens itself. A single source-linked fill sits in free air 800 units in
    # front of that lens; the segment to it is unobstructed by the mesh.
    sign_point = np.asarray((21200, -4120, 2272), float)
    hit, gap, _ = first_hit(triangles, sign_point, (0, 0, 1))
    assert owners[hit] == 'wall.10' and materials[hit] == 'tiles.op' and gap > 800
    samples.append(dict(ref='object.3.wallwash', fixture_ref='object.3', kind='sign',
                        at=[21200.0, -4120.0, 3070.0], color=[.45, 1.0, .55],
                        intensity=1.5, range=6000, radius=350, flicker=0.0))
    proofs.append(dict(ref='object.3.wallwash', source='object.3/glow.green',
                       source_to_proxy_clearance=gap, proxy_offset_from_lens=798,
                       purpose='original RC5074 green exit wall wash'))
    assert len(samples) == 30

    profile = W / "room3d/lighting/ROOM5070.toml"
    assert not profile.exists()
    lines = ['# Private morgue candidate: two dim bunk strips, bright operating strip, door lenses and lamp head.',
             'inherit = "_MANSION"', 'source = "ROOM5070"',
             'ambient = [0.105, 0.110, 0.108]', 'exposure = 1.40',
             'fog = [0.000001, 0.025, 0.030, 0.030, 0.0]',
             'effects = [0.0, 0.001]', 'fixture_flicker = 0.0',
             'tint = [1.0, 1.0, 1.0]']
    for number in range(4):
        lines += ['', f'[override."light.{number}"]', 'enabled = false']
    for item in samples:
        lines += ['', '[[light]]'] + [key + ' = ' + json.dumps(value) for key, value in item.items()]
    profile.write_text('\n'.join(lines) + '\n')
    assert len(tomllib.loads(profile.read_text())['light']) == 30

    lab = R / 'build/lighting-lab-5070-current'
    assert not lab.exists()
    (lab / 'readings').mkdir(parents=True)
    reading = R / 'room3d/readings/ROOM5070.toml'
    os.link(reading, lab / 'readings/ROOM5070.toml')
    for room in ('room5070', 'room5071'):
        dst = lab / 'built' / room
        dst.mkdir(parents=True)
        for suffix in ('.obj', '.cameras', '.proj'):
            os.link(installed / (room + suffix), dst / (room + suffix))
        os.link(installed / 'room5070.mtl', dst / 'room5070.mtl')
        for line in (installed / 'room5070.mtl').read_text().splitlines():
            if line.startswith('map_Kd '):
                texture = line.split(' ', 1)[1]
                if not (dst / texture).exists():
                    os.link(installed / texture, dst / texture)
        exported = export_profile(profile, lab / 'readings', R / 'assets', dst / (room + '.lights'))
        assert exported['exported_lights'] == 30
    assert sha(lab / 'built/room5070/room5070.lights') == sha(lab / 'built/room5071/room5071.lights')

    originals = {}
    for camera in range(8):
        pak = R / f'assets/USA/Stage5/RC507{camera}.pak'
        raw = PakDecoder(pak.read_bytes()).run()
        offsets = find_tims(raw)
        assert len(offsets) == 1
        pixels, width, height, _, _ = parse_tim(raw, offsets[0])
        assert (width, height) == (320, 240)
        originals[str(pak.relative_to(R))] = dict(sha256=sha(pak), decoded_rgb_sha256=hashlib.sha256(np.asarray(pixels, np.uint8).tobytes()).hexdigest())
    receipt = dict(status='private source rig exported; bake/native review pending',
                   owner_obj_sha256=obj_sha, reading_sha256=sha(reading),
                   profile_sha256=sha(profile), lights_sha256=sha(lab / 'built/room5070/room5070.lights'),
                   original_paks=originals, samples=proofs, bunker_energy=3.6,
                   operating_energy=4.8 + .4, red_exit_energy=.75, green_exit_energy=2.85,
                   holds=['Source art balance and material appearance', '32-bit bake/cache',
                          'Native both-actor original/free views and moving max frame tick'])
    (W / 'room3d/qa/ROOM5070_SOURCE_LIGHTING_20261024.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print('ROOM5070: 29 source-surface samples exported privately')


if __name__ == '__main__':
    main()
