import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import room3d_complaints as complaints


class ComplaintTest(unittest.TestCase):
    def setUp(self):
        self.fixture = {'image': 'fixture.jpg', 'status': 'open', 'pose': {
            'room': 'ROOM1060', 'player': [17000, 5000], 'target': [17000, -3000, 2000],
            'distance': 2400, 'pitch': -0.1}}

    def test_pose_validation_does_not_mutate_status_or_pose(self):
        before = copy.deepcopy(self.fixture)
        complaints.fixture_pose(self.fixture)
        self.assertEqual(self.fixture, before)

    def test_missing_and_invalid_poses_fail(self):
        for pose in ([], {}, {**self.fixture['pose'], 'pitch': float('nan')},
                     {**self.fixture['pose'], 'player': [40000, 0]},
                     {**self.fixture['pose'], 'player': [1.1, 0]},
                     {**self.fixture['pose'], 'distance': 0},
                     {**self.fixture['pose'], 'eye': [1, float('nan'), 3]},
                     {**self.fixture['pose'], 'pitch': True}):
            with self.assertRaises(ValueError): complaints.fixture_pose({**self.fixture, 'pose': pose})

    def test_only_pose_assignments_change(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'poses.toml'
            text = '# Keep this comment\n[[fixture]]\nimage = "fixture.jpg"\nroom = "unknown"\nstatus = "open"\npose = []\n'
            path.write_text(text)
            complaints.update_pose_fields(path, {'fixture.jpg': self.fixture['pose']})
            result = path.read_text()
            self.assertEqual([line for line in result.splitlines() if not line.startswith('pose =')],
                             [line for line in text.splitlines() if not line.startswith('pose =')])
            import tomllib
            self.assertEqual(tomllib.loads(result)['fixture'][0]['pose'], self.fixture['pose'])

    def test_route_anchor_does_not_create_additional_photo_stops(self):
        import numpy as np
        import qa_plan
        floor=np.array([[[-6000,0,-6000],[6000,0,-6000],[6000,0,6000]],
                        [[-6000,0,-6000],[6000,0,6000],[-6000,0,6000]]],float)
        grid=complaints.fixture_grid(floor, [])
        looks=[{**self.fixture['pose'], 'player': p} for p in ([0,0],[4000,0],[4000,4000])]
        route=complaints.fixture_route(grid, looks)
        self.assertEqual([k for x,z,k in route if k >= 0], [0,1,2])
        self.assertTrue(any(k == -1 and x == 0 and z == 0 for x,z,k in route))
        self.assertEqual(sum(line.startswith('look ') for line in qa_plan.look_lines(looks,route)),3)

    def test_offline_entry_point_adds_native_ingame_column(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); fixtures=root/'fixtures';fixtures.mkdir();out=root/'out';out.mkdir()
            source=fixtures/'fixture.jpg';Image.new('RGB',(390,960),(10,20,30)).save(source)
            (fixtures/'poses.toml').write_text('[[fixture]]\nimage = "fixture.jpg"\nstatus = "open"\n'
                'pose = { room = "ROOM1060", player = [0,0], target = [0,0,1], eye = [0,-2700,0] }\n')
            Image.new('RGB',(854,480),(50,60,70)).save(out/'fixture-ingame.png')
            with patch.object(complaints,'load_scene'), patch.object(complaints,'Renderer') as renderer:
                renderer.return_value.render.return_value=np.full((480,854,3),100,dtype='uint8')
                report=complaints.render_fixtures(fixtures,root/'built',out,'ROOM1060')
            self.assertEqual(len(report),1);self.assertEqual(report[0]['status'],'open')
            with Image.open(report[0]['sheet']) as image, Image.open(source) as reference:
                self.assertEqual(image.size,(2098,984))
                self.assertEqual(image.getpixel((0,983)),reference.getpixel((0,959)))
                self.assertEqual(image.getpixel((390,24)),(100,100,100))
                self.assertEqual(image.getpixel((1244,24)),(50,60,70))

    def test_sheets_keep_original_dimensions_and_pixels(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); paths=[]
            for i, size in enumerate(((390,960), (854,480), (854,480))):
                path=root/f'{i}.png';Image.new('RGB',size,(i*50,20,30)).save(path);paths.append(path)
            out=root/'sheet.png'; complaints.comparison_sheet(paths,['before','offline','game'],out)
            with Image.open(out) as image:
                self.assertEqual(image.size,(2098,984))
                self.assertEqual(image.getpixel((390,24)),(50,20,30))
                self.assertEqual(image.getpixel((1244,24)),(100,20,30))
                self.assertEqual(image.getpixel((0,983)),(0,20,30))


if __name__ == '__main__': unittest.main()
