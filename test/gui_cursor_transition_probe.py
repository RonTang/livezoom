"""Check that lens entry and exit never expose the default arrow cursor.

Run this while livezoom_pyside6.py is active. The probe uses a text area in the
target terminal so the source cursor is IBeam, then inspects the transition
records written by livezoom_cursor.log.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import pathlib
import sys
import threading
import time


sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from gui_tooltip_probe import (  # noqa: E402
    HWND_TOPMOST,
    SWP_NOACTIVATE,
    SWP_NOSIZE,
    choose_lens,
    choose_terminal,
    class_name,
    rect_of,
    user32,
)


class CursorInfo(ctypes.Structure):
    _fields_ = (
        ("cbSize", wt.DWORD),
        ("flags", wt.DWORD),
        ("hCursor", wt.HANDLE),
        ("ptScreenPos", wt.POINT),
    )


class IconInfo(ctypes.Structure):
    _fields_ = (
        ("fIcon", wt.BOOL),
        ("xHotspot", wt.DWORD),
        ("yHotspot", wt.DWORD),
        ("hbmMask", wt.HBITMAP),
        ("hbmColor", wt.HBITMAP),
    )


class Bitmap(ctypes.Structure):
    _fields_ = (
        ("bmType", ctypes.c_long),
        ("bmWidth", ctypes.c_long),
        ("bmHeight", ctypes.c_long),
        ("bmWidthBytes", ctypes.c_long),
        ("bmPlanes", wt.WORD),
        ("bmBitsPixel", wt.WORD),
        ("bmBits", ctypes.c_void_p),
    )


class BitmapInfoHeader(ctypes.Structure):
    _fields_ = (
        ("biSize", wt.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    )


class RgbQuad(ctypes.Structure):
    _fields_ = (
        ("rgbBlue", wt.BYTE),
        ("rgbGreen", wt.BYTE),
        ("rgbRed", wt.BYTE),
        ("rgbReserved", wt.BYTE),
    )


class BitmapInfo(ctypes.Structure):
    _fields_ = (
        ("bmiHeader", BitmapInfoHeader),
        ("bmiColors", RgbQuad * 1),
    )


class WndClass(ctypes.Structure):
    _fields_ = (
        ("style", wt.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    )


user32.GetCursorInfo.argtypes = [ctypes.POINTER(CursorInfo)]
user32.LoadCursorW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
user32.LoadCursorW.restype = wt.HANDLE
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.PostThreadMessageW.argtypes = [
    wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM,
]
user32.SendMessageTimeoutW.argtypes = [
    wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT,
    ctypes.POINTER(ctypes.c_size_t),
]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wt.HWND
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.UpdateWindow.argtypes = [wt.HWND]
user32.GetMessageW.argtypes = [
    ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT,
]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DestroyWindow.argtypes = [wt.HWND]
user32.RegisterClassW.argtypes = [ctypes.POINTER(WndClass)]
user32.RegisterClassW.restype = wt.ATOM
user32.UnregisterClassW.argtypes = [wt.LPCWSTR, wt.HINSTANCE]
user32.DefWindowProcW.argtypes = [
    wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM,
]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.GetIconInfo.argtypes = [
    wt.HANDLE, ctypes.POINTER(IconInfo),
]
user32.GetIconInfo.restype = wt.BOOL
gdi32 = ctypes.windll.gdi32
gdi32.GetObjectW.argtypes = [
    wt.HANDLE, ctypes.c_int, ctypes.c_void_p,
]
gdi32.GetObjectW.restype = ctypes.c_int
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.GetDIBits.argtypes = [
    wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p,
    ctypes.POINTER(BitmapInfo), wt.UINT,
]
gdi32.GetDIBits.restype = ctypes.c_int
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.DeleteObject.argtypes = [wt.HANDLE]

IDC_ARROW = 32512
IDC_IBEAM = 32513


def standard_cursor(cursor_id: int) -> int:
    return int(user32.LoadCursorW(None, ctypes.cast(
        cursor_id, wt.LPCWSTR)) or 0)


def current_cursor() -> tuple[int, int]:
    info = CursorInfo()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetCursorInfo(ctypes.byref(info)):
        return 0, 0
    return int(info.hCursor or 0), int(info.flags)


def bitmap_data(hdc, bitmap) -> tuple[bytes, int, int, int]:
    details = Bitmap()
    if not bitmap or not gdi32.GetObjectW(
            bitmap, ctypes.sizeof(details), ctypes.byref(details)):
        return b"", 0, 0, 0
    width = int(details.bmWidth)
    height = abs(int(details.bmHeight))
    bit_count = int(details.bmBitsPixel)
    if width <= 0 or height <= 0 or bit_count <= 0:
        return b"", 0, 0, 0
    stride = ((width * bit_count + 31) // 32) * 4
    size = stride * height
    buffer = (ctypes.c_ubyte * size)()
    info = BitmapInfo()
    info.bmiHeader.biSize = ctypes.sizeof(BitmapInfoHeader)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = height
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = bit_count
    info.bmiHeader.biCompression = 0
    copied = gdi32.GetDIBits(
        hdc, bitmap, 0, height, buffer, ctypes.byref(info), 0)
    if copied != height:
        return b"", width, height, bit_count
    return bytes(buffer), width, height, bit_count


def cursor_descriptor(handle: int) -> tuple[str, bool]:
    if not handle:
        return "", True
    icon = IconInfo()
    if not user32.GetIconInfo(handle, ctypes.byref(icon)):
        return "", False
    try:
        hdc = gdi32.CreateCompatibleDC(None)
        if not hdc:
            return "", False
        try:
            mask, mask_width, mask_height, mask_bits = bitmap_data(
                hdc, icon.hbmMask)
            color, color_width, color_height, color_bits = bitmap_data(
                hdc, icon.hbmColor)
        finally:
            gdi32.DeleteDC(hdc)
        digest = hashlib.sha256()
        digest.update(
            repr((
                mask_width, mask_height, mask_bits,
                color_width, color_height, color_bits,
            )).encode("ascii"))
        digest.update(mask)
        digest.update(color)
        transparent = bool(
            mask and mask_bits == 1 and
            all(value == 0xFF for value in mask))
        return digest.hexdigest(), transparent
    finally:
        if icon.hbmMask:
            gdi32.DeleteObject(icon.hbmMask)
        if icon.hbmColor:
            gdi32.DeleteObject(icon.hbmColor)


class CursorSampler(threading.Thread):
    def __init__(self, proxy: int = 0):
        super().__init__(daemon=True)
        self.stop_event = threading.Event()
        self.proxy = proxy
        self.samples: list[
            tuple[float, int, int, str, bool, str, str]
        ] = []

    def run(self) -> None:
        last_state = None
        last_sample_state = None
        last_image_check = 0.0
        while not self.stop_event.is_set():
            info = CursorInfo()
            info.cbSize = ctypes.sizeof(info)
            if not user32.GetCursorInfo(ctypes.byref(info)):
                time.sleep(0.0002)
                continue
            handle = int(info.hCursor or 0)
            flags = int(info.flags)
            target = user32.WindowFromPoint(info.ptScreenPos)
            target_class = class_name(target)
            state = (handle, flags)
            now = time.perf_counter()
            if (state != last_state or now - last_image_check >= 0.002 or
                    target_class != (
                        last_sample_state[4] if last_sample_state else "")):
                descriptor, transparent = cursor_descriptor(handle)
                proxy_descriptor = ""
                if self.proxy:
                    proxy_cursor = int(
                        user32.GetClassLongPtrW(self.proxy, -12) or 0)
                    proxy_descriptor, proxy_transparent = cursor_descriptor(
                        proxy_cursor)
                    if proxy_transparent:
                        proxy_descriptor = ""
                sample_state = (
                    handle, flags, descriptor, transparent, target_class,
                    proxy_descriptor)
                if sample_state != last_sample_state:
                    self.samples.append((
                        now, handle, flags, descriptor, transparent,
                        target_class, proxy_descriptor))
                    last_sample_state = sample_state
                last_state = state
                last_image_check = now
            time.sleep(0.0002)

    def stop(self) -> None:
        self.stop_event.set()
        self.join(timeout=1.0)


class EditProbeWindow(threading.Thread):
    def __init__(self, ibeam: int):
        super().__init__(daemon=True)
        self.ibeam = ibeam
        self.ready = threading.Event()
        self.hwnd = 0
        self.setcursor_calls = 0
        self.class_name = f"LiveZoomCursorProbe_{id(self):x}"
        self.instance = ctypes.windll.kernel32.GetModuleHandleW(None)
        self.wndproc_ref = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM
        )(self._wndproc)

    def _wndproc(self, hwnd, message, wparam, lparam):
        if message == 0x0020:  # WM_SETCURSOR
            self.setcursor_calls += 1
            user32.SetCursor(self.ibeam)
            return 1
        if message == 0x0010:  # WM_CLOSE
            user32.DestroyWindow(hwnd)
            return 0
        if message == 0x0002:  # WM_DESTROY
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def run(self) -> None:
        window_class = WndClass()
        window_class.style = 0x0003  # CS_HREDRAW | CS_VREDRAW
        window_class.lpfnWndProc = ctypes.cast(
            self.wndproc_ref, ctypes.c_void_p)
        window_class.hInstance = self.instance
        window_class.hCursor = self.ibeam
        window_class.hbrBackground = 6  # COLOR_WINDOW + 1
        window_class.lpszClassName = self.class_name
        user32.RegisterClassW(ctypes.byref(window_class))
        style = 0x10CF0000  # WS_OVERLAPPEDWINDOW | WS_VISIBLE
        self.hwnd = int(user32.CreateWindowExW(
            0x00000008, self.class_name, "LiveZoom IBeam Probe", style,
            160, 160, 900, 520, None, None,
            self.instance, None) or 0)
        if self.hwnd:
            user32.ShowWindow(self.hwnd, 5)
            user32.UpdateWindow(self.hwnd)
        self.ready.set()
        if not self.hwnd:
            return
        message = wt.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))
        user32.UnregisterClassW(self.class_name, self.instance)

    def stop(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, 0x0010, 0, 0)  # WM_CLOSE
        self.join(timeout=1.0)


def wait_for_cursor(expected: int, timeout: float) -> int:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        actual, _ = current_cursor()
        if actual == expected:
            return actual
        time.sleep(0.005)
    return current_cursor()[0]


def find_proxy(pid: int) -> int:
    rows = []
    callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def collect(hwnd, _):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if (owner.value == pid and
                class_name(hwnd).startswith("livezoom_edge_proxy_")):
            rows.append(int(hwnd))
        return True

    callback = callback_type(collect)
    user32.EnumWindows(callback, 0)
    return rows[-1] if rows else 0


def proxy_has_ibeam(proxy: int, ibeam_descriptor: str) -> bool:
    handle = int(user32.GetClassLongPtrW(proxy, -12) or 0)
    descriptor, transparent = cursor_descriptor(handle)
    return not transparent and descriptor == ibeam_descriptor


def send_window_cursor_message(hwnd: int) -> None:
    result = ctypes.c_size_t()
    user32.SendMessageTimeoutW(
        hwnd, 0x0020, hwnd, 0x02000001, 0x0002, 100,
        ctypes.byref(result))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", default="livezoom_cursor.log")
    parser.add_argument(
        "--target", choices=("edit", "terminal", "conhost"), default="edit")
    parser.add_argument("--lens-pid", type=int)
    parser.add_argument("--keep-lens", action="store_true")
    args = parser.parse_args()

    lens = None
    sampler = None
    editor = None
    try:
        lens, lens_rect = choose_lens(args.lens_pid)
        arrow = standard_cursor(IDC_ARROW)
        ibeam = standard_cursor(IDC_IBEAM)
        if not arrow or not ibeam:
            raise RuntimeError("failed to load standard cursor handles")
        arrow_descriptor, _ = cursor_descriptor(arrow)
        ibeam_descriptor, _ = cursor_descriptor(ibeam)
        if not arrow_descriptor or not ibeam_descriptor:
            raise RuntimeError("failed to fingerprint standard cursors")
        if args.target == "edit":
            editor = EditProbeWindow(ibeam)
            editor.start()
            if not editor.ready.wait(timeout=2.0) or not editor.hwnd:
                raise RuntimeError("failed to create EDIT IBeam target")
            terminal = editor.hwnd
            terminal_class = "EDIT"
            terminal_rect = rect_of(terminal)
        else:
            terminal, terminal_class, terminal_pid, terminal_rect = (
                choose_terminal(args.target))
        proxy = find_proxy(args.lens_pid) if args.lens_pid else 0
        if not proxy:
            raise RuntimeError("recording proxy window was not found")

        user32.SetCursorPos(10, 10)
        time.sleep(0.3)
        user32.BringWindowToTop(terminal)
        user32.SetForegroundWindow(terminal)
        user32.SetWindowPos(
            lens, HWND_TOPMOST, -800, -800, 0, 0,
            SWP_NOSIZE | SWP_NOACTIVATE)
        time.sleep(0.3)

        target_x = terminal_rect.left + (
            terminal_rect.right - terminal_rect.left) * 2 // 3
        target_y = terminal_rect.top + (
            terminal_rect.bottom - terminal_rect.top) * 2 // 3
        exit_x = terminal_rect.left + (
            terminal_rect.right - terminal_rect.left) // 4
        exit_y = target_y

        target = user32.WindowFromPoint(wt.POINT(target_x, target_y))
        exit_target = user32.WindowFromPoint(wt.POINT(exit_x, exit_y))
        print(
            f"probe_target=0x{terminal:X}:{terminal_class} "
            f"inside_target=0x{target:X}:{class_name(target)} "
            f"exit_target=0x{exit_target:X}:{class_name(exit_target)}")

        # Establish a real IBeam at the text target before moving the pointer.
        user32.SetCursorPos(exit_x, exit_y)
        time.sleep(0.05)
        send_window_cursor_message(exit_target)
        source_before_lens = wait_for_cursor(ibeam, 0.2)
        if source_before_lens != ibeam:
            raise AssertionError(
                "failed to establish IBeam source: "
                f"expected=0x{ibeam:X} actual=0x{source_before_lens:X} "
                f"target=0x{exit_target:X}:{class_name(exit_target)} "
                f"wm_setcursor={editor.setcursor_calls if editor else 'n/a'}")

        # Center the lens around the destination without crossing it yet.
        lens_x = target_x - (lens_rect.right - lens_rect.left) // 2
        lens_y = target_y - (lens_rect.bottom - lens_rect.top) // 2
        user32.SetWindowPos(
            lens, HWND_TOPMOST, lens_x, lens_y, 0, 0,
            SWP_NOSIZE | SWP_NOACTIVATE)
        time.sleep(0.25)

        # Reassert IBeam immediately before the single jump into the lens.
        user32.SetCursorPos(exit_x, exit_y)
        time.sleep(0.05)
        send_window_cursor_message(exit_target)
        source_before_lens = wait_for_cursor(ibeam, 0.2)
        if source_before_lens != ibeam:
            raise AssertionError(
                "IBeam source changed while positioning the lens: "
                f"expected=0x{ibeam:X} actual=0x{source_before_lens:X}")

        # Cross the lens boundary into a known text target, then leave onto
        # another text target while remaining outside the lens circle.
        sampler = CursorSampler()
        sampler.start()
        lens_radius = (lens_rect.right - lens_rect.left) // 2
        boundary_x = target_x - lens_radius
        prehide_x = boundary_x - 12
        prehide_at = None
        enter_at = None
        direction = 1 if target_x >= exit_x else -1
        x = exit_x
        while (x - target_x) * direction < 0:
            now = time.perf_counter()
            if prehide_at is None and (x - prehide_x) * direction >= 0:
                prehide_at = now
            if enter_at is None and (x - boundary_x) * direction >= 0:
                enter_at = now
            user32.SetCursorPos(x, target_y)
            time.sleep(0.002)
            x += direction * 2
        if prehide_at is None:
            raise AssertionError("probe never reached the prehide boundary")
        if enter_at is None:
            enter_at = time.perf_counter()
        user32.SetCursorPos(target_x, target_y)
        time.sleep(0.8)
        inside_handle, inside_flags = current_cursor()
        inside_target = user32.WindowFromPoint(
            wt.POINT(target_x, target_y))
        if (not class_name(inside_target).startswith(
                "livezoom_edge_proxy_") or
                not proxy_has_ibeam(proxy, ibeam_descriptor)):
            raise AssertionError(
                "recording proxy did not retain the IBeam virtual cursor")
        exit_at = time.perf_counter()
        user32.SetCursorPos(exit_x, exit_y)
        time.sleep(1.0)
        restored_handle, restored_flags = current_cursor()
        samples = sampler.samples
        sampler.stop()
        sampler = None
        if restored_handle != ibeam:
            raise AssertionError(
                "IBeam was not restored after leaving the lens: "
                f"expected=0x{ibeam:X} actual=0x{restored_handle:X}")
        point = wt.POINT(exit_x, exit_y)
        target = user32.WindowFromPoint(point)
        print(
            f"arrow=0x{arrow:X} ibeam=0x{ibeam:X} "
            f"before_lens=0x{source_before_lens:X}")
        print(
            f"inside=0x{inside_handle:X} flags={inside_flags} "
            f"restored=0x{restored_handle:X} flags={restored_flags} "
            f"exit_target=0x{target:X} class={class_name(target)!r}")

        if not samples:
            raise AssertionError("cursor transition sampler produced no samples")
        visible_arrows = [
            sample for sample in samples
            if sample[2] & 1 and sample[3] == arrow_descriptor
        ]
        if visible_arrows:
            detail = ", ".join(
                f"{timestamp - enter_at:.3f}s:0x{handle:X}"
                for timestamp, handle, _flags, _digest, _transparent,
                _target_class
                in visible_arrows[:8])
            raise AssertionError(
                "visible default arrow during cursor transition: " + detail)
        hidden_samples = [
            sample for sample in samples
            if prehide_at <= sample[0] <= exit_at and
            sample[5].startswith("livezoom_edge_proxy_")
        ]
        if not hidden_samples:
            raise AssertionError("cursor was never hidden after lens entry")
        ownership_samples = [
            sample for sample in samples
            if prehide_at <= sample[0] <= exit_at and
            sample[5].startswith("livezoom_edge_proxy_")
        ]
        if not ownership_samples:
            raise AssertionError("proxy never acquired the cursor")
        ownership_at = ownership_samples[0][0]
        hidden_after_ownership = [
            sample for sample in hidden_samples
            if sample[0] >= ownership_at
        ]
        if not hidden_after_ownership:
            raise AssertionError("cursor never hid after proxy ownership")
        hide_latency = hidden_after_ownership[0][0] - ownership_at
        if hide_latency > 0.035:
            raise AssertionError(
                f"cursor hide was delayed by {hide_latency * 1000:.1f}ms")
        restored_samples = [
            sample for sample in samples
            if sample[0] >= exit_at and sample[2] & 1 and
            sample[3] == ibeam_descriptor
        ]
        if not restored_samples:
            raise AssertionError("visible IBeam was not sampled after exit")
        restore_latency = restored_samples[0][0] - exit_at
        if restore_latency > 0.150:
            raise AssertionError(
                f"IBeam restore was delayed by {restore_latency * 1000:.1f}ms")

        print(
            "PASS: IBeam source preserved; "
            f"hide={hide_latency * 1000:.1f}ms "
            f"restore={restore_latency * 1000:.1f}ms")
        return 0
    finally:
        if sampler is not None:
            sampler.stop()
        user32.SetCursorPos(10, 10)
        user32.SystemParametersInfoW(0x0057, 0, None, 0)
        if editor is not None:
            editor.stop()
        if lens is not None and not args.keep_lens:
            gui_thread = user32.GetWindowThreadProcessId(lens, None)
            if gui_thread:
                user32.PostThreadMessageW(gui_thread, 0x0012, 0, 0)
                time.sleep(0.8)
            user32.SystemParametersInfoW(0x0057, 0, None, 0)


if __name__ == "__main__":
    raise SystemExit(main())
