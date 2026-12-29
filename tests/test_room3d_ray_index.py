"""CPU-only equivalence to the orbit tool's exhaustive ray predicates."""
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import room3d_orbit as orbit
from room3d_ray_index import RayIndex


class LinearIndex:
    def __init__(self, triangles, labels=None):
        self.triangles, self.labels = triangles, labels

    def first_hit(self, origin, direction, limit, exclude=None):
        ids = np.arange(len(self.triangles))
        if exclude is not None and self.labels is not None:
            ids = ids[self.labels != exclude]
        distance, index = orbit.first_hit(origin, direction, self.triangles[ids], limit)
        return distance, int(ids[index]) if index >= 0 else -1


class LinearRoom(orbit.Room):
    def __init__(self, scene):
        super().__init__(scene)
        self._solid_index = LinearIndex(self.solid)
        self._floor_index = LinearIndex(self.floors)
        self._shell_index = LinearIndex(self.shell, self.shell_labels)


def plane(z):
    return [[-10., -10., z], [10., -10., z], [0., 10., z]]


def box(lo, hi):
    x,y,z = lo; X,Y,Z = hi
    v = np.array([[x,y,z],[X,y,z],[X,Y,z],[x,Y,z],
                  [x,y,Z],[X,y,Z],[X,Y,Z],[x,Y,Z]], float)
    faces = [[0,3,2,1],[4,5,6,7],[0,4,7,3],
             [1,2,6,5],[0,1,5,4],[3,7,6,2]]
    return np.array([v[[a,b,c]] for a,b,c,d in faces] +
                    [v[[a,c,d]] for a,b,c,d in faces])


class RayIndexTests(unittest.TestCase):
    def same(self, triangles, origin, direction, limit=40000., leaf_size=16):
        triangles = np.asarray(triangles, float).reshape(-1,3,3)
        expected = orbit.first_hit(np.asarray(origin,float),np.asarray(direction,float),triangles,limit)
        actual = RayIndex(triangles, leaf_size).first_hit(origin,direction,limit)
        self.assertEqual(actual[1], expected[1])
        self.assertEqual(actual[0], expected[0])
        return actual

    def test_empty_degenerate_parallel_and_zero_direction(self):
        for tri in [[], [np.zeros((3,3))], [plane(10)]]:
            self.same(tri,[0,0,0],[0,0,0])
            self.same(tri,[0,0,0],[1,0,0])
        self.same([plane(10)],[0,0,0],[0,0,1])

    def test_strict_near_and_limit_cutoffs(self):
        for z in [1.,np.nextafter(1.,2.),20.,100.]:
            for limit in [1.,20.,100.,np.nextafter(z,np.inf),np.inf]:
                self.same([plane(z)],[0,0,0],[0,0,1],limit)

    def test_first_input_wins_equal_hits_across_leaves(self):
        triangles = np.array([plane(20),plane(40),plane(20),plane(60),plane(20)])
        hit = self.same(triangles,[0,0,0],[0,0,1],leaf_size=1)
        self.assertEqual(hit,(20.,0))

    def test_excluded_labels_do_not_change_original_index_or_tie_order(self):
        tri=np.array([plane(20),plane(20),plane(40),plane(20)])
        labels=np.array([7,8,7,8]);index=RayIndex(tri,1,labels)
        for exclude in [None,7,8,99]:
            expected=LinearIndex(tri,labels).first_hit([0,0,0],[0,0,1],100,exclude)
            self.assertEqual(index.first_hit([0,0,0],[0,0,1],100,exclude),expected)
        self.assertEqual(index.first_hit([0,0,0],[0,0,1],100,7),(20.,1))

    def test_edges_vertices_axes_and_large_translations(self):
        tri=np.array([plane(20),plane(30)])
        for shift in [np.zeros(3),np.array([30000.,-18000.,24000.])]:
            for point in [[0,0,0],[-10,-10,0],[10,-10,0],[0,10,0],[0,-10,0]]:
                self.same(tri+shift,np.array(point)+shift,[0,0,1],leaf_size=1)
        self.same(tri,[0,0,100],[0,0,-1],leaf_size=1)

    def test_nonfinite_triangles_do_not_hide_valid_geometry(self):
        tri=np.array([plane(5),plane(20)]);tri[0,0,0]=np.nan
        with np.errstate(invalid='ignore'):
            self.assertEqual(self.same(tri,[0,0,0],[0,0,1]),(20.,1))
        self.same([plane(20)],[np.nan,0,0],[0,0,1])

    def test_random_queries_match_exhaustive_hits(self):
        rng=np.random.default_rng(430384)
        tri=rng.uniform(-30000,30000,(513,3,3));index=RayIndex(tri)
        for k in range(300):
            origin=rng.uniform(-40000,40000,3);direction=rng.normal(size=3);direction/=np.linalg.norm(direction)
            if k%3==0:direction=np.eye(3)[(k//3)%3]*(1 if k%2 else -1)
            limit=float(rng.uniform(2,80000))
            expected=orbit.first_hit(origin,direction,tri,limit);actual=index.first_hit(origin,direction,limit)
            self.assertEqual(actual[1],expected[1],k)
            self.assertEqual(actual[0],expected[0],k)

    def test_invalid_index_arguments_fail_early(self):
        for size in [0,-1,1.5]:
            with self.assertRaises(ValueError):RayIndex([plane(20)],size)
        with self.assertRaises(ValueError):RayIndex(np.zeros((3,3)))
        with self.assertRaises(ValueError):RayIndex([plane(20)],labels=[])

    def test_room_decisions_and_every_pose_match_linear_queries(self):
        shell=box([-6000,-5000,-6000],[6000,0,6000])[:,[0,2,1]]
        furniture=box([-400,-1600,-400],[400,0,400])
        void=box([-9000,-6000,-9000],[9000,1000,9000])
        tri=np.concatenate([shell,furniture,void])
        labels=np.repeat([0,1,2],12)
        mesh=SimpleNamespace(positions=tri,label=labels,shell=labels!=1,
                             labels=[('shell','wall'),('furniture','box'),('void','void')])
        scene=SimpleNamespace(mesh=mesh);slow=LinearRoom(scene);fast=orbit.Room(scene)
        for point in [[0,-1000,0],[2000,-1500,0],[7000,-1000,0],[0,1000,0],[0,-6000,0]]:
            self.assertEqual(fast.inside_solid(point),slow.inside_solid(point))
            self.assertEqual(fast.floor_below(point),slow.floor_below(point))
        for _,(_,mask) in orbit.objects(scene).items():
            own=orbit.own_index(scene,mask);a=orbit.object_poses(slow,mask,own);b=orbit.object_poses(fast,mask,own)
            self.assertEqual([x[0]for x in a],[x[0]for x in b])
            for x,y in zip(a,b):
                np.testing.assert_array_equal(x[1],y[1]);np.testing.assert_array_equal(x[2],y[2])


if __name__=='__main__':unittest.main()
