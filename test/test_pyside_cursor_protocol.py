from __future__ import annotations

import importlib.util
import inspect
import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


livezoom = load_module("livezoom_pyside_cursor_protocol", "livezoom_pyside6.py")
reference = load_module("livezoom_test_cursor_protocol", "livezoom.test.py")


class FakeFactory:
    transparent = 0x7000

    def base_source(self, handle):
        return handle


class FakeGuard:
    def source_for(self, _handle):
        return None


def make_lab():
    lab = livezoom._RecordingEdgeProxy.__new__(livezoom._RecordingEdgeProxy)
    lab.factory = FakeFactory()
    lab.system_guard = FakeGuard()
    lab.inside = False
    lab.cursor_source = 0x2002
    lab.last_visible_source = 0x2002
    return lab


class CursorProtocolTests(unittest.TestCase):
    def test_ibeam_source_survives_transparent_global_handle(self):
        lab = make_lab()
        self.assertEqual(lab._visible_cursor_source(0x7000, 0x2002), 0x2002)

    def test_unknown_global_falls_back_to_last_visible_ibeam(self):
        lab = make_lab()
        self.assertEqual(lab._visible_cursor_source(None, None), 0x2002)

    def test_hidden_cursor_shape_still_follows_target_window(self):
        lab = make_lab()
        lab.inside = True
        source = lab._visible_cursor_source(0x2002, None)
        self.assertEqual(source, 0x2002)
        self.assertEqual(lab.last_visible_source, 0x2002)

    def test_arm_proxy_is_visible_for_ev_but_hit_through(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.arm_zone)
        self.assertIn("show=True, hit=False", source)

    def test_parked_proxy_stays_visible_and_transparent_inside(self):
        source = inspect.getsource(
            livezoom._RecordingEdgeProxy._park_persistent_proxy)
        self.assertIn("style | WS_EX_TRANSPARENT", source)
        self.assertIn("user32.ShowWindow(self.proxy, 5)", source)
        self.assertNotIn("user32.ShowWindow(self.proxy, 0)", source.split(
            "def _park_persistent_proxy", 1)[0])

    def test_enter_submits_magnification_before_transparent_proxy(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.enter_zone)
        self.assertLess(source.index("self.mag_hide(True)"),
                        source.index("_activate_prepared_proxy"))
        self.assertLess(source.index("self.system_guard.hide()"),
                        source.index("self._park_persistent_proxy(True)"))

    def test_enter_submits_one_null_after_hide_and_before_role_restore(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.enter_zone)
        null_submission = "user32.SetCursor(None)"
        self.assertEqual(source.count(null_submission), 1)
        null_index = source.index(null_submission)
        self.assertLess(source.index("self.mag_hide(True)"), null_index)
        self.assertLess(
            source.index("self._prime_proxy_cursor("), null_index)
        self.assertLess(null_index, source.index("self.system_guard.hide()"))

    def test_leave_commits_ibeam_before_restoring_system_roles(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.leave_zone)
        self.assertLess(source.index("visible_copy = self.factory.copy(source)"),
                        source.index("self.system_guard.restore("))
        self.assertLess(source.index("self._notify_frame(visible_copy"),
                        source.index("self.system_guard.restore("))

    def test_cursor_core_is_identical_to_test_build(self):
        methods = (
            ("_RecordingEdgeProxy", "mag_hide"),
            ("_RecordingEdgeProxy", "_activate_prepared_proxy"),
            ("_RecordingEdgeProxy", "arm_zone"),
            ("_RecordingEdgeProxy", "_park_persistent_proxy"),
            ("_RecordingEdgeProxy", "enter_zone"),
            ("RecordingCursorGuard", "_run"),
        )
        for class_name, method_name in methods:
            with self.subTest(class_name=class_name, method_name=method_name):
                actual = inspect.getsource(
                    getattr(getattr(livezoom, class_name), method_name))
                expected = inspect.getsource(
                    getattr(getattr(reference, class_name), method_name))
                self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
