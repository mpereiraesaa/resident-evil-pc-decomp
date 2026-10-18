"""Export topology, relief, wall attachment and storey identity of detail kit."""
from collections import Counter
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from room3d_details import emit_picture_frame, emit_twin_globe_lamp, GILT_PROFILE
from room3d_handmade import Mesh
from room3d_orbit import first_hit


def mesh(dy=0):
    result = Mesh('detail', {'gilt': {}, 'brass': {}, 'glow': {}}, lambda p, n: (.6, .6, .6))
    result.phase = (0, -dy, 0)
    return result


def faces(m):
    vertices, result, material = [], [], None
    for line in m.lines:
        words = line.split()
        if words[0] == 'v':
            vertices.append(tuple(map(float, words[1:4])))
        elif words[0] == 'usemtl':
            material = words[1]
        elif words[0] == 'f':
            result.append((material, np.array([vertices[int(w.split('/')[0])-1] for w in words[1:]])))
    return result


def assert_closed(test, fs):
    edges, directed = Counter(), Counter()
    volume = 0
    for _, p in fs:
        p = p.astype(np.float32).astype(float)
        test.assertEqual(len(p), len(set(map(tuple, p))))
        for i in range(1, len(p)-1):
            test.assertGreater(np.linalg.norm(np.cross(p[i]-p[0], p[i+1]-p[0])), 1e-8)
            volume += np.dot(p[0], np.cross(p[i], p[i+1]))/6
        pts = list(map(tuple, p))
        for a, b in zip(pts, pts[1:]+pts[:1]):
            edges[tuple(sorted((a, b)))] += 1
            directed[a, b] += 1
    test.assertTrue(all(count == 2 for count in edges.values()), Counter(edges.values()))
    test.assertTrue(all(directed[a, b] == directed[b, a] == 1 for a, b in edges))
    test.assertGreater(volume, 0)


def picture(side='south', dy=0, **extra):
    m = mesh(dy)
    args = dict(side=side, line=2000, a=1000, b=2600, top=-3200+dy,
                bottom=-1800+dy, frame_material='gilt')
    args.update(extra)
    emit_picture_frame(m, **args)
    return m


class PictureFrameTests(unittest.TestCase):
    def test_closed_outward_and_empty_aperture_on_every_wall(self):
        for side in ['south', 'north', 'east', 'west']:
            with self.subTest(side=side):
                fs = faces(picture(side)); assert_closed(self, fs)
                tri = np.array([[p[0], p[i], p[i+1]] for _, p in fs for i in range(1, len(p)-1)])
                sign = 1 if side in ('south', 'west') else -1
                def point(u, y, d):
                    return np.array((u, y, 2000+sign*d) if side in ('south', 'north')
                                    else (2000+sign*d, y, u), float)
                direction = point(0, 0, 0)-point(0, 0, 1)
                self.assertTrue(np.isinf(first_hit(point(1800, -2500, 500), direction, tri, 1000)[0]))
                for t in [.05, .17, .30, .48, .63, .75, .92]:
                    depth = np.interp(t, *np.array(GILT_PROFILE).T)*110
                    for u, y in [(1000-t*110, -2500), (2600+t*110, -2500),
                                 (1800, -3200-t*110), (1800, -1800+t*110)]:
                        self.assertAlmostEqual(first_hit(point(u, y, 500), direction, tri, 1000)[0],
                                               500-depth, delta=.003)

    def test_full_back_and_all_four_mitered_corners_remain_closed(self):
        fs = faces(picture()); back = [p for _, p in fs if np.all(p[:, 2] == 2000)]
        self.assertTrue(back)
        self.assertAlmostEqual(sum(abs(sum(np.cross(p[i]-p[0], p[i+1]-p[0])[2]
                                            for i in range(1, len(p)-1)))/2 for p in back),
                               (1820*1620-1600*1400), delta=2)
        self.assertEqual({m for m, p in fs}, {'gilt'})

    def test_storey_translation_preserves_exact_geometry_uv_and_colour(self):
        for side in ['south', 'north', 'east', 'west']:
            a, b = picture(side), picture(side, 6800)
            self.assertEqual(len(a.lines), len(b.lines))
            for x, y in zip(a.lines, b.lines):
                if x.startswith('v '):
                    vx, vy = np.array(list(map(float, x.split()[1:]))), np.array(list(map(float, y.split()[1:])))
                    vy[1] -= 6800
                    np.testing.assert_allclose(vx, vy, atol=1e-10, rtol=0)
                else:
                    self.assertEqual(x, y)

    def test_invalid_profile_dimensions_or_rebate_leave_mesh_unwritten(self):
        for kw in [dict(profile=[]), dict(profile=[[0, 1], [.5, .2]]),
                   dict(profile=[[0, 1], [0, 1], [1, 1]]), dict(profile=[[0, 0], [1, 1]]),
                   dict(profile=[[0, 1], [1, float('nan')]]), dict(width=-1), dict(depth=0),
                   dict(canvas_depth=100), dict(a=3000), dict(side='diagonal'), dict(top=True),
                   dict(width=.000001), dict(frame_material='missing')]:
            m = mesh(); before = m.lines.copy()
            args = dict(side='south', line=2000, a=1000, b=2600, top=-3200,
                        bottom=-1800, frame_material='gilt'); args.update(kw)
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                emit_picture_frame(m, **args)
            self.assertEqual(m.lines, before)
            self.assertEqual(m._vertex_precision, 0)


