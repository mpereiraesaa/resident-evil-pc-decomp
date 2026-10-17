"""Inspection coverage, plan protocol, and separation from the walk reports."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import qa_plan
import qa_playtest


class InspectionPlanTest(unittest.TestCase):
    def setUp(self):
        self.floor = np.array([[[-6000, 0, -6000], [6000, 0, -6000], [6000, 0, 6000]],
                               [[-6000, 0, -6000], [6000, 0, 6000], [-6000, 0, 6000]]], dtype=float)
        self.obj = {'name': 'column.0', 'kind': 'column',
                    'lo': np.array([-500, -3500, -500]), 'hi': np.array([500, 0, 500])}

    def generate(self, objects, collision=()):
        with patch.object(qa_plan, 'load_mesh', return_value=(self.floor, [], [])), \
             patch.object(qa_plan, 'boxes', return_value=list(collision)), \
             patch.object(qa_plan, 'inspection_objects', return_value=objects):
            return qa_plan.inspection_plan('mesh', 'rdt', 'reading', (0, -4000))

    def test_bounds_follow_inherited_reading_and_real_builder_geometry(self):
        import room3d_reading
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'ROOM1000.toml').write_text('room = "ROOM1000"\n[shell]\nfloor = 0\n[[zone]]\nbox = [0,0,10000,10000]\n'
                '[[column]]\nat = [3000,4000]\ntop = -3500\nradius = 500\n')
            path=root/'ROOM1010.toml'
            path.write_text('room = "ROOM1010"\nbase = { reading = "ROOM1000", y = 1000 }\n'
                '[[door]]\nwall = "north"\nspan = [6000,8000]\ntop = -3000\n'
                '[[painting]]\nwall = "west"\nspan = [2000,4000]\ny = [-3000,-1000]\n')
            with patch.object(room3d_reading, 'survey', return_value={'cameras': []}):
                objects=qa_plan.inspection_objects(path, root/'dummy.rdt')
            by_name={q['name']:q for q in objects}
            self.assertLess(by_name['column.0']['lo'][1], -2400)
            self.assertGreaterEqual(by_name['column.0']['hi'][1], 1000)
            np.testing.assert_array_equal(by_name['door.0']['face'][[0,2]], [7000,10000])
            np.testing.assert_array_equal(by_name['door.0']['normal'], [0,0,-1])
            self.assertIn('painting.0', by_name)
            self.assertEqual(sum(q['kind']=='wall' for q in objects), 4)

    def test_six_views_include_back(self):
        looks, route, objects = self.generate([self.obj])
        ring = [q for q in looks if q['view'] == 'ring']
        self.assertEqual(len(ring), 6)
        self.assertTrue(any(q['player'][0] < -1500 for q in ring))
        self.assertTrue(any(q['player'][0] > 1500 for q in ring))
        self.assertEqual(objects[0]['looks'], list(range(len(looks))))
        lines = qa_plan.look_lines(looks, route)
        self.assertTrue(lines[0].startswith('look '))
        self.assertTrue(all(len(line.split()) == 8 for line in lines if line.startswith('look ')))

    def test_obstructed_back_is_dropped_but_other_views_stay(self):
        looks, _, _ = self.generate([self.obj], [(-2500, -500, -1500, 500, 0, 0)])
        self.assertFalse(any(q['player'][0] < -1500 and abs(q['player'][1]) < 500 for q in looks))
        self.assertTrue(any(q['player'][0] > 1500 for q in looks))

    def test_raised_part_has_upward_below_pose(self):
        raised = {**self.obj, 'kind': 'slab', 'lo': np.array([-1500, -4000, -1500]),
                  'hi': np.array([1500, -3600, 1500])}
        looks, _, _ = self.generate([raised])
        below = [q for q in looks if q['view'] == 'below']
        self.assertEqual(len(below), 1)
        self.assertLess(below[0]['pitch'], 0)

    def test_door_face_is_700_units_from_wall(self):
        door = {**self.obj, 'kind': 'door', 'face': np.array([0, -1700, -5000]),
                'normal': np.array([0, 0, 1])}
        looks, _, _ = self.generate([door])
        face = next(q for q in looks if q['view'] == 'face')
        self.assertEqual(face['player'], [0, -4300])

    def test_close_door_targets_clear_the_original_collision_not_only_the_mesh(self):
        door = {**self.obj, 'kind': 'door', 'face': np.array([0, -1700, -5000]),
                'normal': np.array([0, 0, 1])}
        collision = [(-6000, -6000, 6000, -4700, 0, 1)]
        looks, _, _ = self.generate([door], collision)
        face = next(q for q in looks if q['view'] == 'face')
        self.assertGreater(face['player'][1], -4200)
        self.assertLessEqual(np.linalg.norm(np.array(face['player']) - [0, -4300]), 500)
        for q in looks:
            self.assertFalse(qa_plan.in_box(*q['player'], collision[0], qa_plan.INSPECTION_CLEARANCE))

    def test_unavailable_object_is_reported(self):
        obj = {**self.obj, 'lo': np.array([20000, -3500, 20000]),
               'hi': np.array([21000, 0, 21000])}
        looks, _, objects = self.generate([obj])
        self.assertEqual(looks, [])
        self.assertTrue(objects[0]['unavailable'])

    def test_legacy_lines_and_log_are_unchanged(self):
        self.assertEqual(qa_plan.plan_lines([(1.1, 2.2, 0), (3, 4, -1)]), ['wp 1 2', 'via 3 4'])
        before = '[qa] room 1 06 pass 1 wp 2 reached x=1 z=2 ticks=3\n'
        inspection = '[qa] room 1 06 pass 2 look 2 reached x=10 z=20 ticks=3\n'
        self.assertEqual(qa_playtest.parse_log(before), qa_playtest.parse_log(before+inspection))

    def test_inspect_evidence_keeps_native_pixels_and_walk_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); session = root/'session'; session.mkdir()
            out = root/'room1060'; out.mkdir()
            look = {'object': 'column.0', 'view': 'ring'}
            plan = {'stage': 1, 'room': 6, 'name': 'room1060', 'out': out,
                    'looks': [look, look], 'objects': []}
            for suffix in ('v0', 'vs0'):
                Image.new('RGB', (854, 480), (10, 20, 30)).save(session/f'qa-s1-r06-l00-{suffix}.ppm')
            walk = session/'qa-s1-r06-w00-v0.ppm'; walk.write_bytes(b'walk evidence')
            report = qa_playtest.inspect_sheets(plan, session,
                '[qa] room 1 06 pass 2 look 0 reached x=1 z=2 ticks=3\n'
                '[qa] room 1 06 look 0 eye=1.000,-2700.000,3.500 target=4.000,-5000.000,6.000')
            self.assertEqual(report['cameras'][0]['eye'], [1., -2700., 3.5])
            self.assertEqual(report['rendered'], [0]); self.assertEqual(report['missing'], [1])
            self.assertEqual(walk.read_bytes(), b'walk evidence')
            with Image.open(out/'inspect/sheets/qa-s1-r06-l00.png') as image:
                self.assertEqual(image.size, (1708, 504))
                self.assertEqual(image.getpixel((854, 24)), (10, 20, 30))
            # Repeat analysis works after raw frames have been reviewed/pruned.
            for p in (out/'inspect/frames').glob('*.ppm'): p.unlink()
            self.assertEqual(qa_playtest.inspect_sheets(plan, session, '')['rendered'], [0])


if __name__ == '__main__':
    unittest.main()
