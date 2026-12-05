"""Verify that Alt+left drag still moves LiveZoom while its cursor is hidden."""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import pathlib
import sys
import time


sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from gui_tooltip_probe import (  # noqa: E402
    HWND_TOPMOST,
    SWP_NOACTIVATE,
    SWP_NOSIZE,
    choose_lens,
    user32,
)


class MouseInput(ctypes.Structure):
    _fields_ = (
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    )


class KeyboardInput(ctypes.Structure):
    _fields_ = (
        ("wVk", wt.WORD),
        ("wScan", wt.WORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    )


class InputUnion(ctypes.Union):
    _fields_ = (
        ("mi", MouseInput),
        ("ki", KeyboardInput),
    )


class Input(ctypes.Structure):
    _anonymous_ = ("data",)
    _fields_ = (
        ("type", wt.DWORD),
        ("data", InputUnion),
    )


user32.SendInput.argtypes = [
    wt.UINT, ctypes.POINTER(Input), ctypes.c_int,
]
user32.SendInput.restype = wt.UINT
user32.SetWindowPos.argtypes = [
    wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wt.UINT,
]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]


KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
VK_MENU = 0x12


def send_input(value: Input) -> None:
    sent = user32.SendInput(1, ctypes.byref(value), ctypes.sizeof(value))
    if sent != 1:
        raise ctypes.WinError(ctypes.get_last_error())


def key_event(vk: int, keyup: bool = False) -> None:
    value = Input()
    value.type = 1
    value.ki.wVk = vk
    value.ki.dwFlags = KEYEVENTF_KEYUP if keyup else 0
    send_input(value)


def mouse_event(flags: int) -> None:
    value = Input()
    value.type = 0
    value.mi.dwFlags = flags
    send_input(value)


def rect_of(hwnd: int) -> wt.RECT:
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lens-pid", type=int)
    parser.add_argument("--keep-lens", action="store_true")
    args = parser.parse_args()

    lens = None
    left_down = False
    alt_down = False
    try:
        lens, lens_rect = choose_lens(args.lens_pid)
        width = lens_rect.right - lens_rect.left
        height = lens_rect.bottom - lens_rect.top
        start_x, start_y = 300, 180
        user32.SetWindowPos(
            lens, HWND_TOPMOST, start_x, start_y, 0, 0,
            SWP_NOSIZE | SWP_NOACTIVATE)
        time.sleep(0.3)

        center_x = start_x + width // 2
        center_y = start_y + height // 2
        user32.SetCursorPos(center_x, center_y)
        time.sleep(0.5)
        before = rect_of(lens)

        key_event(VK_MENU)
        alt_down = True
        time.sleep(0.05)
        mouse_event(MOUSEEVENTF_LEFTDOWN)
        left_down = True
        time.sleep(0.05)
        for offset in range(4, 44, 4):
            user32.SetCursorPos(center_x + offset, center_y + offset // 2)
            time.sleep(0.025)
        mouse_event(MOUSEEVENTF_LEFTUP)
        left_down = False
        key_event(VK_MENU, keyup=True)
        alt_down = False
        time.sleep(0.4)
        after = rect_of(lens)

        moved_x = after.left - before.left
        moved_y = after.top - before.top
        print(
            f"lens=0x{lens:X} before=({before.left},{before.top}) "
            f"after=({after.left},{after.top}) "
            f"delta=({moved_x},{moved_y})")
        if abs(moved_x) < 20 or abs(moved_y) < 10:
            raise AssertionError("Alt+left drag did not move the lens")
        print("PASS: Alt+left drag moved the lens")
        return 0
    finally:
        if left_down:
            mouse_event(MOUSEEVENTF_LEFTUP)
        if alt_down:
            key_event(VK_MENU, keyup=True)
        user32.SetCursorPos(10, 10)
        if lens is not None and not args.keep_lens:
            gui_thread = user32.GetWindowThreadProcessId(lens, None)
            if gui_thread:
                user32.PostThreadMessageW(gui_thread, 0x0012, 0, 0)
                time.sleep(0.8)


if __name__ == "__main__":
    raise SystemExit(main())
