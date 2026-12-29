"""Keep Wine alive until every logged QaMode screenshot is fully written."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
SPEC = importlib.util.spec_from_file_location(
    "runtime", Path(__file__).resolve().parents[1] / "tools/check_room3d_runtime.py")
RUNTIME = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNTIME)


class CaptureCompletionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)

    def shot(self, name, payload=b"\n\x00\xff" * 2):
        path = self.out / name
        path.write_bytes(b"P6\n2 1\n255\n" + payload)
        return path

    def event(self, pass_id=1, kind="wp", stop=0, outcome="reached"):
        return f"[qa] room 5 01 pass {pass_id} {kind} {stop} {outcome} x=0 z=0\n"

    def test_final_frame_missing_then_partial_then_complete(self):
        log = self.event() + "[qa] done\n"
        for view in range(3):
            self.shot(f"qa-s5-r01-w00-v{view}.ppm")
        final = "qa-s5-r01-w00-v3.ppm"
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log), [final])
        self.shot(final, b"\x00" * 5)
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log), [final])
        self.shot(final)
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log), [])

    def test_real_route_requires_all_185_frames(self):
        log = "".join(self.event(pass_id=p, stop=i) for p in (0, 1) for i in range(37))
        pending = RUNTIME.pending_qa_captures(self.out, log)
        self.assertEqual(len(pending), 185)
        for name in pending:
            self.shot(name)
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log), [])
        (self.out / "qa-s5-r01-w36-v3.ppm").write_bytes(b"P6\n2 1\n255\n")
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log), ["qa-s5-r01-w36-v3.ppm"])

    def test_blocked_walk_is_photographed_blocked_look_is_skipped(self):
        log = self.event(0, outcome="blocked") + self.event(2, "look", 1, "blocked")
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log), ["qa-s5-r01-w00-vf.ppm"])
        self.shot("qa-s5-r01-w00-vf.ppm")
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log), [])

    def test_source_frames_for_all_modern_views_and_inspect(self):
        log = self.event() + self.event(2, "look", 7)
        pending = RUNTIME.pending_qa_captures(self.out, log, True)
        self.assertEqual(len(pending), 10)
        self.assertIn("qa-s5-r01-l07-vs0.ppm", pending)
        self.assertIn("qa-s5-r01-w00-vs3.ppm", pending)

    def test_no_modern_camera_uses_x_and_checks_payload(self):
        log = self.event() + self.event(2, "look", 7)
        self.shot("qa-s5-r01-w00-vx.ppm")
        final = "qa-s5-r01-l07-vx.ppm"
        self.shot(final, b"")
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log, True), [final])
        self.shot(final)
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log, True), [])

    def test_multiple_rooms_and_duplicate_events(self):
        log = self.event(0) * 2 + "[qa] room 7 0C pass 0 wp 3 reached x=0 z=0\n"
        self.assertEqual(RUNTIME.pending_qa_captures(self.out, log),
                         ["qa-s5-r01-w00-vf.ppm", "qa-s7-r0C-w03-vf.ppm"])

    def test_no_photographed_events_does_not_pass(self):
        self.assertTrue(RUNTIME.pending_qa_captures(self.out, "[qa] done\n"))

    def test_invalid_header_and_extra_bytes_do_not_pass(self):
        path = self.out / "bad.ppm"
        for data in (b"P3\n2 1\n255\n" + b"\x00" * 6,
                     b"P6\n0 1\n255\n", b"P6\n16385 1\n255\n",
                     b"P6\n2 1\n255\n" + b"\x00" * 7):
            path.write_bytes(data)
            self.assertFalse(RUNTIME.complete_qa_ppm(path))

    def test_first_pixel_whitespace_is_not_eaten_as_header(self):
        self.assertTrue(RUNTIME.complete_qa_ppm(self.shot("valid.ppm")))

    def test_autopilot_acknowledges_target_room_input_ownership(self):
        for mode in ("fixed", "modern", "inspect"):
            log = f"[qa] room 5 01 pass {mode} from x=30000 z=-3500\n"
            self.assertTrue(RUNTIME.qa_room_pass_started(log, 5, 1))
            self.assertFalse(RUNTIME.qa_room_pass_started(log, 1, 1))
            self.assertFalse(RUNTIME.qa_room_pass_started(log, 5, 0x10))

    def test_reached_or_skipped_is_not_a_pass_start_acknowledgment(self):
        for log in (self.event(), "[qa] room 5 01 skipped: never reached\n", "[qa] done\n"):
            self.assertFalse(RUNTIME.qa_room_pass_started(log, 5, 1))

    def test_runtime_clears_menu_sequence_when_autopilot_changes_room_first(self):
        assets = self.out / "assets"
        (assets / "USA/Stage5").mkdir(parents=True)
        exe, mesh = self.out / "test.exe", self.out / "test.obj"
        exe.write_bytes(b"test fixture")
        mesh.write_text("# minimal fixture\n")
        output = self.out / "session"
        clock = [0.]
        log = "[room3d] loaded room5010.obj\n[qa] room 5 01 pass fixed from x=30000 z=3500\n"

        class Process:
            def __init__(self, *args, **kwargs):
                self.stopped = False
                (output / "re1_debug.log").write_text(log)

            def poll(self):
                return 0 if self.stopped else None

            def terminate(self):
                self.stopped = True

            def wait(self, timeout=None):
                return 0

        def finish_after_handoff(seconds):
            # This is the actual command file consumed by both platform
            # scripted-input hooks: no key tokens, only its command identity.
            self.assertEqual((output / "test-keys.txt").read_text().splitlines()[0], "")
            (output / "re1_debug.log").write_text(log + self.event(0) + "[qa] done\n")
            (output / "qa-s5-r01-w00-vf.ppm").write_bytes(b"P6\n1 1\n255\n\x00\x00\x00")
            clock[0] += seconds

        with mock.patch.object(RUNTIME.subprocess, "Popen", Process), \
             mock.patch.object(RUNTIME.time, "monotonic", lambda: clock[0]), \
             mock.patch.object(RUNTIME.time, "sleep", finish_after_handoff), \
             mock.patch.object(RUNTIME, "stop_owned_test_processes"):
            report = RUNTIME.run.__wrapped__(exe, assets, mesh, output, stage=5,
                                            target_room=1, hold_until="[qa] done",
                                            extra_env={"RE1_TEST_GPU": "software"})
        self.assertTrue(report["passed"])
        self.assertTrue(report["qa_capture_complete"])
        self.assertEqual(report["driver_phase"], "interaction")


if __name__ == "__main__":
    unittest.main()
