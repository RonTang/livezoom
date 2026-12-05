"""Stress the recording cursor handoff with repeated lens entries and exits."""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import pathlib
import random
import statistics
import sys
import time


sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gui_cursor_transition_probe as probe  # noqa: E402


HWND_TOPMOST = wt.HWND(-1)
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010


def cursor_state() -> tuple[int, int, bool, str, str]:
    info = probe.CursorInfo()
    info.cbSize = ctypes.sizeof(info)
    if not probe.user32.GetCursorInfo(ctypes.byref(info)):
        return 0, 0, True, "", ""
    handle = int(info.hCursor or 0)
    flags = int(info.flags)
    descriptor, transparent = probe.cursor_descriptor(handle)
    target = probe.user32.WindowFromPoint(info.ptScreenPos)
    return handle, flags, transparent, descriptor, probe.class_name(target)


def wait_until(predicate, timeout: float) -> tuple[bool, float]:
    started = time.perf_counter()
    deadline = started + timeout
    while time.perf_counter() < deadline:
        if predicate():
            return True, time.perf_counter() - started
        time.sleep(0.001)
    return False, time.perf_counter() - started


def find_proxy(pid: int) -> int:
    rows = []
    callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def collect(hwnd, _):
        owner = wt.DWORD()
        probe.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        name = probe.class_name(hwnd)
        if owner.value == pid and name.startswith("livezoom_edge_proxy_"):
            rows.append(int(hwnd))
        return True

    callback = callback_type(collect)
    probe.user32.EnumWindows(callback, 0)
    return rows[-1] if rows else 0


