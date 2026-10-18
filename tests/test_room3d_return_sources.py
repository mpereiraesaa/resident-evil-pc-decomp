"""Return copies retain explicit HD sources and their own root identity."""
import tomllib
import unittest
from tests.test_room3d_reading import regenerate


class ReturnSourceTests(unittest.TestCase):
    SOURCE='''room = "ROOM10B0"
title = "stairs"
base = { reading = "ROOM10B0", y = 0 }
[[exemplar]]
material = "iron.lamp"
room = "ROOM2070"
camera = 6
[[exemplar]]
material = "brass"
room = "ROOM10B0"
[[door]]
art_from = { room = "ROOM1180", door = 0 }
'''
    COPY='''# Return-visit copy of ROOM10B0.toml: generated
room = "ROOM60B0"
title = "return stairs"
[[exemplar]]
room = "ROOM60B0"
'''

    def test_only_root_identity_comes_from_the_copy(self):
        text=regenerate(self.COPY,self.SOURCE);r=tomllib.loads(text)
        self.assertEqual(r['room'],'ROOM60B0');self.assertEqual(r['title'],'return stairs')
        self.assertEqual([e['room'] for e in r['exemplar']],['ROOM2070','ROOM10B0'])
        self.assertEqual(r['door'][0]['art_from']['room'],'ROOM1180')
        self.assertEqual(r['base'],dict(reading='ROOM10B0',y=0))

    def test_generation_is_idempotent_after_nested_sources(self):
        once=regenerate(self.COPY,self.SOURCE)
        self.assertEqual(regenerate(once,self.SOURCE),once)

    def test_copy_without_a_root_title_does_not_take_a_nested_title(self):
        source='room="ROOM10B0"\ntitle="source"\n[[object]]\ntitle="fixture"\nroom="ROOM2070"\n'
        copy='# Return-visit copy\nroom="ROOM60B0"\n[[object]]\ntitle="old fixture"\nroom="ROOM1180"\n'
        result=tomllib.loads(regenerate(copy,source))
        self.assertEqual(result['title'],'source')
        self.assertEqual(result['object'],[dict(title='fixture',room='ROOM2070')])


if __name__=='__main__':unittest.main()
