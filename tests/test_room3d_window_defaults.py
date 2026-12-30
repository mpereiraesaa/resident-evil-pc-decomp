"""Every room retains its legacy window/export inputs when the opt-in is absent.

The reference freezes just the pre-hook window methods; all current shell,
object, lighting and paint code is shared. No images are generated or changed.
"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_reading import Builder, load_reading
ASSET_ROOT = next((p for p in (ROOT, *ROOT.parents)
                   if (p / 'assets/USA/Stage1/ROOM1060.RDT').is_file()), None)
reference = ROOT / 'tests/fixtures/room3d_legacy_windows.py'
spec = importlib.util.spec_from_file_location('legacy_window_reference', reference)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)

class LegacyBuilder(Builder):
    _openings = legacy.legacy_openings
    windows = legacy.legacy_windows


def fingerprints(builder):
    mesh = builder.build()
    geometry = hashlib.sha256(('\n'.join(mesh.lines)+'\n').encode()).hexdigest()
    payload = dict(materials=builder.palette.spec, leaves=builder.door_leaves,
                   headroom=mesh.raw_light, phase=mesh.phase,
                   cameras=builder.hides_text())
    data = json.dumps(payload, sort_keys=True, separators=(',', ':'),
                      default=lambda v: v.tolist() if hasattr(v, 'tolist') else str(v))
    return dict(geometry=geometry, paint_inputs=hashlib.sha256(data.encode()).hexdigest(),
                triangles=mesh.triangles, vertices=mesh.vertex_count)


# Every room is built twice, eleven minutes in a row: each group of rooms is a
# test of its own, so tests/run_parallel.py can share them out.
GROUPS = 16


def all_readings():
    return sorted((ROOT / 'room3d/readings').glob('ROOM*.toml'))


class WindowDefaultCompatibilityTests(unittest.TestCase):
    parallel_tests = True            # for tests/run_parallel.py

    def test_the_groups_hold_every_room_once(self):
        readings = all_readings()
        self.assertGreaterEqual(len(readings), 160)
        self.assertEqual(sorted(p for g in range(GROUPS) for p in readings[g::GROUPS]), readings)
        self.assertEqual(sum(name.startswith('test_legacy_outputs_group_') for name in dir(self)), GROUPS)

    def keeps_legacy_outputs(self, group):
        """These readings keep their legacy outputs without the opt-in."""
        readings = all_readings()[group::GROUPS]
        rows = []
        for path in readings:
            with self.subTest(room=path.stem):
                reading = load_reading(path)
                # The hall now explicitly opts in. Disable that enum only in
                # this in-memory default-path check; no reading file is edited.
                disabled = 0
                for window in reading.get('window', []):
                    if window.get('kind') == 'recessed_arch':
                        window['kind'] = 'arch'
                        disabled += 1
                    if window.pop('sill_board', True) is False:   # ROOM1170's bare hatch
                        disabled += 1
                rdt = ASSET_ROOT / 'assets/USA' / ('Stage'+path.stem[4]) / (path.stem+'.RDT')
                self.assertTrue(rdt.is_file(), str(rdt))
                random.seed(1060); np.random.seed(1060)
                expected = fingerprints(LegacyBuilder(copy.deepcopy(reading), rdt))
                random.seed(1060); np.random.seed(1060)
                actual = fingerprints(Builder(copy.deepcopy(reading), rdt))
                self.assertEqual(expected, actual)
                rows.append(dict(room=path.stem, opt_in_disabled=disabled,
                                 reading_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                 rdt_sha256=hashlib.sha256(rdt.read_bytes()).hexdigest(), **actual))
        self.assertEqual(len(rows), len(readings))
        if os.environ.get('RE1_WINDOW_DEFAULT_REPORT'):
            report = dict(scope='All raw OBJ bytes and deterministic MTL/paint/headroom/camera inputs match frozen legacy window methods with the new enum disabled. Images not regenerated; output byte identity follows unchanged inputs and unchanged export code. This is not a game/whole-room gate.',
                          rooms=len(rows), reference_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(), rows=rows)
            report_path = Path(os.environ['RE1_WINDOW_DEFAULT_REPORT'])      # one file per group
            report_path.with_name(f'{report_path.stem}-{group:02d}{report_path.suffix}').write_text(json.dumps(report, indent=2)+'\n')


def group_test(group):
    @unittest.skipUnless(ASSET_ROOT, 'requires original USA game assets')
    def test(self):
        self.keeps_legacy_outputs(group)
    return test


for number in range(GROUPS):
    setattr(WindowDefaultCompatibilityTests, f'test_legacy_outputs_group_{number:02d}', group_test(number))
