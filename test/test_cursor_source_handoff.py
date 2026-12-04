from __future__ import annotations

import importlib.util
import inspect
import pathlib
import unittest
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "livezoom_test_cursor_handoff", ROOT / "livezoom.test.py")
livezoom = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(livezoom)


class FakeFactory:
    transparent = 0x7000

    def __init__(self):
        self.sources = {}

    def base_source(self, handle):
        return self.sources.get(handle, handle)

    def source_for(self, handle):
        return self.sources.get(handle)


class FakeGuard:
    def source_for(self, handle):
        return None


class CursorSourceHandoffTests(unittest.TestCase):
    def test_factory_does_not_silently_substitute_default_arrow(self):
        with self.assertRaisesRegex(ValueError, "cursor source unavailable"):
            livezoom._RecordingCursorFactory.copy(
                livezoom._RecordingCursorFactory.__new__(
                    livezoom._RecordingCursorFactory), None)

    def test_known_ibeam_survives_invalid_global_cursor_snapshot(self):
        lab = livezoom._RecordingEdgeProxy.__new__(
            livezoom._RecordingEdgeProxy)
        lab.factory = FakeFactory()
        lab.system_guard = FakeGuard()
        lab.inside = False
        lab.cursor_source = 0x2002
        lab.last_visible_source = 0x2002

        source = lab._visible_cursor_source(None, None)

        self.assertEqual(source, 0x2002)

    def test_hidden_cursor_shape_still_follows_target_window(self):
        lab = livezoom._RecordingEdgeProxy.__new__(
            livezoom._RecordingEdgeProxy)
        lab.factory = FakeFactory()
        lab.system_guard = FakeGuard()
        lab.inside = True
        lab.cursor_source = 0x2002
        lab.last_visible_source = 0x2002
        fake_user32 = mock.Mock()
        fake_user32.LoadCursorW.return_value = 0x1003

        with mock.patch.object(livezoom, "user32", fake_user32):
            source = lab._visible_cursor_source(0x1003, None)

        self.assertEqual(source, 0x1003)
        self.assertEqual(lab.last_visible_source, 0x1003)

    def test_exit_uses_known_source_without_probing_target(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.leave_zone)
        self.assertNotIn("_probe_target_cursor_source", source)
        self.assertIn("last_visible_source", source)
        self.assertIn("factory.copy(source)", source)

    def test_exit_defers_fallback_arrow_until_after_park(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.leave_zone)
        self.assertIn("defer_roles={32512}", source)
        self.assertIn("EXIT_ARROW_RESTORE_DELAY", source)
        park = source.index("_park_persistent_proxy")
        delayed_restore = source.index("self.system_guard.restore()", park)
        release = source.index('_release_entry_brake("出圈交接已完成")')
        self.assertLess(park, delayed_restore)
        self.assertLess(delayed_restore, release)

    def test_exit_brake_is_manually_released(self):
        start = inspect.getsource(livezoom._RecordingEdgeProxy._start_exit_brake)
        service = inspect.getsource(
            livezoom._RecordingEdgeProxy._service_entry_brake)
        enter = inspect.getsource(livezoom._RecordingEdgeProxy.enter_zone)
        self.assertIn("entry_brake_manual = True", start)
        self.assertIn("not self.entry_brake_manual", service)
        self.assertIn("self.entry_brake_deadline is not None", service)
        self.assertIn(
            "self._release_entry_brake(\"重新进入，取消出圈交接锁\")",
            enter)

    def test_transitions_avoid_input_queue_and_wait_hacks(self):
        transitions = "\n".join((
            inspect.getsource(livezoom._RecordingEdgeProxy.arm_zone),
            inspect.getsource(livezoom._RecordingEdgeProxy.enter_zone),
            inspect.getsource(livezoom._RecordingEdgeProxy.leave_zone),
        ))
        for forbidden in (
                "_attach_input_thread", "_detach_input_thread",
                "wait-recover", "late-wait-guard"):
            self.assertNotIn(forbidden, transitions)

    def test_removed_experiments_do_not_return(self):
        source = (ROOT / "livezoom.test.py").read_text(encoding="utf-8")
        for forbidden in (
                "_attach_input_thread", "_detach_input_thread",
                "AttachThreadInput", "maybe_reconcile",
                "reconcile_due", "PROBE_SETTLE_STABLE"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
