"""Foliage must remain finite, closed and visible from its reverse side."""
import sys
import unittest
import tempfile
from unittest.mock import patch
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from room3d_botanical import planting, sword_plant, ivy_trail, tree, potted_sapling, _ivy_leaf


class Surface:
    def __init__(self):
        self.faces = []
        self.phase = (0., 0., 0.)
        self._vertex_precision = 0

    def poly(self, points, material):
        self.faces.append(np.asarray(points, float))

    def poly_away(self, points, material, inside):
        self.poly(points, material)


class BotanicalTests(unittest.TestCase):
    def assert_closed(self, mesh):
        edges = Counter()
        for face in mesh.faces:
            self.assertTrue(np.isfinite(face).all())
            self.assertGreaterEqual(len(face), 3)
            area = sum(np.linalg.norm(np.cross(face[j]-face[0], face[j+1]-face[0]))
                       for j in range(1, len(face)-1))
            self.assertGreater(area, 1e-6)
            points = [tuple(np.round(v, 5)) for v in face]
            for a, b in zip(points, points[1:]+points[:1]):
                self.assertNotEqual(a, b)
                edges[tuple(sorted((a,b)))] += 1
        self.assertTrue(edges)
        self.assertEqual(set(edges.values()), {2}, 'each leaf and stem must have a closed boundary')

    def test_sword_leaves_root_in_soil_without_pot(self):
        mesh = Surface()
        sword_plant(mesh, dict(at=[7000,5000], base=-620, height=2000, leaves=7), 0, lambda x:x)
        self.assert_closed(mesh)
        vertices = np.vstack(mesh.faces)
        self.assertAlmostEqual(vertices[:,1].max(), -620)
        self.assertLess(vertices[:,1].min(), -2500)
        self.assertGreater(np.ptp(vertices[:,0]), 300)
        self.assertGreater(np.ptp(vertices[:,2]), 300)

    def test_planting_fills_its_bed_with_closed_clumps_inside_the_margin(self):
        bed = dict(box=[1000, 2000, 3600, 3200], base=-450, spacing=520, margin=150, height=700, spread=300)
        with patch('room3d_botanical.sword_plant', wraps=sword_plant) as clump:
            mesh = Surface()
            planting(mesh, bed, 0, lambda x: x)
        self.assert_closed(mesh)
        # 2300 x 900 inside the margin at 520 apart: a 4 x 2 grid of clumps.
        roots = [call.args[1]['at'] for call in clump.call_args_list]
        self.assertEqual(len(roots), 8)
        for x, z in roots:
            self.assertTrue(1150 <= x <= 3450 and 2150 <= z <= 3050)
        heights = [call.args[1]['height'] for call in clump.call_args_list]
        self.assertTrue(all(700 * 0.75 <= h <= 700 * 1.25 for h in heights))
        self.assertGreater(max(heights) - min(heights), 50)
        self.assertAlmostEqual(np.vstack(mesh.faces)[:, 1].max(), -450)
        # Seeded by its box: the same bed builds the same leaves.
        again = Surface()
        planting(again, bed, 0, lambda x: x)
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(mesh.faces, again.faces)))

    def test_tree_leans_tapers_and_carries_a_closed_crown(self):
        mesh = Surface()
        tree(mesh, dict(at=[1000, 2000], base=-500, height=4000, radius=150, lean=[1, 0], tilt=20,
                        crown=[2400, 1800], leaves=120, leaf_length=150), 0, lambda x: x)
        self.assert_closed(mesh)
        v = np.vstack(mesh.faces)
        # Rooted in the soil: the tilted foot ring dips at most its radius x sin(tilt) into it.
        self.assertTrue(-500 <= v[:, 1].max() <= -500 + 150 * np.sin(np.radians(25)))   # + the trunk's slight bow
        # Leaning east by 20 degrees: the trunk's top is 4000 sin 20 east of its foot, the crown round it.
        top_x = 1000 + 4000 * np.sin(np.radians(20))
        self.assertAlmostEqual((v[:, 0].min() + v[:, 0].max()) / 2, top_x, delta=500)
        self.assertLess(v[:, 1].min(), -500 - 4000 * np.cos(np.radians(20)))
        again = Surface()
        tree(again, dict(at=[1000, 2000], base=-500, height=4000, radius=150, leaves=120), 0, lambda x: x)
        third = Surface()
        tree(third, dict(at=[1000, 2000], base=-500, height=4000, radius=150, leaves=120), 0, lambda x: x)
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(again.faces, third.faces)))

    def test_planting_rejects_an_empty_bed(self):
        for bad in (dict(box=[0, 0, 0, 100]), dict(box=[0, 0, 200, 200], margin=150), dict(box=[0, 0, 900, 900], vary=1.0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                planting(Surface(), bad, 0, lambda x: x)

    def test_every_supported_leaf_count_keeps_a_range_of_leaf_heights(self):
        for count in range(3,25):
            with self.subTest(leaves=count), patch('room3d_botanical._blade') as blade:
                sword_plant(Surface(), dict(at=[0,0],height=2000,leaves=count), 0, lambda x:x)
                heights=[-min(p[1] for p in call.args[1]) for call in blade.call_args_list]
                self.assertEqual(len(heights),count)
                self.assertGreater(max(heights)-min(heights),400)
                self.assertGreaterEqual(max(heights),1900)

    def test_ivy_wall_and_ceiling_have_closed_lobed_leaves(self):
        for points, normal in [([[0,0,0],[30,700,40],[0,1600,90]], [1,0,0]),
                               ([[0,0,0],[700,0,30],[1600,0,0]], [0,1,0])]:
            with self.subTest(normal=normal):
                mesh=Surface()
                ivy_trail(mesh, dict(points=points,normal=normal), 0, lambda x:x)
                self.assert_closed(mesh)
                self.assertGreater(len(mesh.faces), 200)

    def test_offset_ovate_vines_are_closed_and_repeatable(self):
        vine = dict(points=[[0, 0, 0], [0, 900, 40], [0, 1800, 0]],
                    normal=[1, 0, 0], offsets=[[0, 0, 0], [30, 0, 60]],
                    leaf_shape='ovate', spacing=140)
        mesh = Surface()
        ivy_trail(mesh, vine, 0, lambda x: x)
        self.assert_closed(mesh)
        again = Surface()
        ivy_trail(again, vine, 0, lambda x: x)
        self.assertEqual(len(mesh.faces), len(again.faces))
        self.assertTrue(all(np.array_equal(a, b) for a, b in zip(mesh.faces, again.faces)))

    def test_potted_sapling_has_stems_and_individual_leaves(self):
        from room3d_handmade import Mesh
        palette = {name: dict(static_light=1., tile=(2000., 2000.), sampler='linear_wrap')
                   for name in ('rust', 'wood', 'hedge')}
        mesh = Mesh('sapling', palette, lambda p, n: (1., 1., 1.))
        potted_sapling(mesh, dict(at=[23900, 28750], height=2600,
                                   spread=650, pot_radius=320, pot_height=600,
                                   pot='rust', bark='wood', material='hedge'), 0, lambda x: x)
        vertices = np.asarray([[float(v) for v in line.split()[1:4]]
                               for line in mesh.lines if line.startswith('v ')])
        self.assertTrue(np.isfinite(vertices).all())
        self.assertGreater(len(vertices), 1000)
        self.assertAlmostEqual(vertices[:, 1].max(), 0, delta=1)
        self.assertLess(vertices[:, 1].min(), -2500)

    def test_rejects_collapsed_or_invalid_authored_geometry(self):
        for values in [dict(at=[0,0],leaves=2), dict(at=[float('nan'),0]),
                       dict(at=[0,0],height=-1), dict(at=[0,0],thickness=0)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                sword_plant(Surface(), values, 0, lambda x:x)
        for values in [dict(points=[[0,0,0],[0,0,0]]),
                       dict(points=[[0,0,0],[0,900,0]],normal=[0,0,0]),
                       dict(points=[[0,0,0],[900,0,0]],normal=[1,0,0])]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                ivy_trail(Surface(), values, 0, lambda x:x)


class IvyTextureTests(unittest.TestCase):
    def mesh(self):
        from room3d_handmade import Mesh
        mesh = Mesh('leaf', {'ivy': dict(static_light=1., tile=(2000., 2000.), sampler='linear_wrap')},
                    lambda p, n: (1., 1., 1.))
        mesh._vertex_precision = 5
        return mesh

    def test_whole_leaf_uvs_follow_rotation_and_storey_translation(self):
        reference = None
        for i in range(24):
            angle = i * np.pi / 12
            direction = np.array([np.cos(angle), 0., np.sin(angle)])
            normal = np.array([0., 1., 0.]) if i % 2 else direction
            along = direction if i % 2 else np.array([0., 1., 0.])
            side = np.cross(along, normal)
            root = np.array([5600. + i * 73, -4800. + (6800 if i % 3 == 0 else 0), 5000. + i * 31])
            mesh = self.mesh()
            _ivy_leaf(mesh, root, along, side, normal, 200., 110., 'ivy', 8.)
            uv = np.array([list(map(float, line.split()[1:])) for line in mesh.lines if line.startswith('vt ')])
            with self.subTest(pose=i):
                self.assertTrue(np.isfinite(uv).all())
                self.assertGreaterEqual(uv.min(), 0.)
                self.assertLessEqual(uv.max(), 1.)
                self.assertIn((.5, 0.), map(tuple, uv))
                self.assertIn((.5, 1.), map(tuple, uv))
                if reference is not None:
                    np.testing.assert_array_equal(uv, reference)
                self.assertNotIn('leaf', mesh.materials['ivy'])
            reference = uv

    def test_existing_material_frame_is_restored(self):
        mesh = self.mesh()
        previous = ([1., 2., 3.], [1., 0., 0.], [0., 1., 0.], 23., 45.)
        mesh.materials['ivy']['leaf'] = previous
        _ivy_leaf(mesh, np.zeros(3), np.array([0., 1., 0.]), np.array([0., 0., 1.]),
                  np.array([1., 0., 0.]), 200., 110., 'ivy', 8.)
        self.assertIs(mesh.materials['ivy']['leaf'], previous)

    def test_failed_leaf_emission_restores_material_frame(self):
        for existing in (False, True):
            mesh = self.mesh()
            previous = ([1., 2., 3.], [1., 0., 0.], [0., 1., 0.], 23., 45.)
            if existing:
                mesh.materials['ivy']['leaf'] = previous
            with self.subTest(existing=existing), patch.object(mesh, 'poly_away', side_effect=RuntimeError('draw abort')):
                with self.assertRaisesRegex(RuntimeError, 'draw abort'):
                    _ivy_leaf(mesh, np.zeros(3), np.array([0., 1., 0.]), np.array([0., 0., 1.]),
                              np.array([1., 0., 0.]), 200., 110., 'ivy', 8.)
                self.assertEqual('leaf' in mesh.materials['ivy'], existing)
                if existing:
                    self.assertIs(mesh.materials['ivy']['leaf'], previous)


class BotanicalReadingTests(unittest.TestCase):
    def test_inherited_foliage_translates_without_changing_shape(self):
        from room3d_reading import Builder, load_reading
        root=Path(__file__).resolve().parents[1]
        assets=next((p/'assets/USA' for p in (root,*root.parents) if (p/'assets/USA/Stage1').is_dir()), None)
        if assets is None:
            self.skipTest('original RDT assets unavailable')
        text = '''room = "ROOMBASE"
[shell]
floor = 0
[[zone]]
box = [0,0,3000,3000]
[[object]]
kind = "plant"
style = "sword"
at = [1200,1400]
base = -300
height = 1600
[[object]]
kind = "plant"
style = "ivy"
points = [[2000,-2500,400],[2010,-1500,450],[2000,-500,400]]
normal = [1,0,0]
'''
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/'ROOMBASE.toml';base.write_text(text)
            upper=Path(d)/'ROOMUPPER.toml';upper.write_text('room="ROOMUPPER"\nbase={reading="ROOMBASE",y=6800}\n')
            meshes=[]
            for path in [base,upper]:
                b=Builder(load_reading(path), assets/'Stage1/ROOM10C0.RDT')
                b.objects()
                vertices=np.array([[float(v) for v in line.split()[1:4]] for line in b.mesh.lines if line.startswith('v ')])
                self.assertGreater(len(vertices),1000)
                meshes.append(vertices)
            np.testing.assert_allclose(meshes[1]-meshes[0], np.broadcast_to([0,6800,0],meshes[0].shape),atol=.001)

    def test_room_widening_moves_ivy_support_path(self):
        from room3d_reading import _stretch_reading
        reading=dict(stretch_x=[[1000,500]], object=[dict(kind='plant',style='ivy',points=[[200,-1200,100],[2000,-1000,200]])])
        result=_stretch_reading(reading)
        self.assertEqual(result['object'][0]['points'],[[200,-1200,100],[2500,-1000,200]])


if __name__ == '__main__':
    unittest.main()