def proxy_has_ibeam(proxy: int, ibeam_descriptor: str) -> bool:
    handle = int(probe.user32.GetClassLongPtrW(proxy, -12) or 0)
    descriptor, transparent = probe.cursor_descriptor(handle)
    return not transparent and descriptor == ibeam_descriptor


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lens-pid", type=int)
    parser.add_argument("--cycles", type=int, default=100)
    parser.add_argument("--keep-lens", action="store_true")
    args = parser.parse_args()

    lens = None
    editor = None
    sampler = None
    try:
        lens, lens_rect = probe.choose_lens(args.lens_pid)
        arrow = probe.standard_cursor(probe.IDC_ARROW)
        ibeam = probe.standard_cursor(probe.IDC_IBEAM)
        arrow_descriptor, _ = probe.cursor_descriptor(arrow)
        ibeam_descriptor, _ = probe.cursor_descriptor(ibeam)
        if not arrow_descriptor or not ibeam_descriptor:
            raise RuntimeError("failed to fingerprint standard cursors")

        editor = probe.EditProbeWindow(ibeam)
        editor.start()
        if not editor.ready.wait(timeout=2.0) or not editor.hwnd:
            raise RuntimeError("failed to create IBeam target")
        target_hwnd = editor.hwnd
        target_rect = probe.rect_of(target_hwnd)
        target_x = (target_rect.left + target_rect.right) // 2
        target_y = (target_rect.top + target_rect.bottom) // 2
        width = lens_rect.right - lens_rect.left
        height = lens_rect.bottom - lens_rect.top

        probe.user32.SetWindowPos(
            lens, HWND_TOPMOST,
            target_x - width // 2, target_y - height // 2,
            0, 0, SWP_NOSIZE | SWP_NOACTIVATE)
        time.sleep(0.3)
        probe.user32.SetCursorPos(10, 10)
        time.sleep(0.1)

        left_exit = target_rect.left + 50
        right_exit = target_rect.right - 50
        lens_radius = width // 2
        if abs(target_x - left_exit) <= lens_radius + 20:
            raise RuntimeError("left exit point is not outside the lens")
        if abs(right_exit - target_x) <= lens_radius + 20:
            raise RuntimeError("right exit point is not outside the lens")

        proxy = find_proxy(args.lens_pid) if args.lens_pid else 0
        if not proxy:
            raise RuntimeError("recording proxy window was not found")
        proxy_class = probe.class_name(proxy)
        sampler = probe.CursorSampler(proxy)
        sampler.start()
        rng = random.Random(0xC0FFEE)
        hide_latencies = []
        restore_latencies = []

        for cycle in range(1, args.cycles + 1):
            cycle_start = time.perf_counter()
            start_x = left_exit if cycle % 2 else right_exit
            probe.user32.SetCursorPos(start_x, target_y)
            time.sleep(0.025)
            probe.send_window_cursor_message(target_hwnd)
            source_handle, source_flags = probe.current_cursor()
            source_descriptor, source_transparent = probe.cursor_descriptor(
                source_handle)
            if (source_flags & 1 == 0 or source_transparent or
                    source_descriptor != ibeam_descriptor):
                raise AssertionError(
                    f"cycle {cycle}: IBeam source unavailable before entry")

            time.sleep(0.02)
            sample_start = len(sampler.samples)
            move_started = time.perf_counter()
            direction = 1 if target_x > start_x else -1
            x = start_x
            while (target_x - x) * direction > 0:
                step = rng.randint(3, 11)
                x += direction * min(step, abs(target_x - x))
                probe.user32.SetCursorPos(x, target_y)
                time.sleep(rng.uniform(0.001, 0.004))
            probe.user32.SetCursorPos(target_x, target_y)

            hidden, hide_latency = wait_until(
                lambda: (
                    (state := cursor_state())[4].startswith(
                        "livezoom_edge_proxy_") and
                    proxy_has_ibeam(proxy, ibeam_descriptor)
                ),
                0.150,
            )
            state = cursor_state()
            if not hidden:
                raise AssertionError(
                    f"cycle {cycle}: cursor was not hidden within 150ms "
                    f"handle=0x{state[0]:X} flags={state[1]} target={state[4]}")
            hide_latencies.append(hide_latency)
            hidden_at = time.perf_counter()

            time.sleep(0.035)
            state = cursor_state()
            if (not state[4].startswith("livezoom_edge_proxy_") or
                    not proxy_has_ibeam(proxy, ibeam_descriptor)):
                raise AssertionError(
                    f"cycle {cycle}: system cursor was not hidden behind proxy "
                    f"handle=0x{state[0]:X} flags={state[1]} target={state[4]} "
                    f"proxy={proxy_class}")

            exit_started = time.perf_counter()
            probe.user32.SetCursorPos(start_x, target_y)
            restored, restore_latency = wait_until(
                lambda: (
                    (state := cursor_state())[1] & 1 and
                    not state[2] and state[3] == ibeam_descriptor
                ),
                0.200,
            )
            state = cursor_state()
            if not restored:
                raise AssertionError(
                    f"cycle {cycle}: IBeam was not restored within 200ms "
                    f"handle=0x{state[0]:X} flags={state[1]} target={state[4]}")
            restore_latencies.append(restore_latency)

            cycle_samples = sampler.samples[sample_start:]
            visible_arrows = [
                sample for sample in cycle_samples
                if sample[2] & 1 and sample[3] == arrow_descriptor
            ]
            if visible_arrows:
                sample = visible_arrows[0]
                if sample[0] < hidden_at:
                    phase = "entry"
                elif sample[0] < exit_started:
                    phase = "inside"
                else:
                    phase = "exit"
                raise AssertionError(
                    f"cycle {cycle}: default arrow appeared during {phase} "
                    f"t={sample[0] - cycle_start:.3f}s "
                    f"handle=0x{sample[1]:X} target={sample[5]} "
                    f"samples=" + repr([
                        (
                            round(item[0] - cycle_start, 3),
                            hex(item[1]),
                            item[2],
                            item[4],
                            item[5],
                        )
                        for item in cycle_samples[:12]
                    ]))
            inside_samples = [
                sample for sample in cycle_samples
                if hidden_at <= sample[0] < exit_started
            ]
            lost_virtual = [
                sample for sample in inside_samples
                if sample[6] != ibeam_descriptor
            ]
            if lost_virtual:
                sample = lost_virtual[0]
                raise AssertionError(
                    f"cycle {cycle}: proxy virtual IBeam disappeared "
                    f"t={sample[0] - cycle_start:.3f}s "
                    f"proxy_cursor={sample[6][:12] or 'blank'}")
            system_cursor_visible = [
                sample for sample in inside_samples
                if (sample[2] & 1 and
                    not sample[5].startswith("livezoom_edge_proxy_"))
            ]
            if system_cursor_visible:
                sample = system_cursor_visible[0]
                raise AssertionError(
                    f"cycle {cycle}: system real cursor became visible "
                    f"t={sample[0] - cycle_start:.3f}s target={sample[5]}")
            time.sleep(0.02)
            if cycle % 10 == 0 or cycle == args.cycles:
                print(
                    f"PASS {cycle}/{args.cycles} "
                    f"hide_avg={statistics.mean(hide_latencies) * 1000:.1f}ms "
                    f"restore_avg={statistics.mean(restore_latencies) * 1000:.1f}ms",
                    flush=True,
                )

        sampler.stop()
        sampler = None
        print(
            f"STRESS PASS {args.cycles}/{args.cycles} "
            f"hide_max={max(hide_latencies) * 1000:.1f}ms "
            f"restore_max={max(restore_latencies) * 1000:.1f}ms")
        return 0
    finally:
        if sampler is not None:
            sampler.stop()
        probe.user32.SetCursorPos(10, 10)
        probe.user32.SystemParametersInfoW(0x0057, 0, None, 0)
        if editor is not None:
            editor.stop()
        if lens is not None and not args.keep_lens:
            gui_thread = probe.user32.GetWindowThreadProcessId(lens, None)
            if gui_thread:
                probe.user32.PostThreadMessageW(gui_thread, 0x0012, 0, 0)
                time.sleep(0.8)
            probe.user32.SystemParametersInfoW(0x0057, 0, None, 0)


if __name__ == "__main__":
    raise SystemExit(main())
