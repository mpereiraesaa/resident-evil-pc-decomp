"""Scoped reading emission and actual 32-bit ModernLayout; no GPU/game/install."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from room3d_reading import action_zone_lines,load_reading
SOURCE=bytes.fromhex('8435c003a4066c0701001f058604ec7700003c0f00043381')
ZONE=dict(slot=0,x=13700,z=960,width=2550,depth=1900)

class ModernZoneAuthoringTests(unittest.TestCase):
    def test_default_false_byte_parity_and_explicit_scope(self):
        self.assertEqual(action_zone_lines({}),[])
        self.assertEqual(action_zone_lines({'action_zone':[ZONE]}),['zone 0 13700 960 2550 1900\n'])
        self.assertEqual(action_zone_lines({'action_zone':[dict(ZONE,modern_only=False)]}),action_zone_lines({'action_zone':[ZONE]}))
        self.assertEqual(action_zone_lines({'action_zone':[dict(ZONE,modern_only=True)]}),['zone_modern 0 13700 960 2550 1900\n'])

    def test_bad_scope_unknown_fields_duplicates_and_bounded_count(self):
        for value in [None,0,1,'true','false',[],{}]:
            with self.subTest(value=value),self.assertRaises(ValueError):action_zone_lines({'action_zone':[dict(ZONE,modern_only=value)]})
        for value in [dict(ZONE,lock=2),dict(ZONE,width=True),dict(ZONE,slot=24),dict(ZONE,x=32767)]:
            with self.subTest(value=value),self.assertRaises(ValueError):action_zone_lines({'action_zone':[value]})
        with self.assertRaises(ValueError):action_zone_lines({'action_zone':[ZONE,dict(ZONE,modern_only=True)]})
        self.assertEqual(len(action_zone_lines({'action_zone':[dict(ZONE,slot=i,modern_only=True)for i in range(8)]})),8)
        with self.assertRaises(ValueError):action_zone_lines({'action_zone':[dict(ZONE,slot=i,modern_only=True)for i in range(9)]})

    def test_scope_is_not_inherited_by_other_room(self):
        with tempfile.TemporaryDirectory()as folder:
            folder=Path(folder);base=folder/'BASE.toml';child=folder/'CHILD.toml'
            base.write_text('room="BASE"\nseed=1\n[[action_zone]]\nslot=0\nx=13700\nz=960\nwidth=2550\ndepth=1900\nmodern_only=true\n')
            child.write_text('room="CHILD"\nbase={reading="BASE",y=0}\n')
            self.assertTrue(load_reading(base)['action_zone'][0]['modern_only'])
            self.assertNotIn('action_zone',load_reading(child))

    def test_emitted_scope_changes_only_layout_not_geometry(self):
        source=ROOT/'assets/USA/Stage4/ROOM4020.RDT'
        if not source.is_file():self.skipTest('private original RDT required for export parity')
        from room3d_reading import build_reading
        with tempfile.TemporaryDirectory()as folder:
            folder=Path(folder);reading=folder/'ROOMTEST.toml'
            text='room="ROOMTEST"\nseed=1\n[[action_zone]]\nslot=0\nx=13700\nz=960\nwidth=2550\ndepth=1900\nmodern_only=SCOPE\n[shell]\nfloor=0\nceiling=-4200\n[[zone]]\nbox=[1764,2250,7074,8136]\n'
            for value in ['false','true']:
                reading.write_text(text.replace('SCOPE',value));build_reading(reading,source,folder/value)
            before,after=folder/'false',folder/'true'
            self.assertEqual({p.name for p in before.iterdir()},{p.name for p in after.iterdir()})
            for old in before.iterdir():
                if old.suffix!='.layout':self.assertEqual(old.read_bytes(),(after/old.name).read_bytes(),old.name)
            self.assertEqual((before/'roomtest.layout').read_text(),'RE1LAYOUT 1\nzone 0 13700 960 2550 1900\n')
            self.assertEqual((after/'roomtest.layout').read_text(),'RE1LAYOUT 1\nzone_modern 0 13700 960 2550 1900\n')

    @unittest.skipUnless(sys.platform=='linux'and shutil.which('g++'),'32-bit original legacy harness')
    def test_existing_legacy_runtime_fixture(self):
        (ROOT/'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory()as folder:
            exe=Path(folder)/'legacy-zone-test'
            subprocess.run(['g++','-m32','-std=c++17','-O2','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-Wno-attributes',str(ROOT/'tests/modern_layout_zone_test.cpp'),'-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True,cwd=ROOT,timeout=30)

    @unittest.skipUnless(sys.platform=='linux'and shutil.which('g++'),'32-bit portable runtime harness')
    def test_real_reader_scope_records_and_original_variant_returns(self):
        with tempfile.TemporaryDirectory()as folder:
            folder=Path(folder);exe=folder/'modern-zone-test'
            subprocess.run(['g++','-m32','-std=c++17','-O2','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-Wno-attributes',str(ROOT/'tests/modern_layout_modern_zone_test.cpp'),'-o',str(exe)],check=True)
            from mine_room_scd import CMDS
            for stage in [1,6]:
                for variant in [0,1]:
                    path=ROOT/f'assets/USA/Stage{stage}/ROOM{stage}0F{variant}.RDT';record=SOURCE
                    if path.is_file():
                        data=path.read_bytes();p=struct.unpack_from('<I',data,0x60)[0];doors=[]
                        while(size:=struct.unpack_from('<H',data,p)[0]):
                            q=p+2
                            while q<p+size:
                                opcode=data[q];width=CMDS[opcode][1];self.assertIsNotNone(width)
                                if opcode==0x0c and data[q+1]==0:doors.append(data[q+2:q+26])
                                q+=width+1
                            p+=size
                        self.assertEqual(doors,[SOURCE]);record=doors[0]
                    (folder/f'ROOM{stage}0F{variant}.bin').write_bytes(record)
                    (folder/f'room{stage}0F{variant}.layout').write_text('RE1LAYOUT 1\n'+''.join(action_zone_lines({'action_zone':[dict(ZONE,modern_only=True)]})))
            subprocess.run([str(exe),str(folder)],check=True,timeout=30)
