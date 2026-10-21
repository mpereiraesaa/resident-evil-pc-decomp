"""Window area light samples follow apertures and conserve fixture energy."""
import copy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from room3d_mansion_lighting import calibrate, encode_resolved, rectangle_samples, window_rectangle


class WindowEmitterTests(unittest.TestCase):
    def profile(self):
        return dict(ambient=[.05,.06,.04],exposure=1.5,fog=[0,.04,.05,.03,0],
                    effects=[0,0],fixture_intensity=2,fixture_min_reach=6000,
                    fixture_reach_scale=1,fixture_flicker=0,fixture_radius=80)

    def source(self):
        return dict(ref='window.0',kind='window',at=[400,-2200,5100],
                    inward=[1,0,0],color=[.7,.8,.6],strength=1.9,reach=18500,
                    emitter_rectangle=window_rectangle(dict(kind='rect',half=800,height=2400,recess=260),
                                                       [0,-2200,5100],[1,0,0]))

    def test_samples_fill_actual_recessed_glass_plane_on_every_wall(self):
        entry=dict(kind='rect',half=800,height=2400,recess=260)
        for inward in ([1,0,0],[-1,0,0],[0,0,1],[0,0,-1]):
            for dy in (0,6800):
                with self.subTest(inward=inward,dy=dy):
                    origin=np.array([5000,-2200+dy,8000])
                    rect=window_rectangle(entry,origin,inward)
                    points=np.array(rectangle_samples(rect))
                    # Recessed glass is 220 behind the wall; the emitter is
                    # eight towards the room, not 400 in front of its reveal.
                    np.testing.assert_allclose(points.mean(0),origin-np.array(inward)*212)
                    relative=points-np.array(rect['centre'])
                    np.testing.assert_allclose(relative@np.array(inward),0)
                    self.assertEqual(set(relative@np.array(rect['across'])),{-600.,-200.,200.,600.})
                    self.assertEqual(set(relative[:,1]),{-900.,-300.,300.,900.})

    def test_energy_offset_and_parent_settings_are_preserved(self):
        source=self.source();old=copy.deepcopy(source);profile=self.profile()
        point=calibrate(profile,[source])[0]
        profile['kind']={'window':dict(emitters='rectangle',samples=16)}
        profile['override']={'window.0':dict(offset=[10,20,30])}
        nodes=calibrate(profile,[source])
        self.assertEqual(source,old)
        self.assertAlmostEqual(sum(n['intensity'] for n in nodes),point['intensity'])
        for node,position in zip(nodes,rectangle_samples(source['emitter_rectangle'])):
            self.assertEqual(node['fixture_ref'],'window.0')
            self.assertEqual(node['at'],[x+y for x,y in zip(position,[10,20,30])])
            for key in ('color','range','direction','cone','flicker','phase','radius'):
                self.assertEqual(node[key],point[key])

    def test_point_rigs_remain_byte_identical_with_unused_aperture_metadata(self):
        source=self.source();legacy=copy.deepcopy(source);legacy.pop('emitter_rectangle')
        profile=self.profile()
        self.assertEqual(encode_resolved(profile,calibrate(profile,[source])),
                         encode_resolved(profile,calibrate(profile,[legacy])))

    def test_flush_plane_and_unsupported_arch_are_explicit(self):
        rect=window_rectangle(dict(kind='rect'),[100,-1200,200],[0,0,1])
        self.assertEqual(rect['centre'],[100,-1200,238])
        self.assertIsNone(window_rectangle(dict(kind='arch'),[0,0,0],[1,0,0]))
        profile=self.profile();profile['emitters']='rectangle';source=self.source();source.pop('emitter_rectangle')
        with self.assertRaisesRegex(ValueError,'no rectangular window geometry'):
            calibrate(profile,[source])

    def test_invalid_counts_frames_and_dimensions_are_rejected(self):
        rect=self.source()['emitter_rectangle']
        for count in (0,2,15,65,16.0):
            with self.subTest(count=count),self.assertRaises(ValueError):rectangle_samples(rect,count)
        for key,value in [('centre',[float('nan'),0,0]),('across',[0,0,0]),
                          ('up',[0,0,-1]),('half_width',0),('half_height',-1)]:
            changed=dict(rect,**{key:value})
            with self.subTest(key=key),self.assertRaises(ValueError):rectangle_samples(changed)
        for key,value in [('half',0),('height',-1),('recess',-3)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                window_rectangle(dict(kind='rect',**{key:value}),[0,0,0],[1,0,0])