class TwinGlobeTests(unittest.TestCase):
    def test_every_component_is_closed_and_outward_on_all_wall_directions(self):
        for direction in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            with self.subTest(direction=direction):
                m = mesh(); emit_twin_globe_lamp(m, (3000, -2400, 4000), direction, lambda name: name)
                fs = faces(m)
                assert_closed(self, fs)
                self.assertEqual({mat for mat, p in fs}, {'brass', 'glow'})
                for mat in ['glow', 'brass']:
                    assert_closed(self, [(s, p) for s, p in fs if s == mat])

    def test_backplate_sits_on_wall_and_two_symmetric_globes_sit_in_cups(self):
        m = mesh(); emit_twin_globe_lamp(m, (0, 0, 0), (0, 1), lambda name: name)
        fs = faces(m); all_points = np.concatenate([p for _, p in fs])
        self.assertEqual(all_points[:, 2].min(), 0)
        glow = np.concatenate([p for mat, p in fs if mat == 'glow'])
        self.assertEqual(set(np.round(glow[:, 1], 3)), set(np.round(-glow[:, 1]-456, 3)))
        self.assertEqual(set(map(tuple, glow)), set(map(tuple, glow*np.array([-1, 1, 1]))))
        self.assertAlmostEqual(glow[:, 0].min(), -380)
        self.assertAlmostEqual(glow[:, 0].max(), 380)
        self.assertAlmostEqual(glow[:, 1].max(), -118)
        # Brass collars rise above the globe's bottom pole and support it.
        brass = np.concatenate([p for mat, p in fs if mat == 'brass'])
        self.assertAlmostEqual(brass[:, 1].min(), -126)
        self.assertEqual(m._vertex_precision, 0)

    def test_storey_translation_and_uniform_scale(self):
        a, b, c = mesh(), mesh(6800), mesh()
        for m, point, scale in [(a, (0, -2400, 0), 1), (b, (0, 4400, 0), 1), (c, (0, -4800, 0), 2)]:
            emit_twin_globe_lamp(m, point, (0, 1), lambda name: name, scale=scale)
        for (ma, pa), (mb, pb), (mc, pc) in zip(faces(a), faces(b), faces(c)):
            self.assertEqual(ma, mb); self.assertEqual(ma, mc)
            np.testing.assert_allclose(pa, pb-[0, 6800, 0], atol=1e-10, rtol=0)
            np.testing.assert_allclose(pa*2, pc, atol=.0011, rtol=0)
        for x, y in zip(a.lines, b.lines):
            if not x.startswith('v '):
                self.assertEqual(x, y)

    def test_invalid_inputs_fail_without_partial_geometry(self):
        for kw in [dict(scale=0), dict(scale=-1), dict(scale=.00000001), dict(scale=float('inf')),
                   dict(out_dir=(0, 0)), dict(out_dir=(1, 1)), dict(out_dir=(0,)),
                   dict(wall_point=(0, float('nan'), 0)), dict(glass=''), dict(metal='missing')]:
            m = mesh(); before = m.lines.copy()
            args = dict(wall_point=(0, -2400, 0), out_dir=(0, 1), use=lambda name: name); args.update(kw)
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                emit_twin_globe_lamp(m, **args)
            self.assertEqual(m.lines, before)


if __name__ == '__main__':
    unittest.main()
