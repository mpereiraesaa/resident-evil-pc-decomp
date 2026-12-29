"""Validate the isolated camera-shade release; detached, no retries/install.

Each child has a recorded process identity. Tests use verified llvmpipe, not
the hardware GPU lease. Existing asset/FFmpeg symlinks are read-only inputs.
"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import time

W = Path(__file__).resolve().parents[2]
R = Path(subprocess.check_output(
    ['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'],
    cwd=W, text=True).strip()).parent
Q = R / 'build/camera-shade-release-current'
Q.mkdir(exist_ok=True)
result = Q / 'validation-result.json'
if result.exists():
    raise SystemExit('Existing result: inspect its process identities; do not duplicate/retry')


def identity(pid):
    fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
    return dict(pid=pid, start_ticks=int(fields[19]), pgid=os.getpgid(pid))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


record = dict(manager=identity(os.getpid()), status='starting',
              head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip(),
              scope='Release validation only; no main advance or installation',
              started=time.time(), children={})


def save():
    result.write_text(json.dumps(record, indent=2) + '\n')


save()
python = str(R/'build/room3d-tools-venv/bin/python')
software_tests = (
    "import sys,unittest;sys.path.insert(0,'tools');"
    "from run_software_room_tool import software_context;software_context();"
    "suite=unittest.defaultTestLoader.discover('tests');"
    "r=unittest.TextTestRunner(verbosity=1).run(suite);"
    "raise SystemExit(0 if r.wasSuccessful() else 1)")
commands = {
    'suite': [python, '-c', software_tests],
    'windows': [python, 'tools/build_windows_cross.py'],
    'shade': [python, 'tools/run_software_room_tool.py', '--root', str(W),
              'tools/check_room_camera_shade.py', '--reference', '2ceee68'],
}
running = {}
streams = []
available = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines()
                     if line.startswith('MemAvailable:'))) * 1024
record['mem_available_before_children'] = available
if available < 8 * 1024**3:
    record.update(status='terminal', exit_code=2, error='Need at least8GiB MemAvailable before heavy validation')
    save()
    raise SystemExit(2)
try:
    for name, command in commands.items():
        log = Q/(name+'.log')
        stream = log.open('xb')
        streams.append(stream)
        child = subprocess.Popen(['nice', '-n', '10', *command], cwd=W,
                                 stdout=stream, stderr=subprocess.STDOUT)
        running[name] = child
        record['children'][name] = dict(identity=identity(child.pid),
                                       status='running', log=str(log))
        save()
    record['status'] = 'validating'
    save()
    for name, child in running.items():
        code = child.wait()
        record['children'][name].update(status='terminal', exit_code=code,
                                       log_sha256=sha(Q/(name+'.log')))
        save()
    ok = all(child.returncode == 0 for child in running.values())
    record.update(status='terminal', exit_code=0 if ok else 1,
                  finished=time.time())
    if ok:
        record['windows_pe_sha256'] = sha(W/'build/windows-cross/residentevil.exe')
    save()
finally:
    for stream in streams:
        stream.close()

raise SystemExit(record['exit_code'])
