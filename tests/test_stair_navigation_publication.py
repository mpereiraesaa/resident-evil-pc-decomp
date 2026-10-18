"""Connected navigation publication must match final source/destination meshes."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import build_stair_navigation_mod as nav
from adapt_stair_navigation import fingerprint


class NavigationPublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.assets=self.root/'USA';self.meshes=self.root/'mods';self.hints=self.root/'hints'
        self.hints.mkdir()
        self.doors={}
        for room,destination,slot in [('106','203',4),('203','106',0)]:
            (self.hints/f'room{room}0.stairs').write_text(
                f'RE1STAIRS 1\nramp 4000 0 5000 6000 0 5000 200\nportal {slot} 5500 0 5000 300\n')
            for character in range(2):
                name=f'room{room}{character}'
                rdt=self.assets/f'Stage{room[0]}'/(name.upper()+'.RDT')
                rdt.parent.mkdir(parents=True,exist_ok=True);rdt.write_bytes(b'fixture')
                mesh=self.meshes/f'Stage{room[0]}'/(name+'.obj')
                mesh.parent.mkdir(parents=True,exist_ok=True)
                mesh.write_text('g floor\nv 0 0 0\nv 10000 0 0\nv 10000 0 10000\nv 0 0 10000\nf 1 2 3 4\n')
                self.doors[name]=[dict(kind='door',slot=slot,destinationStage=int(destination[0]),
                    destinationRoom=int(destination[1:],16),arrival=[5000,0,5000,0])]
        mock=patch.object(nav,'inventory',side_effect=lambda p:self.doors[p.stem.lower()])
        mock.start();self.addCleanup(mock.stop)

    def test_selecting_source_includes_destination_and_both_characters(self):
        result=nav.refresh(self.assets,self.meshes,['106'],self.hints)
        self.assertEqual(len(result['profiles']),4)
        for record in result['profiles']:
            mesh=nav.mesh_path(self.meshes,record['room'])
            text=(self.meshes/record['file']).read_text()
            self.assertTrue(text.startswith('RE1STAIRS 3\n'))
            self.assertIn(f'mesh_fnv1a32 {fingerprint(mesh.read_bytes()):08x}',text)
            dep=record['destination_meshes'][0]
            destination=f"room{dep['stage']}{dep['room']:02x}{dep['variant']}"
            self.assertEqual(dep['mesh_fnv1a32'],f'{fingerprint(nav.mesh_path(self.meshes,destination).read_bytes()):08x}')
        # Changing the destination refreshes navigation at both ends.
        mesh=nav.mesh_path(self.meshes,'room2030');mesh.write_text(mesh.read_text()+'# new export\n')
        nav.refresh(self.assets,self.meshes,['203'],self.hints)
        self.assertIn(f'destination 4 2 03 0 {fingerprint(mesh.read_bytes()):08x}',
                      (self.meshes/'Stage1/room1060.stairs').read_text())

    def test_missing_destination_never_publishes_partial_set(self):
        nav.mesh_path(self.meshes,'room2031').unlink()
        with self.assertRaisesRegex(ValueError,'Missing exact runtime mesh'):
            nav.refresh(self.assets,self.meshes,['106'],self.hints)
        self.assertEqual(list(self.meshes.rglob('*.stairs')),[])

    def test_invalid_geometry_preserves_previous_profiles(self):
        nav.refresh(self.assets,self.meshes,['106'],self.hints)
        before={p:p.read_bytes() for p in self.meshes.rglob('*.stairs')}
        nav.mesh_path(self.meshes,'room2030').write_text('g floor\n')
        with self.assertRaisesRegex(ValueError,'room2030: No floor support'):
            nav.refresh(self.assets,self.meshes,['106'],self.hints)
        self.assertEqual(before,{p:p.read_bytes() for p in before})
        self.assertEqual(list(self.meshes.glob('.stairs-*')),[])

    def test_mesh_changed_after_export_cannot_publish(self):
        output=self.root/'navigation'
        report=nav.build(self.assets,self.meshes,self.hints,output,['106'])
        mesh=nav.mesh_path(self.meshes,'room2030')
        mesh.write_text(mesh.read_text()+'# concurrent room export\n')
        with self.assertRaisesRegex(ValueError,'mesh changed during navigation export'):
            nav.publish(output,self.meshes,report)
        self.assertEqual(list(self.meshes.rglob('*.stairs')),[])

    def shared_model(self):
        for room,y,slot,dy in [('106',0,4,6800),('203',6800,0,-6800)]:
            (self.hints/f'room{room}0.stairs').write_text(
                f'RE1STAIRS 1\nramp 4000 {y} 5000 6000 {y} 5000 200\nportal {slot} 5500 {y} 5000 300\nseam {slot} {dy}\n')
            for character in range(2):
                nav.mesh_path(self.meshes,f'room{room}{character}').write_text(
                    f'g floor\nv 0 {y} 0\nv 10000 {y} 0\nv 10000 {y} 10000\nv 0 {y} 10000\nf 1 2 3 4\n')

    def test_same_model_seam_binds_both_revisions_and_preserves_translation(self):
        self.shared_model()
        result=nav.refresh(self.assets,self.meshes,['106'],self.hints)
        self.assertEqual(len(result['profiles']),4)
        for record in result['profiles']:
            text=(self.meshes/record['file']).read_text()
            self.assertTrue(text.startswith('RE1STAIRS 4\n'))
            slot,dy=(4,6800)if record['room'][4:7]=='106'else(0,-6800)
            self.assertIn(f'seam {slot} {dy}\n',text)
            self.assertIn(f'destination {slot} ',text)
            self.assertNotIn('arrival ',text)

    def test_same_floor_with_different_prop_rejects_seam_without_partial_publication(self):
        self.shared_model()
        nav.refresh(self.assets,self.meshes,['106'],self.hints)
        before={p:p.read_bytes()for p in self.meshes.rglob('*.stairs')}
        # Floor support alone cannot prove this is one model in two frames.
        mesh=nav.mesh_path(self.meshes,'room2031')
        mesh.write_text(mesh.read_text()+'g prop\nv 100 5000 100\nv 200 5000 100\nv 200 5000 200\nf 5 6 7\n')
        with self.assertRaisesRegex(ValueError,'complete destination model'):
            nav.refresh(self.assets,self.meshes,['106'],self.hints)
        self.assertEqual(before,{p:p.read_bytes()for p in before})


if __name__=='__main__':unittest.main()
