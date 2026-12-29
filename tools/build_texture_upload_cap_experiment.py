#!/usr/bin/env python3
"""Build a private texture-upload byte-cap comparison without editing Room3D.cpp.

Only the numeric byte cap changes; the four-ms limit and one-MiB rows stay.
The translation unit is supplied to clang on stdin. Other objects are linked
from a fresh current-main Windows build. This never installs an executable.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys


def build(repo, out, cap):
    repo, out = repo.resolve(), out.resolve()
    if not out.is_relative_to(repo / 'build') or out.exists():
        raise ValueError('use a new private output directory under build/')

    def git(*args):
        return subprocess.check_output(['git', *args], cwd=repo, text=True).strip()

    if git('branch', '--show-current') != 'main' or git('status', '--porcelain'):
        raise ValueError('root main must be clean')
    head = git('rev-parse', 'HEAD')
    source = repo / 'src/game/Room3D.cpp'
    original = source.read_bytes()
    needle = b'while(bytes<8u*1024u*1024u &&'
    if original.count(needle) != 1 or cap not in (8, 32):
        raise ValueError('source contract changed; inspect it before experimenting')
    modified = original.replace(needle, f'while(bytes<{cap}u*1024u*1024u &&'.encode())
    sha = lambda data: hashlib.sha256(data).hexdigest()
    root_exe = repo / 'build/windows-cross/residentevil.exe'
    root_sha = sha(root_exe.read_bytes())
    spec = importlib.util.spec_from_file_location('windows_cross', repo / 'tools/build_windows_cross.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root_obj = module.OBJ
    target_name = source.relative_to(repo).as_posix().replace('/', '_') + '.o'
    # Reject stale objects before making a private build. Never refresh or
    # replace another build's objects as a side effect of this experiment.
    for unit in module.sources():
        obj = root_obj / (unit.relative_to(repo).as_posix().replace('/', '_') + '.o')
        includes = module.object_dependencies(unit, obj)
        deps = [unit, module.PROJECT] + includes
        if (not obj.is_file() or not includes or
                any(not p.exists() or p.stat().st_mtime > obj.stat().st_mtime for p in deps)):
            raise ValueError('build current root main first: ' + str(unit))
    module.BUILD, module.OBJ, module.EXE = out, out / 'obj', out / 'residentevil.exe'
    module.OBJ.mkdir(parents=True)
    for obj in root_obj.iterdir():
        if obj.is_file() and obj.name not in (target_name, target_name + '.d'):
            (module.OBJ / obj.name).symlink_to(obj)
    old_run = module.run
    compiled = []

    def run(command):
        if '-c' not in command:
            return old_run(command)
        at = command.index('-c')
        if command[at + 1] != str(source):
            raise ValueError('unexpected stale unit in private build: ' + command[at + 1])
        command = list(command)
        command[at + 1] = '-'
        command[at:at] = ['-iquote', str(source.parent), '-x', 'c++']
        # Preserve diagnostics/__FILE__; no source copy or backup is written.
        content = ('#line 1 ' + json.dumps(str(source)) + '\n').encode() + modified
        subprocess.run(command, cwd=repo, input=content, check=True)
        compiled.append(str(source))

    module.run = run
    argv = sys.argv
    try:
        sys.argv = [str(repo / 'tools/build_windows_cross.py')]
        if module.main() != 0 or compiled != [str(source)]:
            raise RuntimeError('private Windows build did not compile exactly the intended unit')
    finally:
        sys.argv = argv
    if source.read_bytes() != original or sha(root_exe.read_bytes()) != root_sha:
        raise RuntimeError('root source/executable changed during private build')
    if git('rev-parse', 'HEAD') != head or git('status', '--porcelain'):
        raise RuntimeError('main changed during private build; revalidate the candidate')
    record = dict(scope='Private byte-cap study only; no activation/installation or speedup claim.',
                  main=head, cap_mib=cap, time_budget_ms=4, row_chunk_mib=1,
                  source_sha256=sha(original), compiled_source_sha256=sha(modified),
                  root_executable_unchanged=root_sha,
                  candidate_sha256=sha(module.EXE.read_bytes()))
    (out / 'build-receipt.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--cap', type=int, choices=(8, 32), required=True)
    args = parser.parse_args()
    build(args.repo, args.out, args.cap)
