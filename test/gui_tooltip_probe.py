"""Automated Windows Terminal tooltip probe for livezoom.

Run while livezoom_pyside6.py is active. The script finds the terminal's
caption close button, places the lens around it, hovers the button, then
prints new tooltip diagnostics from livezoom_cursor.log.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import pathlib
import time


user32 = ctypes.windll.user32
user32.SetProcessDPIAware.argtypes = []
user32.EnumWindows.argtypes = [ctypes.c_void_p, wt.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.SetWindowPos.argtypes = [
    wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.UINT,
]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]

HWND_TOPMOST = wt.HWND(-1)
HWND_NOTOPMOST = wt.HWND(-2)
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010


def class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, len(buf))
    return buf.value


def pid_of(hwnd: int) -> int:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def rect_of(hwnd: int) -> wt.RECT:
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect


def windows() -> list[tuple[int, str, int, wt.RECT]]:
    result: list[tuple[int, str, int, wt.RECT]] = []
    callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def collect(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            result.append((hwnd, class_name(hwnd), pid_of(hwnd), rect_of(hwnd)))
        return True

    callback = callback_type(collect)
    user32.EnumWindows(callback, 0)
    return result


def choose_terminal(target: str):
    all_windows = windows()
    preferred_names = (
        ("ConsoleWindowClass",) if target == "conhost"
        else ("CASCADIA_HOSTING_WINDOW_CLASS",))
    for preferred in preferred_names:
        for hwnd, name, pid, rect in all_windows:
            if (name == preferred and rect.right - rect.left > 300 and
                    rect.bottom - rect.top > 200):
                return hwnd, name, pid, rect
    raise RuntimeError(f"visible {target} window not found")


def choose_lens(lens_pid: int | None = None) -> tuple[int, wt.RECT]:
    candidates = [
        (hwnd, rect) for hwnd, name, pid, rect in windows()
        if ((lens_pid is None or pid == lens_pid) and name.startswith("Qt") and
            rect.right - rect.left >= 500 and
            rect.bottom - rect.top >= 500)
    ]
    if not candidates:
        raise RuntimeError("livezoom Qt lens window not found")
    return max(
        candidates,
        key=lambda item: (item[1].right - item[1].left) *
        (item[1].bottom - item[1].top))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", default="livezoom_cursor.log")
    parser.add_argument("--wait", type=float, default=3.0)
    parser.add_argument("--target", choices=("terminal", "conhost"), default="terminal")
    parser.add_argument("--lens-pid", type=int)
    parser.add_argument("--keep-lens", action="store_true")
    args = parser.parse_args()

    log_path = pathlib.Path(args.log).resolve()
    offset = log_path.stat().st_size if log_path.exists() else 0
    lens = None
    terminal = None
    try:
        terminal, terminal_class, terminal_pid, terminal_rect = choose_terminal(args.target)
        target_x = terminal_rect.right - 24
        target_y = terminal_rect.top + 19
        lens, lens_rect = choose_lens(args.lens_pid)

        user32.BringWindowToTop(terminal)
        user32.SetForegroundWindow(terminal)
        user32.SetWindowPos(
            terminal, HWND_TOPMOST, 0, 0, 0, 0,
            SWP_NOSIZE | SWP_NOACTIVATE)
        time.sleep(0.4)

        # Center the 600x600 lens host on the caption close button.
        lens_x = target_x - (lens_rect.right - lens_rect.left) // 2
        lens_y = target_y - (lens_rect.bottom - lens_rect.top) // 2
        user32.SetWindowPos(
            lens, HWND_TOPMOST, lens_x, lens_y, 0, 0,
            SWP_NOSIZE | SWP_NOACTIVATE)
        time.sleep(0.4)
        user32.SetCursorPos(target_x, target_y)
        time.sleep(args.wait)

        point = wt.POINT(target_x, target_y)
        target = user32.WindowFromPoint(point)
        print(
            f"target_mode={args.target} terminal=0x{terminal:X} "
            f"class={terminal_class} pid={terminal_pid} "
            f"rect=({terminal_rect.left},{terminal_rect.top},"
            f"{terminal_rect.right},{terminal_rect.bottom})")
        print(f"lens=0x{lens:X} moved=({lens_x},{lens_y})")
        print(
            f"cursor=({target_x},{target_y}) target=0x{target:X} "
            f"class={class_name(target)!r}")

        with log_path.open("r", encoding="utf-8", errors="replace") as handle:
            handle.seek(offset)
            for line in handle:
                if "tooltip" in line.lower() or "startup version" in line:
                    print(line.rstrip())
    finally:
        user32.SetCursorPos(10, 10)
        if terminal is not None:
            user32.SetWindowPos(
                terminal, HWND_NOTOPMOST, 0, 0, 0, 0,
                SWP_NOSIZE | SWP_NOACTIVATE)
        user32.SystemParametersInfoW(0x0057, 0, None, 0)
        if lens is not None and not args.keep_lens:
            gui_thread = user32.GetWindowThreadProcessId(lens, None)
            if gui_thread:
                user32.PostThreadMessageW(gui_thread, 0x0012, 0, 0)
                time.sleep(0.8)
            user32.SystemParametersInfoW(0x0057, 0, None, 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
