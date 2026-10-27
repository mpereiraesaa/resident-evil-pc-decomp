"""Resume canonical paint-audit objects without weakening the room gate.

Only complete per-object paint results are checkpointed. Audit code, inputs,
render resolution and all gate/review rules are fingerprinted or unchanged.
This standalone QA runner never edits an existing authoring tool.
"""
import argparse
import ast
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys

from run_software_room_tool import software_context


def instrument(function, previous, save):
    """Insert only a cache lookup and an after-result checkpoint callback."""
    original = ast.parse(inspect.getsource(function))
    node = original.body[0]
    loop = next(n for n in node.body if isinstance(n, ast.For))
    if ast.unparse(loop.target) != '(label, (kind, mask))':
        raise ValueError('Canonical paint-audit iteration changed; review instrumentation')
    writes = [i for i, n in enumerate(loop.body) if isinstance(n, ast.Assign)
              and len(n.targets) == 1 and ast.unparse(n.targets[0]) == 'results[label]']
    if len(writes) != 1:
        raise ValueError('Canonical paint-audit result boundary changed')
    position = writes[0] + 1
    callback = ast.parse('_qa_checkpoint_save(results)').body[0]
    lookup = ast.parse('if label in _qa_checkpoint_previous:\n results[label] = _qa_checkpoint_previous[label]\n continue').body[0]
    loop.body.insert(position, callback)
    loop.body.insert(0, lookup)
    # Prove that removing the two insertions leaves the original AST exactly.
    import copy
    verified = copy.deepcopy(original)
    verified_loop = next(n for n in verified.body[0].body if isinstance(n, ast.For))
    del verified_loop.body[position + 1]
    del verified_loop.body[0]
    if ast.dump(verified, include_attributes=False) != ast.dump(ast.parse(inspect.getsource(function)), include_attributes=False):
        raise ValueError('Unexpected audit semantic change')
    namespace = dict(function.__globals__, _qa_checkpoint_previous=previous, _qa_checkpoint_save=save)
    exec(compile(ast.fix_missing_locations(original), function.__code__.co_filename, 'exec'), namespace)
    return namespace[function.__name__]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--qa-build', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('room')
    args = parser.parse_args()
    root, qa, out = args.root.resolve(strict=True), args.qa_build.resolve(strict=True), args.out.resolve()
    room = args.room.upper()
    if len(room) != 8 or not room.startswith('ROOM') or any(c not in '0123456789ABCDEF' for c in room[4:]):
        parser.error('Expected ROOMxxxx')
    built = qa / 'built' / room.lower()
    if not built.is_dir():
        parser.error('Missing built room')
    os.chdir(root)
    sys.path.insert(0, str(root / 'tools'))
    import room3d_gate as gate
    paint = gate.room3d_paint_audit
    rdt = gate.room3d_complaints.rdt_of(room)
    inputs = [*sorted((root / 'tools').glob('*.py')), *sorted(built.rglob('*')),
              root / 'room3d/readings' / (room + '.toml'), Path(rdt), Path(__file__)]
    manifest = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs if p.is_file()}
    stats = {path: (Path(path).stat().st_size, Path(path).stat().st_mtime_ns, Path(path).stat().st_ino)
             for path in manifest}
    fingerprint = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    checkpoint = out / 'paint-checkpoint.json'
    previous = {}
    if checkpoint.exists():
        state = json.loads(checkpoint.read_text())
        if state['fingerprint'] != fingerprint:
            raise ValueError('Inputs changed: discard this stale checkpoint before a fresh audit')
        previous = state['results']
    completed = dict(previous)

    def save(results):
        for path, expected in stats.items():
            current = Path(path).stat()
            if (current.st_size, current.st_mtime_ns, current.st_ino) != expected:
                raise ValueError(f'Audit input changed during this run: {path}')
        completed.update(results)
        temporary = checkpoint.with_suffix('.tmp')
        temporary.write_text(json.dumps({'fingerprint': fingerprint, 'results': completed}, indent=1) + '\n')
        os.replace(temporary, checkpoint)
        print(f'PAINT_CHECKPOINT complete_objects={len(completed)} last={next(reversed(results))}', flush=True)

    paint.paint_audit = instrument(paint.paint_audit, previous, save)
    software_context()
    summary = gate.gate(room, qa, out, renders=False)
    if any(hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest for path, digest in manifest.items()):
        raise ValueError('Audit inputs changed; no final gate result is accepted')
    print(json.dumps(summary, indent=2), flush=True)
    raise SystemExit(0 if summary['passed'] else 1)


if __name__ == '__main__':
    main()
