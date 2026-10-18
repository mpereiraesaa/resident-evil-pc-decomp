"""A closed door is a shell obstacle even when no source camera is behind it."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tests.test_room3d_quality_tools import build, Builder
from room3d_render import read_obj


class DoorShellTests(unittest.TestCase):
    def scene(self, side='south', group=None, behind=()):
        extra = f'[[door]]\nwall="{side}"\nspan=[3000,4200]\ntop=-3000\n'
        if group is not None:
            extra += f'group="{group}"\n'
        extra += '[[object]]\nkind="box"\nbox=[5000,5000,5400,5400]\ntop=-1000\nmaterial="wood"\n'
        if group:
            extra += f'[[hide]]\ncamera=0\ngroups=["{group}"]\n'
        with patch.object(Builder,'_cameras_behind',return_value=list(behind)):
            builder, mesh = build(extra,top='door_art=true\n')
        with tempfile.TemporaryDirectory() as tmp:
            obj=Path(tmp)/'room.obj';obj.write_text('\n'.join(mesh.lines))
            parsed=read_obj(obj)
        return builder,mesh,parsed

    def test_no_camera_behind_still_makes_every_door_face_a_shell_face(self):
        for side in ['south','north','west','east']:
            with self.subTest(side=side):
                builder,_,mesh=self.scene(side)
                index=mesh.labels.index(('door.0','door'))
                selected=mesh.label==index
                self.assertTrue(selected.any())
                self.assertTrue(mesh.shell[selected].all())
                self.assertTrue(all('door_0' in g for g,keep in zip(mesh.groups,selected)if keep))
                self.assertEqual(builder.auto_hides,[])

    def test_explicit_camera_hide_alias_keeps_its_binding_and_gets_shell_classification(self):
        builder,_,mesh=self.scene(group='closet_face',behind=(1,))
        index=mesh.labels.index(('door.0','door'));selected=mesh.label==index
        self.assertTrue(mesh.shell[selected].all())
        self.assertTrue(all({'door_0','closet_face'}<=g for g,keep in zip(mesh.groups,selected)if keep))
        self.assertIn('hide 0 closet_face',builder.hides_text().splitlines())
        self.assertEqual([g for _,g in builder.auto_hides if g.startswith('door')],[])

    def test_generated_camera_hide_and_following_prop_keep_their_own_roles(self):
        builder,_,mesh=self.scene(behind=(0,))
        self.assertIn('hide 0 door_0',builder.hides_text().splitlines())
        prop=mesh.labels.index(('object.0','box'));selected=mesh.label==prop
        self.assertTrue(selected.any())
        self.assertFalse(mesh.shell[selected].any())

    def test_explicit_matching_group_is_not_duplicated(self):
        _,mesh,_=self.scene(group='door_0')
        self.assertNotIn('g door_0 door_0',mesh.lines)
        self.assertIn('g door_0',mesh.lines)


if __name__=='__main__':unittest.main()
