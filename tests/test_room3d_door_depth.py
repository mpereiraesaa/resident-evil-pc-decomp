"""Grazing door pictures can be measured at the actual recessed leaf plane."""
import tempfile
import unittest
from pathlib import Path
from tests.test_room3d_quality_tools import build, Builder, load_reading


class DoorDepthTests(unittest.TestCase):
    def door(self, side, depth=None):
        extra = f'[[door]]\nwall="{side}"\nline=5000\nspan=[3000,4200]\ntop=-3000\n'
        if depth is not None:
            extra += f'art_depth={depth}\n'
        return build(extra, top='door_art=true\n')[0]

    def test_default_frame_is_unchanged_for_every_wall(self):
        for side, expected in [('south',(4200,0,5140)),('north',(3000,0,4860)),
                               ('west',(5140,0,3000)),('east',(4860,0,4200))]:
            with self.subTest(side=side):
                self.assertEqual(self.door(side).door_leaves[0]['origin'], expected)

    def test_negative_depth_samples_recessed_plane_with_same_uv_direction(self):
        for side, expected in [('south',(4200,0,4840)),('north',(3000,0,5160)),
                               ('west',(4840,0,3000)),('east',(5160,0,4200))]:
            with self.subTest(side=side):
                old = self.door(side).door_leaves[0]
                leaf = self.door(side,-160).door_leaves[0]
                self.assertEqual(leaf['origin'], expected)
                for key in ['eu','ev','lu','lv']:
                    self.assertEqual(leaf[key],old[key])

    def test_depth_is_a_distance_when_inheriting_a_storey(self):
        b = self.door('south',-160)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'ROOM4020.toml').write_text('room="ROOM4020"\ndoor_art=true\n[shell]\nfloor=0\nceiling=-4200\nauto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n[[door]]\nwall="south"\nline=5000\nspan=[3000,4200]\ntop=-3000\nart_depth=-160\n')
            (root/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            upper=Builder(load_reading(root/'ROOM4021.toml'),b.rdt_path);upper.build()
        old,new = b.door_leaves[0],upper.door_leaves[0]
        self.assertEqual(new['origin'],(old['origin'][0],old['origin'][1]+6800,old['origin'][2]))
        self.assertEqual(new['art_dy'],old['art_dy']+6800)
        self.assertEqual(new['lv'],old['lv'])

    def test_invalid_depth_fails_with_actionable_error(self):
        for depth in ['true','"-160"','nan','inf','[1,2]']:
            with self.subTest(depth=depth),self.assertRaisesRegex(ValueError,'art_depth must be a finite number'):
                self.door('south',depth)


if __name__ == '__main__':
    unittest.main()
