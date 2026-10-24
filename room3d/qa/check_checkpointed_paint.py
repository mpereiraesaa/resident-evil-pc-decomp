"""Actual two-object paint audit interruption/replay control, software only.

Does not change source tools, acceptance states, fixtures or installed files.
The production runner audits every object; this control tests replay semantics.
"""
from pathlib import Path
import copy
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
REPO = next(p for p in ROOT.parents if (p / 'assets/USA/Stage1').is_dir())
sys.path.insert(0, str(ROOT / 'tools'))
from run_checkpointed_room_gate import instrument, software_context

software_context()
AUTHORING = REPO / 'build/room3d-publication/43-greenhouse'
sys.path.insert(0, str(AUTHORING / 'tools'))
import room3d_paint_audit as paint

scene = paint.scene_for(REPO / 'build/greenhouse-sculpt-current/built/room10c0',
                        REPO / 'assets/USA/Stage1/ROOM10C0.RDT')
renderer = paint.Renderer(scene)
original_objects = paint.objects
selected = {k: v for k, v in original_objects(scene).items() if k in ('object.0', 'object.1')}
assert len(selected) == 2
paint.objects = lambda scene: selected
original_render = renderer.render
calls = [0]


def render(*args, **kwargs):
    calls[0] += 1
    return original_render(*args, **kwargs)


class Interrupted(Exception):
    pass


saved = {}


def checkpoint(results):
    saved.update(copy.deepcopy(results))
    raise Interrupted()


renderer.render = render
try:
    baseline = paint.paint_audit(scene, renderer=renderer)
    baseline_calls = calls[0]
    calls[0] = 0
    try:
        instrument(paint.paint_audit, {}, checkpoint)(scene, renderer=renderer)
    except Interrupted:
        pass
    assert len(saved) == 1
    resumed = instrument(paint.paint_audit, saved, lambda results: None)(scene, renderer=renderer)
    assert resumed == baseline, 'Resumed real audit differs from uninterrupted real audit'
    assert calls[0] == baseline_calls, 'Completed object was rerendered or work was skipped'
    print(json.dumps({'scope': 'Real canonical two-object paint replay control; not whole-room acceptance',
                      'renderer': renderer.ctx.info['GL_RENDERER'], 'objects': list(selected),
                      'render_calls': baseline_calls, 'interrupted_plus_resumed_calls': calls[0],
                      'result_identical': True, 'audit_ast_unchanged_except_lookup_and_checkpoint': True}))
finally:
    paint.objects = original_objects
    renderer.release()
