#!/usr/bin/env python3
"""The whole Python suite in parallel, with the time of every test.

    build/room3d-tools-venv/bin/python tests/run_parallel.py            # six workers
    build/room3d-tools-venv/bin/python tests/run_parallel.py -j 3 room3d_reading stair

Made to run beside other work: every worker has the lowest CPU and disk
priority and one thread, and none starts while less than --memory GB is free.
Each test class runs in a process of its own; a class that was slow last time,
or that sets `parallel_tests = True`, is divided into its tests. Times are kept in build/test-times.json. Names
select the test files that contain them. Exits 1 when anything fails.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMES = ROOT / "build/test-times.json"
SPLIT_SECONDS = 20.0            # a class slower than this is divided


class TimedResult(unittest.TextTestResult):
    def startTest(self, test):
        self.began = time.monotonic()
        super().startTest(test)

    def stopTest(self, test):
        super().stopTest(test)
        self.times = getattr(self, "times", {})
        self.times[test.id()] = time.monotonic() - self.began


def worker(report, names):
    """Run the named tests and write what happened to `report`."""
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    result = unittest.TextTestRunner(resultclass=TimedResult, verbosity=0).run(suite)
    Path(report).write_text(json.dumps({
        "ran": result.testsRun, "skipped": len(result.skipped), "ok": result.wasSuccessful(),
        "times": getattr(result, "times", {})}))


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


def shares_setup(case):
    """A class with setUpClass or setUpModule stays whole: dividing it repeats that work."""
    kind = type(case)
    return (kind.setUpClass.__func__ is not unittest.TestCase.setUpClass.__func__
            or hasattr(sys.modules[kind.__module__], "setUpModule"))


def units(suite, times):
    """[(expected seconds, [test names])], longest first."""
    classes = {}
    for case in cases(suite):
        if type(case).__module__ == "unittest.loader":              # a file that does not import
            raise SystemExit(f"cannot load {case.id()}: {getattr(case, '_exception', '')}")
        classes.setdefault(f"{type(case).__module__}.{type(case).__qualname__}", []).append(case)
    found = []
    for name, members in classes.items():
        known = [times.get(c.id(), 0.5) for c in members]
        slow = sum(known) > SPLIT_SECONDS or getattr(members[0], "parallel_tests", False)
        if slow and len(members) > 1 and not shares_setup(members[0]):
            found += [(t, [c.id()]) for t, c in zip(known, members)]
        else:
            found.append((sum(known), [name]))
    return sorted(found, key=lambda u: -u[0])


def free_gb():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1048576
    return 0.0


def start(names, folder, index):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (ROOT, ROOT / "tests", ROOT / "tools"))))
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        env[name] = "1"
    report, log = folder / f"{index}.json", folder / f"{index}.log"
    quiet = ["nice", "-n", "19"] + (["ionice", "-c", "3"] if shutil.which("ionice") else [])
    with log.open("w") as out:
        process = subprocess.Popen([*quiet, sys.executable, __file__, "--worker", str(report), *names],
                                   cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT)
    return process, names, report, log


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-j", "--jobs", type=int, default=min(6, max(1, (os.cpu_count() or 2) // 3)))
    ap.add_argument("--memory", type=float, default=6.0, help="GB that must be free before a worker starts")
    ap.add_argument("--slowest", type=int, default=15, help="how many of the slowest tests to list")
    ap.add_argument("only", nargs="*", help="parts of test file names")
    args = ap.parse_args()
    sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tools")]
    times = json.loads(TIMES.read_text()) if TIMES.exists() else {}
    suite = unittest.TestSuite(
        unittest.defaultTestLoader.loadTestsFromName(p.stem) for p in sorted((ROOT / "tests").glob("test*.py"))
        if not args.only or any(part in p.stem for part in args.only))
    waiting = units(suite, times)
    expected = suite.countTestCases()
    print(f"{expected} tests in {len(waiting)} parts, {args.jobs} workers", flush=True)
    began, running, failed, ran, skipped, index = time.monotonic(), [], [], 0, 0, 0
    with tempfile.TemporaryDirectory(prefix="re1-tests-") as folder:
        try:
            while waiting or running:
                # one always runs, or a full machine would wait for ever
                while waiting and len(running) < args.jobs and (not running or free_gb() >= args.memory):
                    running.append(start(waiting.pop(0)[1], Path(folder), index))
                    index += 1
                for job in [j for j in running if j[0].poll() is not None]:
                    running.remove(job)
                    process, names, report, log = job
                    # a worker that died wrote no report: that is a failure too
                    data = json.loads(report.read_text()) if report.exists() else {"ran": 0, "skipped": 0, "ok": False, "times": {}}
                    ran += data["ran"]
                    skipped += data["skipped"]
                    times.update(data["times"])
                    if not data["ok"]:
                        failed.append(names)
                        print(f"FAILED {' '.join(names)} (exit {process.returncode})\n{log.read_text(errors='replace')[-6000:]}", flush=True)
                time.sleep(0.1)
        finally:
            for job in running:
                job[0].terminate()
    TIMES.parent.mkdir(exist_ok=True)
    fresh = TIMES.with_suffix(".tmp")
    fresh.write_text(json.dumps(times, indent=0, sort_keys=True))
    fresh.replace(TIMES)
    here = {c.id() for c in cases(suite)}
    slow = sorted(((t, n) for n, t in times.items() if n in here), reverse=True)
    print(f"\nslowest of {sum(t for t, _ in slow):.0f} s of tests:")
    for seconds, name in slow[:args.slowest]:
        print(f"  {seconds:7.1f} s  {name}")
    complete = ran == expected
    if not complete:
        print(f"only {ran} of {expected} tests ran")
    print(f"\nran {ran} tests in {time.monotonic() - began:.0f} s, {skipped} skipped, {len(failed)} parts failed")
    return 0 if complete and not failed else 1


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--worker":
        worker(sys.argv[2], sys.argv[3:])
    else:
        sys.exit(main())
