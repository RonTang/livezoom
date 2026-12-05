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

    def test_hidden_inside_state_does_not_latch_default_arrow(self):
        source = inspect.getsource(
            livezoom._RecordingEdgeProxy.refresh_cursor_override)
        self.assertIn("self.inside and self.cursor_display_hidden", source)
        self.assertLess(source.index("return"),
                        source.index("GetCursorInfo"))

    def test_arm_proxy_is_visible_for_ev_but_hit_through(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.arm_zone)
        self.assertIn("show=True, hit=False", source)

    def test_parked_proxy_keeps_real_cursor_source_inside(self):
        source = inspect.getsource(
            livezoom._RecordingEdgeProxy._park_persistent_proxy)
        self.assertIn("style & ~WS_EX_TRANSPARENT", source)
        self.assertIn("self.hidden_cursor_handle = handle", source)
        self.assertIn("handle = self.factory.copy(source)", source)
        self.assertNotIn("transparent_copy()", source.split("else:", 1)[0])
        self.assertIn("user32.ShowWindow(self.proxy, 5)", source)
        self.assertNotIn("user32.ShowWindow(self.proxy, 0)", source.split(
            "def _park_persistent_proxy", 1)[0])

    def test_enter_submits_magnification_before_transparent_proxy(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.enter_zone)
        self.assertLess(source.index("self.mag_hide(True)"),
                        source.index("_activate_prepared_proxy"))
        self.assertLess(source.index("self.system_guard.hide()"),
                        source.index("self._park_persistent_proxy(True,"))

    def test_enter_hides_roles_before_proxy_activation(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.enter_zone)
        self.assertLess(source.index("self.mag_hide(True)"),
                        source.index("self.system_guard.hide()"))
        self.assertLess(source.index("self.system_guard.hide()"),
                        source.index("_activate_prepared_proxy"))
        self.assertLess(
            source.index("self._refresh_cursor_owner_after_hide("),
            source.index("_activate_prepared_proxy"))
        self.assertNotIn("user32.SetCursor(None)", source)

    def test_activation_submits_transparent_proxy_cursor(self):
        source = inspect.getsource(
            livezoom._RecordingEdgeProxy._activate_prepared_proxy)
        self.assertIn("style & ~WS_EX_TRANSPARENT", source)
        self.assertIn("user32.SetCursor(cursor_handle)", source)
        self.assertIn("user32.ShowCursor(False)", source)
        self.assertNotIn("user32.SetCursor(None)", source)

    def test_inside_proxy_follows_cursor_and_keeps_hidden_handle(self):
        source = inspect.getsource(
            livezoom._RecordingEdgeProxy.follow_inside_proxy)
        self.assertIn("self.hidden_cursor_handle", source)
        self.assertIn("SetWindowPos(", source)
        self.assertIn("WS_EX_TRANSPARENT", source)

    def test_target_cursor_owner_is_refreshed_after_role_hide(self):
        source = inspect.getsource(
            livezoom._RecordingEdgeProxy._refresh_cursor_owner_after_hide)
        self.assertIn("0x0020", source)
        self.assertIn("SendMessageTimeoutW(", source)

    def test_entry_hide_count_starts_before_boundary(self):
        source = inspect.getsource(
            livezoom._RecordingEdgeProxy.prepare_entry_hide)
        self.assertIn("ENTRY_HIDE_AHEAD_PX", source)
        self.assertIn("user32.ShowCursor(False)", source)
        self.assertIn("outside_distance_squared", source)

    def test_alt_drag_switches_inside_proxy_to_passthrough(self):
        follow = inspect.getsource(
            livezoom._RecordingEdgeProxy.follow_inside_proxy)
        guard = inspect.getsource(
            livezoom.RecordingCursorGuard.set_drag_passthrough)
        self.assertIn("self.drag_passthrough", follow)
        self.assertIn("WS_EX_TRANSPARENT", follow)
        self.assertIn("self._drag_passthrough = bool(enabled)", guard)

    def test_leave_commits_ibeam_before_restoring_system_roles(self):
        source = inspect.getsource(livezoom._RecordingEdgeProxy.leave_zone)
        self.assertLess(source.index("visible_copy = self.factory.copy(source)"),
                        source.index("self.system_guard.restore("))
        self.assertLess(source.index("self._notify_frame(visible_copy"),
                        source.index("self.system_guard.restore("))
        self.assertIn("owner-after-park", source)

    def test_unaffected_magnification_hide_matches_reference(self):
        actual = inspect.getsource(livezoom._RecordingEdgeProxy.mag_hide)
        expected = inspect.getsource(reference._RecordingEdgeProxy.mag_hide)
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
