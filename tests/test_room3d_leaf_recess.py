"""Fit a physical leaf behind its casing without moving the casing or its art."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
from tests.test_room3d_quality_tools import build, Builder, load_reading
from room3d_audit import audit


def positions(mesh, material=None):
    vertices, selected = [], []
    current = None
    for line in mesh.lines:
        w = line.split()
        if w and w[0] == 'v':
            vertices.append(tuple(map(float, w[1:4])))
        elif w and w[0] == 'usemtl':
            current = w[1]
        elif w and w[0] == 'f' and (material is None or current == material):
            selected.extend(vertices[int(ref.split('/')[0]) - 1] for ref in w[1:])
    return np.unique(np.asarray(selected), axis=0)


class LeafRecessTests(unittest.TestCase):
    def door(self, side='south', depth=None, line=5000):
        extra = f'[[door]]\nwall="{side}"\nline={line}\nspan=[3000,4200]\ntop=-3000\n'
        if depth is not None:
            extra += f'leaf_recess={depth}\n'
        return build(extra, top='door_art=true\n')

    def test_default_geometry_and_picture_are_unchanged_on_every_wall(self):
        for side in ['south', 'north', 'west', 'east']:
            with self.subTest(side=side):
                old, a = self.door(side)
                explicit, b = self.door(side, 160)
                self.assertEqual(a.lines, b.lines)
                self.assertEqual(old.door_leaves, explicit.door_leaves)

    def test_shallow_leaf_moves_inside_the_fixed_casing_but_not_the_sample_plane(self):
        for side, axis, sign, plane in [('south',2,1,4970), ('north',2,-1,5030),
                                        ('west',0,1,4970), ('east',0,-1,5030)]:
            with self.subTest(side=side):
                old, a = self.door(side)
                new, b = self.door(side, 30)
                leaf = positions(b, 'doorart.0')
                np.testing.assert_array_equal(leaf[:,axis], np.full(len(leaf), plane))
                self.assertEqual(old.door_leaves, new.door_leaves)
                pa, pb = positions(a), positions(b)
                # The casing's 90-proud face and cap keep their actual bounds.
                np.testing.assert_array_equal(pa[sign*(pa[:,axis]-5000)>80],
                                              pb[sign*(pb[:,axis]-5000)>80])

    def test_shallow_jambs_head_and_threshold_pass_the_closed_door_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'door.obj'
            for side,line in [('south',2250),('north',8136),('west',1764),('east',7074)]:
                with self.subTest(side=side):
                    _, mesh = self.door(side,30,line)
                    path.write_text('\n'.join(mesh.lines))
                    self.assertEqual(audit(path)['door.0']['failures'], {})

    def test_recess_is_a_distance_when_inheriting_the_other_storey(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = ('room="ROOM4020"\ndoor_art=true\n[shell]\nfloor=0\n'
                      'ceiling=-4200\nauto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n'
                      '[[door]]\nwall="south"\nspan=[3000,4200]\ntop=-3000\nleaf_recess=30\n')
            (root/'ROOM4020.toml').write_text(source)
            (root/'ROOM4021.toml').write_text('room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            original, _ = self.door()
            a = Builder(load_reading(root/'ROOM4020.toml'), original.rdt_path)
            shifted = load_reading(root/'ROOM4021.toml')
            self.assertEqual(shifted['door'][0]['leaf_recess'],30)
            b = Builder(shifted, original.rdt_path)
            np.testing.assert_array_equal(positions(a.build(),'doorart.0'),
                                          positions(b.build(),'doorart.0')-[0,6800,0])

    def test_invalid_physical_recess_fails_explicitly(self):
        for depth in ['0','-1','nan','inf','true','"30"','[30]']:
            with self.subTest(depth=depth),self.assertRaisesRegex(ValueError,'leaf_recess must be a finite positive'):
                self.door(depth=depth)


if __name__ == '__main__':
    unittest.main()
