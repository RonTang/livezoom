"""
livezoom.test.py — Windows 桌面放大镜实验版。

WGC 采集桌面，WebView2 Canvas 显示放大内容；支持托盘、全局快捷键、
PPT 全屏联动、录屏可见模式和真实光标动画。
录屏可见模式包含高速边沿 proxy、预测走廊、一次性补救锁、光标状态确认
及离开交接；tooltip 包含透明重悬停循环修复。

运行: python livezoom.test.py
提权: python livezoom.test.py --admin
快捷键: Ctrl+Alt+H 显示/隐藏；Ctrl+Alt+M PPT 全屏期间临时唤醒
配置: 修改下方 CFG；更新日志见 README.md 的“更新日志”分区。
"""

# pyright: reportUnreachableCode=false
# ↑ 库将 run() 标注为 NoReturn，导致 finally 被误报不可达（实际 terminate 后正常返回）。
# 治本：改 pyminiwebview 的 run() 标注后，本行即可删除。

__version__ = "0.34.60"

import base64
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import queue
import random
import subprocess
import sys
import threading
import time
import traceback
import winreg
import zlib
from array import array
from collections import OrderedDict, deque
from contextlib import ExitStack

_NATIVE_ERRORS = (OSError, AttributeError, TypeError, ValueError, RuntimeError,
                  ctypes.ArgumentError)

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

# Win32 函数签名（必须在创建任何窗口之前设置好）
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCapture.argtypes = []
user32.GetCapture.restype = wt.HWND
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wt.BOOL
user32.ClipCursor.argtypes = [ctypes.c_void_p]
user32.ClipCursor.restype = wt.BOOL
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetClassLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetClassLongPtrW.restype = ctypes.c_ssize_t
user32.GetClassLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetClassLongPtrW.restype = ctypes.c_ssize_t
user32.SetCursor.argtypes = [wt.HANDLE]
user32.SetCursor.restype = wt.HANDLE
user32.GetCursor.argtypes = []
user32.GetCursor.restype = wt.HANDLE
user32.LoadCursorW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
user32.LoadCursorW.restype = wt.HANDLE
user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT,
                              ctypes.c_int, ctypes.c_int, wt.UINT]
user32.LoadImageW.restype = wt.HANDLE
user32.CreateCursor.argtypes = [wt.HINSTANCE, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
user32.CreateCursor.restype = wt.HANDLE
user32.SetSystemCursor.argtypes = [wt.HANDLE, wt.DWORD]
user32.SetSystemCursor.restype = wt.BOOL
user32.DestroyCursor.argtypes = [wt.HANDLE]
user32.DestroyCursor.restype = wt.BOOL
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
user32.SystemParametersInfoW.restype = wt.BOOL
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindow.restype = wt.HWND
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetShellWindow.argtypes = []
user32.GetShellWindow.restype = wt.HWND
user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
user32.PrintWindow.restype = wt.BOOL
user32.EnumWindows.argtypes = [ctypes.c_void_p, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL
user32.EnumChildWindows.argtypes = [wt.HWND, ctypes.c_void_p, wt.LPARAM]
user32.EnumChildWindows.restype = wt.BOOL
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
user32.GetLayeredWindowAttributes.argtypes = [
    wt.HWND, ctypes.POINTER(wt.DWORD),
    ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(wt.DWORD)]
user32.GetLayeredWindowAttributes.restype = wt.BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL
user32.PaintDesktop.argtypes = [wt.HDC]
user32.PaintDesktop.restype = wt.BOOL
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.MonitorFromWindow.restype = wt.HANDLE
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromPoint.restype = wt.HANDLE
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.c_void_p]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]

gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.PatBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.DWORD]
gdi32.SaveDC.argtypes = [wt.HDC]
gdi32.SaveDC.restype = ctypes.c_int
gdi32.RestoreDC.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SelectClipRgn.argtypes = [wt.HDC, wt.HANDLE]
gdi32.CreateRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.CreateRectRgn.restype = wt.HANDLE
gdi32.SetViewportOrgEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT,
                            ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
gdi32.GetObjectW.argtypes = [wt.HGDIOBJ, ctypes.c_int, ctypes.c_void_p]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]

kernel32.OpenProcess.restype = wt.HANDLE
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD,
                                                ctypes.c_void_p, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.SetConsoleCtrlHandler.argtypes = [ctypes.c_void_p, wt.BOOL]
try:
    _psapi = ctypes.windll.psapi
    _psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]
except _NATIVE_ERRORS:
    _psapi = None


class ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("PageFaultCount", wt.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _rss_mb():
    """返回进程工作集（MB），读取失败返回 -1。"""
    if _psapi is None:
        return -1.0
    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if _psapi.GetProcessMemoryInfo(
            kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        return counters.WorkingSetSize / 1048576.0
    return -1.0


kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]

dwmapi = ctypes.windll.dwmapi
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

shell32 = ctypes.windll.shell32
shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.c_void_p]
shell32.IsUserAnAdmin.argtypes = []
shell32.IsUserAnAdmin.restype = wt.BOOL
shell32.ShellExecuteW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR,
                                   wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]
shell32.ShellExecuteW.restype = wt.HINSTANCE

user32.SetWindowDisplayAffinity.argtypes = [wt.HWND, wt.DWORD]
user32.SetWindowDisplayAffinity.restype = wt.BOOL
user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.DWORD, wt.BYTE, wt.DWORD]
user32.SetLayeredWindowAttributes.restype = wt.BOOL
user32.LoadIconW.restype = wt.HICON
user32.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
user32.RegisterClassW.restype = wt.ATOM
user32.RegisterClassW.argtypes = [ctypes.c_void_p]
user32.UnregisterClassW.argtypes = [wt.LPCWSTR, wt.HINSTANCE]
user32.UnregisterClassW.restype = wt.BOOL
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DestroyWindow.argtypes = [wt.HWND]
user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.restype = wt.BOOL
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, wt.UINT, wt.LPCWSTR]
user32.TrackPopupMenu.restype = ctypes.c_int
user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wt.HWND, ctypes.c_void_p]
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SendMessageTimeoutW.argtypes = [
    wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT,
    ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wt.BOOL
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, wt.HINSTANCE, wt.DWORD]
user32.SetWinEventHook.argtypes = [wt.UINT, wt.UINT, wt.HMODULE, ctypes.c_void_p,
                                   wt.DWORD, wt.DWORD, wt.DWORD]
user32.SetWinEventHook.restype = wt.HANDLE
user32.UnhookWinEvent.argtypes = [wt.HANDLE]
user32.UnhookWinEvent.restype = wt.BOOL
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetCursorInfo.argtypes = [ctypes.c_void_p]
user32.GetCursorInfo.restype = wt.BOOL
user32.CopyIcon.argtypes = [wt.HANDLE]
user32.CopyIcon.restype = wt.HANDLE
user32.SendInput.argtypes = [wt.UINT, ctypes.c_void_p, ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.GetIconInfo.argtypes = [wt.HANDLE, ctypes.c_void_p]
user32.DrawIconEx.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, wt.HANDLE,
                              ctypes.c_int, ctypes.c_int, wt.UINT,
                              wt.HANDLE, wt.UINT]
user32.DrawIconEx.restype = wt.BOOL
user32.TranslateMessage.argtypes = [ctypes.c_void_p]
user32.PeekMessageW.restype = wt.BOOL
user32.PeekMessageW.argtypes = [ctypes.c_void_p, wt.HWND, wt.UINT, wt.UINT, wt.UINT]
user32.DispatchMessageW.argtypes = [ctypes.c_void_p]

# DPI 感知：必须在创建窗口前调用（否则抓屏物理坐标与窗口逻辑尺寸错位）。
# Python 的清单可能已把进程锁为 Per-Monitor V1；此时进程级 API 返回 ACCESS_DENIED，
# 但 UI 线程仍可切到 V2。pyminiwebview 随后会识别该上下文，不再误报初始化失败。
if hasattr(user32, "SetThreadDpiAwarenessContext"):
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetThreadDpiAwarenessContext.restype = wt.HANDLE
_dpi_aware = False
if hasattr(user32, "SetProcessDpiAwarenessContext"):
    user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetProcessDpiAwarenessContext.restype = wt.BOOL
    _dpi_aware = bool(user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)))
    if not _dpi_aware and hasattr(user32, "SetThreadDpiAwarenessContext"):
        _dpi_aware = bool(user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)))
if not _dpi_aware:
    user32.SetProcessDPIAware()


def _enable_thread_per_monitor_v2():
    """进程清单锁为 V1 时，新建线程仍需各自切换到 V2，才能读写物理坐标。"""
    if hasattr(user32, "SetThreadDpiAwarenessContext"):
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))


CURSOR_LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "livezoom_cursor.log")
_cursor_log = None
_cursor_log_lock = threading.Lock()
_cursor_log_started = time.perf_counter()
_cursor_log_initialized = False


def _log_cursor(message):
    global _cursor_log, _cursor_log_initialized
    if not CFG.get("cursor_log", False):
        return
    with _cursor_log_lock:
        if not CFG.get("cursor_log", False):
            return
        if _cursor_log is None:
            mode = "a" if _cursor_log_initialized else "w"
            _cursor_log = open(CURSOR_LOG_PATH, mode, encoding="utf-8")
            _cursor_log_initialized = True
        elapsed = time.perf_counter() - _cursor_log_started
        _cursor_log.write(f"{elapsed:10.6f} tid={threading.get_native_id():5} {message}\n")
        _cursor_log.flush()


def _set_cursor_log_enabled(enabled):
    global _cursor_log
    with _cursor_log_lock:
        CFG["cursor_log"] = bool(enabled)
        if not enabled and _cursor_log is not None:
            _cursor_log.close()
            _cursor_log = None


def _close_cursor_log():
    global _cursor_log
    with _cursor_log_lock:
        if _cursor_log is not None:
            _cursor_log.close()
            _cursor_log = None


class _AsyncFileLog:
    def __init__(self, path):
        self.path = path
        self.started = time.perf_counter()
        self._queue = queue.Queue(maxsize=4096)
        self._dropped = 0
        self._closed = False
        self._thread = threading.Thread(
            target=self._run, name=f"async-log-{os.path.basename(path)}", daemon=True)
        self._thread.start()

    def write(self, message):
        if self._closed:
            return
        elapsed = time.perf_counter() - self.started
        line = f"{elapsed:10.6f} tid={threading.get_native_id():5} {message}\n"
        try:
            self._queue.put_nowait(line)
        except queue.Full:
            self._dropped += 1

    def _run(self):
        try:
            with open(self.path, "w", encoding="utf-8") as stream:
                stopped = False
                while not stopped:
                    item = self._queue.get()
                    if item is None:
                        break
                    batch = [item]
                    while len(batch) < 256:
                        try:
                            item = self._queue.get_nowait()
                        except queue.Empty:
                            break
                        if item is None:
                            stopped = True
                            break
                        batch.append(item)
                    stream.writelines(batch)
                    if self._dropped:
                        stream.write(f"[async-log] dropped={self._dropped}\n")
                        self._dropped = 0
                    stream.flush()
        except OSError as exc:
            print(f"[async-log] {self.path}: {exc}", flush=True)

    def close(self):
        self._closed = True
        try:
            self._queue.put(None, timeout=2.0)
        except queue.Full:
            pass
        self._thread.join(timeout=2.0)


WORD_SUBMENU_LOG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "livezoom_word_submenu.log")
_word_submenu_log = None
_word_submenu_log_lock = threading.Lock()


def _log_word_submenu(message):
    global _word_submenu_log
    with _word_submenu_log_lock:
        if _word_submenu_log is None:
            _word_submenu_log = _AsyncFileLog(WORD_SUBMENU_LOG_PATH)
        _word_submenu_log.write(message)


def _close_word_submenu_log():
    global _word_submenu_log
    with _word_submenu_log_lock:
        logger, _word_submenu_log = _word_submenu_log, None
    if logger is not None:
        logger.close()


TOOLTIP_LOG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "livezoom_tooltip.log")
_tooltip_log = None
_tooltip_log_lock = threading.Lock()


def _log_tooltip(message):
    global _tooltip_log
    with _tooltip_log_lock:
        if _tooltip_log is None:
            _tooltip_log = _AsyncFileLog(TOOLTIP_LOG_PATH)
        _tooltip_log.write(message)


def _close_tooltip_log():
    global _tooltip_log
    with _tooltip_log_lock:
        logger, _tooltip_log = _tooltip_log, None
    if logger is not None:
        logger.close()


# Windows 默认定时器分辨率 15.6ms，会让 time.sleep(21ms) 睡到 30~40ms，拖垮抓帧节拍。
# 提到 1ms 后高频态才能真正按 fps 跑满；退出时恢复。
winmm = ctypes.windll.winmm
winmm.timeBeginPeriod(1)

_unraisable_orig = sys.unraisablehook
def _unraisable_quiet(args):
    """send 在原生消息循环的 ctypes 回调边界内执行，Ctrl+C 若在 trampoline 入口
    （send 的 try 生效前）被投递，会以 unraisable 形式打印 traceback。
    退出阶段的 KeyboardInterrupt 一律静默；其余异常走默认 hook。"""
    if args.exc_type is KeyboardInterrupt:
        print("[exit] unraisable KeyboardInterrupt 已拦截", flush=True)
        return
    _unraisable_orig(args)
sys.unraisablehook = _unraisable_quiet

# 防 Chromium 遮挡后台化：红果等 topmost 应用前台时，遮挡追踪器按矩形判定本窗口
# "被完全遮挡"，渲染器被后台化——JS 照跑、帧照收，但合成器停帧（画面冻结、日志全绿）。
# WebView2 在浏览器进程启动时读取此环境变量，须在创建 WebView 之前设置。
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
    "--disable-backgrounding-occluded-windows "   # 关键：被遮挡也不后台化
    "--disable-backgrounding-timer-throttling "
    "--disable-renderer-backgrounding"
)

class _PixelBuffer:
    """固定大小 BGRA 缓冲；底层内存永不移动，可跨线程交替发布。"""
    __slots__ = ("w", "h", "data", "view", "_cview", "address")

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.data = bytearray(w * h * 4)
        self.view = memoryview(self.data)
        self._cview = (ctypes.c_ubyte * len(self.data)).from_buffer(self.data)
        self.address = ctypes.addressof(self._cview)


_BIT_ONE = tuple(bytes((value >> bit) & 1 for bit in range(7, -1, -1))
                 for value in range(256))
_BIT_ZERO = tuple(bytes(1 - ((value >> bit) & 1) for bit in range(7, -1, -1))
                  for value in range(256))

import pyminiwebview
from pyminiwebview_win32 import FramelessWindow, set_click_through as set_native_click_through
from pyminiwebview_helpers import call_js

# ------------------------- 配置 -------------------------
DMIN = 150                     # 可见区域最小宽度/直径（物理像素）
DMAX = 800                     # 普通模式宿主窗口尺寸；可见区域由 CFG["diameter"] 经 CSS 缩放

CFG = {
    "diameter": 800,            # 圆形直径或矩形宽度（物理像素）：150~800，经 transform 缩放实现
    "rect_height": 800,          # 默认方形可见区域；右键拖动后保存独立高度
    "shape": "rectangle",       # 默认方形；托盘可切换 circle
    "zoom": 2.0,                # 放大倍数
    "border_width": 3,          # 0 = 无边框
    "border_color": "#FF3B30",  # 边框颜色
    "border_style": "solid",    # solid / dashed / dotted
    "fps": 60,                  # 抓屏帧率
    "smoothing": True,          # 平滑放大（False = 像素块模式，整数倍放大时更锐利）
    "encode": "auto",           # raw | deflate | auto(默认)；deflate= zlib L1，文字内容最优；
                            # auto=先探测 10 帧锁定，之后每 900 帧重探（内容类型可能变）
    "perf_log": True,           # 每 300 帧打印各阶段耗时，实机调优用
    "filter_fps": 30,           # 镜头下方窗口的后台重绘帧率；前台鼠标抓帧不等待重绘
    "filter_margin": 192,       # 背景帧四周预抓余量（物理像素）：覆盖背景刷新与拖动位移
    "filter_mask_margin": 192,  # 遮挡区扩边（物理像素）：覆盖 WGC 帧相对当前窗口的时延
    "exclude_from_capture": False, # 默认录屏可见；
                                # False=保持 WDA_NONE，重叠区用 PrintWindow 实时重建镜头下方内容
    "capture_border": False,      # WGC 采集时屏幕四周的黄色提示边框；托盘可切换
    "low_interval": 0.2,        # 低频抓帧间隔（秒）：鼠标静止且无变化时每这么久抓一帧
    "stable_delay": 0.5,        # high→low 所需连续静默时长；变化会重新计时，防周期闪烁来回切换
    "sentinel_block_px": 32,    # 哨兵目标块边长（源像素）：grid=clamp(ceil(w/块长),2,grid_max)
                                # 块尺寸随镜头宽度恒定——块太大漏检小变化（光标占块面积比骤降）
    "sentinel_grid_max": 16,    # grid 上限：块数=grid²、总采样=块数×每块点数，CPU 随之增长
    "sentinel_samples": 2,      # 高频态每块基础采样（30Hz  regime，必须省 CPU）
    "sentinel_hot_bonus": 4,    # 热区额外采样点数上限（0=关闭热度偏置，纯均匀采样）
    "scale": "gllanczos",       # 默认 GL-Lanczos+USM（PIL 管线的 WebGL 复刻，画质等价、
                                # 像素重活在浏览器进程、零依赖）；当前 WebGL 档失败时尝试
                                # 另一档，GL-Lanczos/NIS 均不可用才自动回退 JS 平滑

    "marker": "cursor",           # cursor=当前坐标合成真实光标（含动画）| cross=红十 | none=无
    "show_cursor": True,          # 当前坐标单次合成真实光标；截图不含原生光标
    "hide_system_cursor": True,   # 默认进入可见区域时隐藏系统真实指针；放大画面内的光标不受影响
    "cursor_log": False,          # 光标诊断日志；默认关闭，避免高频写入影响切换时序，托盘可开启
}
DRAG_VK = 0x12                  # 按住临时取消穿透以便拖动：0x12=Alt 0x11=Ctrl 0x10=Shift 0x14=CapsLock
_DRAG_KEY_ALIASES = {           # LL 钩子通常报告左右键，而非通用修饰键
    0x10: {0x10, 0xA0, 0xA1},  # Shift / LShift / RShift
    0x11: {0x11, 0xA2, 0xA3},  # Ctrl / LControl / RControl
    0x12: {0x12, 0xA4, 0xA5},  # Alt / LMenu / RMenu
}


def _drag_modifier_held():
    return any(bool(user32.GetAsyncKeyState(vk) & 0x8000)
               for vk in _DRAG_KEY_ALIASES.get(DRAG_VK, {DRAG_VK}))


def _restore_system_cursors_best_effort():
    """异常退出兜底：即使业务清理未完成，也重载并刷新用户系统指针。"""
    try:
        user32.SystemParametersInfoW(0x0057, 0, None, 0)   # SPI_SETCURSORS
        point = wt.POINT()
        if user32.GetCursorPos(ctypes.byref(point)):
            user32.SetCursorPos(point.x, point.y)
    except _NATIVE_ERRORS:
        pass


HOTKEY_TOGGLE = 1               # Ctrl+Alt+H  显示 / 隐藏（非 PPT 全屏状态下）
HOTKEY_WAKE   = 2               # Ctrl+Alt+M  PPT 全屏期间临时唤醒
PPT_PROCESSES = {"powerpnt.exe", "wpp.exe"}   # PPT / WPS 演示
SYSTEM_CURSOR_IDS = (32512, 32513, 32514, 32515, 32516, 32642, 32643,
                     32644, 32645, 32646, 32648, 32649, 32650, 32651)
SYSTEM_CURSOR_NAMES = dict(zip(SYSTEM_CURSOR_IDS, (
    "Arrow", "IBeam", "Wait", "Crosshair", "UpArrow", "SizeNWSE", "SizeNESW",
    "SizeWE", "SizeNS", "SizeAll", "No", "Hand", "AppStarting", "Help")))
RECORDING_CURSOR_IDS = SYSTEM_CURSOR_IDS + (32631,)
RECORDING_CURSOR_KEY = r"Control Panel\Cursors"
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
VK_H, VK_M = 0x48, 0x4D
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
GW_HWNDPREV = 3                # Z 序中紧邻当前窗口上方的窗口
GA_ROOT = 2                    # GetAncestor：顶层根窗口
HWND_TOP = 0                   # 同组内 Z 序第一
SWP_NOZORDER, SWP_NOACTIVATE, SWP_NOSIZE, SWP_NOMOVE = 0x0004, 0x0010, 0x0001, 0x0002

# ------------------------- GDI 抓屏 -------------------------
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]

class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]

class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD), ("szDevice", wt.WCHAR * 32)]

class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD),
                ("hCursor", wt.HANDLE), ("ptScreenPos", wt.POINT)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("mi", MOUSEINPUT)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wt.BOOL), ("xHotspot", wt.DWORD), ("yHotspot", wt.DWORD),
                ("hbmMask", wt.HBITMAP), ("hbmColor", wt.HBITMAP)]

class BITMAP(ctypes.Structure):
    _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long),
                ("bmHeight", ctypes.c_long), ("bmWidthBytes", ctypes.c_long),
                ("bmPlanes", wt.WORD), ("bmBitsPixel", wt.WORD), ("bmBits", ctypes.c_void_p)]

class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", wt.BYTE * 8)]


class MAGIMAGEHEADER(ctypes.Structure):
    _fields_ = [("width", wt.UINT), ("height", wt.UINT), ("format", GUID),
                ("stride", wt.UINT), ("offset", wt.UINT), ("cbSize", ctypes.c_size_t)]


class MAGTRANSFORM(ctypes.Structure):
    _fields_ = [("m", ctypes.c_float * 9)]


_MAG_CALLBACK = ctypes.WINFUNCTYPE(
    wt.BOOL, wt.HWND, ctypes.c_void_p, MAGIMAGEHEADER, ctypes.c_void_p,
    MAGIMAGEHEADER, wt.RECT, wt.RECT, wt.HANDLE)
_mag = ctypes.windll.Magnification
_mag.MagInitialize.argtypes = []
_mag.MagInitialize.restype = wt.BOOL
_mag.MagUninitialize.argtypes = []
_mag.MagUninitialize.restype = wt.BOOL
_mag.MagShowSystemCursor.argtypes = [wt.BOOL]
_mag.MagShowSystemCursor.restype = wt.BOOL
_mag.MagSetWindowSource.argtypes = [wt.HWND, wt.RECT]
_mag.MagSetWindowSource.restype = wt.BOOL
_mag.MagSetWindowTransform.argtypes = [wt.HWND, ctypes.POINTER(MAGTRANSFORM)]
_mag.MagSetWindowTransform.restype = wt.BOOL
_mag.MagSetWindowFilterList.argtypes = [wt.HWND, wt.DWORD, ctypes.c_int,
                                        ctypes.POINTER(wt.HWND)]
_mag.MagSetWindowFilterList.restype = wt.BOOL
_mag.MagSetImageScalingCallback.argtypes = [wt.HWND, ctypes.c_void_p]
_mag.MagSetImageScalingCallback.restype = wt.BOOL


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT),
                ("uFlags", wt.UINT), ("uCallbackMessage", wt.UINT),
                ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD),
                ("szInfo", wt.WCHAR * 256), ("uTimeoutOrVersion", wt.UINT),
                ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", GUID), ("hBalloonIcon", wt.HICON)]

class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HANDLE),   # wintypes 无 HCURSOR/HBRUSH，用 HANDLE
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]

# ------------------------- 系统托盘 -------------------------
WM_QUIT = 0x0012
WM_TRAY = 0x0401
ID_TRAY_TOGGLE, ID_TRAY_ZIN, ID_TRAY_ZOUT, ID_TRAY_DIN, ID_TRAY_DOUT, \
    ID_TRAY_ENC, ID_TRAY_SCALE, ID_TRAY_SMOOTH, ID_TRAY_MARKER, ID_TRAY_WAKE, ID_TRAY_CURSOR, \
    ID_TRAY_EXCLUDE, ID_TRAY_BORDER, ID_TRAY_HIDE_CURSOR, ID_TRAY_SHAPE, ID_TRAY_LOG, ID_TRAY_EXIT = \
    1001, 1002, 1003, 1004, 1005, 1007, 1008, 1009, 1010, 1011, 1012, 1013, 1014, 1015, 1016, 1017, 1006
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04
NIM_ADD, NIM_DELETE = 0, 2

class TrayIcon:
    """原始 Win32 托盘图标（零第三方依赖）。
    左键单击触发 on_click()，右键弹出菜单，菜单项经 on_command(id) 回调。"""
    _wp = None   # wndproc 必须类级持有防 GC

    def __init__(self, tip, on_click, on_command, on_build_menu=None):
        self.on_click = on_click
        self.on_command = on_command
        self.on_build_menu = on_build_menu   # 可选：右键建菜单时追加自定义项
        self._commands = deque()
        TrayIcon._wp = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT,
                                          wt.WPARAM, wt.LPARAM)(self._wndproc)
        inst = kernel32.GetModuleHandleW(None)
        cls = WNDCLASSW()
        cls.lpfnWndProc = ctypes.cast(TrayIcon._wp, ctypes.c_void_p)
        cls.hInstance = inst
        cls.lpszClassName = "livezoom_tray_v1"
        if not user32.RegisterClassW(ctypes.byref(cls)):
            raise ctypes.WinError(descr="RegisterClassW 失败")
        # 隐藏工具窗口：弹出菜单时临时显示，确保菜单能取得前台鼠标跟踪。
        self.hwnd = user32.CreateWindowExW(
            0x00000080, "livezoom_tray_v1", "", 0x80000000,
            -32000, -32000, 1, 1, None, None, inst, None)
        if not self.hwnd:
            raise ctypes.WinError(descr="CreateWindowExW 失败")
        self.icon = user32.LoadIconW(None, wt.LPCWSTR(0x7F00))   # IDI_APPLICATION=0x7F00（0x7F02 是问号）
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self.icon
        nid.szTip = tip[:127]
        if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None
            raise ctypes.WinError(descr="Shell_NotifyIconW 失败")

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAY:
            if lparam == 0x0202:                       # WM_LBUTTONUP
                try:
                    self.on_click()
                except BaseException:
                    print("[tray] 左键回调异常", flush=True)
                    traceback.print_exc()
            elif lparam == 0x0205:                     # WM_RBUTTONUP
                pt = wt.POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                menu = user32.CreatePopupMenu()
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_TOGGLE, "显示 / 隐藏\tCtrl+Alt+H")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_WAKE, "PPT 全屏唤醒\tCtrl+Alt+M")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_ZIN, "放大 +0.5")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_ZOUT, "缩小 -0.5")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_DIN, "放大镜加大 +50")
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_DOUT, "放大镜缩小 -50")
                if self.on_build_menu:
                    self.on_build_menu(menu)
                user32.AppendMenuW(menu, 0x0800, 0, None)            # MF_SEPARATOR
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_EXIT, "退出")
                user32.ShowWindow(hwnd, 5)  # SW_SHOW
                user32.SetForegroundWindow(hwnd)
                try:
                    cmd = user32.TrackPopupMenu(
                        menu, 0x01AA,  # RETURNCMD|NONOTIFY|RIGHTBUTTON|RIGHTALIGN|BOTTOMALIGN
                        pt.x, pt.y, 0, hwnd, None)
                    user32.PostMessageW(hwnd, 0x0000, 0, 0)  # WM_NULL：让菜单正确消失
                finally:
                    user32.ShowWindow(hwnd, 0)  # SW_HIDE
                    user32.DestroyMenu(menu)
                if cmd:
                    self._commands.append(cmd)
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def dispatch_commands(self):
        # 不在 Win32 窗口回调内调用 view.dispatch，避免原生消息循环重入卡死。
        while self._commands:
            cmd = self._commands.popleft()
            try:
                self.on_command(cmd)
            except BaseException:
                print(f"[tray] 菜单命令 {cmd} 异常", flush=True)
                traceback.print_exc()

    def close(self):
        if not self.hwnd:
            return
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        user32.DestroyWindow(self.hwnd)
        self.hwnd = None

# ------------------------- LL 键盘钩子（热键兜底） -------------------------
_LL_HOOK = None
_ll_cb_ref = None
_MOUSE_LL_HOOK = None
_mouse_ll_cb_ref = None
OFFICE_WATCH_INTERVAL_SECONDS = 0.002
_POINTER_INPUT_EVENTS = {
    0x0201,  # WM_LBUTTONDOWN
    0x0202,  # WM_LBUTTONUP
    0x0204,  # WM_RBUTTONDOWN
    0x0205,  # WM_RBUTTONUP
}
_POINTER_EVENT_NAMES = {
    0x0201: "LDOWN",
    0x0202: "LUP",
    0x0204: "RDOWN",
    0x0205: "RUP",
}

def install_ll_hook(on_key, on_alt=None):
    """WH_KEYBOARD_LL 全局键盘钩子：RegisterHotKey 不可用时兜底。
    on_key(vk) 在 Ctrl+Alt+H / Ctrl+Alt+M 首次按下时触发（与 MOD_NOREPEAT 一致）；
    on_alt(pressed) 在拖动键按下/抬起瞬间触发，支持左右修饰键。"""
    global _LL_HOOK, _ll_cb_ref
    drag_keys = _DRAG_KEY_ALIASES.get(DRAG_VK, {DRAG_VK})
    hotkeys_down = set()

    def _proc(code, wparam, lparam):
        if code >= 0:
            vk = ctypes.cast(lparam, ctypes.POINTER(wt.DWORD)).contents.value
            is_down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            is_up = wparam in (WM_KEYUP, WM_SYSKEYUP)
            if on_alt is not None and vk in drag_keys and (is_down or is_up):
                on_alt(is_down)
            if vk in (VK_H, VK_M):
                if is_up:
                    hotkeys_down.discard(vk)
                elif is_down:
                    modifiers_down = (
                        bool(user32.GetAsyncKeyState(0x11) & 0x8000)
                        and bool(user32.GetAsyncKeyState(0x12) & 0x8000)
                    )
                    if modifiers_down and vk not in hotkeys_down:
                        hotkeys_down.add(vk)
                        on_key(vk)
        return user32.CallNextHookEx(_LL_HOOK, code, wparam, lparam)

    _ll_cb_ref = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                    wt.WPARAM, wt.LPARAM)(_proc)
    _LL_HOOK = user32.SetWindowsHookExW(13, ctypes.cast(_ll_cb_ref, ctypes.c_void_p),
                                        kernel32.GetModuleHandleW(None), 0)
    return bool(_LL_HOOK)


def install_mouse_ll_hook(on_button):
    """WH_MOUSE_LL：Office 点击后保持固定时长的镜头抬升。"""
    global _MOUSE_LL_HOOK, _mouse_ll_cb_ref

    def _proc(code, wparam, lparam):
        if code >= 0 and int(wparam) in _POINTER_INPUT_EVENTS:
            on_button(int(wparam))
        return user32.CallNextHookEx(
            _MOUSE_LL_HOOK, code, wparam, lparam)

    _mouse_ll_cb_ref = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)(_proc)
    _MOUSE_LL_HOOK = user32.SetWindowsHookExW(
        14, ctypes.cast(_mouse_ll_cb_ref, ctypes.c_void_p),
        kernel32.GetModuleHandleW(None), 0)
    return bool(_MOUSE_LL_HOOK)


class _PrintWindowCtx:
    """复用的 GDI 位图，供后台线程离屏渲染窗口或保存一帧重建结果。"""
    def __init__(self, screen):
        self.screen = screen
        self.mem = gdi32.CreateCompatibleDC(screen)
        self.bmp = None
        self.default_bmp = None
        self.w = self.h = 0
        self.pixels = None

    def ensure(self, w, h):
        if (w, h) == (self.w, self.h):
            return True
        bmp = gdi32.CreateCompatibleBitmap(self.screen, w, h)
        if not bmp:
            return False
        previous = gdi32.SelectObject(self.mem, bmp)
        if not previous:
            gdi32.DeleteObject(bmp)
            return False
        if self.default_bmp is None:
            self.default_bmp = previous
        if self.bmp:
            gdi32.DeleteObject(self.bmp)
        self.bmp = bmp
        self.w, self.h = w, h
        self.pixels = _PixelBuffer(w, h)
        return True

    def read(self):
        info = BITMAPINFO()
        hdr = info.bmiHeader
        hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hdr.biWidth = self.w
        hdr.biHeight = -self.h
        hdr.biPlanes = 1
        hdr.biBitCount = 32
        gdi32.GetDIBits(self.mem, self.bmp, 0, self.h, self.pixels.address,
                        ctypes.byref(info), 0)
        return self.pixels

    def render(self, hwnd):
        source_rect = wt.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(source_rect)):
            return None
        visible_rect = wt.RECT()
        hr = dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(visible_rect), ctypes.sizeof(visible_rect))
        if hr < 0:
            visible_rect = source_rect
        # PrintWindow 始终从完整窗口原点绘制；不可见边只在复制阶段按 DWM 可见矩形裁掉。
        w, h = source_rect.right - source_rect.left, source_rect.bottom - source_rect.top
        if w <= 0 or h <= 0 or not self.ensure(w, h):
            return None
        if not user32.PrintWindow(hwnd, self.mem, 0x00000002):
            return None
        return visible_rect, source_rect

    def close(self):
        if self.bmp:
            if self.default_bmp:
                gdi32.SelectObject(self.mem, self.default_bmp)
            gdi32.DeleteObject(self.bmp)
            self.bmp = None
        self.default_bmp = None
        gdi32.DeleteDC(self.mem)


def _is_non_rendering_system_overlay(hwnd):
    """TextInputHost 的覆盖窗会对 PrintWindow 返回成功但不绘制，不能拿空黑图覆盖桌面。"""
    title = _window_text(hwnd)
    if title not in ("Windows 输入体验", "Windows Input Experience"):
        return False
    class_name = (wt.WCHAR * 256)()
    user32.GetClassNameW(hwnd, class_name, len(class_name))
    return class_name.value == "Windows.UI.Core.CoreWindow"


def _is_cloaked_window(hwnd):
    """IsWindowVisible 不包含 DWM cloaked 状态；最小化应用的子窗口可能仍被误枚举。"""
    cloaked = wt.DWORD()
    hr = dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    return hr >= 0 and cloaked.value != 0


def _is_tooltip_window(hwnd):
    class_name = (wt.WCHAR * 256)()
    user32.GetClassNameW(hwnd, class_name, len(class_name))
    return class_name.value in (
        "tooltips_class32", "MicrosoftWindowsTooltip", "Net UI Tool Window",
        "Qt5QWindowToolTipSaveBits")


_OFFICE_PROCESS_NAMES = {"winword.exe", "wps.exe", "excel.exe"}
_OFFICE_PROCESS_CACHE = {}
_PROCESS_CACHE_TTL_SECONDS = 5.0
_OFFICE_MENU_EVENT_IDS = {
    0x8004,  # EVENT_OBJECT_REORDER
    0x8005,  # EVENT_OBJECT_FOCUS
    0x8006,  # EVENT_OBJECT_SELECTION
    0x800A,  # EVENT_OBJECT_STATECHANGE
    0x800B,  # EVENT_OBJECT_LOCATIONCHANGE
    0x8013,  # EVENT_OBJECT_INVOKED
}
_OFFICE_EVENT_NAMES = {
    0x8004: "REORDER",
    0x8005: "FOCUS",
    0x8006: "SELECTION",
    0x8007: "SELECTIONADD",
    0x8008: "SELECTIONREMOVE",
    0x8009: "SELECTIONWITHIN",
    0x800A: "STATECHANGE",
    0x800B: "LOCATIONCHANGE",
    0x800C: "NAMECHANGE",
    0x800D: "DESCRIPTIONCHANGE",
    0x800E: "VALUECHANGE",
    0x800F: "PARENTCHANGE",
    0x8010: "HELPCHANGE",
    0x8011: "DEFAULTACTIONCHANGE",
    0x8012: "ACCELERATORCHANGE",
    0x8013: "INVOKED",
}


def _process_exe_name(pid):
    pid = int(pid or 0)
    now = time.monotonic()
    cached = _OFFICE_PROCESS_CACHE.get(pid)
    if cached is not None and now - cached[0] < _PROCESS_CACHE_TTL_SECONDS:
        return cached[1]
    process_name = ""
    proc = kernel32.OpenProcess(0x1000, False, pid)
    if proc:
        try:
            name = (wt.WCHAR * 260)()
            size = wt.DWORD(260)
            if kernel32.QueryFullProcessImageNameW(
                    proc, 0, name, ctypes.byref(size)):
                process_name = name.value.rsplit("\\", 1)[-1].lower()
        finally:
            kernel32.CloseHandle(proc)
    _OFFICE_PROCESS_CACHE[pid] = (now, process_name)
    if len(_OFFICE_PROCESS_CACHE) > 512:
        for cached_pid, (cached_at, _) in list(_OFFICE_PROCESS_CACHE.items()):
            if now - cached_at >= _PROCESS_CACHE_TTL_SECONDS:
                _OFFICE_PROCESS_CACHE.pop(cached_pid, None)
        while len(_OFFICE_PROCESS_CACHE) > 512:
            _OFFICE_PROCESS_CACHE.pop(next(iter(_OFFICE_PROCESS_CACHE)))
    return process_name


def _window_text(hwnd, capacity=256, timeout_ms=50):
    title = (wt.WCHAR * capacity)()
    result = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(
            hwnd, 0x000D, capacity, ctypes.addressof(title),
            0x0002, timeout_ms, ctypes.byref(result)):
        return ""
    return title.value


def _window_is_office(hwnd):
    hwnd = int(hwnd or 0)
    if not hwnd:
        return False
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process_name = _process_exe_name(pid.value)
    # 窗口标题读取可能跨线程等待；进程名可判定时不再读标题。
    if process_name:
        return process_name in _OFFICE_PROCESS_NAMES
    title_l = _window_text(hwnd).lower()
    return ("microsoft word" in title_l or "microsoft excel" in title_l or
            "wps office" in title_l)


def _window_is_word(hwnd):
    hwnd = int(hwnd or 0)
    if not hwnd:
        return False
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return _process_exe_name(pid.value) == "winword.exe"


def _window_is_excel(hwnd):
    hwnd = int(hwnd or 0)
    if not hwnd:
        return False
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return _process_exe_name(pid.value) == "excel.exe"


def _word_window_diag(hwnd):
    hwnd = int(hwnd or 0)
    if not hwnd:
        return "0x0"
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    class_name = (wt.WCHAR * 256)()
    user32.GetClassNameW(hwnd, class_name, len(class_name))
    title = _window_text(hwnd)
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    style = user32.GetWindowLongPtrW(hwnd, -20) & 0xFFFFFFFF
    return (
        f"0x{hwnd:X} proc={_process_exe_name(pid.value)!r} pid={pid.value} "
        f"class={class_name.value!r} title={title!r} "
        f"visible={bool(user32.IsWindowVisible(hwnd))} "
        f"topmost={bool(style & 0x8)} ex=0x{style:08X} "
        f"rect=({rect.left},{rect.top},{rect.right},{rect.bottom})")


def _tooltip_window_diag(hwnd):
    hwnd = int(hwnd or 0)
    if not hwnd:
        return "hwnd=0x0"
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    class_name = (wt.WCHAR * 256)()
    user32.GetClassNameW(hwnd, class_name, len(class_name))
    title = _window_text(hwnd)
    root = int(user32.GetAncestor(hwnd, GA_ROOT) or hwnd)
    owner = int(user32.GetWindow(hwnd, 4) or 0)
    parent = int(user32.GetParent(hwnd) or 0)
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    window_style = user32.GetWindowLongPtrW(hwnd, -16) & 0xFFFFFFFF
    ex_style = user32.GetWindowLongPtrW(hwnd, -20) & 0xFFFFFFFF
    layered_text = "layered=False"
    if ex_style & WS_EX_LAYERED:
        color_key, alpha, flags = wt.DWORD(), ctypes.c_ubyte(), wt.DWORD()
        layered_ok = bool(user32.GetLayeredWindowAttributes(
            hwnd, ctypes.byref(color_key), ctypes.byref(alpha),
            ctypes.byref(flags)))
        layered_text = (
            f"layered={layered_ok} alpha={alpha.value} "
            f"lflags=0x{flags.value:08X} key=0x{color_key.value:08X}")
    return (
        f"hwnd=0x{hwnd:X} parent=0x{parent:X} root=0x{root:X} "
        f"owner=0x{owner:X} "
        f"proc={_process_exe_name(pid.value)!r} pid={pid.value} "
        f"class={class_name.value!r} title={title!r} "
        f"visible={bool(user32.IsWindowVisible(hwnd))} "
        f"cloaked={_is_cloaked_window(hwnd)} "
        f"topmost={bool(ex_style & 0x8)} style=0x{window_style:08X} "
        f"ex=0x{ex_style:08X} {layered_text} "
        f"rect=({rect.left},{rect.top},{rect.right},{rect.bottom})")


def _tooltip_event_candidate(hwnd):
    """日志候选：已知 tooltip 或 Word/Excel/WPS 的 SHOW/HIDE，未知类也先留证据。"""
    hwnd = int(hwnd or 0)
    if not hwnd:
        return False
    if _is_tooltip_window(hwnd):
        return True
    class_name = (wt.WCHAR * 256)()
    user32.GetClassNameW(hwnd, class_name, len(class_name))
    class_l = class_name.value.lower()
    if any(hint in class_l for hint in (
            "tooltip", "tool tip", "toolsavebits", "qtiplabel")):
        return True
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if _process_exe_name(pid.value) in _OFFICE_PROCESS_NAMES:
        return True
    root = int(user32.GetAncestor(hwnd, GA_ROOT) or hwnd)
    root_pid = wt.DWORD()
    user32.GetWindowThreadProcessId(root, ctypes.byref(root_pid))
    return _process_exe_name(root_pid.value) in _OFFICE_PROCESS_NAMES


def _cursor_target_info():
    point = wt.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        return None
    target = int(user32.WindowFromPoint(point) or 0)
    root = int(user32.GetAncestor(target, GA_ROOT) or target)
    return (
        point, target, root,
        _window_is_office(target) or _window_is_office(root))


def _is_lens_render_window_identity(hwnd):
    """识别 pyminiwebview 的独立 WebView 顶层窗口，不依赖其瞬时矩形。"""
    class_name = (wt.WCHAR * 256)()
    user32.GetClassNameW(hwnd, class_name, len(class_name))
    if not class_name.value.startswith("Chrome_WidgetWin_"):
        return False
    title = _window_text(hwnd)
    return title == "about:blank"


def _is_lens_render_window(hwnd, rect, known_hwnds=()):
    """识别镜头渲染窗；已缓存句柄不再受拖动期间矩形滞后的影响。"""
    if not _is_lens_render_window_identity(hwnd):
        return False
    if hwnd in known_hwnds:
        return True
    window_rect = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(window_rect)):
        return False
    # 拖动时宿主先移动，WebView 顶层窗口可能沿 X 方向晚几像素同步。
    # 完全相等判定会在这几毫秒漏掉渲染窗口，把红色边框重新采进镜头。
    tolerance = 8
    if hasattr(rect, "left"):
        host_left, host_top = rect.left, rect.top
        host_right, host_bottom = rect.right, rect.bottom
    else:
        host_left, host_top, host_right, host_bottom = rect
    host_width = host_right - host_left
    host_height = host_bottom - host_top
    window_width = window_rect.right - window_rect.left
    window_height = window_rect.bottom - window_rect.top
    return (
        abs(window_width - host_width) <= tolerance and
        abs(window_height - host_height) <= tolerance and
        abs(window_rect.left - host_left) <= tolerance and
        abs(window_rect.top - host_top) <= tolerance and
        abs(window_rect.right - host_right) <= tolerance and
        abs(window_rect.bottom - host_bottom) <= tolerance)


def _lens_exclusion_list(host, rect, extra_hwnds=(), known_render_hwnds=()):
    windows = [host]
    windows.extend(hwnd for hwnd in extra_hwnds if hwnd and hwnd not in windows)
    known = set(known_render_hwnds)
    callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def collect(hwnd, _):
        if (hwnd != host and hwnd not in windows and
                _is_lens_render_window(hwnd, rect, known)):
            windows.append(hwnd)
        return True
    cb = callback_type(collect)
    user32.EnumWindows(cb, 0)
    return windows


class _MagnificationCapture:
    """全透明离屏 Magnification 控件，返回排除镜头后的 DWM 合成背景。"""
    def __init__(self, get_host, get_proxy=None, get_render_hwnds=None):
        self.get_host = get_host
        self.get_proxy = get_proxy
        self.get_render_hwnds = get_render_hwnds
        self.ok = False
        self.host = self.mag = None
        self._callback = _MAG_CALLBACK(self._on_frame)
        self._lock = threading.Lock()
        self._backs: list[_PixelBuffer | None] = [None, None]
        self._back_index = 0
        self._latest = None
        self._latest_rect = None
        self._active_rect = None
        self._waiting = False
        self._frame_ready = False

    def open(self):
        inst = kernel32.GetModuleHandleW(None)
        ex_style = 0x00080000 | 0x00000020 | 0x00000080 | 0x08000000
        self.host = user32.CreateWindowExW(
            ex_style, "Static", "livezoom_dwm_filter", 0x80000000,
            0, 0, DMAX, DMAX, None, None, inst, None)
        self.mag = user32.CreateWindowExW(
            WS_EX_TRANSPARENT | 0x00000080 | 0x08000000,
            "Magnifier", "", 0x50000000,
            0, 0, DMAX, DMAX, self.host, None, inst, None)
        if not self.host or not self.mag:
            self.close()
            return False
        user32.SetLayeredWindowAttributes(self.host, 0, 0, 0x00000002)
        user32.SetWindowDisplayAffinity(self.host, 0x11)
        user32.ShowWindow(self.host, 4)
        matrix = (ctypes.c_float * 9)(1, 0, 0, 0, 1, 0, 0, 0, 1)
        transform = MAGTRANSFORM(matrix)
        if not (_mag.MagSetWindowTransform(self.mag, ctypes.byref(transform))
                and _mag.MagSetImageScalingCallback(
                    self.mag, ctypes.cast(self._callback, ctypes.c_void_p))):
            self.close()
            return False
        self.ok = True
        return True

    def _on_frame(self, hwnd, srcdata, srcheader, destdata, destheader,
                  unclipped, clipped, dirty):
        if not self._waiting or self._active_rect is None:
            return True
        left, top, right, bottom = self._active_rect
        w, h = right - left, bottom - top
        if destheader.width != w or destheader.height != h or destheader.stride < w * 4:
            return True
        back = self._backs[self._back_index]
        if back is None or (back.w, back.h) != (w, h):
            back = self._backs[self._back_index] = _PixelBuffer(w, h)
        address = destdata + destheader.offset
        row_bytes = w * 4
        if destheader.stride == row_bytes:
            ctypes.memmove(back.address, address, row_bytes * h)
        else:
            pixels = ctypes.string_at(address, destheader.stride * h)
            for row in range(h):
                back.view[row * row_bytes:(row + 1) * row_bytes] = \
                    pixels[row * destheader.stride:row * destheader.stride + row_bytes]
        with self._lock:
            self._latest, self._latest_rect = back, self._active_rect
        self._back_index = 1 - self._back_index
        self._waiting = False
        self._frame_ready = True
        return True

    def grab(self, rect):
        if not self.ok:
            return None
        left, top, right, bottom = rect
        w, h = right - left, bottom - top
        self._active_rect = rect
        self._waiting = True
        self._frame_ready = False
        flags = SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOMOVE
        user32.SetWindowPos(self.host, None, 0, 0, w, h, flags)
        user32.SetWindowPos(self.mag, None, 0, 0, w, h, flags)
        proxy = self.get_proxy() if self.get_proxy is not None else None
        known = self.get_render_hwnds() if self.get_render_hwnds is not None else ()
        excluded = _lens_exclusion_list(
            self.get_host(), rect, (proxy,), known)
        excluded.append(self.host)
        hwnds = (wt.HWND * len(excluded))(*excluded)
        if not (_mag.MagSetWindowFilterList(self.mag, 0, len(excluded), hwnds)
                and _mag.MagSetWindowSource(self.mag, wt.RECT(left, top, right, bottom))):
            self.ok = False
            self._waiting = False
            return None
        deadline = time.perf_counter() + 0.1
        msg = wt.MSG()
        while not self._frame_ready and time.perf_counter() < deadline:
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0x0001):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            time.sleep(0.001)
        self._waiting = False
        if not self._frame_ready:
            return None
        with self._lock:
            return self._latest, self._latest_rect

    def close(self):
        self.ok = False
        if self.mag:
            user32.DestroyWindow(self.mag)
            self.mag = None
        if self.host:
            user32.DestroyWindow(self.host)
            self.host = None


class AsyncWindowFilter:
    """后台发布 DWM 合成背景；Magnification 运行时、滤镜和指针切换均由本线程管理。"""
    def __init__(self, get_host, is_running, is_recordable, cursor_hide_request, cursor_event,
                 get_proxy=None, cursor_show_event=None, cursor_hide_event=None,
                 get_render_hwnds=None):
        self.get_host = get_host
        self.is_running = is_running
        self.is_recordable = is_recordable
        self.cursor_hide_request = cursor_hide_request
        self.cursor_event = cursor_event
        self.cursor_show_event = cursor_show_event
        self.cursor_hide_event = cursor_hide_event
        self.get_proxy = get_proxy
        self.get_render_hwnds = get_render_hwnds
        self.fast = False
        self._lock = threading.Lock()
        self._front = None
        self._front_rect = None
        self._mag_initialized = False
        self._cursor_logged_request = None

    def _mag_target_detail(self):
        point = wt.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        target = user32.WindowFromPoint(point)
        name = (wt.WCHAR * 256)()
        if target:
            user32.GetClassNameW(target, name, len(name))
        pid = wt.DWORD()
        tid = int(user32.GetWindowThreadProcessId(
            target, ctypes.byref(pid)) or 0) if target else 0
        return (
            f"pos=({point.x},{point.y}) target=0x{int(target or 0):X} "
            f"class={name.value!r} tid={tid} pid={pid.value if target else 0}")

    def _apply_cursor_visibility(self):
        if not self.cursor_event.is_set():
            return
        self.cursor_event.clear()
        if not self._mag_initialized:
            return
        requested = bool(self.cursor_hide_request[0])
        local_before = user32.GetCursor()
        info_before = CURSORINFO()
        info_before.cbSize = ctypes.sizeof(info_before)
        before_ok = bool(user32.GetCursorInfo(ctypes.byref(info_before)))
        detail_before = self._mag_target_detail()
        result = bool(_mag.MagShowSystemCursor(not requested))
        local_after = user32.GetCursor()
        info_after = CURSORINFO()
        info_after.cbSize = ctypes.sizeof(info_after)
        after_ok = bool(user32.GetCursorInfo(ctypes.byref(info_after)))
        detail_after = self._mag_target_detail()
        if requested != self._cursor_logged_request:
            _log_cursor(
                f"Magnification 系统指针 hide={requested} "
                f"ok={result} local=0x{int(local_before or 0):X}->"
                f"0x{int(local_after or 0):X} global=0x"
                f"{int(info_before.hCursor or 0):X}->"
                f"0x{int(info_after.hCursor or 0):X} "
                f"info_ok={before_ok}->{after_ok} "
                f"before[{detail_before}] after[{detail_after}]")
            self._cursor_logged_request = requested
        if self.cursor_show_event is not None and result:
            if requested:
                self.cursor_show_event.clear()
                if self.cursor_hide_event is not None:
                    self.cursor_hide_event.set()
            else:
                self.cursor_show_event.set()
                if self.cursor_hide_event is not None:
                    self.cursor_hide_event.clear()

    def run(self):
        _enable_thread_per_monitor_v2()
        screen = user32.GetDC(None)
        desktop = _PrintWindowCtx(screen)
        printers = {}
        backs: list[_PixelBuffer | None] = [None, None]
        back_index = 0
        announced = False
        mag = _MagnificationCapture(
            self.get_host, self.get_proxy, self.get_render_hwnds)
        mag_checked = False
        self._mag_initialized = bool(_mag.MagInitialize())
        if not self._mag_initialized:
            print("[cursor] Magnification 初始化失败，系统指针隐藏不可用", flush=True)
        else:
            shown = bool(_mag.MagShowSystemCursor(True))
            _log_cursor(
                f"Magnification 系统指针初始化 show={shown}")
        try:
            while self.is_running():
                started = time.perf_counter()
                self._apply_cursor_visibility()
                if not self.is_recordable():
                    self.cursor_event.wait(0.05)
                    continue
                if not mag_checked:
                    mag_checked = True
                    if not self._mag_initialized or not mag.open():
                        print("[filter] Magnification 不可用，回退 WGC + PrintWindow", flush=True)
                try:
                    rc = wt.RECT()
                    if user32.GetWindowRect(self.get_host(), ctypes.byref(rc)) and rc.right > rc.left and rc.bottom > rc.top:
                        oversized_host = (rc.right - rc.left > DMAX or
                                          rc.bottom - rc.top > DMAX)
                        pad = (max(0, int(CFG.get("filter_margin", 192)))
                               if self.fast and not oversized_host else 0)
                        rect = (rc.left - pad, rc.top - pad,
                                rc.right + pad, rc.bottom + pad)
                        captured = mag.grab(rect) if mag.ok else None
                        if captured is not None:
                            back, back_rect = captured
                            with self._lock:
                                self._front, self._front_rect = back, back_rect
                            if not announced:
                                announced = True
                                print("[filter] Magnification DWM 背景重建已启用", flush=True)
                        elif not mag.ok:
                            announced = False
                            w, h = rect[2] - rect[0], rect[3] - rect[1]
                            back = backs[back_index]
                            if back is None or (back.w, back.h) != (w, h):
                                back = _PixelBuffer(w, h)
                                backs[back_index] = back
                            if desktop.ensure(w, h):
                                self._rebuild(back, desktop, rect, printers, screen)
                                with self._lock:
                                    self._front, self._front_rect = back, rect
                                back_index = 1 - back_index
                                if not announced:
                                    announced = True
                                    print("[filter] WGC + PrintWindow 后台重建已启用", flush=True)
                # noinspection PyBroadException
                except Exception as e:
                    print(f"[filter] 后台重建异常: {type(e).__name__}: {e}", flush=True)
                    self.cursor_event.wait(0.2)
                fps = max(5, int(CFG.get("filter_fps", 30))) if self.fast else 4
                self.cursor_event.wait(max(0.001, 1.0 / fps - (time.perf_counter() - started)))
        finally:
            if self._mag_initialized:
                restored = bool(_mag.MagShowSystemCursor(True))
                _log_cursor(f"Magnification finally show ok={restored}")
            mag.close()
            desktop.close()
            for item in printers.values():
                item.close()
            user32.ReleaseDC(None, screen)
            if self._mag_initialized:
                _mag.MagUninitialize()
                self._mag_initialized = False

    def _rebuild(self, target, desktop, rect, printers, screen):
        left, top, right, bottom = rect
        w, h = right - left, bottom - top
        gdi32.PatBlt(desktop.mem, 0, 0, w, h, 0x00000042)
        saved = gdi32.SaveDC(desktop.mem)
        if saved:
            gdi32.SetViewportOrgEx(desktop.mem, -left, -top, None)
            user32.PaintDesktop(desktop.mem)
            gdi32.RestoreDC(desktop.mem, saved)
        target.view[:] = desktop.read().view
        shell = user32.GetShellWindow()
        if shell:
            self._print_over(target, shell, rect, printers, screen)
        windows = []
        host = self.get_host()
        proxy = self.get_proxy() if self.get_proxy is not None else None
        known = (self.get_render_hwnds()
                 if self.get_render_hwnds is not None else ())
        callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def collect(window_hwnd, _):
            if (window_hwnd != host and window_hwnd != proxy and window_hwnd != shell
                    and user32.IsWindowVisible(window_hwnd)
                    and not user32.IsIconic(window_hwnd)
                    and not _is_cloaked_window(window_hwnd)
                    and not _is_non_rendering_system_overlay(window_hwnd)
                    and not _is_lens_render_window(window_hwnd, rect, known)):
                rc = wt.RECT()
                if user32.GetWindowRect(window_hwnd, ctypes.byref(rc)) and not (
                        rc.right <= left or rc.left >= right or
                        rc.bottom <= top or rc.top >= bottom):
                    windows.append(window_hwnd)
            return True
        cb = callback_type(collect)
        user32.EnumWindows(cb, 0)
        for hwnd in reversed(windows):
            self._print_over(target, hwnd, rect, printers, screen)
        alive = set(windows)
        if shell:
            alive.add(shell)
        for hwnd in list(printers):
            if hwnd not in alive:
                printers.pop(hwnd).close()

    @staticmethod
    def _print_over(target, hwnd, rect, printers, screen):
        printer = printers.get(hwnd)
        if printer is None:
            printer = printers[hwnd] = _PrintWindowCtx(screen)
        rendered = printer.render(hwnd)
        if rendered is None:
            return
        visible_rect, source_rect = rendered
        left = max(rect[0], visible_rect.left); top = max(rect[1], visible_rect.top)
        right = min(rect[2], visible_rect.right); bottom = min(rect[3], visible_rect.bottom)
        if left < right and top < bottom:
            source = printer.read()
            row_bytes = (right - left) * 4
            target_left = left - rect[0]
            source_left = left - source_rect.left
            source_top = top - source_rect.top
            for dy in range(top - rect[1], bottom - rect[1]):
                ti = (dy * target.w + target_left) * 4
                si = ((source_top + dy - top + rect[1]) * source.w + source_left) * 4
                target.view[ti:ti + row_bytes] = source.view[si:si + row_bytes]

    def apply(self, raw, x, y, w, h, lens_hwnd):
        """背景完整覆盖时替换镜头区域；覆盖不足时返回 False，丢弃本次合成帧。"""
        lr = wt.RECT()
        if not user32.GetWindowRect(lens_hwnd, ctypes.byref(lr)):
            return False
        # WGC 提供的是整屏最新帧，直到 apply 时才按当前截区裁切；
        # 拖动中帧里的镜头可能仍位于前一两个像素/帧的位置。遮挡区必须留边，
        # 否则旧帧多出的红边会从当前窗口矩形外侧漏出来。
        mask_margin = max(0, int(CFG.get("filter_mask_margin", 192)))
        mask_left = lr.left - mask_margin
        mask_top = lr.top - mask_margin
        mask_right = lr.right + mask_margin
        mask_bottom = lr.bottom + mask_margin
        left = max(x, mask_left); top = max(y, mask_top)
        right = min(x + w, mask_right); bottom = min(y + h, mask_bottom)
        if left >= right or top >= bottom:
            return True
        raw_view = memoryview(raw)
        with self._lock:
            front, rect = self._front, self._front_rect
            if front is None:
                return False
            covered = (rect[0] <= left and rect[1] <= top and
                       rect[2] >= right and rect[3] >= bottom)
            if not covered:
                return False
            left = max(left, rect[0]); top = max(top, rect[1])
            right = min(right, rect[2]); bottom = min(bottom, rect[3])
            if left < right and top < bottom:
                row_bytes = (right - left) * 4
                for sy in range(top - rect[1], bottom - rect[1]):
                    si = (sy * front.w + left - rect[0]) * 4
                    di = ((sy + rect[1] - y) * w + left - x) * 4
                    raw_view[di:di + row_bytes] = front.view[si:si + row_bytes]
        return True


def _cursor_scheme_signature():
    """控制面板修改指针时会重写这些值；用原始值检测变化，不依赖 HCURSOR 是否复用。"""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors") as key:
            count = winreg.QueryInfoKey(key)[1]
            return tuple(winreg.EnumValue(key, i)[:2] for i in range(count))
    except OSError:
        return None
def _system_cursor_file_path(cursor_id):
    name = SYSTEM_CURSOR_NAMES.get(cursor_id)
    if name is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors") as key:
            path = winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None
    return os.path.expandvars(path) if path else None


def _load_system_cursor_file(cursor_id, width, height):
    path = _system_cursor_file_path(cursor_id)
    if not path:
        return None
    return user32.LoadImageW(None, path, 2, width, height, 0x10)


class CursorCtx:
    """读取光标精灵；屏幕像素完全由 WGC 提供。"""
    _CACHE_LIMIT = 32
    _ANIMATION_INTERVAL = 1.0 / 20
    _MAX_ANIMATION_FRAMES = 256

    def __init__(self):
        self.screen = user32.GetDC(None)
        self.mem = gdi32.CreateCompatibleDC(self.screen)
        arrow = user32.LoadCursorW(None, ctypes.cast(32512, wt.LPCWSTR))
        self._fallback_arrow = user32.CopyIcon(arrow) if arrow else 0
        self._mono = {}
        self._sprites = OrderedDict()
        self._animations = {}
        self._animation_started = time.perf_counter()
        self._animation_cursor = None
        self._animation_poll = 0.0
        self._animation_item = None
        self._animation_visible = False
        self._scheme_poll = 0.0
        self._scheme_signature = _cursor_scheme_signature()
        self._scheme_refresh_until = 0.0
        self._recording_sources = {}
        self._recording_role_override = None
        self._recording_lock = threading.Lock()

    def set_recording_override(self, hcursor):
        """proxy 通知期间仍合成真实角色，避免把临时透明 J 绘进放大画面。"""
        with self._recording_lock:
            self._recording_role_override = hcursor

    def _clear_cache(self):
        self._sprites.clear()
        self._animations.clear()
        self._mono.clear()
        self._animation_item = None
        self._animation_visible = False
        self._animation_cursor = None

    def _store_sprite(self, hcursor, sprite):
        self._sprites[hcursor] = sprite
        self._sprites.move_to_end(hcursor)
        while len(self._sprites) > self._CACHE_LIMIT:
            evicted, _ = self._sprites.popitem(last=False)
            self._mono.pop(evicted, None)
            self._animations.pop(evicted, None)

    def _sprite(self, hcursor, use_recording_override=True):
        with self._recording_lock:
            if (use_recording_override and
                    self._recording_role_override is not None):
                hcursor = self._recording_role_override
            cursor_changed = hcursor != self._animation_cursor
            self._animation_cursor = hcursor
            source = self._recording_sources.get(hcursor, hcursor)
            if hcursor not in self._animations:
                self._animations[hcursor] = self._load_animation(source)
            if cursor_changed:
                self._animation_started = time.perf_counter()
            frames = self._animations[hcursor]
            if frames:
                elapsed = time.perf_counter() - self._animation_started
                index = int(elapsed / self._ANIMATION_INTERVAL) % len(frames)
                result = frames[index]
                self._store_sprite(hcursor, result)
                return result
            cached = self._sprites.get(hcursor)
            if cached is not None:
                self._sprites.move_to_end(hcursor)
                return cached
            return self._load_static_sprite(source)

    def _fallback_arrow_sprite(self):
        if not self._fallback_arrow:
            return None
        return self._sprite(self._fallback_arrow, use_recording_override=False)

    def _active_cursor_item(self, cursor_info, visible):
        if _drag_modifier_held():
            fallback = self._fallback_arrow_sprite()
            if fallback is not None:
                return self._fallback_arrow, fallback
        with self._recording_lock:
            override = self._recording_role_override
        if override:
            item = self._sprite(override)
            return (override, item) if item is not None else (0, None)
        item = (self._sprite(cursor_info.hCursor)
                if visible and cursor_info.hCursor else None)
        active_handle = cursor_info.hCursor if item is not None else 0
        return active_handle, item

    @staticmethod
    def _make_color_sprite(pixels, hx, hy, w, h):
        alpha = bytes(pixels[3::4])
        premul = array("H", [0]) * (w * h * 3)
        for i, a in enumerate(alpha):
            if a:
                si, di = i * 4, i * 3
                premul[di] = pixels[si] * a
                premul[di + 1] = pixels[si + 1] * a
                premul[di + 2] = pixels[si + 2] * a
        return pixels, premul, alpha, hx, hy, w, h

    def _draw_color_frame(self, hcursor, step, hx, hy, w, h):
        info = BITMAPINFO()
        hdr = info.bmiHeader
        hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hdr.biWidth, hdr.biHeight = w, -h
        hdr.biPlanes, hdr.biBitCount = 1, 32
        bits = ctypes.c_void_p()
        bmp = gdi32.CreateDIBSection(self.screen, ctypes.byref(info), 0,
                                     ctypes.byref(bits), None, 0)
        if not bmp:
            return None
        previous = gdi32.SelectObject(self.mem, bmp)
        if not previous:
            gdi32.DeleteObject(bmp)
            return None
        try:
            ctypes.memset(bits, 0, w * h * 4)
            if not user32.DrawIconEx(self.mem, 0, 0, hcursor, w, h, step, None, 0x0003):
                return None
            pixels = bytearray(ctypes.string_at(bits, w * h * 4))
        finally:
            gdi32.SelectObject(self.mem, previous)
            gdi32.DeleteObject(bmp)
        return self._make_color_sprite(pixels, hx, hy, w, h)

    def _load_animation(self, hcursor):
        """DrawIconEx 的 istepIfAniCur 可读取动画真实帧；GetIconInfo 始终只给首帧。"""
        ii = ICONINFO()
        if not user32.GetIconInfo(hcursor, ctypes.byref(ii)):
            return None
        try:
            if not ii.hbmColor:
                return None
            bm = BITMAP()
            gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bm))
            w, h = bm.bmWidth, bm.bmHeight
            hx, hy = ii.xHotspot, ii.yHotspot
        finally:
            if ii.hbmMask:
                gdi32.DeleteObject(ii.hbmMask)
            if ii.hbmColor:
                gdi32.DeleteObject(ii.hbmColor)
        frames = []
        for step in range(self._MAX_ANIMATION_FRAMES):
            item = self._draw_color_frame(hcursor, step, hx, hy, w, h)
            if item is None:
                break
            frames.append(item)
        if len(frames) < 2 or len({bytes(item[0]) for item in frames}) < 2:
            return None
        print(f"[cursor] 动画光标 {w}x{h}，{len(frames)} 帧，"
              f"{1.0 / self._ANIMATION_INTERVAL:.0f}fps", flush=True)
        return frames

    def _load_static_sprite(self, hcursor):
        ii = ICONINFO()
        if not user32.GetIconInfo(hcursor, ctypes.byref(ii)):
            return None
        try:
            if ii.hbmColor:
                bm = BITMAP()
                gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bm))
                w, h = bm.bmWidth, bm.bmHeight
                pixel_buffer = _PixelBuffer(w, h)
                pixels = pixel_buffer.data
                info = BITMAPINFO()
                hdr = info.bmiHeader
                hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
                hdr.biWidth = w; hdr.biHeight = -h
                hdr.biPlanes = 1; hdr.biBitCount = 32
                gdi32.GetDIBits(self.mem, ii.hbmColor, 0, h, pixel_buffer.address,
                                ctypes.byref(info), 0)
                alpha = bytes(pixels[3::4])
                if not any(alpha) and ii.hbmMask:
                    visible = self._color_and_mask(ii.hbmMask, w, h)
                    for i, is_visible in enumerate(visible):
                        if is_visible:
                            pixels[i * 4 + 3] = 255
                result = self._make_color_sprite(
                    pixels, ii.xHotspot, ii.yHotspot, w, h)
            else:
                mono = self._mono.get(hcursor)
                if mono is None:
                    mono = self._mono[hcursor] = self._load_mono_mask(
                        ii.hbmMask, announce=hcursor not in self._mono)
                w, h, stride, xor_p, and_p = mono
                and_m = self._mask_bits(and_p, w, h, stride, _BIT_ONE)
                xor_m = self._mask_bits(xor_p, w, h, stride, _BIT_ONE)
                result = (None, and_m, xor_m, ii.xHotspot, ii.yHotspot, w, h)
            self._store_sprite(hcursor, result)
            return result
        finally:
            if ii.hbmMask:
                gdi32.DeleteObject(ii.hbmMask)
            if ii.hbmColor:
                gdi32.DeleteObject(ii.hbmColor)

    @staticmethod
    def _mask_bits(data, w, h, stride, table):
        out = bytearray(w * h)
        for y in range(h):
            row = b"".join(table[value] for value in data[y * stride:(y + 1) * stride])
            out[y * w:(y + 1) * w] = row[:w]
        return out

    def _color_and_mask(self, hbm, w, h):
        stride = ((w + 31) // 32) * 4
        buf = (ctypes.c_ubyte * (stride * h))()
        info = BITMAPINFO()
        hdr = info.bmiHeader
        hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hdr.biWidth = w; hdr.biHeight = h
        hdr.biPlanes = 1; hdr.biBitCount = 1
        gdi32.GetDIBits(self.mem, hbm, 0, h, buf, ctypes.byref(info), 0)
        rows = b"".join(bytes(buf[y * stride:(y + 1) * stride])
                        for y in range(h - 1, -1, -1))
        return self._mask_bits(rows, w, h, stride, _BIT_ZERO)

    def _restore_animation_state(self, cursor, started):
        self._animation_cursor = cursor
        self._animation_started = started

    def preload_system_cursors(self, on_cached=None):
        """缓存所有标准角色；提供回调时先透明化，再从独立文件句柄补全动画。"""
        active_cursor = self._animation_cursor
        animation_started = self._animation_started
        cursors = []
        for cursor_id in SYSTEM_CURSOR_IDS:
            hcursor = user32.LoadCursorW(None, wt.LPCWSTR(cursor_id))
            if hcursor:
                cursors.append((cursor_id, hcursor))
        if on_cached is not None:
            ci = CURSORINFO()
            ci.cbSize = ctypes.sizeof(CURSORINFO)
            if user32.GetCursorInfo(ctypes.byref(ci)):
                cursors.sort(key=lambda cursor: cursor[1] != ci.hCursor)
        deferred = []
        success = True
        with ExitStack() as cleanup:
            cleanup.callback(self._restore_animation_state, active_cursor, animation_started)
            for cursor_id, hcursor in cursors:
                source = None
                if on_cached is not None:
                    sprite = self._load_static_sprite(hcursor)
                    if sprite is not None:
                        source = _load_system_cursor_file(cursor_id, sprite[5], sprite[6])
                if source is None:
                    self._sprite(hcursor)
                else:
                    source_sprite = self._load_static_sprite(source)
                    if source_sprite is not None:
                        self._store_sprite(hcursor, source_sprite)
                        self._sprites.pop(source, None)
                        self._mono.pop(hcursor, None)
                        source_mono = self._mono.pop(source, None)
                        if source_mono is not None:
                            self._mono[hcursor] = source_mono
                    deferred.append((hcursor, source))
                    cleanup.callback(user32.DestroyCursor, source)
                if on_cached is not None and not on_cached(cursor_id):
                    success = False
                    break
            if success:
                for hcursor, source in deferred:
                    self._animations[hcursor] = self._load_animation(source)
        return success

    def poll_scheme(self, interval=0.25):
        if self._recording_sources:
            return False
        now = time.perf_counter()
        if now < self._scheme_refresh_until:
            self._clear_cache()
        changed = False
        if now - self._scheme_poll >= interval:
            self._scheme_poll = now
            signature = _cursor_scheme_signature()
            if signature is not None:
                if self._scheme_signature is not None and signature != self._scheme_signature:
                    self._clear_cache()
                    self._scheme_refresh_until = now + 1.0
                    changed = True
                    print("[cursor] 系统指针方案已变化，重新加载光标", flush=True)
                self._scheme_signature = signature
        return changed

    def reload_system_cursors(self, on_cached):
        """方案变化后逐角色缓存新图并立即隐藏，避免读回透明替换图。"""
        self._clear_cache()
        self._scheme_refresh_until = 0.0
        return self.preload_system_cursors(on_cached)

    def poll_animation(self):
        """低频时也以 30Hz 检查光标小图；只有精灵换帧才唤醒整幅采集。"""
        if not CFG.get("show_cursor") or CFG.get("marker") == "cross":
            return False
        now = time.perf_counter()
        if now - self._animation_poll < 1.0 / 30:
            return False
        self._animation_poll = now
        ci = CURSORINFO()
        ci.cbSize = ctypes.sizeof(CURSORINFO)
        if not user32.GetCursorInfo(ctypes.byref(ci)):
            return False
        visible = bool(ci.flags & 1)
        active_handle, item = self._active_cursor_item(ci, visible)
        if item is None:
            changed = self._animation_visible
            self._animation_visible = False
            self._animation_item = None
            self._animation_cursor = None
            return changed
        pixels, aux, alpha_or_xor = item[:3]
        previous = self._animation_item
        changed = (not self._animation_visible or previous is None or
                   previous[0] != active_handle)
        if not changed:
            if pixels is None:
                changed = aux != previous[2] or alpha_or_xor != previous[3]
            else:
                changed = pixels != previous[1]
        self._animation_item = (active_handle, pixels, aux, alpha_or_xor)
        self._animation_visible = True
        return changed

    def composite(self, raw, x, y, w, h, cursor_x, cursor_y):
        """按当前坐标合成一次真实光标；彩色 Alpha 与单色 AND/XOR 均保留。"""
        if not CFG.get("show_cursor") or CFG.get("marker") == "cross":
            return
        ci = CURSORINFO()
        ci.cbSize = ctypes.sizeof(CURSORINFO)
        info_ok = bool(user32.GetCursorInfo(ctypes.byref(ci)))
        visible = info_ok and bool(ci.flags & 1)
        _, item = self._active_cursor_item(ci, visible)
        if item is None:
            return
        pixels, aux, alpha_or_xor, hx, hy, cw, ch = item
        ox, oy = cursor_x - x - hx, cursor_y - y - hy
        x0, y0 = max(0, ox), max(0, oy)
        x1, y1 = min(w, ox + cw), min(h, oy + ch)
        if x0 >= x1 or y0 >= y1:
            return
        sx0, sy0 = x0 - ox, y0 - oy
        count = x1 - x0
        if pixels is None:
            xor_m = alpha_or_xor
            for row in range(y1 - y0):
                si = (sy0 + row) * cw + sx0
                di = ((y0 + row) * w + x0) * 4
                for _ in range(count):
                    a, b = aux[si], xor_m[si]
                    if not (a and not b):
                        for channel in range(3):
                            value = raw[di + channel] if a else 0
                            raw[di + channel] = value ^ 255 if b else value
                    si += 1
                    di += 4
        else:
            premul = aux
            alpha = alpha_or_xor
            for row in range(y1 - y0):
                si = (sy0 + row) * cw + sx0
                di = ((y0 + row) * w + x0) * 4
                for _ in range(count):
                    a = alpha[si]
                    if a == 255:
                        pi = si * 4
                        raw[di:di + 3] = pixels[pi:pi + 3]
                    elif a:
                        pi, inv = si * 3, 255 - a
                        raw[di] = (premul[pi] + raw[di] * inv) // 255
                        raw[di + 1] = (premul[pi + 1] + raw[di + 1] * inv) // 255
                        raw[di + 2] = (premul[pi + 2] + raw[di + 2] * inv) // 255
                    si += 1
                    di += 4

    def _load_mono_mask(self, hbm, announce=False):
        """读单色光标的双平面掩码：位图高=2×光标高，按惯例上半 XOR 平面、下半 AND 平面。
        正高度 GetDIBits 输出 bottom-up：缓冲前 ch 行=位图下半=AND，后 ch 行=XOR。
        若渲染黑白颠倒，设 CFG["cursor_mask_swap"]=True。返回 (cw, ch, stride, xor, and)。"""
        bm = BITMAP()
        gdi32.GetObjectW(hbm, ctypes.sizeof(BITMAP), ctypes.byref(bm))
        cw, ch2 = bm.bmWidth, bm.bmHeight
        ch = max(1, ch2 // 2)
        stride = ((cw + 31) // 32) * 4       # DIB 行按 4 字节对齐（旧公式 2 字节对齐在
                                             # 32 宽时碰巧相等，DPI 缩放的 48+ 宽会整行错位）
        info = BITMAPINFO()
        hdr = info.bmiHeader
        hdr.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        hdr.biWidth = cw
        hdr.biHeight = ch2
        hdr.biPlanes = 1
        hdr.biBitCount = 1
        hdr.biCompression = 0
        buf = (ctypes.c_ubyte * (stride * ch2))()
        gdi32.GetDIBits(self.mem, hbm, 0, ch2, buf, ctypes.byref(info), 0)
        data = bytes(buf)
        first, second = data[:ch * stride], data[ch * stride:]
        # 自动判定平面归属：AND 平面背景全 1（光标只占小区域），1 位多的那半是 AND
        ones_first = int.from_bytes(first, "little").bit_count()
        ones_second = int.from_bytes(second, "little").bit_count()
        and_p, xor_p = (first, second) if ones_first >= ones_second else (second, first)
        if CFG.get("cursor_mask_swap"):          # 个别系统黑白颠倒时的手动兜底
            and_p, xor_p = xor_p, and_p
        # GetDIBits 正高度输出是 bottom-up：把两个平面翻回 top-down，
        # 否则垂直不对称的单色光标（十字/禁止符等）合成出来上下颠倒
        def _flip(plane):
            return b"".join(plane[(ch - 1 - r) * stride:(ch - r) * stride] for r in range(ch))
        xor_p, and_p = _flip(xor_p), _flip(and_p)
        if announce:
            print(f"[cursor] 单色光标 {cw}x{ch} 已加载（AND 平面={'half1' if ones_first >= ones_second else 'half2'}）",
                  flush=True)
        return cw, ch, stride, xor_p, and_p

    def close(self):
        self._clear_cache()
        if self._fallback_arrow:
            user32.DestroyCursor(self._fallback_arrow)
            self._fallback_arrow = 0
        gdi32.DeleteDC(self.mem)
        user32.ReleaseDC(None, self.screen)


# ---------------- 录屏可见：v0.7.11 边沿 proxy＋预测走廊＋系统角色稳态 ----------------
RECORDING_PROXY_SIZE = 96
ENTRY_BRAKE_DURATION = 0.080
EXIT_ARROW_STABLE_PROBES = 3
EXIT_ARROW_RESTORE_MAX = 0.080
EXIT_ARROW_ACTUAL_GRACE = 0.012
EXIT_BRAKE_MAX = 0.120
ENTRY_EDGE_MAX_DEPTH = 3
WATCH_INTERVAL_SECONDS = 0.0005
WATCH_VELOCITY_WINDOW = 0.006
WATCH_FAST_SPEED = 1200.0
WATCH_PREDICT_HORIZON = 0.012
REENTRY_LOCK_WINDOW = 0.300
REENTRY_EXIT_MARGIN = 48
REENTRY_MIN_EXIT_DEPTH = 2
EXIT_VISIBLE_HOLD = 0.032
PROBE_SETTLE_MAX = 0.006
SMTO_BLOCK = 0x0001
SMTO_ABORTIFHUNG = 0x0002
GCLP_HCURSOR = -12
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
GWL_EXSTYLE = -20


def _point_in_rect(point, rect):
    return (rect.left <= point.x < rect.right and
            rect.top <= point.y < rect.bottom)


def _rect_has_area(rect):
    return rect.right > rect.left and rect.bottom > rect.top


class _LensZone:
    """一次同步对应一个不可变几何快照；高频线程不会读到半更新状态。"""
    def __init__(self, snapshot=None):
        self.valid = snapshot is not None
        if snapshot is None:
            snapshot = (0, 0, 0, 0, "rectangle", DMIN, 1)
        left, top, right, bottom, shape, diameter, rect_height = snapshot
        self.key = tuple(snapshot)
        self.host = wt.RECT(left, top, right, bottom)
        self.shape = shape
        self.diameter = diameter
        self.rect_height = rect_height
        width, height = lens_dimensions(diameter, shape, rect_height)
        cx, cy = (left + right) / 2, (top + bottom) / 2
        self.rect = wt.RECT(math.floor(cx - width / 2), math.floor(cy - height / 2),
                            math.ceil(cx + width / 2), math.ceil(cy + height / 2))
        self.cx, self.cy = cx, cy
        self.width, self.height = width, height
        self.radius = width / 2

    def contains(self, x, y):
        return bool(self.valid and point_in_lens(
            x, y, self.host, self.diameter, self.shape, self.rect_height))

    def outside_distance_squared(self, x, y):
        if self.shape == "circle":
            distance = max(0.0, math.hypot(x - self.cx, y - self.cy) - self.radius)
            return distance * distance
        rect = self.rect
        dx = max(rect.left - x, 0, x - (rect.right - 1))
        dy = max(rect.top - y, 0, y - (rect.bottom - 1))
        return dx * dx + dy * dy

    def entry_depth(self, point):
        if not self.contains(point.x, point.y):
            return None
        if self.shape == "circle":
            return max(0.0, self.radius - math.hypot(point.x - self.cx, point.y - self.cy))
        rect = self.rect
        return min(point.x - rect.left, rect.right - 1 - point.x,
                   point.y - rect.top, rect.bottom - 1 - point.y)


class _RapidReentryTracker:
    """只由高频线程访问：真实边沿产生一次性再进入凭证。"""
    def __init__(self):
        self.reset()

    def reset(self):
        self.was_inside = None
        self.outside_since = None
        self.exit_event = None

    def observe(self, now, x, y, zone):
        inside = zone.contains(x, y)
        entered = self.was_inside is False and inside
        exited = self.was_inside is True and not inside
        if exited:
            self.outside_since = now
            self.exit_event = None
        if not inside and self.outside_since is not None and self.exit_event is None:
            if zone.outside_distance_squared(x, y) >= REENTRY_MIN_EXIT_DEPTH ** 2:
                self.exit_event = (self.outside_since, x, y)
        reentry = None
        if entered:
            if self.exit_event is not None:
                exit_time, exit_x, exit_y = self.exit_event
                elapsed = now - exit_time
                near_exit = zone.outside_distance_squared(exit_x, exit_y)
                if (0 <= elapsed <= REENTRY_LOCK_WINDOW and
                        near_exit <= REENTRY_EXIT_MARGIN ** 2):
                    reentry = ((exit_x, exit_y), elapsed)
            self.outside_since = None
            self.exit_event = None
        self.was_inside = inside
        return entered, reentry, exited


def _recording_cursor_info(tag):
    info = CURSORINFO()
    info.cbSize = ctypes.sizeof(info)
    ok = user32.GetCursorInfo(ctypes.byref(info))
    _log_cursor(f"probe[{tag}] ok={bool(ok)} visible={bool(info.flags & 1)} "
                f"handle=0x{info.hCursor or 0:X} "
                f"pos=({info.ptScreenPos.x},{info.ptScreenPos.y})")
    return info


def _recording_nudge(dx):
    event = INPUT(0, MOUSEINPUT(dx, 0, 0, 0x0001, 0, 0))
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(event)) != 1:
        raise ctypes.WinError(ctypes.get_last_error())


def _recording_pump_messages(duration):
    """proxy 所属线程的短时消息泵；保留 WM_QUIT。"""
    deadline = time.perf_counter() + duration
    message = wt.MSG()
    while True:
        while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            if message.message == WM_QUIT:
                user32.PostQuitMessage(0)
                return
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return
        time.sleep(min(0.001, remaining))


class _RecordingCursorFactory:
    """所有角色与 proxy 通知均使用独立副本，模板永不交给 SetSystemCursor。"""
    def __init__(self):
        self.width = max(32, user32.GetSystemMetrics(13))
        self.height = max(32, user32.GetSystemMetrics(14))
        self.copies = []
        self.sources = {}
        self.animation_paths = {}
        stride = ((self.width + 31) // 32) * 4
        and_bits = (wt.BYTE * (stride * self.height))(*([0xFF] * (stride * self.height)))
        xor_bits = (wt.BYTE * (stride * self.height))()
        self.transparent = user32.CreateCursor(
            None, 0, 0, self.width, self.height,
            ctypes.byref(and_bits), ctypes.byref(xor_bits))
        if not self.transparent:
            raise ctypes.WinError(ctypes.get_last_error())

    def _own(self, handle, source):
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self.copies.append(handle)
        self.sources[handle] = source
        while len(self.copies) > 48:
            evicted = self.copies.pop(0)
            self.sources.pop(evicted, None)
            user32.DestroyCursor(evicted)
        return handle

    def base_source(self, handle):
        """把本工厂创建的副本追溯到真实源，避免 proxy 句柄被当成箭头或透明源。"""
        seen = set()
        while handle in self.sources and handle not in seen:
            seen.add(handle)
            handle = self.sources[handle]
        return handle

    def _copy_source(self, source):
        path = self.animation_paths.get(source)
        if path:
            handle = user32.LoadImageW(
                None, path, 2, self.width, self.height, 0x10)
            if handle:
                return handle
        return user32.CopyIcon(source)

    def copy(self, source):
        if not source:
            raise ValueError("cursor source unavailable")
        source = self.base_source(source)
        return self._own(self._copy_source(source), source)

    def system_copy(self, source):
        return self._copy_source(self.base_source(source))

    def transparent_copy(self):
        return self.copy(self.transparent)

    def close(self):
        for handle in self.copies:
            user32.DestroyCursor(handle)
        self.copies.clear()
        self.sources.clear()
        self.animation_paths.clear()
        if self.transparent:
            user32.DestroyCursor(self.transparent)
            self.transparent = None


class _RecordingSystemCursorGuard:
    """稳态隐藏时保留透明句柄→原始角色映射，出圈不得把非默认指针回退成箭头。"""
    def __init__(self, factory, cursor_ctx):
        self.factory = factory
        self.cursor_ctx = cursor_ctx
        self.originals = {}
        self.original_roles = {}
        self.role_sources = {}
        self.prepared_transparent = {}
        self.transparent_roles = {}
        self.dirty = set()
        self._scheme_poll = 0.0
        self._scheme_signature = _cursor_scheme_signature()

    @property
    def active(self):
        return bool(self.dirty)

    def poll_scheme(self, interval=0.25):
        now = time.perf_counter()
        if now - self._scheme_poll < interval:
            return False
        self._scheme_poll = now
        signature = _cursor_scheme_signature()
        if signature is None:
            return False
        changed = (self._scheme_signature is not None and
                   signature != self._scheme_signature)
        self._scheme_signature = signature
        return changed

    def _capture(self):
        if self.originals:
            return
        for role in RECORDING_CURSOR_IDS:
            handle = user32.LoadCursorW(None, ctypes.cast(role, wt.LPCWSTR))
            if not handle:
                continue
            path = _system_cursor_file_path(role)
            source = None
            if path and path.lower().endswith(".ani"):
                source = _load_system_cursor_file(
                    role, self.factory.width, self.factory.height)
                if source:
                    self.factory.animation_paths[handle] = path
                    self.factory.animation_paths[source] = path
            if not source:
                source = user32.CopyIcon(handle)
            if source:
                self.originals[handle] = source
                self.original_roles[int(handle)] = role
                self.role_sources[role] = source
        if 32512 not in self.role_sources:
            raise RuntimeError("无法保存系统箭头光标")
        # 放大画面始终读取真实源，不把透明角色或 proxy 的 J 绘进镜头。
        with self.cursor_ctx._recording_lock:
            self.cursor_ctx._recording_sources = dict(self.originals)

    def prepare(self):
        self._capture()
        for role in self.role_sources:
            if role not in self.prepared_transparent:
                handle = user32.CopyIcon(self.factory.transparent)
                if not handle:
                    raise ctypes.WinError(ctypes.get_last_error())
                self.prepared_transparent[role] = handle

    def hide(self, roles=None):
        self.prepare()
        selected = set(self.role_sources if roles is None else roles)
        selected.intersection_update(self.role_sources)
        selected.difference_update(self.dirty)
        if not selected:
            return
        try:
            for role in sorted(selected, key=lambda item: item != 32512):
                transparent = self.prepared_transparent.pop(role)
                local_before = user32.GetCursor()
                info_before = CURSORINFO()
                info_before.cbSize = ctypes.sizeof(info_before)
                user32.GetCursorInfo(ctypes.byref(info_before))
                if not user32.SetSystemCursor(transparent, role):
                    user32.DestroyCursor(transparent)
                    raise ctypes.WinError(ctypes.get_last_error())
                local_after = user32.GetCursor()
                info_after = CURSORINFO()
                info_after.cbSize = ctypes.sizeof(info_after)
                user32.GetCursorInfo(ctypes.byref(info_after))
                self.dirty.add(role)
                self.transparent_roles[transparent] = role
                _log_cursor(
                    f"role-hide role={role} "
                    f"name={SYSTEM_CURSOR_NAMES.get(role, '?')} "
                    f"local=0x{int(local_before or 0):X}->"
                    f"0x{int(local_after or 0):X} global=0x"
                    f"{int(info_before.hCursor or 0):X}->"
                    f"0x{int(info_after.hCursor or 0):X}")
            _log_cursor(f"SetSystemCursor：{len(self.dirty)} 个角色已透明（副本已预建）")
        except Exception:
            self.restore()
            raise

    def restore(self, defer_roles=()):
        if not self.dirty:
            return
        deferred = set(defer_roles)
        failed = []
        # 非箭头角色先恢复，避免 IBeam/Hand 仍透明时系统短暂回退到箭头。
        roles = (role for role in self.dirty if role not in deferred)
        for role in sorted(roles, key=lambda item: item == 32512):
            source = self.role_sources.get(role)
            if not source:
                continue
            local_before = user32.GetCursor()
            info_before = CURSORINFO()
            info_before.cbSize = ctypes.sizeof(info_before)
            user32.GetCursorInfo(ctypes.byref(info_before))
            restored = self.factory.system_copy(source)
            if restored and user32.SetSystemCursor(restored, role):
                self.dirty.remove(role)
                for handle, mapped_role in list(self.transparent_roles.items()):
                    if mapped_role == role:
                        self.transparent_roles.pop(handle, None)
            else:
                if restored:
                    user32.DestroyCursor(restored)
                failed.append(role)
            local_after = user32.GetCursor()
            info_after = CURSORINFO()
            info_after.cbSize = ctypes.sizeof(info_after)
            user32.GetCursorInfo(ctypes.byref(info_after))
            _log_cursor(
                f"role-restore role={role} "
                f"name={SYSTEM_CURSOR_NAMES.get(role, '?')} "
                f"ok={role not in failed} local=0x{int(local_before or 0):X}->"
                f"0x{int(local_after or 0):X} global=0x"
                f"{int(info_before.hCursor or 0):X}->"
                f"0x{int(info_after.hCursor or 0):X}")
        if failed:
            raise RuntimeError(f"系统光标角色恢复失败：{failed}")
        if self.dirty:
            _log_cursor(
                "SetSystemCursor：真实光标已恢复，"
                f"暂缓角色={sorted(self.dirty)}")
        else:
            _log_cursor("SetSystemCursor：所有已修改角色已恢复真实光标")

    def source_for(self, current):
        if not current:
            return None
        source = self.originals.get(current)
        if source:
            return source
        role = self.transparent_roles.get(current)
        if role is not None:
            source = self.role_sources.get(role)
            if source:
                return source
        return None

    def role_handle_transparent(self, handle):
        """SetSystemCursor 可能保留原角色句柄编号，只替换其图像内容。"""
        if not handle:
            return False
        role = self.original_roles.get(int(handle))
        return role is not None and role in self.dirty

    def close(self):
        try:
            self.restore()
        except Exception as exc:
            _log_cursor(f"逐角色恢复失败：{exc!r}；尝试 SPI_SETCURSORS")
            if user32.SystemParametersInfoW(0x0057, 0, None, 0):
                self.dirty.clear()
        finally:
            with self.cursor_ctx._recording_lock:
                self.cursor_ctx._recording_sources = {}
            for handle in self.prepared_transparent.values():
                user32.DestroyCursor(handle)
            self.prepared_transparent.clear()
            for handle in self.originals:
                self.factory.animation_paths.pop(handle, None)
            for source in set(self.originals.values()):
                self.factory.animation_paths.pop(source, None)
                user32.DestroyCursor(source)
            self.originals.clear()
            self.original_roles.clear()
            self.role_sources.clear()
            self.transparent_roles.clear()



def _write_window_long(hwnd, index, value):
    ctypes.set_last_error(0)
    previous = user32.SetWindowLongPtrW(hwnd, index, value)
    error = ctypes.get_last_error()
    if previous == 0 and error:
        raise ctypes.WinError(error)


class _RecordingEdgeProxy:
    """v0.7.10/v0.7.11 功能核；窗口只能由 RecordingCursorGuard 的工作线程操作。"""
    def __init__(self, cursor_ctx, cursor_show_event=None,
                 cursor_hide_request=None, cursor_event=None,
                 cursor_hide_event=None):
        self.cursor_ctx = cursor_ctx
        self.cursor_show_event = cursor_show_event
        self.cursor_hide_request = cursor_hide_request
        self.cursor_event = cursor_event
        self.cursor_hide_event = cursor_hide_event
        self.factory = _RecordingCursorFactory()
        self.system_guard = _RecordingSystemCursorGuard(self.factory, cursor_ctx)
        self.proxy = None
        self.proxy_enabled = False
        self.inside = False
        self.armed = False
        self.prepared_frames = None
        self.cursor_source = None
        self.last_visible_source = None
        info = CURSORINFO()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetCursorInfo(ctypes.byref(info)) and info.hCursor:
            self.last_visible_source = info.hCursor
        self.mag_hidden = False
        self.entry_brake_active = False
        self.entry_brake_predictive = False
        self.entry_brake_origin = None
        self.entry_brake_deadline = None
        self.entry_brake_manual = False
        self.brake_lock = threading.RLock()
        self.zone = _LensZone()
        self.transition_count = 0
        self.setcursor_serial = 0
        self.trace_wndproc = False
        self.transition_watch_active = False
        self.transition_watch_tag = ""
        self.transition_last_state = None
        self.show_allowed = True
        self.last_notify_handle = None
        self._arrow_restore_pending = False
        self._arrow_restore_deadline = 0.0
        self._arrow_restore_stable_handle = 0
        self._arrow_restore_stable_count = 0
        self._arrow_restore_arrow_since = 0.0
        self._arrow_restore_tag = ""
        self._pending_override_source = None
        self._pending_override_count = 0
        self._pending_override_since = 0.0

    def attach_zone(self, zone):
        if zone.key != self.zone.key:
            self.zone = zone
            if not zone.valid or not _rect_has_area(zone.rect):
                _log_cursor("录屏指针区域无面积：禁用进入隐藏与预测裁剪")

    def _visible_cursor_source(self, current, fallback=None):
        """解析当前句柄；透明 proxy/角色以及 0 句柄回退到最后可信的真实指针。"""
        def normalize(handle):
            if not handle:
                return None
            base = self.factory.base_source(handle)
            if base == self.factory.transparent:
                return None
            return self.system_guard.source_for(base) or base

        for candidate in (current, fallback, self.cursor_source,
                          self.last_visible_source):
            source = normalize(candidate)
            if source:
                self.last_visible_source = source
                return source
        return self.last_visible_source

    def _cursor_matches(self, current, expected, allow_equivalent=False):
        if current == expected:
            return True
        if not allow_equivalent or not current or not expected:
            return False
        expected_source = self.factory.base_source(expected)
        current_source = self._visible_cursor_source(current, self.cursor_source)
        return bool(expected_source and current_source == expected_source)

    def _is_arrow_source(self, source):
        arrow_source = self.system_guard.role_sources.get(32512)
        if not source or not arrow_source:
            return False
        return (self.factory.base_source(source) ==
                self.factory.base_source(arrow_source))

    def set_cursor_override(self, source):
        if source:
            if source != self.cursor_source:
                self._log_cursor_state(
                    f"source-change old=0x{int(self.cursor_source or 0):X} "
                    f"new=0x{int(source or 0):X}")
            self.cursor_source = source
            self.last_visible_source = source
        self._pending_override_source = None
        self._pending_override_count = 0
        self._pending_override_since = 0.0
        self.cursor_ctx.set_recording_override(self.cursor_source)

    def refresh_cursor_override(self):
        info = CURSORINFO()
        info.cbSize = ctypes.sizeof(info)
        if not user32.GetCursorInfo(ctypes.byref(info)):
            return
        source = self._visible_cursor_source(info.hCursor, self.cursor_source)
        if not source:
            return
        if ((self.inside or self.armed) and self.cursor_source and
                source != self.cursor_source):
            now = time.perf_counter()
            if source != self._pending_override_source:
                self._pending_override_source = source
                self._pending_override_count = 1
                self._pending_override_since = now
            else:
                self._pending_override_count += 1
            if (self._pending_override_count < 4 or
                    now - self._pending_override_since < 0.008):
                return
        self._pending_override_source = None
        self._pending_override_count = 0
        self._pending_override_since = 0.0
        if (self.armed and self.prepared_frames and
                self.factory.base_source(self.prepared_frames[0]) !=
                self.factory.base_source(source)):
            previous = self.prepared_frames[0]
            handle = self.factory.copy(source)
            self.prepared_frames[0] = handle
            if (self.proxy is not None and
                    user32.GetClassLongPtrW(self.proxy, GCLP_HCURSOR) == previous):
                user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, handle)
        self.set_cursor_override(source)

    def _log_cursor_state(self, tag):
        local = user32.GetCursor()
        info = CURSORINFO()
        info.cbSize = ctypes.sizeof(info)
        info_ok = bool(user32.GetCursorInfo(ctypes.byref(info)))
        point = wt.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        target = user32.WindowFromPoint(point)
        name = (wt.WCHAR * 256)()
        if target:
            user32.GetClassNameW(target, name, len(name))
        pid = wt.DWORD()
        tid = int(user32.GetWindowThreadProcessId(
            target, ctypes.byref(pid)) or 0) if target else 0
        proxy = self.proxy
        if proxy:
            proxy_visible = bool(user32.IsWindowVisible(proxy))
            proxy_style = user32.GetWindowLongPtrW(
                proxy, GWL_EXSTYLE) & 0xFFFFFFFF
            proxy_cursor = user32.GetClassLongPtrW(proxy, GCLP_HCURSOR)
        else:
            proxy_visible = False
            proxy_style = 0
            proxy_cursor = 0
        _log_cursor(
            f"state[{tag}] pos=({point.x},{point.y}) local=0x{int(local or 0):X} "
            f"global=0x{int(info.hCursor or 0):X} info_ok={info_ok} "
            f"flags={info.flags} target=0x{int(target or 0):X} "
            f"class={name.value!r} tid={tid} pid={pid.value if target else 0} "
            f"proxy=0x{int(proxy or 0):X} visible={proxy_visible} "
            f"transparent={bool(proxy_style & WS_EX_TRANSPARENT)} "
            f"class_cursor=0x{int(proxy_cursor or 0):X} "
            f"inside={self.inside} armed={self.armed}")

    def mag_hide(self, hide):
        # MagShowSystemCursor 由 AsyncWindowFilter 执行。进入前等待隐藏确认，
        # 避免 proxy 与角色切换发生在系统指针仍可见的窗口内。
        if self.mag_hidden != hide:
            self.mag_hidden = hide
            if (self.cursor_hide_request is not None and
                    self.cursor_event is not None):
                if hide and self.cursor_hide_event is not None:
                    self.cursor_hide_event.clear()
                self.cursor_hide_request[0] = hide
                self.cursor_event.set()
                if hide and self.cursor_hide_event is not None:
                    if not self.cursor_hide_event.wait(0.020):
                        _log_cursor("Magnification 隐藏确认超时")
            _log_cursor(f"Magnification 主程序请求状态={'隐藏' if hide else '显示'}")

    @staticmethod
    def _mouse_button_down():
        return any(user32.GetAsyncKeyState(vk) & 0x8000
                   for vk in (0x01, 0x02, 0x04, 0x05, 0x06))

    def _start_entry_brake(self, source="主循环实际越界", rapid_reentry=None,
                           entry_edge=False):
        with self.brake_lock:
            if self._mouse_button_down():
                return
            point = wt.POINT()
            if not user32.GetCursorPos(ctypes.byref(point)):
                return
            zone = self.zone
            inside = zone.contains(point.x, point.y)
            if self.entry_brake_active:
                if self.entry_brake_predictive and inside:
                    self.entry_brake_predictive = False
                    self.entry_brake_deadline = time.perf_counter() + ENTRY_BRAKE_DURATION
                    _log_cursor(f"预测走廊内确认实际越界：pos=({point.x},{point.y})，来源={source}")
                return
            if not inside or (rapid_reentry is None and not entry_edge):
                return
            depth = zone.entry_depth(point)
            if rapid_reentry is None and (depth is None or depth > ENTRY_EDGE_MAX_DEPTH):
                _log_cursor(f"真实越界边沿补救放弃：首个内部点已深入={depth}px")
                return
            clip = wt.RECT(point.x - 1, point.y - 1, point.x + 2, point.y + 2)
            if not user32.ClipCursor(ctypes.byref(clip)):
                _log_cursor(f"真实越界边沿补救锁启动失败 err={ctypes.get_last_error()}")
                return
            self.entry_brake_active = True
            self.entry_brake_predictive = False
            self.entry_brake_manual = False
            self.entry_brake_origin = "rapid_reentry" if rapid_reentry is not None else "entry_edge"
            self.entry_brake_deadline = time.perf_counter() + ENTRY_BRAKE_DURATION
            _log_cursor(f"进入补救锁：pos=({point.x},{point.y})，3x3px，"
                        f"深度={depth}px，来源={source}，origin={self.entry_brake_origin}")

    def _start_predictive_brake(self, clip, speed, ttc):
        if not _rect_has_area(clip):
            return
        with self.brake_lock:
            if (self.entry_brake_active or self.inside or not self.proxy_enabled or
                    self._mouse_button_down()):
                return
            if not user32.ClipCursor(ctypes.byref(clip)):
                _log_cursor(f"预测走廊启动失败 err={ctypes.get_last_error()}")
                return
            self.entry_brake_active = True
            self.entry_brake_predictive = True
            self.entry_brake_manual = False
            self.entry_brake_origin = "predictive"
            self.entry_brake_deadline = time.perf_counter() + ENTRY_BRAKE_DURATION
            _log_cursor(f"预测走廊启动：speed={speed:.0f}px/s，ttc={ttc * 1000:.2f}ms，"
                        f"clip=({clip.left},{clip.top},{clip.right},{clip.bottom})")

    def _start_exit_brake(self, source):
        """出圈交接锁：冻结继续移动，等 proxy 完成一次 EV 可感知的可见切换。"""
        with self.brake_lock:
            if (self.entry_brake_active or not self.proxy_enabled or
                    self._mouse_button_down()):
                return
            point = wt.POINT()
            if not user32.GetCursorPos(ctypes.byref(point)) or self.zone.contains(point.x, point.y):
                return
            clip = wt.RECT(point.x - 1, point.y - 1, point.x + 2, point.y + 2)
            if not user32.ClipCursor(ctypes.byref(clip)):
                _log_cursor(f"出圈交接锁启动失败 err={ctypes.get_last_error()}")
                return
            self.entry_brake_active = True
            self.entry_brake_predictive = False
            self.entry_brake_manual = True
            self.entry_brake_origin = "exit_handoff"
            self.entry_brake_deadline = (
                time.perf_counter() + EXIT_BRAKE_MAX)
            _log_cursor(f"出圈交接锁：pos=({point.x},{point.y})，3x3px，来源={source}")

    def _release_entry_brake(self, reason):
        with self.brake_lock:
            if not self.entry_brake_active:
                return
            if user32.ClipCursor(None):
                self.entry_brake_active = False
                self.entry_brake_predictive = False
                self.entry_brake_origin = None
                self.entry_brake_deadline = None
                self.entry_brake_manual = False
                _log_cursor(f"指针边界锁释放：{reason}")
            else:
                _log_cursor(f"进入刹车释放失败 err={ctypes.get_last_error()}；稍后重试（{reason}）")

    def _service_entry_brake(self):
        with self.brake_lock:
            if not self.entry_brake_active:
                return
            if self._mouse_button_down() and self.entry_brake_origin != "exit_handoff":
                self._release_entry_brake("检测到鼠标键按下，提前放行")
            elif ((not self.entry_brake_manual or
                   self.entry_brake_origin == "exit_handoff") and
                  self.entry_brake_deadline is not None and
                  time.perf_counter() >= self.entry_brake_deadline):
                self._release_entry_brake("锁定时长结束")

    def _pump_entry_brake(self, duration):
        deadline = time.perf_counter() + duration
        while True:
            self._service_entry_brake()
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                break
            _recording_pump_messages(min(0.002, remaining))
        self._service_entry_brake()

    def _pump_arm_entry_watch(self, duration):
        deadline = time.perf_counter() + duration
        while True:
            if self.entry_brake_active:
                self._service_entry_brake()
            else:
                point = wt.POINT()
                if (user32.GetCursorPos(ctypes.byref(point)) and
                        self.zone.contains(point.x, point.y)):
                    self._start_entry_brake(
                        source="预测准备等待期间真实越界", entry_edge=True)
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                break
            _recording_pump_messages(min(0.002, remaining))
        self._service_entry_brake()

    def _show_proxy(self, cursor_handle, tag, show=True, hit=True, watch_entry=False):
        point = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            raise ctypes.WinError(ctypes.get_last_error())
        left, top = point.x - RECORDING_PROXY_SIZE // 2, point.y - RECORDING_PROXY_SIZE // 2
        if self.proxy is None:
            self.proxy = user32.CreateWindowExW(
                0x00000008 | 0x00000080 | WS_EX_LAYERED | 0x08000000 | WS_EX_TRANSPARENT,
                self.proxy_class, "", 0x80000000,
                left, top, RECORDING_PROXY_SIZE, RECORDING_PROXY_SIZE,
                None, None, kernel32.GetModuleHandleW(None), None)
            if not self.proxy:
                raise ctypes.WinError(ctypes.get_last_error())
        style = user32.GetWindowLongPtrW(self.proxy, GWL_EXSTYLE)
        style = (style & ~WS_EX_TRANSPARENT) if hit else (style | WS_EX_TRANSPARENT)
        _write_window_long(self.proxy, GWL_EXSTYLE, style)
        # alpha=1：整个 96×96 区域可接管 WM_SETCURSOR；色键全透明不能用于命中。
        user32.SetLayeredWindowAttributes(self.proxy, 0, 1, 0x00000002)
        user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, cursor_handle)
        flags = SWP_NOACTIVATE | (0x0040 if show else 0)
        user32.SetWindowPos(self.proxy, wt.HWND(-1), left, top,
                            RECORDING_PROXY_SIZE, RECORDING_PROXY_SIZE, flags)
        user32.ShowWindow(self.proxy, 5 if show else 0)
        if hit:
            user32.SetCursor(cursor_handle)
        if watch_entry:
            self._pump_arm_entry_watch(0.022)
        else:
            _recording_pump_messages(0.022)
        _log_cursor(f"proxy[{tag}] show={show} hit={hit} class_cursor=0x{cursor_handle:X} "
                    f"rect=({left},{top}) hwnd=0x{self.proxy:X}")
        return point

    def _activate_prepared_proxy(self, cursor_handle, tag):
        if self.proxy is None:
            raise RuntimeError("可见穿透预建 proxy 不存在")
        point = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            raise ctypes.WinError(ctypes.get_last_error())
        user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, cursor_handle)
        style = user32.GetWindowLongPtrW(self.proxy, GWL_EXSTYLE)
        _write_window_long(self.proxy, GWL_EXSTYLE, style & ~WS_EX_TRANSPARENT)
        user32.SetWindowPos(self.proxy, wt.HWND(-1),
                            point.x - RECORDING_PROXY_SIZE // 2,
                            point.y - RECORDING_PROXY_SIZE // 2,
                            RECORDING_PROXY_SIZE, RECORDING_PROXY_SIZE,
                            SWP_NOACTIVATE | 0x0020)
        user32.SetCursor(cursor_handle)
        _log_cursor(f"proxy[{tag}] 驻留窗口转为可命中")

    def _prime_proxy_cursor(self, cursor_handle, tag):
        """在边界锁内微移一次，强制系统向已命中的 proxy 派发 WM_SETCURSOR。"""
        point = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            return False
        user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, cursor_handle)
        user32.SetCursor(cursor_handle)
        user32.SetCursorPos(point.x + 1, point.y)
        _recording_pump_messages(0.001)
        user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, cursor_handle)
        user32.SetCursor(cursor_handle)
        user32.SetCursorPos(point.x, point.y)
        _recording_pump_messages(0.001)
        info = _recording_cursor_info(tag)
        matched = self._cursor_matches(
            info.hCursor, cursor_handle, allow_equivalent=True)
        _log_cursor(
            f"proxy[{tag}] SetCursorPos-prime desired=0x{cursor_handle:X} "
            f"global=0x{int(info.hCursor or 0):X} match={matched}")
        return matched

    def _notify_frame(self, handle, tag, hold, nudge_dx=1, sync_after_nudge=False,
                      wait_cursor_event=False, retry_handle=None, issue_nudge=True,
                      confirm_hold=0.008, accept_equivalent=False):
        if self.proxy is None:
            raise RuntimeError("proxy 尚未创建")
        user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, handle)
        if self.entry_brake_active:
            self._pump_entry_brake(hold)
        else:
            time.sleep(hold)
        point = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            raise ctypes.WinError(ctypes.get_last_error())
        user32.SetWindowPos(self.proxy, wt.HWND(-1),
                            point.x - RECORDING_PROXY_SIZE // 2,
                            point.y - RECORDING_PROXY_SIZE // 2,
                            RECORDING_PROXY_SIZE, RECORDING_PROXY_SIZE, SWP_NOACTIVATE)
        hit = user32.WindowFromPoint(point)
        serial_before = self.setcursor_serial
        if issue_nudge:
            _recording_nudge(nudge_dx)
        else:
            # 隐藏阶段不能移动真实鼠标：下层窗口会同时处理 WM_MOUSEMOVE 并
            # SetCursor(IDC_ARROW)。直接通知自有 proxy 不会触发该竞争。
            result = ctypes.c_size_t()
            user32.SendMessageTimeoutW(
                self.proxy, 0x0020, self.proxy, 0x02000001,
                SMTO_BLOCK | SMTO_ABORTIFHUNG, 20, ctypes.byref(result))
        # 异步窗口可能在通知后覆盖目标形态；调用方可要求立即同步重设同一帧。
        if sync_after_nudge:
            user32.SetCursor(handle)
        wait_started = time.perf_counter()
        active_handle = handle
        retry_used = False
        retry_started = None
        reasserts = 0
        if wait_cursor_event:
            # 保底 8ms；每次 proxy WM_SETCURSOR 后复核全局状态，被后续事件覆盖则等下一条。
            min_deadline = time.perf_counter() + 0.008
            max_deadline = min_deadline + 0.018
            required_serial = serial_before
            next_reassert = time.perf_counter()
            while True:
                if self.entry_brake_active:
                    self._service_entry_brake()
                now = time.perf_counter()
                event_ready = self.setcursor_serial != required_serial
                if now >= max_deadline:
                    break
                if now >= min_deadline and event_ready:
                    info = CURSORINFO()
                    info.cbSize = ctypes.sizeof(info)
                    if (user32.GetCursorInfo(ctypes.byref(info)) and
                            self._cursor_matches(
                                info.hCursor, active_handle, accept_equivalent)):
                        break
                    required_serial = self.setcursor_serial
                if (retry_handle is not None and not retry_used and
                        now >= min_deadline):
                    # 目标线程迟到的 WM_SETCURSOR 可能吞掉第一次提交；换同形态
                    # 副本会再次触发 proxy 通知，避免直接显示错误形态。
                    active_handle = retry_handle
                    user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, active_handle)
                    required_serial = self.setcursor_serial
                    if issue_nudge:
                        _recording_nudge(-nudge_dx)
                    else:
                        user32.SendMessageTimeoutW(
                            self.proxy, 0x0020, self.proxy, 0x02000001,
                            SMTO_BLOCK | SMTO_ABORTIFHUNG, 20, ctypes.byref(result))
                    user32.SetCursor(active_handle)
                    retry_used = True
                    retry_started = time.perf_counter()
                elif not issue_nudge and now >= next_reassert:
                    # 目标线程仍可能在下一次消息泵中覆盖一次；隐藏阶段用零
                    # 鼠标输入的 proxy 通知重复提交同一形态，缩短错误窗口。
                    user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, active_handle)
                    user32.SendMessageTimeoutW(
                        self.proxy, 0x0020, self.proxy, 0x02000001,
                        SMTO_BLOCK | SMTO_ABORTIFHUNG, 20, ctypes.byref(result))
                    user32.SetCursor(active_handle)
                    reasserts += 1
                    next_reassert = now + 0.001
                _recording_pump_messages(min(0.001, max_deadline - now))
            if retry_used:
                # 重试后的正确形态可能比原截止时间晚约 1ms 才生效。只在这条
                # 失败路径继续观察状态，不让 Mag 在仍为默认箭头时显示。
                post_deadline = time.perf_counter() + PROBE_SETTLE_MAX
                while time.perf_counter() < post_deadline:
                    _recording_pump_messages(0.0005)
                    info = CURSORINFO()
                    info.cbSize = ctypes.sizeof(info)
                    if (user32.GetCursorInfo(ctypes.byref(info)) and
                            self._cursor_matches(
                                info.hCursor, active_handle, accept_equivalent)):
                        break
        elif not issue_nudge:
            settle_deadline = time.perf_counter() + confirm_hold
            next_reassert = time.perf_counter()
            while time.perf_counter() < settle_deadline:
                if self.entry_brake_active:
                    self._service_entry_brake()
                info = CURSORINFO()
                info.cbSize = ctypes.sizeof(info)
                if (user32.GetCursorInfo(ctypes.byref(info)) and
                        self._cursor_matches(
                            info.hCursor, active_handle, accept_equivalent)):
                    break
                now = time.perf_counter()
                if now >= next_reassert:
                    user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, active_handle)
                    user32.SendMessageTimeoutW(
                        self.proxy, 0x0020, self.proxy, 0x02000001,
                        SMTO_BLOCK | SMTO_ABORTIFHUNG, 20, ctypes.byref(result))
                    user32.SetCursor(active_handle)
                    reasserts += 1
                    next_reassert = now + 0.001
                _recording_pump_messages(0.0005)
        elif self.entry_brake_active:
            self._pump_entry_brake(confirm_hold)
        else:
            _recording_pump_messages(confirm_hold)
        wait_ms = (time.perf_counter() - wait_started) * 1000
        info = _recording_cursor_info(tag)
        self.last_notify_handle = active_handle
        capture = user32.GetCapture()
        retry_ms = ((time.perf_counter() - retry_started) * 1000
                    if retry_started is not None else 0.0)
        _log_cursor(f"proxy[{tag}] match={info.hCursor == active_handle} "
                    f"hit_match={hit == self.proxy} nudge={issue_nudge} retry={retry_used} "
                    f"reasserts={reasserts} "
                    f"capture=0x{capture or 0:X} left={bool(user32.GetAsyncKeyState(0x01) & 0x8000)} "
                    f"wait_event={wait_cursor_event} "
                    f"event_seen={self.setcursor_serial != serial_before} "
                    f"wait_ms={wait_ms:.2f} retry_ms={retry_ms:.2f}")
        return info.hCursor == active_handle

    def _cursor_handle_is_transparent(self, handle):
        if not handle:
            return True
        handle = int(handle)
        transparent = int(self.factory.transparent or 0)
        if transparent and handle == transparent:
            return True
        if handle in self.system_guard.transparent_roles:
            return True
        if self.system_guard.role_handle_transparent(handle):
            return True
        return bool(
            transparent and
            int(self.factory.base_source(handle) or 0) == transparent)

    def _confirm_visible_cursor(self, handle, tag, timeout=0.036):
        """恢复 Mag 系统指针前，确认 proxy 可见形态已经稳定。"""
        deadline = time.perf_counter() + timeout
        stable = 0
        reasserts = 0
        while time.perf_counter() < deadline:
            _recording_pump_messages(0.001)
            info = CURSORINFO()
            info.cbSize = ctypes.sizeof(info)
            matched = bool(
                user32.GetCursorInfo(ctypes.byref(info)) and
                self._cursor_matches(
                    info.hCursor, handle, allow_equivalent=True))
            if matched:
                stable += 1
                if stable >= 2:
                    _log_cursor(
                        f"proxy[{tag}] visible-stable "
                        f"handle=0x{int(handle or 0):X} "
                        f"global=0x{int(info.hCursor or 0):X}")
                    return True
            else:
                stable = 0
                if reasserts < 2:
                    user32.SetClassLongPtrW(
                        self.proxy, GCLP_HCURSOR, handle)
                    user32.SetCursor(handle)
                    reasserts += 1
        final = _recording_cursor_info(tag + "-timeout")
        _log_cursor(
            f"proxy[{tag}] visible-confirm-timeout "
            f"desired=0x{int(handle or 0):X} "
            f"global=0x{int(final.hCursor or 0):X} "
            f"reasserts={reasserts}")
        return False

    def _defer_arrow_restore(self, tag):
        if 32512 not in self.system_guard.dirty:
            return
        self._arrow_restore_pending = True
        self._arrow_restore_deadline = (
            time.perf_counter() + EXIT_ARROW_RESTORE_MAX)
        self._arrow_restore_stable_handle = 0
        self._arrow_restore_stable_count = 0
        self._arrow_restore_arrow_since = 0.0
        self._arrow_restore_tag = tag
        _log_cursor(
            f"proxy[{tag}] Arrow 非阻塞恢复，上限 "
            f"{EXIT_ARROW_RESTORE_MAX * 1000:.0f}ms")

    def _finish_deferred_arrow_restore(self, reason):
        if not self._arrow_restore_pending:
            return
        tag = self._arrow_restore_tag or "arrow-restore"
        self._arrow_restore_pending = False
        self._arrow_restore_stable_handle = 0
        self._arrow_restore_stable_count = 0
        self._arrow_restore_arrow_since = 0.0
        try:
            if 32512 in self.system_guard.dirty:
                self.system_guard.restore()
            _log_cursor(f"proxy[{tag}] Arrow 恢复 reason={reason}")
        except Exception as exc:
            _log_cursor(f"proxy[{tag}] Arrow 恢复失败：{exc!r}")

    def _service_deferred_arrow_restore(self):
        if not self._arrow_restore_pending:
            return
        if self.inside:
            self._arrow_restore_pending = False
            self._arrow_restore_stable_handle = 0
            self._arrow_restore_stable_count = 0
            self._arrow_restore_arrow_since = 0.0
            return
        now = time.perf_counter()
        if now >= self._arrow_restore_deadline:
            self._finish_deferred_arrow_restore("timeout")
            return
        info = CURSORINFO()
        info.cbSize = ctypes.sizeof(info)
        if not user32.GetCursorInfo(ctypes.byref(info)):
            self._arrow_restore_stable_handle = 0
            self._arrow_restore_stable_count = 0
            self._arrow_restore_arrow_since = 0.0
            return
        handle = int(info.hCursor or 0)
        role = self.system_guard.original_roles.get(handle)
        proxy_copy = handle in self.factory.copies
        transparent = self._cursor_handle_is_transparent(handle)
        if role == 32512 and not proxy_copy:
            if not self._arrow_restore_arrow_since:
                self._arrow_restore_arrow_since = now
            elif now - self._arrow_restore_arrow_since >= EXIT_ARROW_ACTUAL_GRACE:
                self._finish_deferred_arrow_restore("actual-arrow")
                return
        else:
            self._arrow_restore_arrow_since = 0.0
        eligible = bool(
            handle and role != 32512 and not proxy_copy and
            not transparent and info.flags & 1)
        if eligible and handle == self._arrow_restore_stable_handle:
            self._arrow_restore_stable_count += 1
        elif eligible:
            self._arrow_restore_stable_handle = handle
            self._arrow_restore_stable_count = 1
        else:
            self._arrow_restore_stable_handle = 0
            self._arrow_restore_stable_count = 0
        if self._arrow_restore_stable_count >= EXIT_ARROW_STABLE_PROBES:
            self._finish_deferred_arrow_restore("cursor-stable")

    def _destroy_proxy(self, tag):
        if self.proxy is not None:
            handle = self.proxy
            self.proxy = None
            user32.ShowWindow(handle, 0)
            if not user32.DestroyWindow(handle):
                _log_cursor(f"proxy[{tag}] DestroyWindow 失败 err={ctypes.get_last_error()}")
            _log_cursor(f"proxy[{tag}] 已销毁，输入恢复直接透传")

    def _park_persistent_proxy(self, inside, source=None, prepared_handle=None):
        if self.proxy is None:
            return
        if inside:
            handle = self.factory.transparent_copy()
            self.prepared_frames = None
            self.armed = False
            state = "区内透明 J 穿透驻留"
        else:
            if source is None:
                info = _recording_cursor_info("persistent-park")
                source = self._visible_cursor_source(info.hCursor, self.cursor_source)
            else:
                source = self._visible_cursor_source(source, self.cursor_source)
            if not source:
                self.prepared_frames = None
                self.armed = False
                user32.ShowWindow(self.proxy, 0)
                _log_cursor("区外预准备跳过：没有可信的真实光标源")
                return
            self.set_cursor_override(source)
            # 成功出圈时复用刚完成 visible 通知的句柄，避免 park 再触发一次
            # 同形状但不同句柄的 cursor 更新。
            handle = prepared_handle or self.factory.copy(source)
            self.prepared_frames = [handle, self.factory.transparent_copy()]
            self.armed = True
            state = "区外真实副本穿透预准备"
        user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, handle)
        style = user32.GetWindowLongPtrW(self.proxy, GWL_EXSTYLE)
        _write_window_long(self.proxy, GWL_EXSTYLE, style | WS_EX_TRANSPARENT)
        point = wt.POINT()
        if user32.GetCursorPos(ctypes.byref(point)):
            user32.SetWindowPos(self.proxy, wt.HWND(-1),
                                point.x - RECORDING_PROXY_SIZE // 2,
                                point.y - RECORDING_PROXY_SIZE // 2,
                                RECORDING_PROXY_SIZE, RECORDING_PROXY_SIZE, SWP_NOACTIVATE)
        user32.ShowWindow(self.proxy, 5)
        self.refresh_cursor_override()
        _log_cursor(f"全程预准备驻留：{state}，proxy=0x{self.proxy:X}")

    def arm_zone(self):
        if self.armed or self.inside or not self.proxy_enabled or not self.zone.valid:
            return
        tag = f"arm-{self.transition_count + 1}"
        try:
            self.system_guard.prepare()
            real = _recording_cursor_info(tag + "-before")
            source = self._visible_cursor_source(real.hCursor, self.cursor_source)
            self.set_cursor_override(source)
            frames = [self.factory.copy(source), self.factory.transparent_copy()]
            self._show_proxy(frames[0], tag, show=True, hit=False, watch_entry=True)
            self.prepared_frames = frames
            self.armed = True
            _log_cursor(f"全程预准备完成：proxy 可见但命中穿透，hwnd=0x{self.proxy:X}")
        except Exception as exc:
            self._destroy_proxy(tag)
            self.prepared_frames = None
            self.armed = False
            _log_cursor(f"预测准备失败：{exc!r}；越界时使用普通路径")

    def follow_armed_proxy(self):
        if not self.armed or self.proxy is None:
            return
        point = wt.POINT()
        if user32.GetCursorPos(ctypes.byref(point)):
            user32.SetWindowPos(self.proxy, wt.HWND(-1),
                                point.x - RECORDING_PROXY_SIZE // 2,
                                point.y - RECORDING_PROXY_SIZE // 2,
                                RECORDING_PROXY_SIZE, RECORDING_PROXY_SIZE, SWP_NOACTIVATE)

    def maintain_preparation(self):
        if self.inside or self.armed or not self.proxy_enabled:
            return
        if self.proxy is None:
            self.arm_zone()
        else:
            self._park_persistent_proxy(False)

    def disarm_zone(self, reason):
        self._release_entry_brake(reason)
        self._destroy_proxy("disarm")
        self.prepared_frames = None
        self.armed = False
        self.cursor_source = None
        self.cursor_ctx.set_recording_override(None)

    def on_left_release(self):
        if not self.proxy_enabled:
            return
        # 只记录最终形态，不再重放可见 proxy 状态。
        self._log_cursor_state("left-release")

    def enter_zone(self):
        if self.entry_brake_active and self.entry_brake_manual:
            self._release_entry_brake("重新进入，取消出圈交接锁")
        self._start_entry_brake()
        self.transition_count += 1
        self.show_allowed = False
        tag = f"enter-{self.transition_count}"
        _log_cursor(f"===== 进入 {tag} brake={self.entry_brake_origin} =====")
        self.transition_watch_active = True
        self.transition_watch_tag = tag
        self.transition_last_state = None
        self.trace_wndproc = True
        self._log_cursor_state(tag + "-start")
        real = _recording_cursor_info(tag + "-before")
        source = self._visible_cursor_source(real.hCursor, self.cursor_source)
        self.set_cursor_override(source)
        self.mag_hide(True)
        # 目标窗口在 proxy 接管前可能先提交类默认 Arrow；只预隐藏 Arrow，
        # IBeam/Hand 等真实角色仍由目标窗口继续管理。
        try:
            self.system_guard.hide((32512,))
        except Exception as exc:
            _log_cursor(f"Arrow 入口预隐藏失败：{exc!r}")
        try:
            fast_path = bool(self.armed and self.proxy is not None and self.prepared_frames)
            if fast_path:
                frames = self.prepared_frames
                self._activate_prepared_proxy(frames[-1], tag)
                start_index = 1
            else:
                # 非预准备路径也以透明形态直接建立 proxy，不能先显示真实副本。
                frames = [self.factory.transparent_copy()]
                start_index = 0
                self._show_proxy(frames[0], tag)
            self._log_cursor_state(tag + "-proxy-hit")
            self._prime_proxy_cursor(
                frames[start_index], tag + "-SetCursorPos-prime")
            # SetCursor(NULL) 直接提交“无指针”状态；透明副本用于后续 WM_SETCURSOR。
            user32.SetCursor(None)
            self._log_cursor_state(tag + "-transparent-current")
            # 首帧直接提交透明形态，后续由 proxy 的 WM_SETCURSOR 维持。
            j2 = self.factory.transparent_copy()
            for index in range(start_index, len(frames)):
                first = index == start_index
                hold = 0 if first else (0.006 if fast_path else 0.016)
                matched = self._notify_frame(
                    frames[index], f"{tag}-frame{index}", hold,
                    sync_after_nudge=first, issue_nudge=False,
                    confirm_hold=0.004 if first else 0.008)
                self._log_cursor_state(f"{tag}-frame{index}")
                if not matched and first:
                    # 下层窗口可能在首个 WM_SETCURSOR 后立刻覆盖一次真实形态。
                    # 换同图形透明副本立即重试，不等固定 J-burst 周期。
                    self._notify_frame(
                        j2, f"{tag}-frame{index}-retry", 0,
                        sync_after_nudge=True, issue_nudge=False,
                        confirm_hold=0.004)
                    self._log_cursor_state(f"{tag}-frame{index}-retry")
            # 先确认 proxy 的透明 cursor 已成为全局 cursor，再透明化系统角色；
            # 反过来会在角色切换的数毫秒内暴露 DefWindowProc 的默认箭头。
            self.system_guard.hide()
            self._log_cursor_state(tag + "-roles-hidden")
            burst_started = time.perf_counter()
            if not (user32.GetAsyncKeyState(0x01) & 0x8000):
                for burst_index, (handle, delta) in enumerate(
                        ((j2, 1), (frames[-1], -1)), 1):
                    now = wt.POINT()
                    if not (user32.GetCursorPos(ctypes.byref(now)) and
                            self.zone.contains(now.x, now.y)):
                        break
                    self._notify_frame(handle, f"{tag}-J-burst{burst_index}",
                                       0, nudge_dx=delta, issue_nudge=False)
                    self._log_cursor_state(f"{tag}-J-burst{burst_index}")
            remaining = 0.035 - (time.perf_counter() - burst_started)
            if remaining > 0:
                if self.entry_brake_active:
                    self._pump_entry_brake(remaining)
                else:
                    _recording_pump_messages(remaining)
        except Exception as exc:
            self._release_entry_brake("进入异常，提前放行")
            _log_cursor(f"proxy[{tag}] 进入增强失败：{exc!r}；保留持续隐藏")
            try:
                self.system_guard.hide()
            except Exception as system_exc:
                _log_cursor(f"SetSystemCursor 回退失败：{system_exc!r}")
            self.mag_hide(True)
        finally:
            self._log_cursor_state(tag + "-before-park")
            if (self.entry_brake_active and
                    not self.entry_brake_manual and
                    self.entry_brake_deadline is not None and
                    time.perf_counter() >= self.entry_brake_deadline):
                self._release_entry_brake("进入流程收尾")
            self._park_persistent_proxy(True)
            self._log_cursor_state(tag + "-after-park")
            self.inside = True
            self._log_cursor_state(tag + "-done")
            self.trace_wndproc = False
            self.transition_watch_active = False
            self.transition_watch_tag = ""
            self.transition_last_state = None
        self.refresh_cursor_override()

    def leave_zone(self):
        leave_started = time.perf_counter()
        if self.entry_brake_active and self.entry_brake_origin != "exit_handoff":
            self._release_entry_brake("离开镜头")
        self.transition_count += 1
        tag = f"leave-{self.transition_count}"
        _log_cursor(f"===== 离开 {tag} =====")
        self.transition_watch_active = True
        self.transition_watch_tag = tag
        self.transition_last_state = None
        self.trace_wndproc = True
        self._log_cursor_state(tag + "-start")
        self._start_exit_brake("主循环离开检测")
        self.show_allowed = False
        if self.cursor_show_event is not None:
            self.cursor_show_event.clear()
        source = None
        visible_copy = None
        parked_visible = None
        visible_handle = None
        defer_arrow = False
        try:
            # 进出仍是同一个 IBeam/Hand 时，目标窗口没有形态变化；继续使用
            # 隐藏前记录的真实源，创建同图像、不同 HCURSOR 的可见副本。
            source = self.last_visible_source or self.cursor_source
            if not source:
                real = _recording_cursor_info(tag + "-source-fallback")
                source = self._visible_cursor_source(
                    real.hCursor, self.last_visible_source)
            if not source:
                raise RuntimeError("没有可用于出圈恢复的真实光标源")
            self.set_cursor_override(source)
            _log_cursor(f"出圈恢复源[{tag}] source=0x{int(source or 0):X}")
            self._log_cursor_state(tag + "-source")
            visible_copy = self.factory.copy(source)
            visible_retry = self.factory.copy(source)
            fast_path = bool(self.proxy is not None and user32.IsWindowVisible(self.proxy))
            if fast_path:
                self._activate_prepared_proxy(visible_copy, tag + "-visible-handoff")
            else:
                self._show_proxy(visible_copy, tag + "-visible-handoff")
            self._log_cursor_state(tag + "-visible-handoff")
            self._prime_proxy_cursor(
                visible_copy, tag + "-visible-SetCursorPos-prime")
            # 系统角色仍透明时先提交 proxy 目标形态，避免恢复角色时目标窗口的
            # 默认箭头进入 visible 之前的观察窗口。
            self._notify_frame(visible_copy, tag + "-previsible", 0,
                               sync_after_nudge=True, wait_cursor_event=True,
                               retry_handle=visible_retry, issue_nudge=False,
                               accept_equivalent=True)
            self._log_cursor_state(tag + "-previsible")
            visible_handle = self.last_notify_handle or visible_copy
            defer_arrow = (32512 in self.system_guard.dirty and
                           not self._is_arrow_source(source))
            self.system_guard.restore(
                defer_roles={32512} if defer_arrow else ())
            self._log_cursor_state(tag + "-roles-restored")
            # proxy 仍命中时提交可见形态；park 后由目标窗口重新获得 cursor 所有权。
            user32.SetClassLongPtrW(self.proxy, GCLP_HCURSOR, visible_handle)
            user32.SetCursor(visible_handle)
            visible_stable = self._confirm_visible_cursor(
                visible_handle, tag + "-visible")
            self._log_cursor_state(tag + "-visible-committed")
            self.show_allowed = True
            if (self.cursor_show_event is not None and
                    self.cursor_hide_request is not None and
                    self.cursor_event is not None):
                self.cursor_hide_request[0] = False
                self.cursor_event.set()
                show_ready = self.cursor_show_event.wait(timeout=0.040)
                if not show_ready:
                    _log_cursor(f"proxy[{tag}] 等待系统游标恢复显示超时")
                if not visible_stable:
                    _log_cursor(
                        f"proxy[{tag}] 可见形态未确认，Mag 系统光标延迟显示")
            else:
                self.mag_hide(False)
            self._log_cursor_state(tag + "-mag-show-requested")
            # Magnification 显示同形态；再次 nudge 形成 EV 可感知事件，但保持
            # 同一 cursor 句柄，避免 WGC 因同图形副本切换而清空重绘一帧。
            self._notify_frame(visible_handle, tag + "-visible", 0,
                               sync_after_nudge=True, wait_cursor_event=True)
            self._log_cursor_state(tag + "-visible-notified")
            parked_visible = visible_handle
            _recording_pump_messages(EXIT_VISIBLE_HOLD)
            self.mag_hide(False)
            self._log_cursor_state(tag + "-visible-hold-done")
            _log_cursor(f"离开可见恢复完成：{(time.perf_counter() - leave_started) * 1000:.1f}ms")
        except Exception as exc:
            _log_cursor(f"proxy[{tag}] 恢复通知失败：{exc!r}；交还目标窗口")
            try:
                self.system_guard.restore()
            except Exception as system_exc:
                _log_cursor(f"SetSystemCursor 恢复重试失败：{system_exc!r}")
            self.mag_hide(False)
        finally:
            self._log_cursor_state(tag + "-before-park")
            self.show_allowed = True
            try:
                self._park_persistent_proxy(
                    False, source or self.cursor_source,
                    prepared_handle=parked_visible)
                if defer_arrow and 32512 in self.system_guard.dirty:
                    self._defer_arrow_restore(tag)
            finally:
                self._release_entry_brake("出圈交接已完成")
            self._log_cursor_state(tag + "-after-park")
            self.inside = False
            self.trace_wndproc = False
            self.transition_watch_active = False
            self.transition_watch_tag = ""
            self.transition_last_state = None
        self.refresh_cursor_override()

    def close(self):
        self._finish_deferred_arrow_restore("close")
        self._release_entry_brake("录屏指针守卫退出")
        self._destroy_proxy("close")
        try:
            self.system_guard.close()
        finally:
            self.cursor_source = None
            self.cursor_ctx.set_recording_override(None)
            self.factory.close()



def make_prediction_corridor(point, vx, vy, zone, details=None):
    """矩形保留 v0.7.11 公式；圆形使用同一速度模型求射线入圈点。"""
    def reject(reason, nearest_ttc=None):
        if details is not None:
            details.clear()
            details.update(reason=reason, ttc=nearest_ttc)
        return None

    speed = math.hypot(vx, vy)
    if not zone.valid or not _rect_has_area(zone.rect):
        return reject("zone_degenerate")
    if speed < WATCH_FAST_SPEED:
        return reject("speed_below_threshold")
    if zone.contains(point.x, point.y):
        return reject("point_inside")

    if zone.shape == "circle":
        ox, oy = point.x - zone.cx, point.y - zone.cy
        a = vx * vx + vy * vy
        b = 2 * (ox * vx + oy * vy)
        c = ox * ox + oy * oy - zone.radius * zone.radius
        discriminant = b * b - 4 * a * c
        if a <= 0 or discriminant < 0:
            return reject("no_intersection")
        ttc = (-b - math.sqrt(discriminant)) / (2 * a)
        if not (0 < ttc <= WATCH_PREDICT_HORIZON):
            return reject("outside_horizon", ttc)
        # 目标点向圆内延伸 1px，走廊覆盖真实边界而非只覆盖切点。
        target_t = ttc + 1.0 / speed
        target_x = point.x + vx * target_t
        target_y = point.y + vy * target_t
    else:
        rect = zone.rect
        candidates = []
        if vx > 0 and point.x < rect.left:
            t = (rect.left - point.x) / vx
            y = point.y + vy * t
            if rect.top <= y < rect.bottom:
                candidates.append((t, rect.left + 1, y))
        if vx < 0 and point.x >= rect.right:
            t = (rect.right - 1 - point.x) / vx
            y = point.y + vy * t
            if rect.top <= y < rect.bottom:
                candidates.append((t, rect.right - 2, y))
        if vy > 0 and point.y < rect.top:
            t = (rect.top - point.y) / vy
            x = point.x + vx * t
            if rect.left <= x < rect.right:
                candidates.append((t, x, rect.top + 1))
        if vy < 0 and point.y >= rect.bottom:
            t = (rect.bottom - 1 - point.y) / vy
            x = point.x + vx * t
            if rect.left <= x < rect.right:
                candidates.append((t, x, rect.bottom - 2))
        if not candidates:
            return reject("no_intersection")
        ttc, target_x, target_y = min(candidates, key=lambda item: item[0])
        if not (0 < ttc <= WATCH_PREDICT_HORIZON):
            return reject("outside_horizon", ttc)

    left = math.floor(min(point.x, target_x) - 1)
    top = math.floor(min(point.y, target_y) - 1)
    right = math.ceil(max(point.x, target_x) + 2)
    bottom = math.ceil(max(point.y, target_y) + 2)
    if details is not None:
        details.clear()
        details.update(reason="corridor_candidate", ttc=ttc)
    return wt.RECT(left, top, right, bottom), speed, ttc


class _PrecisionEntryWatcher:
    """v0.7.10 高频边沿：只做坐标检测与 ClipCursor，不触碰 proxy HWND。"""
    def __init__(self, lab):
        self.lab = lab
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run, name="recording-entry-watch", daemon=True)
        self.timer = None

    def _create_timer(self):
        try:
            create = kernel32.CreateWaitableTimerExW
        except AttributeError:
            return
        create.argtypes = [ctypes.c_void_p, wt.LPCWSTR, wt.DWORD, wt.DWORD]
        create.restype = wt.HANDLE
        kernel32.SetWaitableTimer.argtypes = [
            wt.HANDLE, ctypes.POINTER(ctypes.c_longlong), ctypes.c_long,
            ctypes.c_void_p, ctypes.c_void_p, wt.BOOL]
        kernel32.SetWaitableTimer.restype = wt.BOOL
        kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
        kernel32.WaitForSingleObject.restype = wt.DWORD
        self.timer = create(None, None, 0x00000002, 0x00100002)
        _log_cursor(f"高频检测线程：高精度 WaitableTimer={bool(self.timer)}")

    def _wait(self):
        if self.stop_event.is_set():
            return
        if self.timer:
            due = ctypes.c_longlong(-int(WATCH_INTERVAL_SECONDS * 10_000_000))
            if kernel32.SetWaitableTimer(self.timer, ctypes.byref(due), 0, None, None, False):
                kernel32.WaitForSingleObject(self.timer, 100)
                return
        time.sleep(WATCH_INTERVAL_SECONDS)

    def start(self):
        self._create_timer()
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread.is_alive():
            self.thread.join(0.3)
        if self.timer:
            kernel32.CloseHandle(self.timer)
            self.timer = None

    def run(self):
        history = deque()
        reentry_tracker = _RapidReentryTracker()
        try:
            while not self.stop_event.is_set():
                self._wait()
                if self.stop_event.is_set():
                    break
                zone = self.lab.zone
                if not self.lab.proxy_enabled or not zone.valid:
                    if self.lab.entry_brake_active:
                        self.lab._release_entry_brake("录屏 proxy 已停用")
                    history.clear()
                    reentry_tracker.reset()
                    continue
                point = wt.POINT()
                now = time.perf_counter()
                if not user32.GetCursorPos(ctypes.byref(point)):
                    continue
                if self.lab.transition_watch_active:
                    cursor_info = CURSORINFO()
                    cursor_info.cbSize = ctypes.sizeof(cursor_info)
                    info_ok = bool(user32.GetCursorInfo(ctypes.byref(cursor_info)))
                    local = user32.GetCursor()
                    cursor_state = (
                        cursor_info.hCursor if info_ok else 0,
                        cursor_info.flags if info_ok else 0,
                        int(local or 0),
                        point.x, point.y)
                    if cursor_state != self.lab.transition_last_state:
                        self.lab._log_cursor_state(
                            f"{self.lab.transition_watch_tag}-watch")
                        self.lab.transition_last_state = cursor_state
                else:
                    self.lab.transition_last_state = None
                entered, rapid_reentry, exited = reentry_tracker.observe(
                    now, point.x, point.y, zone)
                history.append((now, point.x, point.y))
                while history and now - history[0][0] > WATCH_VELOCITY_WINDOW:
                    history.popleft()
                inside = zone.contains(point.x, point.y)
                if exited:
                    self.lab._start_exit_brake("高频线程内→外实际越界")
                if inside:
                    if self.lab.entry_brake_active or entered:
                        self.lab._start_entry_brake(
                            source="高频线程外→内实际越界" if entered else "高频线程实际越界",
                            rapid_reentry=rapid_reentry, entry_edge=entered)
                elif self.lab.entry_brake_active:
                    pass
                elif len(history) >= 2:
                    old_t, old_x, old_y = history[0]
                    dt = now - old_t
                    if dt >= 0.002:
                        vx = (point.x - old_x) / dt
                        vy = (point.y - old_y) / dt
                        details = {}
                        prediction = make_prediction_corridor(
                            point, vx, vy, zone, details)
                        if prediction:
                            clip, speed, ttc = prediction
                            self.lab._start_predictive_brake(clip, speed, ttc)
                self.lab._service_entry_brake()
        except Exception as exc:
            _log_cursor(f"高频检测线程异常：{exc!r}；释放裁剪并退出线程")
            self.lab._release_entry_brake("高频检测线程异常")


class RecordingCursorGuard:
    """录屏守卫：独立工作线程持续泵 proxy 消息，抓屏线程只发布快照。"""
    def __init__(self, cursor_ctx, cursor_show_event=None,
                 cursor_hide_request=None, cursor_event=None,
                 cursor_hide_event=None):
        self._cursor_ctx = cursor_ctx
        self._cursor_show_event = cursor_show_event
        self._cursor_hide_request = cursor_hide_request
        self._cursor_event = cursor_event
        self._cursor_hide_event = cursor_hide_event
        self._condition = threading.Condition()
        self._running = True
        self._enabled = False
        self._snapshot = None
        self._lab = None
        self._watcher = None
        self._registered = False
        self._proxy_class = None
        self._proxy_wndproc = None
        self._ready = threading.Event()
        self.ok = True
        self._thread = threading.Thread(
            target=self._run, name="recording-edge-proxy", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    @property
    def hwnd(self):
        return self._lab.proxy if self._lab is not None else None

    @property
    def roles_transparent(self):
        # 兼容 tooltip 防护的旧命名：返回 proxy 是否处于区内或预准备状态；
        # 系统角色的实际隐藏状态由 system_guard.active 单独记录。
        return bool(self._lab is not None and
                    (self._lab.inside or self._lab.armed))

    @property
    def show_allowed(self):
        return bool(self._lab is None or self._lab.show_allowed)

    def sync(self, rect, shape, diameter, rect_height):
        snapshot = (rect.left, rect.top, rect.right, rect.bottom,
                    shape, int(diameter), rect_height)
        with self._condition:
            if snapshot != self._snapshot:
                self._snapshot = snapshot
                self._condition.notify_all()

    def set_enabled(self, enabled):
        with self._condition:
            self._enabled = bool(enabled) and self.ok
            self._condition.notify_all()

    def close(self):
        with self._condition:
            self._running = False
            self._enabled = False
            self._condition.notify_all()
        self._thread.join(timeout=10.0)
        if self._thread.is_alive():
            print("[cursor] 录屏边沿 proxy 线程退出超时", flush=True)

    def _proxy_window_proc(self, hwnd, message, wparam, lparam):
        if message == 0x0020:  # WM_SETCURSOR
            if self._lab is not None:
                self._lab.setcursor_serial += 1
            cursor = user32.GetClassLongPtrW(hwnd, GCLP_HCURSOR)
            trace = bool(self._lab is not None and self._lab.trace_wndproc)
            if trace:
                local_before = user32.GetCursor()
                info_before = CURSORINFO()
                info_before.cbSize = ctypes.sizeof(info_before)
                before_ok = bool(user32.GetCursorInfo(
                    ctypes.byref(info_before)))
                _log_cursor(
                    f"proxy-msg[before] tag={self._lab.transition_watch_tag} "
                    f"lparam=0x{int(lparam or 0) & 0xFFFFFFFF:08X} "
                    f"class=0x{int(cursor or 0):X} "
                    f"local=0x{int(local_before or 0):X} "
                    f"global=0x{int(info_before.hCursor or 0):X} "
                    f"info_ok={before_ok}")
            if cursor:
                user32.SetCursor(cursor)
                if trace:
                    local_after = user32.GetCursor()
                    info_after = CURSORINFO()
                    info_after.cbSize = ctypes.sizeof(info_after)
                    after_ok = bool(user32.GetCursorInfo(
                        ctypes.byref(info_after)))
                    _log_cursor(
                        f"proxy-msg[after] tag={self._lab.transition_watch_tag} "
                        f"class=0x{int(cursor or 0):X} "
                        f"local=0x{int(local_after or 0):X} "
                        f"global=0x{int(info_after.hCursor or 0):X} "
                        f"info_ok={after_ok}")
                return 1
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _register_proxy_class(self):
        instance = kernel32.GetModuleHandleW(None)
        self._proxy_class = f"livezoom_edge_proxy_{os.getpid()}_{id(self):x}"
        self._proxy_wndproc = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)(self._proxy_window_proc)
        cls = WNDCLASSW()
        cls.lpfnWndProc = ctypes.cast(self._proxy_wndproc, ctypes.c_void_p)
        cls.hInstance = instance
        # 类游标默认透明：窗口首次命中或样式切换的瞬间也不能闪出系统箭头。
        cls.hCursor = self._lab.factory.transparent
        cls.lpszClassName = self._proxy_class
        if not user32.RegisterClassW(ctypes.byref(cls)):
            error = ctypes.get_last_error()
            if error != 1410:
                raise ctypes.WinError(error)
        self._registered = True
        self._lab.proxy_class = self._proxy_class

    def _run(self):
        _enable_thread_per_monitor_v2()
        try:
            self._lab = _RecordingEdgeProxy(
                self._cursor_ctx, self._cursor_show_event,
                self._cursor_hide_request, self._cursor_event,
                self._cursor_hide_event)
            self._register_proxy_class()
            self._watcher = _PrecisionEntryWatcher(self._lab)
            self._watcher.start()
            self._ready.set()
            left_was_down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
            left_session_active = False
            while True:
                with self._condition:
                    if not self._running:
                        break
                    enabled = self._enabled
                    snapshot = self._snapshot
                lab = self._lab
                lab.proxy_enabled = bool(enabled and snapshot is not None)
                if snapshot is not None:
                    lab.attach_zone(_LensZone(snapshot))
                _recording_pump_messages(0)
                try:
                    if (not lab.inside and not lab.system_guard.active and
                            lab.system_guard.poll_scheme()):
                        lab.disarm_zone("系统指针方案变化")
                        lab.system_guard.close()
                    if not lab.proxy_enabled:
                        if lab.inside:
                            lab.leave_zone()
                        elif lab.armed or lab.proxy is not None:
                            lab.disarm_zone("录屏 proxy 停用")
                        else:
                            lab._release_entry_brake("录屏 proxy 停用")
                    else:
                        point = wt.POINT()
                        drag_input_active = (
                            _drag_modifier_held() and
                            lab._mouse_button_down())
                        if (not drag_input_active and
                                user32.GetCursorPos(ctypes.byref(point))):
                            now_inside = lab.zone.contains(point.x, point.y)
                            if lab.inside and not now_inside:
                                lab.leave_zone()
                            elif not lab.inside and now_inside:
                                lab.enter_zone()
                            elif not now_inside:
                                if not lab.armed:
                                    lab.arm_zone()
                                else:
                                    lab.follow_armed_proxy()
                        left_down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
                        if left_down and (lab.inside or lab.armed):
                            left_session_active = True
                        if left_was_down and not left_down:
                            if left_session_active:
                                lab.on_left_release()
                            left_session_active = False
                        left_was_down = left_down
                        lab._service_entry_brake()
                        lab.maintain_preparation()
                    lab._service_deferred_arrow_restore()
                    if lab.inside or lab.armed or lab.proxy is not None:
                        lab.refresh_cursor_override()
                except Exception as exc:
                    _log_cursor(f"录屏 proxy 状态循环异常：{type(exc).__name__}: {exc}")
                    print(f"[cursor] 录屏 proxy 状态循环异常：{exc}", flush=True)
                    time.sleep(0.05)
                with self._condition:
                    self._condition.wait(0.002 if enabled else 0.05)
        except Exception as exc:
            self.ok = False
            _log_cursor(f"录屏 proxy 初始化失败：{type(exc).__name__}: {exc}")
            print(f"[cursor] 录屏边沿 proxy 不可用，保留 Magnification：{exc}", flush=True)
        finally:
            self._ready.set()
            if self._watcher is not None:
                self._watcher.stop()
            if self._lab is not None:
                try:
                    self._lab.close()
                except Exception as exc:
                    _log_cursor(f"录屏 proxy 收尾异常：{exc!r}")
                    user32.SystemParametersInfoW(0x0057, 0, None, 0)
                    self._cursor_ctx.set_recording_override(None)
            if self._registered:
                user32.UnregisterClassW(self._proxy_class, kernel32.GetModuleHandleW(None))
                self._registered = False
            _log_cursor("录屏边沿 proxy 工作线程已退出")


class TooltipHitThroughGuard:
    """tooltip 显示时立即抬升镜头，低频状态检查只处理仍在镜头之上的兜底。"""
    FALLBACK_Z_LIMIT = 64

    def __init__(self, cursor_guard, is_visible, get_host):
        self.cursor_guard = cursor_guard
        self.is_visible = is_visible
        self.get_host = get_host
        self.modified = {}
        self.fallback_tooltips = set()
        self.fallback_lock = threading.Lock()
        self.tooltip_log_lock = threading.Lock()
        self.tooltip_log_last = {}
        self.tooltip_log_suppressed = {}
        self.helper_window_state = {}
        self.helper_z_state = None
        self.helper_inspect_lock = threading.Lock()
        self.office_watch_stop = threading.Event()
        self.office_watch_thread = None
        self.event_queue = queue.Queue(maxsize=2048)
        self.event_thread = None
        self.accept_events = False
        self.event_dropped = 0
        self.hook = None
        self.office_hook = None
        self.callback = ctypes.WINFUNCTYPE(
            None, wt.HANDLE, wt.DWORD, wt.HWND, ctypes.c_long, ctypes.c_long,
            wt.DWORD, wt.DWORD)(self._on_event)
        self.office_callback = ctypes.WINFUNCTYPE(
            None, wt.HANDLE, wt.DWORD, wt.HWND, ctypes.c_long, ctypes.c_long,
            wt.DWORD, wt.DWORD)(self._on_office_event)

    def _enqueue_event(self, item):
        if not self.accept_events:
            return
        try:
            self.event_queue.put_nowait(item)
        except queue.Full:
            self.event_dropped += 1

    def _event_loop(self):
        while True:
            item = self.event_queue.get()
            if item is None:
                break
            if not self.accept_events:
                continue
            if self.event_dropped:
                _log_tooltip(f"EVENT_QUEUE dropped={self.event_dropped}")
                self.event_dropped = 0
            try:
                if item[0] == "tooltip":
                    self._process_event(*item[1:])
                elif item[0] == "office":
                    self._process_office_event(*item[1:])
                elif item[0] == "pointer":
                    self._process_office_pointer(*item[1:])
            except Exception:
                traceback.print_exc()

    def _log_tooltip_event(self, key, message, min_interval=0.0):
        now = time.perf_counter()
        with self.tooltip_log_lock:
            last = self.tooltip_log_last.get(key, 0.0)
            if min_interval and now - last < min_interval:
                self.tooltip_log_suppressed[key] = (
                    self.tooltip_log_suppressed.get(key, 0) + 1)
                return None
            suppressed = self.tooltip_log_suppressed.pop(key, 0)
            self.tooltip_log_last[key] = now
            if len(self.tooltip_log_last) > 512:
                stale = [k for k, value in self.tooltip_log_last.items()
                         if now - value > 30.0]
                for stale_key in stale:
                    self.tooltip_log_last.pop(stale_key, None)
                    self.tooltip_log_suppressed.pop(stale_key, None)
        if callable(message):
            message = message()
        suffix = f" suppressed={suppressed}" if suppressed else ""
        message = f"{message}{suffix}"
        _log_tooltip(message)
        return message

    def _remember_fallback(self, hwnd):
        hwnd = int(hwnd or 0)
        if not hwnd:
            return
        with self.fallback_lock:
            self.fallback_tooltips.add(hwnd)

    def _forget_fallback(self, hwnd):
        with self.fallback_lock:
            self.fallback_tooltips.discard(int(hwnd or 0))

    def _tooltip_overlaps_host(self, tooltip):
        tooltip_rect = wt.RECT()
        host_rect = wt.RECT()
        return bool(
            user32.GetWindowRect(tooltip, ctypes.byref(tooltip_rect)) and
            user32.GetWindowRect(self.get_host(), ctypes.byref(host_rect)) and
            not (
                tooltip_rect.right <= host_rect.left or
                tooltip_rect.left >= host_rect.right or
                tooltip_rect.bottom <= host_rect.top or
                tooltip_rect.top >= host_rect.bottom))

    def _tooltip_is_above_host(self, tooltip, host):
        """沿 GW_HWNDPREV 链只判断当前 tooltip 是否仍压在镜头上方。"""
        current = user32.GetWindow(host, GW_HWNDPREV)
        for _ in range(self.FALLBACK_Z_LIMIT):
            if not current:
                return False
            if int(current) == int(tooltip):
                return True
            current = user32.GetWindow(current, GW_HWNDPREV)
        return False

    def inspect_office_helpers(self):
        with self.helper_inspect_lock:
            self._inspect_office_helpers()

    def _inspect_office_helpers(self):
        """低噪声记录 Office 顶层/子窗口状态变化，定位轻量 helper tip。"""
        host = int(self.get_host() or 0)
        if not host or not self.is_visible():
            return
        point = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            return
        target = int(user32.WindowFromPoint(point) or 0)
        foreground = int(user32.GetForegroundWindow() or 0)
        foreground_root = int(
            user32.GetAncestor(foreground, GA_ROOT) or foreground)
        if not (_window_is_office(target) or
                _window_is_office(foreground_root)):
            if self.helper_window_state:
                _log_tooltip("HELPER_SCOPE exit")
                self.helper_window_state.clear()
                self.helper_z_state = None
            return
        host_rect = wt.RECT()
        if not user32.GetWindowRect(host, ctypes.byref(host_rect)):
            return

        def window_class(hwnd):
            value = (wt.WCHAR * 256)()
            user32.GetClassNameW(hwnd, value, len(value))
            return value.value

        def window_title(hwnd):
            return _window_text(hwnd)

        def relevant(hwnd, rect):
            class_l = window_class(hwnd).lower()
            title_l = window_title(hwnd).lower()
            hinted = any(hint in class_l or hint in title_l for hint in (
                "tooltip", "tool tip", "toolsavebits", "qtiplabel",
                "livepreview", "helper", "popup", "drop", "shadow",
                "net ui", "mso", "_ww"))
            overlaps = not (
                rect.right <= host_rect.left or
                rect.left >= host_rect.right or
                rect.bottom <= host_rect.top or
                rect.top >= host_rect.bottom)
            contains_cursor = (
                rect.left <= point.x < rect.right and
                rect.top <= point.y < rect.bottom)
            return hinted or overlaps or contains_cursor

        candidates = {}

        def add_candidate(hwnd):
            hwnd = int(hwnd or 0)
            if not hwnd or hwnd == host:
                return
            rect = wt.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return
            if not relevant(hwnd, rect):
                return
            candidates[hwnd] = rect

        add_candidate(target)
        add_candidate(foreground)
        add_candidate(foreground_root)
        callback_type = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        def collect_top(hwnd, _):
            if _window_is_office(hwnd):
                add_candidate(hwnd)
            return True

        top_cb = callback_type(collect_top)
        user32.EnumWindows(top_cb, 0)

        roots = {int(user32.GetAncestor(hwnd, GA_ROOT) or hwnd)
                 for hwnd in candidates}
        roots.add(foreground_root)
        for root in tuple(roots):
            if not _window_is_office(root):
                continue
            add_candidate(root)

            def collect_child(hwnd, _):
                add_candidate(hwnd)
                return True

            child_cb = callback_type(collect_child)
            user32.EnumChildWindows(root, child_cb, 0)

        cursor_chain = []
        current = target
        for _ in range(12):
            if not current:
                break
            cursor_chain.append(
                f"0x{int(current):X}:{window_class(current)!r}")
            parent = int(user32.GetParent(current) or 0)
            if parent == current:
                break
            current = parent

        seen = set()
        changed_helpers = []
        for hwnd, rect in candidates.items():
            seen.add(hwnd)
            style = user32.GetWindowLongPtrW(hwnd, -16) & 0xFFFFFFFF
            ex_style = user32.GetWindowLongPtrW(hwnd, -20) & 0xFFFFFFFF
            visible = bool(user32.IsWindowVisible(hwnd))
            cloaked = _is_cloaked_window(hwnd)
            signature = (
                visible, cloaked, style, ex_style,
                rect.left, rect.top, rect.right, rect.bottom,
                int(user32.GetParent(hwnd) or 0))
            if self.helper_window_state.get(hwnd) == signature:
                continue
            self.helper_window_state[hwnd] = signature
            overlap = not (
                rect.right <= host_rect.left or
                rect.left >= host_rect.right or
                rect.bottom <= host_rect.top or
                rect.top >= host_rect.bottom)
            above = self._tooltip_is_above_host(hwnd, host)
            contains_cursor = (
                rect.left <= point.x < rect.right and
                rect.top <= point.y < rect.bottom)
            if above or contains_cursor:
                changed_helpers.append(hwnd)
            _log_tooltip(
                f"HELPER_WINDOW overlap={overlap} above_lens={above} "
                f"cursor_inside={contains_cursor} "
                f"lens_visible={self.is_visible() and bool(user32.IsWindowVisible(host))} "
                f"lens_rect=({host_rect.left},{host_rect.top},"
                f"{host_rect.right},{host_rect.bottom}) "
                f"cursor_chain={' > '.join(cursor_chain)} "
                f"window={_tooltip_window_diag(hwnd)}")
        for hwnd in tuple(self.helper_window_state):
            if hwnd not in seen and not user32.IsWindow(hwnd):
                self.helper_window_state.pop(hwnd, None)

        z_windows = []
        current = int(user32.GetWindow(host, GW_HWNDPREV) or 0)
        for index in range(16):
            if not current:
                break
            z_windows.append(f"{index}:{_tooltip_window_diag(current)}")
            current = int(user32.GetWindow(current, GW_HWNDPREV) or 0)
        z_signature = tuple(z_windows)
        z_changed = z_signature != self.helper_z_state
        if z_signature != self.helper_z_state:
            self.helper_z_state = z_signature
            _log_tooltip(
                f"HELPER_Z_ABOVE cursor=({point.x},{point.y}) "
                f"target=0x{target:X} foreground=0x{foreground:X} "
                f"lens_visible={self.is_visible() and bool(user32.IsWindowVisible(host))} "
                f"lens_rect=({host_rect.left},{host_rect.top},"
                f"{host_rect.right},{host_rect.bottom}) "
                f"windows={' > '.join(z_windows) if z_windows else 'none'}")
    def _raise_host_above_peer(self):
        """镜头已是 TOPMOST 时放到同组第一，解决 Office 菜单抢顶。"""
        host = int(self.get_host() or 0)
        if not host:
            return False
        return bool(user32.SetWindowPos(
            host, HWND_TOP, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))

    def _office_context_active(self):
        """当前是否处于需要压制原生 Office tooltip 的上下文。"""
        if not self.is_visible():
            return False
        point = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            return False
        target = int(user32.WindowFromPoint(point) or 0)
        target_root = int(user32.GetAncestor(target, GA_ROOT) or target)
        foreground = int(user32.GetForegroundWindow() or 0)
        foreground_root = int(
            user32.GetAncestor(foreground, GA_ROOT) or foreground)
        return bool(
            _window_is_office(target) or _window_is_office(target_root) or
            _window_is_office(foreground_root))

    def _office_candidate_above_host(self):
        host = int(self.get_host() or 0)
        if not host:
            return False
        host_rect = wt.RECT()
        if not user32.GetWindowRect(host, ctypes.byref(host_rect)):
            return False
        current = user32.GetWindow(host, GW_HWNDPREV)
        for _ in range(self.FALLBACK_Z_LIMIT):
            if not current:
                return False
            rect = wt.RECT()
            if (user32.IsWindowVisible(current) and
                    user32.GetWindowRect(current, ctypes.byref(rect)) and
                    not (rect.right <= host_rect.left or rect.left >= host_rect.right or
                         rect.bottom <= host_rect.top or rect.top >= host_rect.bottom) and
                    _tooltip_event_candidate(current)):
                return True
            current = user32.GetWindow(current, GW_HWNDPREV)
        return False

    def _raise_office_candidate_if_needed(self):
        if (self._office_context_active() and
                self._office_candidate_above_host()):
            return self._raise_host_above_peer()
        return False

    def _office_watch_loop(self):
        while not self.office_watch_stop.is_set():
            active = self._office_context_active()
            if active and self._office_candidate_above_host():
                self._raise_host_above_peer()
            self.office_watch_stop.wait(
                OFFICE_WATCH_INTERVAL_SECONDS if active else 0.05)

    def raise_for_office_pointer(self, pointer_event=0):
        self._enqueue_event(("pointer", pointer_event))

    def _process_office_pointer(self, pointer_event=0):
        if not self.is_visible():
            return False
        target_info = _cursor_target_info()
        if target_info is None:
            return False
        point, target, root, is_office = target_info
        if not is_office:
            return False
        started = time.perf_counter()
        result = self._raise_host_above_peer()
        event_name = _POINTER_EVENT_NAMES.get(pointer_event, hex(pointer_event))
        message = self._log_tooltip_event(
            ("pointer", pointer_event, target, root, result),
            lambda: (
                f"POINTER {event_name} result={result} pos=({point.x},{point.y}) "
                f"target={_tooltip_window_diag(target)} "
                f"root={_tooltip_window_diag(root)} "
                f"lens={_tooltip_window_diag(self.get_host())} "
                f"callback_us={(time.perf_counter() - started) * 1e6:.1f}"))
        if message is not None and (_window_is_word(target) or _window_is_word(root)):
            _log_word_submenu(message.replace("POINTER ", "CLICK ", 1))
        return result

    def _make_hit_through(self, hwnd):
        class_name = (wt.WCHAR * 256)()
        user32.GetClassNameW(hwnd, class_name, len(class_name))
        if class_name.value.startswith("Qt5QWindowToolTip"):
            _log_tooltip(
                f"HIT_THROUGH_SKIP reason=qt_tooltip_core "
                f"window={_tooltip_window_diag(hwnd)}")
            return
        if hwnd in self.modified:
            return
        ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
        if ex_style & WS_EX_TRANSPARENT:
            return
        if not ex_style & WS_EX_LAYERED:
            return
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        self.modified[hwnd] = pid.value
        try:
            _write_window_long(hwnd, GWL_EXSTYLE, ex_style | WS_EX_TRANSPARENT)
        except _NATIVE_ERRORS as exc:
            self.modified.pop(hwnd, None)
            _log_cursor(f"tooltip 穿透失败 hwnd=0x{int(hwnd or 0):X}: {exc}")
            return
        actual = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
        _log_cursor(f"tooltip 循环修复 hwnd=0x{int(hwnd or 0):X} "
                    f"before=0x{ex_style:08X} after=0x{actual:08X}")
        _log_tooltip(
            f"HIT_THROUGH hwnd=0x{int(hwnd or 0):X} "
            f"before=0x{ex_style:08X} after=0x{actual:08X} "
            f"window={_tooltip_window_diag(hwnd)}")

    def _restore_one(self, hwnd):
        registered = self.modified.get(hwnd)
        if registered is None:
            return
        owner_pid = registered
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value != owner_pid:
            self.modified.pop(hwnd, None)
            return
        ex_style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
        if ex_style & WS_EX_TRANSPARENT:
            try:
                _write_window_long(hwnd, GWL_EXSTYLE, ex_style & ~WS_EX_TRANSPARENT)
            except _NATIVE_ERRORS as exc:
                _log_cursor(f"tooltip 样式恢复失败 hwnd=0x{int(hwnd or 0):X}: {exc}")
        _log_tooltip(
            f"RESTORE hwnd=0x{int(hwnd or 0):X} "
            f"window={_tooltip_window_diag(hwnd)}")
        self.modified.pop(hwnd, None)

    def _on_office_event(self, _hook, event, hwnd, _object, _child, _thread, _time):
        self._enqueue_event((
            "office", event, int(hwnd or 0), int(_object or 0), int(_child or 0)))

    def _process_office_event(self, event, hwnd_value, _object, _child):
        root = int(user32.GetAncestor(hwnd_value, GA_ROOT) or hwnd_value)
        is_word = _window_is_word(hwnd_value) or _window_is_word(root)
        is_excel = _window_is_excel(hwnd_value) or _window_is_excel(root)
        if not (_window_is_office(hwnd_value) or _window_is_office(root)):
            return
        point = wt.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        cursor_target = int(user32.WindowFromPoint(point) or 0)
        cursor_root = int(
            user32.GetAncestor(cursor_target, GA_ROOT) or cursor_target)
        host = int(self.get_host() or 0)
        started = time.perf_counter()
        before_above = bool(
            self.is_visible() and host and
            self._tooltip_is_above_host(root, host))
        result = None
        attempts = 0
        actionable = False
        if is_word or is_excel:
            actionable = before_above or event in _OFFICE_MENU_EVENT_IDS
            if event == 0x800B and not before_above:
                style = user32.GetWindowLongPtrW(hwnd_value, -20) & 0xFFFFFFFF
                actionable = bool(
                    user32.IsWindowVisible(hwnd_value) and style & 0x8)
        if actionable and self.is_visible():
            for attempts in range(1, 4):
                result = self._raise_host_above_peer()
                if not (host and
                        self._tooltip_is_above_host(root, host)):
                    break
                time.sleep(0.002)
        after_above = bool(
            self.is_visible() and host and
            self._tooltip_is_above_host(root, host))
        message = self._log_tooltip_event(
            ("office", event, hwnd_value, root, before_above,
             after_above, result, attempts),
            lambda: (
                f"EVENT {_OFFICE_EVENT_NAMES.get(event, hex(event))} "
                f"object={int(_object or 0)} child={int(_child or 0)} "
                f"hwnd={_word_window_diag(hwnd_value)} root={_word_window_diag(root)} "
                f"cursor=({point.x},{point.y}) "
                f"target={_word_window_diag(cursor_target)} "
                f"cursor_root={_word_window_diag(cursor_root)} "
                f"lens={_word_window_diag(host)} "
                f"before_above={before_above} result={result} attempts={attempts} "
                f"after_above={after_above} "
                f"callback_us={(time.perf_counter() - started) * 1e6:.1f}"),
            min_interval=0.05)
        if is_word and message is not None:
            _log_word_submenu(message)

    def _on_event(self, _hook, event, hwnd, _object, _child, _thread, _time):
        self._enqueue_event(("tooltip", event, int(hwnd or 0)))

    def _process_event(self, event, hwnd_value):
        if event == 0x8001:  # DESTROY：只清理登记，不访问已销毁窗口样式。
            self._forget_fallback(hwnd_value)
            self.modified.pop(hwnd_value, None)
            return
        if not _tooltip_event_candidate(hwnd_value):
            return
        recognized = _is_tooltip_window(hwnd_value)
        host = int(self.get_host() or 0)
        overlap = bool(
            self.is_visible() and self._tooltip_overlaps_host(hwnd_value))
        above_before = bool(
            host and
            self._tooltip_is_above_host(hwnd_value, host))
        action = None
        if event == 0x8002:  # SHOW
            if recognized:
                self._remember_fallback(hwnd_value)
                if self.is_visible() and overlap:
                    action = bool(user32.SetWindowPos(
                        self.get_host(), -1, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))
                if self.cursor_guard.roles_transparent:
                    self._make_hit_through(hwnd_value)
        elif event == 0x8003:  # HIDE
            if recognized:
                self._forget_fallback(hwnd_value)
                self._restore_one(hwnd_value)
        above_after = bool(
            host and
            self._tooltip_is_above_host(hwnd_value, host))
        event_name = {
            0x8000: "CREATE",
            0x8002: "SHOW",
            0x8003: "HIDE",
        }.get(event, hex(event))
        self._log_tooltip_event(
            ("tooltip", event, hwnd_value, recognized, overlap,
             above_before, above_after, action),
            lambda: (
                f"TOOLTIP {event_name} recognized={recognized} "
                f"overlap={overlap} above_before={above_before} "
                f"action={action} above_after={above_after} "
                f"window={_tooltip_window_diag(hwnd_value)} "
                f"lens={_tooltip_window_diag(host)}"))

    def fallback_raise_if_needed(self):
        """300ms 低频兜底：仅当已记录的 tooltip 仍实际压在镜头之上才调用。"""
        if not self.is_visible():
            return False
        with self.fallback_lock:
            if not self.fallback_tooltips:
                return False
            pending = tuple(self.fallback_tooltips)
        host = int(self.get_host() or 0)
        if not host:
            return False
        for tooltip in pending:
            if (not user32.IsWindowVisible(tooltip) or
                    not _is_tooltip_window(tooltip)):
                self._forget_fallback(tooltip)
                continue
            if (not self._tooltip_overlaps_host(tooltip) or
                    not self._tooltip_is_above_host(tooltip, host)):
                continue
            result = bool(user32.SetWindowPos(
                host, -1, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))
            self._log_tooltip_event(
                ("fallback", tooltip, result),
                lambda: (
                    f"FALLBACK result={result} "
                    f"window={_tooltip_window_diag(tooltip)} "
                    f"lens={_tooltip_window_diag(host)}"))
            return result
        return False

    def safety_raise_for_office(self):
        """300ms 安全保底：仅处理仍与镜头重叠且位于镜头上方的候选窗口。"""
        return self._raise_office_candidate_if_needed()

    def install(self):
        self.accept_events = True
        self.event_thread = threading.Thread(
            target=self._event_loop, name="tooltip-event-worker", daemon=True)
        self.event_thread.start()
        self.office_watch_thread = threading.Thread(
            target=self._office_watch_loop,
            name="office-event-watch", daemon=True)
        self.office_watch_thread.start()
        self.hook = user32.SetWinEventHook(
            0x8000, 0x8003, None, ctypes.cast(self.callback, ctypes.c_void_p), 0, 0, 0)
        self.office_hook = user32.SetWinEventHook(
            0x8004, 0x8013, None,
            ctypes.cast(self.office_callback, ctypes.c_void_p), 0, 0, 0x0002)
        if not self.hook:
            print("[tooltip] WinEventHook 安装失败，保留其余功能", flush=True)
        if not self.office_hook:
            print("[office] 子菜单 WinEventHook 安装失败", flush=True)
        return bool(self.hook and self.office_hook)

    def close(self):
        self.accept_events = False
        if self.hook:
            user32.UnhookWinEvent(self.hook)
            self.hook = None
        if self.office_hook:
            user32.UnhookWinEvent(self.office_hook)
            self.office_hook = None
        if self.event_thread is not None:
            try:
                self.event_queue.put(None, timeout=2.0)
            except queue.Full:
                pass
            self.event_thread.join(timeout=2.0)
            self.event_thread = None
        self.office_watch_stop.set()
        if self.office_watch_thread is not None:
            self.office_watch_thread.join(timeout=0.5)
            self.office_watch_thread = None
        for hwnd in list(self.modified):
            self._restore_one(hwnd)
        with self.fallback_lock:
            self.fallback_tooltips.clear()
        self.helper_window_state.clear()
        self.helper_z_state = None


# ------------------------- WGC 共用的 D3D11 类型 -------------------------
try:
    _d3d11 = ctypes.windll.d3d11
except _NATIVE_ERRORS:
    _d3d11 = None


_GUID = GUID


def _make_guid(d1, d2, d3, d4):
    guid = _GUID()
    guid.Data1, guid.Data2, guid.Data3 = d1, d2, d3
    guid.Data4 = (wt.BYTE * 8)(*d4)
    return guid


_IID_ID3D11Texture2D = _make_guid(
    0x6F15AAF2, 0xD208, 0x4E89,
    (0x9A, 0xB4, 0x48, 0x95, 0x35, 0xD3, 0x4F, 0x9C))
_IID_IDXGIDevice = _make_guid(
    0x54EC77FA, 0x1377, 0x44E6,
    (0x8C, 0x32, 0x88, 0xFD, 0x5F, 0x44, 0xC8, 0x4C))


class _D3D11Mapped(ctypes.Structure):
    _fields_ = [("pData", ctypes.c_void_p), ("RowPitch", wt.UINT), ("DepthPitch", wt.UINT)]


class _D3D11Tex2DDesc(ctypes.Structure):
    _fields_ = [("Width", wt.UINT), ("Height", wt.UINT), ("MipLevels", wt.UINT),
                ("ArraySize", wt.UINT), ("Format", wt.UINT),
                ("SampleCount", wt.UINT), ("SampleQuality", wt.UINT),
                ("Usage", wt.UINT), ("BindFlags", wt.UINT),
                ("CPUAccessFlags", wt.UINT), ("MiscFlags", wt.UINT)]


# ------------------------- 自有 WGC（WinRT ABI，无 capturekit） -------------------------
class _WCom:
    def __init__(self, ptr, name=""):
        if not ptr:
            raise RuntimeError(f"空 COM 指针: {name}")
        self.ptr = int(ptr)
        self.name = name

    def call(self, index, restype, argtypes, *args):
        vt = ctypes.c_void_p.from_address(self.ptr).value
        address = ctypes.c_void_p.from_address(vt + index * ctypes.sizeof(ctypes.c_void_p)).value
        fn = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(address)
        return fn(self.ptr, *args)

    def hcall(self, index, argtypes, *args):
        hr = self.call(index, ctypes.c_long, argtypes, *args)
        if hr < 0:
            raise RuntimeError(f"{self.name}[{index}] hr=0x{hr & 0xFFFFFFFF:08X}")
        return hr

    def out(self, index, argtypes, *args, name=""):
        ptr = ctypes.c_void_p()
        self.hcall(index, (*argtypes, ctypes.c_void_p), *args, ctypes.byref(ptr))
        return _WCom(ptr.value, name)

    def query(self, iid, name=""):
        return self.out(0, (ctypes.c_void_p,), ctypes.byref(iid), name=name)

    def try_query(self, iid, name=""):
        ptr = ctypes.c_void_p()
        hr = self.call(0, ctypes.c_long, (ctypes.c_void_p, ctypes.c_void_p),
                       ctypes.byref(iid), ctypes.byref(ptr))
        return _WCom(ptr.value, name) if hr >= 0 and ptr.value else None

    def release(self):
        if self.ptr:
            ptr, self.ptr = self.ptr, None
            vt = ctypes.c_void_p.from_address(ptr).value
            address = ctypes.c_void_p.from_address(vt + 2 * ctypes.sizeof(ctypes.c_void_p)).value
            ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p)(address)(ptr)


def _wguid(text):
    import uuid
    return _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


_combase = ctypes.windll.combase
_combase.WindowsCreateString.argtypes = [wt.LPCWSTR, wt.UINT, ctypes.POINTER(ctypes.c_void_p)]
_combase.WindowsDeleteString.argtypes = [ctypes.c_void_p]
_combase.RoGetActivationFactory.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                            ctypes.POINTER(ctypes.c_void_p)]
_combase.RoInitialize.argtypes = [wt.UINT]
_combase.RoInitialize.restype = ctypes.c_long


def _wfactory(class_name, iid):
    hs = ctypes.c_void_p()
    hr = _combase.WindowsCreateString(class_name, len(class_name), ctypes.byref(hs))
    if hr < 0:
        raise RuntimeError(f"WindowsCreateString hr=0x{hr & 0xFFFFFFFF:08X}")
    try:
        out = ctypes.c_void_p()
        hr = _combase.RoGetActivationFactory(hs, ctypes.byref(iid), ctypes.byref(out))
        if hr < 0:
            raise RuntimeError(f"RoGetActivationFactory({class_name}) hr=0x{hr & 0xFFFFFFFF:08X}")
        return _WCom(out.value, class_name)
    finally:
        _combase.WindowsDeleteString(hs)


def _wclose(obj):
    if obj is None or not obj.ptr:
        return
    closable = obj.try_query(_wguid("30D5A829-7FA4-4026-83BB-D75BAE4EA99E"))
    if closable is not None:
        closable.hcall(6, ())
        closable.release()
    obj.release()


class _WDelegate:
    _alive = set()
    _dead = []
    def __init__(self, iid, callback):
        self.refs = 1
        self.callback = callback
        self.lock = threading.Lock()
        self.supported = {bytes(_wguid("00000000-0000-0000-C000-000000000046")),
                          bytes(_wguid("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")), bytes(iid)}
        qi_type = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p,
                                     ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))
        self.funcs = [qi_type(self._qi),
                      ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p)(self._addref),
                      ctypes.WINFUNCTYPE(wt.ULONG, ctypes.c_void_p)(self._release),
                      ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p,
                                         ctypes.c_void_p, ctypes.c_void_p)(self._invoke)]
        self.vtbl = (ctypes.c_void_p * 4)(*[ctypes.cast(f, ctypes.c_void_p) for f in self.funcs])
        self.struct = type("_ComStruct", (ctypes.Structure,), {"_fields_": [("vt", ctypes.c_void_p)]})()
        self.struct.vt = ctypes.cast(self.vtbl, ctypes.c_void_p)
        self.ptr = ctypes.addressof(self.struct)
        self._alive.add(self)

    def _qi(self, this, iid, out):
        if bytes(iid.contents) in self.supported:
            out[0] = self.ptr
            self._addref(this)
            return 0
        out[0] = None
        return -2147467262

    def _addref(self, _this):
        with self.lock:
            self.refs += 1
            return self.refs

    def _release(self, _this):
        with self.lock:
            self.refs -= 1
            refs = self.refs
        if refs == 0:
            self._alive.discard(self)
            self._dead.append(self)
            if len(self._dead) > 16:
                self._dead.pop(0)
        return refs

    def _invoke(self, _this, _sender, _args):
        self.callback()
        return 0

    def release(self):
        self._release(0)


def _frame_arrived_iid():
    import uuid
    signature = ("pinterface({9de1c534-6ae1-11e0-84e1-18a905bcc53f};"
                 "rc(Windows.Graphics.Capture.Direct3D11CaptureFramePool;"
                 "{24eb6d22-1975-422e-82e7-780dbd8ddf24});cinterface(IInspectable))")
    return _GUID.from_buffer_copy(uuid.uuid5(uuid.UUID("11f47ad5-7b73-42c0-abae-878b1e16adee"),
                                            signature).bytes_le)


class _WSize(ctypes.Structure):
    _fields_ = [("Width", ctypes.c_int32), ("Height", ctypes.c_int32)]


class WGCapture:
    """自有 WGC：后台轮询帧池，双缓冲发布最新 BGRA 整屏帧。"""
    def __init__(self):
        self.ok = True
        self.last_blt = self.last_dib = 0.0
        self._closed = False
        self._lock = threading.Lock()
        self._border_lock = threading.Lock()
        self._border_required = bool(CFG.get("capture_border", False))
        self.session3 = None
        self._latest = None
        self._latest_monitor = None
        self._latest_left = self._latest_top = 0
        self._backs: list[_PixelBuffer | None] = [None, None]
        self._back_index = 0
        self._left = self._top = 0
        self._monitor_lock = threading.Lock()
        self._frame_event = threading.Event()
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        self._target_monitor = user32.MonitorFromPoint(pt, 1)
        self._active_monitor = None
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _setup(self, monitor):
        if _d3d11 is None:
            raise RuntimeError("自有 WGC 需要 d3d11")
        _d3d11.D3D11CreateDevice.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wt.UINT,
            ctypes.c_void_p, wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_void_p)]
        _d3d11.D3D11CreateDevice.restype = ctypes.c_long
        _d3d11.CreateDirect3D11DeviceFromDXGIDevice.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        _d3d11.CreateDirect3D11DeviceFromDXGIDevice.restype = ctypes.c_long
        dev, ctx = ctypes.c_void_p(), ctypes.c_void_p()
        hr = _d3d11.D3D11CreateDevice(None, 1, None, 0x20, None, 0, 7,
                                      ctypes.byref(dev), None, ctypes.byref(ctx))
        if hr < 0:
            raise RuntimeError(f"D3D11CreateDevice hr=0x{hr & 0xFFFFFFFF:08X}")
        self.dev, self.ctx = _WCom(dev.value, "D3D11Device"), _WCom(ctx.value, "D3D11Context")
        mt = self.dev.try_query(_wguid("9B7E4E00-342C-4106-A19F-4F2704F689F0"))
        if mt is not None:
            mt.call(5, ctypes.c_int, (ctypes.c_int,), 1)
            mt.release()
        dxgi_dev = self.dev.query(_IID_IDXGIDevice, "IDXGIDevice")
        try:
            rt = ctypes.c_void_p()
            hr = _d3d11.CreateDirect3D11DeviceFromDXGIDevice(
                ctypes.c_void_p(dxgi_dev.ptr), ctypes.byref(rt))
            if hr < 0:
                raise RuntimeError(f"CreateDirect3D11DeviceFromDXGIDevice hr=0x{hr & 0xFFFFFFFF:08X}")
            self.rt_device = _WCom(rt.value, "IDirect3DDevice")
        finally:
            dxgi_dev.release()
        mi = MONITORINFOEXW(); mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
            raise RuntimeError("GetMonitorInfoW 失败")
        self._left, self._top = mi.rcMonitor.left, mi.rcMonitor.top
        with self._lock:
            self._latest = None
            self._latest_monitor = None
        interop = _wfactory("Windows.Graphics.Capture.GraphicsCaptureItem",
                            _wguid("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356"))
        try:
            self.item = interop.out(4, (ctypes.c_void_p, ctypes.c_void_p),
                                    ctypes.c_void_p(monitor),
                                    ctypes.byref(_wguid("79C3F95B-31F7-4EC2-A464-632EF5D30760")),
                                    name="GraphicsCaptureItem")
        finally:
            interop.release()
        size = _WSize()
        self.item.hcall(7, (ctypes.c_void_p,), ctypes.byref(size))
        statics = _wfactory("Windows.Graphics.Capture.Direct3D11CaptureFramePool",
                            _wguid("589B103F-6BBC-5DF5-A991-02E28B3B66D5"))
        try:
            self.pool = statics.out(6, (ctypes.c_void_p, ctypes.c_int, ctypes.c_int32, _WSize),
                                    ctypes.c_void_p(self.rt_device.ptr), 87, 2, size,
                                    name="Direct3D11CaptureFramePool")
        finally:
            statics.release()
        self.session = self.pool.out(10, (ctypes.c_void_p,), ctypes.c_void_p(self.item.ptr),
                                     name="GraphicsCaptureSession")
        session2 = self.session.try_query(_wguid("2C39AE40-7D2E-5044-804E-8B6799D4CF9E"))
        if session2 is None:
            raise RuntimeError("IGraphicsCaptureSession2 不可用，无法保证禁用光标")
        try:
            session2.hcall(7, (ctypes.c_ubyte,), 0)
        finally:
            session2.release()
        self.session3 = self.session.try_query(
            _wguid("F2CDD966-22AE-5EA1-9596-3A289344C3BE"))
        try:
            actual = self.set_border_required(self._border_required)
            if actual is None:
                print("[capture] 系统不支持屏幕采集黄边开关", flush=True)
            else:
                print(f"[capture] 屏幕采集黄边={'开启' if actual else '关闭'}", flush=True)
        except _NATIVE_ERRORS as e:
            print(f"[capture] 屏幕采集黄边设置失败: {e}", flush=True)
        self._frame_delegate = _WDelegate(_frame_arrived_iid(), self._frame_event.set)
        self._frame_token = ctypes.c_int64()
        self.pool.hcall(8, (ctypes.c_void_p, ctypes.c_void_p),
                        ctypes.c_void_p(self._frame_delegate.ptr), ctypes.byref(self._frame_token))
        self.staging = None
        self.staging_size = (0, 0)
        self.session.hcall(6, ())
        with self._monitor_lock:
            self._active_monitor = monitor
        print(f"[capture] WGC 就绪：{mi.szDevice}，原点=({self._left},{self._top})，"
              f"尺寸={size.Width}x{size.Height}，include_cursor=False", flush=True)

    def _read_frame(self, frame):
        surface = frame.out(6, (), name="IDirect3DSurface")
        try:
            access = surface.query(_wguid("A9B3D012-3DF2-4EE3-B8D1-8695F457D3C1"))
            try:
                tex = access.out(3, (ctypes.c_void_p,), ctypes.byref(_IID_ID3D11Texture2D),
                                 name="ID3D11Texture2D")
            finally:
                access.release()
        finally:
            surface.release()
        try:
            desc = _D3D11Tex2DDesc()
            tex.call(10, None, (ctypes.c_void_p,), ctypes.byref(desc))
            w, h = int(desc.Width), int(desc.Height)
            if self.staging is None or self.staging_size != (w, h):
                if self.staging is not None:
                    self.staging.release()
                sd = _D3D11Tex2DDesc(w, h, 1, 1, 87, 1, 0, 3, 0, 0x20000, 0)
                self.staging = self.dev.out(5, (ctypes.c_void_p, ctypes.c_void_p),
                                            ctypes.byref(sd), None, name="WGC staging")
                self.staging_size = (w, h)
            self.ctx.call(47, None, (ctypes.c_void_p, ctypes.c_void_p),
                          ctypes.c_void_p(self.staging.ptr), ctypes.c_void_p(tex.ptr))
            mapped = _D3D11Mapped()
            self.ctx.hcall(14, (ctypes.c_void_p, wt.UINT, wt.UINT, wt.UINT, ctypes.c_void_p),
                           ctypes.c_void_p(self.staging.ptr), 0, 1, 0, ctypes.byref(mapped))
            try:
                back = self._backs[self._back_index]
                if back is None or (back.w, back.h) != (w, h):
                    back = _PixelBuffer(w, h)
                    self._backs[self._back_index] = back
                row_bytes = w * 4
                if mapped.RowPitch == row_bytes:
                    ctypes.memmove(back.address, mapped.pData, row_bytes * h)
                else:
                    for row in range(h):
                        ctypes.memmove(back.address + row * row_bytes,
                                       mapped.pData + row * mapped.RowPitch, row_bytes)
                with self._lock:
                    self._latest = back
                    self._latest_monitor = self._active_monitor
                    self._latest_left, self._latest_top = self._left, self._top
                self._back_index = 1 - self._back_index
            finally:
                self.ctx.call(15, None, (ctypes.c_void_p, wt.UINT),
                              ctypes.c_void_p(self.staging.ptr), 0)
        finally:
            tex.release()

    def _monitor_is_active(self, monitor):
        with self._monitor_lock:
            return self._target_monitor == monitor and self._active_monitor == monitor

    def _close_session(self):
        delegate = getattr(self, "_frame_delegate", None)
        if delegate is not None:
            try:
                self.pool.hcall(9, (ctypes.c_int64,), self._frame_token.value)
            except _NATIVE_ERRORS:
                pass
            delegate.release()
            self._frame_delegate = None
        if self.session3 is not None:
            self.session3.release()
            self.session3 = None
        for name in ("session", "pool"):
            obj = getattr(self, name, None)
            if obj is not None:
                _wclose(obj)
                setattr(self, name, None)
        for name in ("staging", "item", "rt_device", "ctx", "dev"):
            obj = getattr(self, name, None)
            if obj is not None:
                obj.release()
                setattr(self, name, None)
        with self._monitor_lock:
            self._active_monitor = None
        with self._lock:
            self._latest = None
            self._latest_monitor = None

    def _pump(self):
        _enable_thread_per_monitor_v2()
        ro_initialized = False
        try:
            hr = _combase.RoInitialize(1)
            if hr < 0 and hr != -2147417850:
                raise RuntimeError(f"RoInitialize hr=0x{hr & 0xFFFFFFFF:08X}")
            ro_initialized = hr >= 0
            while not self._closed:
                with self._monitor_lock:
                    monitor = self._target_monitor
                try:
                    self._setup(monitor)
                    while not self._closed and self._monitor_is_active(monitor):
                        self._frame_event.clear()
                        latest = None
                        while not self._closed and self._monitor_is_active(monitor):
                            ptr = ctypes.c_void_p()
                            self.pool.hcall(7, (ctypes.c_void_p,), ctypes.byref(ptr))
                            if not ptr.value:
                                break
                            if latest is not None:
                                latest.release()
                            latest = _WCom(ptr.value, "Direct3D11CaptureFrame")
                        if latest is not None:
                            try:
                                self._read_frame(latest)
                            finally:
                                latest.release()
                        else:
                            self._frame_event.wait(0.1)
                finally:
                    self._close_session()
        # noinspection PyBroadException
        except Exception as e:
            self.ok = False
            print(f"[wgc] 自有采集失败: {type(e).__name__}: {e}", flush=True)
        finally:
            self._close_session()
            if ro_initialized:
                _combase.RoUninitialize()

    def set_border_required(self, required):
        """设置并读回系统实际值；采集尚未就绪或系统不支持时返回 None。"""
        required = bool(required)
        with self._border_lock:
            self._border_required = required
            if self.session3 is None or not self.session3.ptr:
                return None
            self.session3.hcall(7, (ctypes.c_ubyte,), required)
            actual = ctypes.c_ubyte()
            self.session3.hcall(6, (ctypes.c_void_p,), ctypes.byref(actual))
            return bool(actual.value)

    def grab(self, x, y, w, h):
        if not self.ok:
            return None
        t0 = time.perf_counter()
        monitor = user32.MonitorFromPoint(wt.POINT(x + w // 2, y + h // 2), 1)
        with self._monitor_lock:
            changed = self._target_monitor != monitor
            active = self._active_monitor == monitor
            if changed:
                self._target_monitor = monitor
        if changed:
            with self._lock:
                self._latest = None
                self._latest_monitor = None
            self._frame_event.set()
            print("[capture] 指针进入另一显示器，正在切换 WGC 采集会话", flush=True)
        if not active:
            return None
        with self._lock:
            data = self._latest
            if data is None or self._latest_monitor != monitor:
                return None
            sx, sy = x - self._latest_left, y - self._latest_top
            frame_h, frame_w = data.h, data.w
            x0, y0 = max(0, sx), max(0, sy)
            x1, y1 = min(frame_w, sx + w), min(frame_h, sy + h)
            if x0 >= x1 or y0 >= y1:
                return None
            row_bytes = (x1 - x0) * 4
            out = bytearray(w * h * 4)
            out_view = memoryview(out)
            target_x, target_y = x0 - sx, y0 - sy
            for row in range(y0, y1):
                si = (row * frame_w + x0) * 4
                di = ((target_y + row - y0) * w + target_x) * 4
                out_view[di:di + row_bytes] = data.view[si:si + row_bytes]
        self.last_blt = time.perf_counter() - t0
        self.last_dib = 0.0
        return out

    def close(self):
        self._closed = True
        if self._thread is not threading.current_thread():
            self._thread.join(timeout=2.0)


_rng = random.Random(2026)   # 固定种子，行为可复现

def sentinel_grid_for(w):
    """由截区边长推哨兵分块数：目标块边长 sentinel_block_px，夹紧 [2, sentinel_grid_max]。
    块粒度跟随放大镜尺寸——固定 grid 会让大圆上的哨兵块过大、漏检小变化。
    上限别调太大：块数 = grid²，总采样 = 块数×每块点数，CPU 随其增长。"""
    bp = max(8, int(CFG.get("sentinel_block_px", 48)))
    gmax = max(2, int(CFG.get("sentinel_grid_max", 16)))
    return max(2, min(gmax, (w + bp - 1) // bp))

def sentinel_diff(cur, prev, w, h, hot):
    """按块随机采样并维护变化热度；精确 bytes 比较另行负责变化判定。"""
    grid = sentinel_grid_for(w)
    gw = max(1, w // grid)
    gh = max(1, h // grid)
    base = max(1, int(CFG.get("sentinel_samples", 4)))
    hot_cap = max(0, int(CFG.get("sentinel_hot_bonus", 4)))
    blocks = []
    for by in range(grid):
        y0 = by * gh
        for bx in range(grid):
            b = by * grid + bx
            n = base + min(hot_cap, hot.get(b, 0))
            hit = False
            for _ in range(n):
                x = bx * gw + _rng.randrange(gw)
                y = y0 + _rng.randrange(gh)
                i = (y * w + x) * 4
                # 任一分量变化 >24/255 才算变化：滤掉亚像素抖动、压缩微光
                if max(abs(cur[i] - prev[i]), abs(cur[i + 1] - prev[i + 1]),
                       abs(cur[i + 2] - prev[i + 2])) > 24:
                    hit = True
                    break
            if hit:
                blocks.append(b)
                hot[b] = min(hot_cap, hot.get(b, 0) + 1)
            elif hot.get(b):
                hot[b] -= 1        # 未命中即降温：热区冷却回基础采样
    return blocks

def encode_frame(raw, state):
    """raw: 直接 base64 BGRA；deflate: zlib L1（零依赖，JS 用原生 DecompressionStream 解）；
    auto: 前 10 帧探测压缩率，均值 >0.67 用 raw，否则 deflate。返回 (mode, payload)。"""
    mode = CFG["encode"]
    compressed = None
    if mode == "auto":
        if state["probe_n"] >= 900:   # 周期性重探：内容类型可能已变（桌面->视频等）
            state["probe_n"] = 0
            state["probe_ratio"] = 0.0
        state["probe_n"] += 1
        if state["probe_n"] <= 10:
            compressed = zlib.compress(raw, 1)
            state["probe_ratio"] += len(compressed) / len(raw)
            if state["probe_n"] == 10:
                state["mode"] = "deflate" if state["probe_ratio"] / 10 < 0.67 else "raw"
                print(f"[encode] probe done, ratio={state['probe_ratio']/10:.2f}, mode={state['mode']}")
        mode = state["mode"]
    if mode == "deflate":
        if compressed is None:
            compressed = zlib.compress(raw, 1)
        return "deflate", base64.b64encode(compressed).decode("ascii")
    return "raw", base64.b64encode(raw).decode("ascii")

def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lens_dimensions(diameter, shape="circle", rect_height=None):
    """返回可见区域的物理像素尺寸；普通入口限制 DMAX，全屏入口可超过。"""
    d = max(DMIN, int(diameter))
    if shape == "rectangle":
        if rect_height is None:
            return d, max(1, round(d * 9 / 16))
        return d, max(1, int(rect_height))
    return d, d


def point_in_lens(x, y, rect, diameter, shape="circle", rect_height=None):
    """系统指针隐藏和恢复共用的可见区域命中测试，不使用宿主透明方窗。"""
    cx = (rect.left + rect.right) / 2
    cy = (rect.top + rect.bottom) / 2
    width, height = lens_dimensions(diameter, shape, rect_height)
    if shape == "rectangle":
        return abs(x - cx) <= width / 2 and abs(y - cy) <= height / 2
    radius = width / 2
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2


def lens_window_drag_limits(vx, vy, vw, vh, diameter, shape="circle", rect_height=None):
    """返回宿主窗口可拖到的 (min_x, min_y, max_x, max_y)。

    transform 以窗口中心缩放，可见区域四周留有透明边距。
    钳制可见区域而不是整个固定宿主窗口，透明区仍能探出屏幕。
    """
    width, height = lens_dimensions(diameter, shape, rect_height)
    margin_x = (DMAX - width) // 2
    margin_y = (DMAX - height) // 2
    return (vx - margin_x, vy - margin_y,
            vx + vw - DMAX + margin_x, vy + vh - DMAX + margin_y)


def is_running_as_admin():
    try:
        return bool(shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def relaunch_as_admin():
    """通过 UAC 重启当前脚本/冻结程序；成功时旧进程应直接退出。"""
    if getattr(sys, "frozen", False):
        executable = sys.executable
        arguments = sys.argv[1:]
    else:
        executable = sys.executable
        arguments = [os.path.abspath(__file__), *sys.argv[1:]]
    params = subprocess.list2cmdline(arguments)
    print("[admin] 正在请求管理员权限……", flush=True)
    try:
        result = shell32.ShellExecuteW(None, "runas", executable, params, None, 1)
    except OSError as exc:
        print(f"[admin] 提权启动失败：{exc}", flush=True)
        return False
    if result <= 32:
        # ShellExecute 返回值是动作结果码，不是 GetLastError；取消 UAC 也走这里。
        print(f"[admin] 未获得管理员权限（ShellExecute={result}），继续普通权限运行", flush=True)
        return False
    return True

# ------------------------- 前台 PPT 全屏检测 -------------------------
def foreground_is_ppt_fullscreen():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = _process_exe_name(pid.value)
    if exe not in PPT_PROCESSES:
        return False
    rc_win = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc_win))
    mon = user32.MonitorFromWindow(hwnd, 2)                  # MONITOR_DEFAULTTONEAREST
    mi = MONITORINFOEXW()
    mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return False
    rc = mi.rcMonitor
    return (abs(rc_win.left - rc.left) <= 2 and abs(rc_win.top - rc.top) <= 2 and
            abs(rc_win.right - rc.right) <= 2 and abs(rc_win.bottom - rc.bottom) <= 2)



# ---------------- NVIDIA Image Scaling 1.0.3（NVScaler，WebGL2 实验移植） ----------------
# 来源：https://github.com/NVIDIAGameWorks/NVIDIAImageScaling
# NIS/NIS_Scaler.h、NIS/NIS_Config.h，Copyright(c) 2022 NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# The MIT License(MIT)
# Permission is hereby granted, free of charge, to any person obtaining a copy of
# this software and associated documentation files(the "Software"), to deal in
# the Software without restriction, including without limitation the rights to
# use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
# the Software, and to permit persons to whom the Software is furnished to do so,
# subject to the following conditions:
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
# 官方 compute shader 用共享内存复用邻域；WebGL2 改为源图亮度/边缘预计算 + 输出缩放。
# 官方配置拒绝 2x 以上；本实验档按用户要求保留同一数学路径，允许到 3x。
NIS_COEF_SCALER_B64 = (
    "AAAAAAAAAAAAAIA/AAAAAAAAAAAAAAAAAAAAAAAAAADtDT47qRNQvAAAgD/QRFg8idJeuwAAAAAAAAAAAAAAADtwzjsW+8u8"
    "sp1/P2Rd3DyJ0t67AAAAAAAAAAAAAAAA4C0QPJjdE72k334/5/spPVXBKLxvEgM6AAAAAAAAAABbsT88gSZCvVtCfj/5MWY9"
    "HqdovG8SAzoAAAAAAAAAAB6naDz67Wu9+1x9P7wFkj10RpS8bxIDOgAAAAAAAAAAufyHPAMJir2jAXw/xf6yPVg5tLxvEoM6"
    "AAAAAAAAAAAHX5g8vw6cvfp+ej/0/dQ90ETYvKabxDoAAAAAAAAAAJ7vpzx7FK693gJ5PyL99j1IUPy8bxIDOwAAAAAAAAAA"
    "7FG4PO0Nvr0i/XY/TYQNPuAtEL1SSR07AAAAAAAAAADvycM8XwfOvbgedT8Jih8+nDMive0NPjsAAAAAAAAAAKkT0DyI9Nu9"
    "Ad5yP6H4MT590DO9idJeOwAAAAAAAAAA0ETYPPkP6b1OYnA/lIdFPoLiR73gLZA7AAAAAAAAAADTvOM8s+rzvYSebT9Q/Fg+"
    "iPRbvS6QoDsAAAAAAAAAAPrt6zzb+f69g8BqP0SLbD5E+m29ylTBOwAAAAAAAAAAjgbwPG+BBL6C4mc/EoOAPiUGgb07cM47"
    "AAAAAAAAAAC1N/g8zH8Ivm+BZD+DwIo+KA+Lvdc07zsAAAAAAAAAAEhQ/DwW+wu+l/9gP30/lT4rGJW9ufwHPAAAAAAAAAAA"
    "SFD8PGB2D76Enl0/d76fPsDsnr0HXxg8AAAAAAAAAABuNAA9vAUSvuzAWT/6fqo+w/WovVXBKDwAAAAAAAAAAG40AD3P9xO+"
    "xtxVP30/tT7F/rK9NIA3PAAAAAAAAAAAbjQAPQaBFb6lvVE/iUHAPsgHvb2C4kc8AAAAAAAAAABuNAA9K4cWvvtcTT8MAss+"
    "pgrGvfd1YDwAAAAAAAAAAEhQ/DwZcxe+FR1JP6JF1j6pE9C91zRvPAAAAAAAAAAAtTf4PBlzF740okQ/kzrhPocW2b0kl388"
    "AAAAAAAAAAAhH/Q8GXMXvsUgQD+fPOw+ZRnivbn8hzwAAAAAAAAAAI4G8Dwrhxa+CD07P6s+9z7V5+q9dEaUPAAAAAAAAAAA"
    "+u3rPAaBFb4UPzY/IEEBP/wY873jpZs8AAAAAAAAAADTvOM8z/cTvuVhMT8nwgY/tRX7vQrXozwAAAAAAAAAAECk3zzOiBK+"
    "aCIsPy1DDD8lBgG+xSCwPAAAAAAAAAAA0ETYPIV8EL7nHSc/pb0RP4EEBb7sUbg8AAAAAAAAAACpE9A8XwcOvmreIT/nHRc/"
    "ufwHvluxvzwAAAAAAAAAAILixzzx9Aq+KH4cPyh+HD/x9Aq+guLHPAAAAAAAAAAAW7G/PLn8B77nHRc/at4hP18HDr6pE9A8"
    "AAAAAAAAAADsUbg8gQQFvqW9ET/nHSc/hXwQvtBE2DwAAAAAAAAAAMUgsDwlBgG+LUMMP2giLD/OiBK+QKTfPAAAAAAAAAAA"
    "CtejPLUV+70nwgY/5WExP8/3E77TvOM8AAAAAAAAAADjpZs8/BjzvSBBAT8UPzY/BoEVvvrt6zwAAAAAAAAAAHRGlDzV5+q9"
    "qz73Pgg9Oz8rhxa+jgbwPAAAAAAAAAAAufyHPGUZ4r2fPOw+xSBAPxlzF74hH/Q8AAAAAAAAAAAkl388hxbZvZM64T40okQ/"
    "GXMXvrU3+DwAAAAAAAAAANc0bzypE9C9okXWPhUdST8Zcxe+SFD8PAAAAAAAAAAA93VgPKYKxr0MAss++1xNPyuHFr5uNAA9"
    "AAAAAAAAAACC4kc8yAe9vYlBwD6lvVE/BoEVvm40AD0AAAAAAAAAADSANzzF/rK9fT+1PsbcVT/P9xO+bjQAPQAAAAAAAAAA"
    "VcEoPMP1qL36fqo+7MBZP7wFEr5uNAA9AAAAAAAAAAAHXxg8wOyevXe+nz6Enl0/YHYPvkhQ/DwAAAAAAAAAALn8BzwrGJW9"
    "fT+VPpf/YD8W+wu+SFD8PAAAAAAAAAAA1zTvOygPi72DwIo+b4FkP8x/CL61N/g8AAAAAAAAAAA7cM47JQaBvRKDgD6C4mc/"
    "b4EEvo4G8DwAAAAAAAAAAMpUwTtE+m29RItsPoPAaj/b+f69+u3rPAAAAAAAAAAALpCgO4j0W71Q/Fg+hJ5tP7Pq873TvOM8"
    "AAAAAAAAAADgLZA7guJHvZSHRT5OYnA/+Q/pvdBE2DwAAAAAAAAAAInSXjt90DO9ofgxPgHecj+I9Nu9qRPQPAAAAAAAAAAA"
    "7Q0+O5wzIr0Jih8+uB51P18Hzr3vycM8AAAAAAAAAABSSR074C0QvU2EDT4i/XY/7Q2+vexRuDwAAAAAAAAAAG8SAztIUPy8"
    "Iv32Pd4CeT97FK69nu+nPAAAAAAAAAAAppvEOtBE2Lz0/dQ9+n56P78OnL0HX5g8AAAAAAAAAABvEoM6WDm0vMX+sj2jAXw/"
    "AwmKvbn8hzwAAAAAAAAAAG8SAzp0RpS8vAWSPftcfT/67Wu9HqdoPAAAAAAAAAAAbxIDOh6naLz5MWY9W0J+P4EmQr1bsT88"
    "AAAAAAAAAABvEgM6VcEovOf7KT2k334/mN0TveAtEDwAAAAAAAAAAAAAAACJ0t67ZF3cPLKdfz8W+8u8O3DOOwAAAAAAAAAA"
    "AAAAAInSXrvQRFg8AACAP6kTULztDT47AAAAAAAAAAA="
)
NIS_COEF_USM_B64 = (
    "AAAAACegGb8noJk/J6AZvwAAAAAAAAAAAAAAAAAAAADtDT47GsAbvwBvmT/nHRe/7Q0+uwAAAAAAAAAAAAAAAC6QoDv7XB2/"
    "+Q+ZP+Y/FL+J0t67bxIDOgAAAAAAAAAA1zTvOxueHr8nMZg/094Qv1XBKLwAAAAAAAAAAAAAAAAHXxg8sp0fv8sQlz//IQ2/"
    "/mV3vAAAAAAAAAAAAAAAADSANzxOYiC/SL+VP94CCb93vp+8bxIDOgAAAAAAAAAAguJHPBKDIL/mP5Q/NKIEvz0s1LxvEgM6"
    "AAAAAAAAAAAep2g8094gv76fkj/FIAC/3NcBvW8SAzoAAAAAAAAAACSXfzxOYiC/pU6QP30/9b4JGx69bxIDOgAAAAAAAAAA"
    "ufyHPLKdH79v8I0/5/vpvlr1Ob1vEoM6AAAAAAAAAADgLZA8IGMev09Aiz/kg96+PuhZvW8SgzoAAAAAAAAAAHRGlDz/IR2/"
    "aW+IP7wF0r5t53u9ppvEOgAAAAAAAAAA46WbPMxdG78bL4U/+MLEvk3zjr2mm8Q6AAAAAAAAAAB3vp887MAZv5EPgj8i/ba+"
    "UwWjvW8SAzsAAAAAAAAAAArXozy+wRe/xEJ9P0I+qL4Q6be9UkkdOwAAAAAAAAAACtejPPT9FL99P3U/UPyYvjsBzb3tDT47"
    "AAAAAAAAAAAK16M8BaMSvw3gbT9euom+ZRnivYnSXjsAAAAAAAAAAArXozw73w+/j8JlP7N7cr61Ffu9JJd/OwAAAAAAAAAA"
    "nu+nPLG/DL/EQl0/qoJRvvCFCb7gLZA7AAAAAAAAAAAK16M8Y38Jv2+BVD9pAC++GQQWvi6QoDsAAAAAAAAAAHe+nzxPHga/"
    "zF1LPxb7C75BgiK+fPKwOwAAAAAAAAAAd76fPDy9Ar9BgkI/zhnRvaCJML7KVME7AAAAAAAAAADjpZs8W0L+vhUdOT9L6oS9"
    "2/k+vjtwzjsAAAAAAAAAAAdfmDyZu/a+8kEvP/rt67wofky+idLeOwAAAAAAAAAAB1+YPGkA775CYCU/B18YPKyLW77XNO87"
    "AAAAAAAAAADgLZA8J8LmvgwCGz/KMkQ9+n5qvrn8BzwAAAAAAAAAAE0VjDx3vt++pb0RP1fsrz1seHq+4C0QPAAAAAAAAAAA"
    "JuSDPCL91r6rPgc/EoMAPoEEhb4ukCA8AAAAAAAAAAAm5IM88kHPvnUC+j7VeCk+OwGNvlXBKDwAAAAAAAAAAP5ldzywA8e+"
    "FD/mPpf/UD70/ZS+Dk8vPAAAAAAAAAAAHqdoPNIAvr6FfNA+bHh6Pq36nL5bsT88AAAAAAAAAAD3dWA8GQS2vqMBvD68BZI+"
    "C0alvoLiRzwAAAAAAAAAANBEWDzWxa2+sAOnPrADpz7Wxa2+0ERYPAAAAAAAAAAAguJHPAtGpb68BZI+owG8PhkEtr73dWA8"
    "AAAAAAAAAABbsT88rfqcvmx4ej6FfNA+0gC+vh6naDwAAAAAAAAAAA5PLzz0/ZS+l/9QPhQ/5j6wA8e+/mV3PAAAAAAAAAAA"
    "VcEoPDsBjb7VeCk+dQL6PvJBz74m5IM8AAAAAAAAAAAukCA8gQSFvhKDAD6rPgc/Iv3WvibkgzwAAAAAAAAAAOAtEDxseHq+"
    "V+yvPaW9ET93vt++TRWMPAAAAAAAAAAAufwHPPp+ar7KMkQ9DAIbPyfC5r7gLZA8AAAAAAAAAADXNO87rItbvgdfGDxCYCU/"
    "aQDvvgdfmDwAAAAAAAAAAInS3jsofky++u3rvPJBLz+Zu/a+B1+YPAAAAAAAAAAAO3DOO9v5Pr5L6oS9FR05P1tC/r7jpZs8"
    "AAAAAAAAAADKVME7oIkwvs4Z0b1BgkI/PL0Cv3e+nzwAAAAAAAAAAHzysDtBgiK+FvsLvsxdSz9PHga/d76fPAAAAAAAAAAA"
    "LpCgOxkEFr5pAC++b4FUP2N/Cb8K16M8AAAAAAAAAADgLZA78IUJvqqCUb7EQl0/sb8Mv57vpzwAAAAAAAAAACSXfzu1Ffu9"
    "s3tyvo/CZT873w+/CtejPAAAAAAAAAAAidJeO2UZ4r1euom+DeBtPwWjEr8K16M8AAAAAAAAAADtDT47OwHNvVD8mL59P3U/"
    "9P0UvwrXozwAAAAAAAAAAFJJHTsQ6be9Qj6ovsRCfT++wRe/CtejPAAAAAAAAAAAbxIDO1MFo70i/ba+kQ+CP+zAGb93vp88"
    "AAAAAAAAAACmm8Q6TfOOvfjCxL4bL4U/zF0bv+OlmzwAAAAAAAAAAKabxDpt53u9vAXSvmlviD//IR2/dEaUPAAAAAAAAAAA"
    "bxKDOj7oWb3kg96+T0CLPyBjHr/gLZA8AAAAAAAAAABvEoM6WvU5vef76b5v8I0/sp0fv7n8hzwAAAAAAAAAAG8SAzoJGx69"
    "fT/1vqVOkD9OYiC/JJd/PAAAAAAAAAAAbxIDOtzXAb3FIAC/vp+SP9PeIL8ep2g8AAAAAAAAAABvEgM6PSzUvDSiBL/mP5Q/"
    "EoMgv4LiRzwAAAAAAAAAAG8SAzp3vp+83gIJv0i/lT9OYiC/NIA3PAAAAAAAAAAAAAAAAP5ld7z/IQ2/yxCXP7KdH78HXxg8"
    "AAAAAAAAAAAAAAAAVcEovNPeEL8nMZg/G54ev9c07zsAAAAAAAAAAG8SAzqJ0t675j8Uv/kPmT/7XB2/LpCgOwAAAAAAAAAA"
    "AAAAAO0NPrvnHRe/AG+ZPxrAG7/tDT47AAAAAAAAAAA="
)

NIS_CONFIG_GLSL = r"""
uniform float uDetectRatio;
uniform float uDetectThres;
uniform float uMinContrastRatio;
uniform float uRatioNorm;
uniform float uContrastBoost;
uniform float uEps;
uniform float uSharpStartY;
uniform float uSharpScaleY;
uniform float uSharpStrengthMin;
uniform float uSharpStrengthScale;
uniform float uSharpLimitMin;
uniform float uSharpLimitScale;
"""

NIS_COMMON_GLSL = r"""
float getY(vec3 rgb) {
  return 0.2126 * rgb.r + 0.7152 * rgb.g + 0.0722 * rgb.b;
}
vec4 GetEdgeMap(float p[9]) {
  float g_0 = abs(p[0] + p[1] + p[2] - p[6] - p[7] - p[8]);
  float g_45 = abs(p[3] + p[0] + p[1] - p[7] - p[8] - p[5]);
  float g_90 = abs(p[0] + p[3] + p[6] - p[2] - p[5] - p[8]);
  float g_135 = abs(p[3] + p[6] + p[7] - p[1] - p[2] - p[5]);
  float g_0_90_max = max(g_0, g_90);
  float g_0_90_min = min(g_0, g_90);
  float g_45_135_max = max(g_45, g_135);
  float g_45_135_min = min(g_45, g_135);
  if (g_0_90_max + g_45_135_max == 0.0) return vec4(0.0);
  float e_0_90 = min(g_0_90_max / (g_0_90_max + g_45_135_max), 1.0);
  float e_45_135 = 1.0 - e_0_90;
  bool c_0_90 = (g_0_90_max > (g_0_90_min * uDetectRatio)) &&
                (g_0_90_max > uDetectThres) && (g_0_90_max > g_45_135_min);
  bool c_45_135 = (g_45_135_max > (g_45_135_min * uDetectRatio)) &&
                  (g_45_135_max > uDetectThres) && (g_45_135_max > g_0_90_min);
  bool c_g_0_90 = g_0_90_max == g_0;
  bool c_g_45_135 = g_45_135_max == g_45;
  float f_e_0_90 = (c_0_90 && c_45_135) ? e_0_90 : 1.0;
  float f_e_45_135 = (c_0_90 && c_45_135) ? e_45_135 : 1.0;
  float weight_0 = (c_0_90 && c_g_0_90) ? f_e_0_90 : 0.0;
  float weight_90 = (c_0_90 && !c_g_0_90) ? f_e_0_90 : 0.0;
  float weight_45 = (c_45_135 && c_g_45_135) ? f_e_45_135 : 0.0;
  float weight_135 = (c_45_135 && !c_g_45_135) ? f_e_45_135 : 0.0;
  return vec4(weight_0, weight_90, weight_45, weight_135);
}
"""

NIS_EDGE_FS = """#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uSrc;
uniform vec2 uSrcSize;
""" + NIS_CONFIG_GLSL + NIS_COMMON_GLSL + r"""
in vec2 vUv;
layout(location = 0) out vec4 outY;
layout(location = 1) out vec4 outEdge;
void main() {
  ivec2 pos = ivec2(gl_FragCoord.xy);
  ivec2 hi = ivec2(uSrcSize) - 1;
  float p[9];
  for (int y = 0; y < 3; ++y) {
    for (int x = 0; x < 3; ++x) {
      ivec2 q = clamp(pos + ivec2(x - 1, y - 1), ivec2(0), hi);
      p[y * 3 + x] = getY(texelFetch(uSrc, q, 0).rgb);
    }
  }
  outY = vec4(p[4], 0.0, 0.0, 1.0);
  outEdge = GetEdgeMap(p);
}
"""

NIS_SCALE_FS = """#version 300 es
precision highp float;
precision highp int;
uniform sampler2D uSrc;
uniform sampler2D uY;
uniform sampler2D uEdge;
uniform sampler2D uCoefScaler;
uniform sampler2D uCoefUSM;
uniform vec2 uSrcSize;
uniform vec2 uDstSize;
uniform vec2 uScale;
in vec2 vUv;
out vec4 fragColor;
""" + NIS_CONFIG_GLSL + NIS_COMMON_GLSL + r"""
float nisCoef(sampler2D bank, int phase, int i) {
  vec4 v = texelFetch(bank, ivec2(i < 4 ? 0 : 1, phase), 0);
  return v[i & 3];
}
float CalcLTI(float p0, float p1, float p2, float p3, float p4, float p5, int phase) {
  bool selector = phase <= 32;
  float sel = selector ? p0 : p3;
  float a_min = min(min(p1, p2), sel);
  float a_max = max(max(p1, p2), sel);
  sel = selector ? p2 : p5;
  float b_min = min(min(p3, p4), sel);
  float b_max = max(max(p3, p4), sel);
  float a_cont = a_max - a_min;
  float b_cont = b_max - b_min;
  float cont_ratio = max(a_cont, b_cont) / (min(a_cont, b_cont) + uEps);
  return (1.0 - clamp((cont_ratio - uMinContrastRatio) * uRatioNorm, 0.0, 1.0)) * uContrastBoost;
}
vec4 GetInterpEdgeMap(vec4 edge[4], float fx, float fy) {
  vec4 h0 = mix(edge[0], edge[1], fx);
  vec4 h1 = mix(edge[2], edge[3], fx);
  return mix(h0, h1, fy);
}
float EvalPoly6(float pxl[6], int phase) {
  float y = 0.0;
  float y_usm = 0.0;
  for (int i = 0; i < 6; ++i) {
    y += nisCoef(uCoefScaler, phase, i) * pxl[i];
    y_usm += nisCoef(uCoefUSM, phase, i) * pxl[i];
  }
  float y_scale = 1.0 - clamp((y - uSharpStartY) * uSharpScaleY, 0.0, 1.0);
  float y_sharpness = y_scale * uSharpStrengthScale + uSharpStrengthMin;
  y_usm *= y_sharpness;
  float y_limit = (y_scale * uSharpLimitScale + uSharpLimitMin) * y;
  y_usm = min(y_limit, max(-y_limit, y_usm));
  y_usm *= CalcLTI(pxl[0], pxl[1], pxl[2], pxl[3], pxl[4], pxl[5], phase);
  return y + y_usm;
}
float FilterNormal(float p[36], int phase_x, int phase_y) {
  float h_acc = 0.0;
  for (int j = 0; j < 6; ++j) {
    float v_acc = 0.0;
    for (int i = 0; i < 6; ++i) {
      v_acc += p[i * 6 + j] * nisCoef(uCoefScaler, phase_y, i);
    }
    h_acc += v_acc * nisCoef(uCoefScaler, phase_x, j);
  }
  return h_acc;
}
float AddDirFilters(float p[36], float fx, float fy, int phase_x, int phase_y, vec4 w) {
  float f = 0.0;
  if (w.x > 0.0) {
    float interp0Deg[6];
    for (int i = 0; i < 6; ++i) interp0Deg[i] = mix(p[i * 6 + 2], p[i * 6 + 3], fx);
    f += EvalPoly6(interp0Deg, phase_y) * w.x;
  }
  if (w.y > 0.0) {
    float interp90Deg[6];
    for (int i = 0; i < 6; ++i) interp90Deg[i] = mix(p[12 + i], p[18 + i], fy);
    f += EvalPoly6(interp90Deg, phase_x) * w.y;
  }
  if (w.z > 0.0) {
    float phase_b45 = 0.5 + 0.5 * (fx - fy);
    float temp[7];
    temp[1] = mix(p[13], p[8], phase_b45);
    temp[3] = mix(p[20], p[15], phase_b45);
    temp[5] = mix(p[27], p[22], phase_b45);
    phase_b45 -= 0.5;
    float a = phase_b45 >= 0.0 ? p[2] : p[12];
    float b = phase_b45 >= 0.0 ? p[9] : p[19];
    float c = phase_b45 >= 0.0 ? p[16] : p[26];
    float d = phase_b45 >= 0.0 ? p[23] : p[35];
    temp[0] = mix(p[7], a, abs(phase_b45));
    temp[2] = mix(p[14], b, abs(phase_b45));
    temp[4] = mix(p[21], c, abs(phase_b45));
    temp[6] = mix(p[28], d, abs(phase_b45));
    float interp45Deg[6];
    float phase_p45 = fx + fy;
    int offset = phase_p45 >= 1.0 ? 1 : 0;
    for (int i = 0; i < 6; ++i) interp45Deg[i] = temp[i + offset];
    phase_p45 -= float(offset);
    f += EvalPoly6(interp45Deg, int(phase_p45 * 64.0)) * w.z;
  }
  if (w.w > 0.0) {
    float phase_b135 = 0.5 * (fx + fy);
    float temp[7];
    temp[1] = mix(p[19], p[26], phase_b135);
    temp[3] = mix(p[14], p[21], phase_b135);
    temp[5] = mix(p[9], p[16], phase_b135);
    phase_b135 -= 0.5;
    float a = phase_b135 >= 0.0 ? p[32] : p[18];
    float b = phase_b135 >= 0.0 ? p[27] : p[13];
    float c = phase_b135 >= 0.0 ? p[22] : p[8];
    float d = phase_b135 >= 0.0 ? p[17] : p[3];
    temp[0] = mix(p[25], a, abs(phase_b135));
    temp[2] = mix(p[20], b, abs(phase_b135));
    temp[4] = mix(p[15], c, abs(phase_b135));
    temp[6] = mix(p[10], d, abs(phase_b135));
    float interp135Deg[6];
    float phase_p135 = 1.0 + fx - fy;
    int offset = phase_p135 >= 1.0 ? 1 : 0;
    for (int i = 0; i < 6; ++i) interp135Deg[i] = temp[i + offset];
    phase_p135 -= float(offset);
    f += EvalPoly6(interp135Deg, int(phase_p135 * 64.0)) * w.w;
  }
  return f;
}
float LoadY(ivec2 p) {
  return texelFetch(uY, clamp(p, ivec2(0), ivec2(uSrcSize) - 1), 0).r;
}
vec4 LoadEdge(ivec2 p) {
  return texelFetch(uEdge, clamp(p, ivec2(0), ivec2(uSrcSize) - 1), 0);
}
void main() {
  vec2 src = vUv * uDstSize * uScale - 0.5;
  vec2 floored = floor(src);
  ivec2 base = ivec2(floored);
  vec2 f = src - floored;
  ivec2 phase = ivec2(f * 64.0);
  vec4 edge[4];
  float p[36];
  for (int y = 0; y < 6; ++y) {
    for (int x = 0; x < 6; ++x) p[y * 6 + x] = LoadY(base + ivec2(x - 2, y - 2));
  }
  for (int y = 0; y < 2; ++y) {
    for (int x = 0; x < 2; ++x) edge[y * 2 + x] = LoadEdge(base + ivec2(x, y));
  }
  vec4 w = GetInterpEdgeMap(edge, f.x, f.y);
  float baseWeight = 1.0 - w.x - w.y - w.z - w.w;
  float opY = FilterNormal(p, phase.x, phase.y) * baseWeight;
  opY += AddDirFilters(p, f.x, f.y, phase.x, phase.y, w);
  vec4 op = texture(uSrc, (src + 0.5) / uSrcSize);
  float corr = opY - getY(op.rgb);
  fragColor = vec4(clamp(op.rgb + corr, 0.0, 1.0), 1.0);
}
"""

NIS_JS = r"""
const NIS = (function() {
  const D = __D__;
  const canvas = document.createElement('canvas');
  canvas.width = D; canvas.height = D;
  const gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true, alpha: false,
                                         antialias: false, depth: false, stencil: false });
  let ok = !!gl;
  let error = ok ? '' : 'WebGL2 unavailable';
  if (ok && !gl.getExtension('EXT_color_buffer_float')) {
    ok = false;
    error = 'EXT_color_buffer_float unavailable';
  }
  function sh(type, source) {
    if (!ok) return null;
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source); gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      ok = false;
      error = gl.getShaderInfoLog(shader) || 'shader compilation failed';
      console.error('[nis]', error);
      return null;
    }
    return shader;
  }
  function prog(fragment) {
    const p = gl.createProgram();
    const v = sh(gl.VERTEX_SHADER, GL_VS_GLSL);
    const f = sh(gl.FRAGMENT_SHADER, fragment);
    if (!v || !f) return null;
    gl.attachShader(p, v); gl.attachShader(p, f); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      ok = false;
      error = gl.getProgramInfoLog(p) || 'program link failed';
      console.error('[nis]', error);
      return null;
    }
    return p;
  }
  function makeTex(w, h, internal, format, type, data, filter) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, format, type, data);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return t;
  }
  function floats(b64) {
    const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
    return new Float32Array(bytes.buffer);
  }
  let pEdge = null, pScale = null, preFbo = null;
  let srcTex = null, yTex = null, edgeTex = null, coefScaler = null, coefUSM = null;
  let vbo = null;
  const attribLocations = new Map();
  const uniformLocations = new Map();
  function attribLoc(p, name) {
    let locations = attribLocations.get(p);
    if (!locations) attribLocations.set(p, locations = new Map());
    if (!locations.has(name)) locations.set(name, gl.getAttribLocation(p, name));
    return locations.get(name);
  }
  function uniformLoc(p, name) {
    let locations = uniformLocations.get(p);
    if (!locations) uniformLocations.set(p, locations = new Map());
    if (!locations.has(name)) locations.set(name, gl.getUniformLocation(p, name));
    return locations.get(name);
  }
  if (ok) {
    canvas.addEventListener('webglcontextlost', function(e) {
      e.preventDefault(); ok = false; error = 'WebGL context lost';
    });
    pEdge = prog(NIS_EDGE_FS_GLSL);
    pScale = prog(NIS_SCALE_FS_GLSL);
    srcTex = makeTex(2, 2, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, null, gl.LINEAR);
    yTex = makeTex(D, D, gl.R32F, gl.RED, gl.FLOAT, null, gl.NEAREST);
    edgeTex = makeTex(D, D, gl.RGBA32F, gl.RGBA, gl.FLOAT, null, gl.NEAREST);
    coefScaler = makeTex(2, 64, gl.RGBA32F, gl.RGBA, gl.FLOAT,
                         floats(NIS_COEF_SCALER_B64), gl.NEAREST);
    coefUSM = makeTex(2, 64, gl.RGBA32F, gl.RGBA, gl.FLOAT,
                      floats(NIS_COEF_USM_B64), gl.NEAREST);
    preFbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, preFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, yTex, 0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, edgeTex, 0);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) {
      ok = false;
      error = 'float framebuffer incomplete';
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  }
  function draw(p) {
    const loc = attribLoc(p, 'aPos');
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function bindTex(unit, texture, p, name) {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.uniform1i(uniformLoc(p, name), unit);
  }
  function setConfig(p, w, h) {
    const sharpness = 0.5;
    const slider = sharpness - 0.5;
    const maxScale = slider >= 0 ? 1.25 : 1.75;
    const minScale = slider >= 0 ? 1.25 : 1.0;
    const limitScale = slider >= 0 ? 1.25 : 1.0;
    const strengthMin = Math.max(0, 0.4 + slider * minScale * 1.2);
    const strengthMax = 1.6 + slider * maxScale * 1.8;
    const limitMin = Math.max(0.1, 0.14 + slider * limitScale * 0.32);
    const limitMax = 0.5 + slider * limitScale * 0.6;
    const values = {
      uDetectRatio: 2 * 1127 / 1024,
      uDetectThres: 64 / 1024,
      uMinContrastRatio: 2,
      uRatioNorm: 1 / (10 - 2),
      uContrastBoost: 1,
      uEps: 1 / 255,
      uSharpStartY: 0.45,
      uSharpScaleY: 1 / (0.9 - 0.45),
      uSharpStrengthMin: strengthMin,
      uSharpStrengthScale: strengthMax - strengthMin,
      uSharpLimitMin: limitMin,
      uSharpLimitScale: limitMax - limitMin
    };
    for (const name in values) gl.uniform1f(uniformLoc(p, name), values[name]);
    gl.uniform2f(uniformLoc(p, 'uSrcSize'), w, h);
    gl.uniform2f(uniformLoc(p, 'uDstSize'), D, D);
    gl.uniform2f(uniformLoc(p, 'uScale'), w / D, h / D);
  }
  return {
    get ok() { return ok && !!pEdge && !!pScale && !!preFbo; },
    get error() { return error || 'initialization failed'; },
    render(imgData, w, h) {
      if (!this.ok) return null;
      if (gl.isContextLost()) { ok = false; return null; }
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, imgData.data);
      gl.bindFramebuffer(gl.FRAMEBUFFER, preFbo);
      gl.viewport(0, 0, w, h);
      gl.useProgram(pEdge);
      bindTex(0, srcTex, pEdge, 'uSrc');
      setConfig(pEdge, w, h);
      draw(pEdge);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, D, D);
      gl.useProgram(pScale);
      bindTex(0, srcTex, pScale, 'uSrc');
      bindTex(1, yTex, pScale, 'uY');
      bindTex(2, edgeTex, pScale, 'uEdge');
      bindTex(3, coefScaler, pScale, 'uCoefScaler');
      bindTex(4, coefUSM, pScale, 'uCoefUSM');
      setConfig(pScale, w, h);
      draw(pScale);
      if (!_rp || _rp.length !== D * D * 4) _rp = new Uint8Array(D * D * 4);
      gl.readPixels(0, 0, D, D, gl.RGBA, gl.UNSIGNED_BYTE, _rp);
      const error = gl.getError();
      if (gl.isContextLost()) { ok = false; return null; }
      if (error !== gl.NO_ERROR) return null;
      const out = _outImg(), o = out.data;
      for (let y = 0; y < D; y++) {
        const sp = (D - 1 - y) * D * 4;
        o.set(_rp.subarray(sp, sp + D * 4), y * D * 4);
      }
      return out;
    },
    reset() {
      if (!gl) return;
      gl.bindFramebuffer(gl.FRAMEBUFFER, preFbo);
      gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.clear(gl.COLOR_BUFFER_BIT);
    }
  };
})();
try { window.nis_status(NIS.ok ? 'ok' : NIS.error); } catch (e) {}
"""


# ---------------- GL-Lanczos：PIL LANCZOS+USM 管线的 WebGL 复刻 ----------------
# 数学上与 PIL 等价：Lanczos-3 可分离卷积（H/V 两 pass）+ σ2 高斯模糊（H/V）+
# USM 合成（c + 0.6·(c−b)，阈值 2/255）。像素重活全在浏览器进程，Python 线程只抓+压。
GLZ_LANCZOS_FS = """#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform vec2 uSrcSize;
uniform vec2 uDstSize;
in vec2 vUv;
out vec4 fragColor;
float sinc1(float x) { x *= 3.14159265358979; return abs(x) < 1e-5 ? 1.0 : sin(x) / x; }
float lanczos3(float x) { return abs(x) >= 3.0 ? 0.0 : sinc1(x) * sinc1(x / 3.0); }
void main() {
  // 单趟 2D Lanczos（49 tap）：与可分离两趟数学等价，但消除中间纹理链
  // （高倍放大断续疑为该链与 16F FBO 的状态交互所致）
  vec2 sp = (vUv * uDstSize - 0.5) * (uSrcSize / uDstSize);
  vec2 base = floor(sp);
  vec4 acc = vec4(0.0);
  float wsum = 0.0;
  for (int j = -3; j <= 3; j++) {
    for (int i = -3; i <= 3; i++) {
      vec2 tap = base + vec2(float(i), float(j));
      vec2 dd = sp - tap;
      float w = lanczos3(dd.x) * lanczos3(dd.y);
      acc += texture(uSrc, (tap + 0.5) / uSrcSize) * w;
      wsum += w;
    }
  }
  fragColor = acc / wsum;
}
"""

GLZ_GAUSS_FS = """#version 300 es
precision highp float;
uniform sampler2D uSrc;
uniform vec2 uSrcSize;
uniform vec2 uDstSize;
uniform vec2 uDir;
in vec2 vUv;
out vec4 fragColor;
void main() {
  vec2 sp = (vUv * uDstSize - 0.5) * (uSrcSize / uDstSize);
  vec2 base = floor(sp);
  vec4 acc = vec4(0.0);
  float wsum = 0.0;
  for (int i = -4; i <= 4; i++) {
    vec2 tap = base + uDir * float(i);
    float w = exp(-float(i * i) / 8.0);   // σ=2
    acc += texture(uSrc, (tap + 0.5) / uSrcSize) * w;
    wsum += w;
  }
  fragColor = acc / wsum;
}
"""

GLZ_USM_FS = """#version 300 es
precision highp float;
uniform sampler2D uOrig;
uniform sampler2D uBlur;
uniform float uAmount;
uniform float uThresh;
in vec2 vUv;
out vec4 fragColor;
void main() {
  vec4 c = texture(uOrig, vUv);
  vec4 d = c - texture(uBlur, vUv);
  vec4 m = step(vec4(uThresh), abs(d));
  fragColor = clamp(c + uAmount * d * m, 0.0, 1.0);
}
"""

# ---------------- WebGL2 共用全屏三角形 ----------------
GL_VS_GLSL = """#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() { vUv = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }
"""

GLZ_JS = r"""
let _rp = null, _outD = null;
function _outImg() {
  if (!_outD) _outD = new ImageData(D, D);
  return _outD;
}
// ---------------- GL-Lanczos 管理模块（PIL LANCZOS+USM 的 WebGL 复刻，4 pass）----------------
const GLZ = (function() {
  const D = __D__;
  const canvas = document.createElement('canvas');
  canvas.width = D; canvas.height = D;
  const gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true, alpha: false,
                                         antialias: false, depth: false, stencil: false });
  let ok = !!gl;
  // 关键：中间纹理必须浮点。Lanczos 负瓣的过冲/下冲(<0/>1)写进 RGBA8 会被截断，
  // 第二遍卷积在残缺数据上进行 → 高倍放大时笔画断续。RGBA32F 全程保持过冲。
  if (ok && !gl.getExtension('EXT_color_buffer_float')) ok = false;
  function sh(type, src) {
    if (!ok) return null;
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { ok = false; return null; }
    return s;
  }
  function prog(fs) {
    const p = gl.createProgram();
    const v = sh(gl.VERTEX_SHADER, GL_VS_GLSL);
    const f = sh(gl.FRAGMENT_SHADER, fs);
    if (!v || !f) return null;
    gl.attachShader(p, v); gl.attachShader(p, f); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { ok = false; return null; }
    return p;
  }
  let pLanc = null, pGauss = null, pUsm = null;
  let srcTex = null, texV = null, texB1 = null, texB2 = null;
  let fboV = null, fboB1 = null, fboB2 = null;
  let vbo = null;
  const attribLocations = new Map();
  const uniformLocations = new Map();
  function attribLoc(p, name) {
    let locations = attribLocations.get(p);
    if (!locations) attribLocations.set(p, locations = new Map());
    if (!locations.has(name)) locations.set(name, gl.getAttribLocation(p, name));
    return locations.get(name);
  }
  function uniformLoc(p, name) {
    let locations = uniformLocations.get(p);
    if (!locations) uniformLocations.set(p, locations = new Map());
    if (!locations.has(name)) locations.set(name, gl.getUniformLocation(p, name));
    return locations.get(name);
  }
  function makeTex(w, h, internal) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    const isFloat = (internal === gl.RGBA32F);
    gl.texImage2D(gl.TEXTURE_2D, 0, internal || gl.RGBA, w, h, 0,
                  gl.RGBA, isFloat ? gl.FLOAT : gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return t;
  }
  function makeFbo(t) {
    const f = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, f);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return f;
  }
  if (ok) {
    canvas.addEventListener('webglcontextlost', function(e) { e.preventDefault(); ok = false; });
    pLanc = prog(GLZ_LANCZOS_FS); pGauss = prog(GLZ_GAUSS_FS); pUsm = prog(GLZ_USM_FS);
    srcTex = makeTex(2, 2);
    texV = makeTex(D, D, gl.RGBA32F); texB1 = makeTex(D, D, gl.RGBA32F);
    texB2 = makeTex(D, D, gl.RGBA32F);
    fboV = makeFbo(texV); fboB1 = makeFbo(texB1); fboB2 = makeFbo(texB2);
    // FBO 完整性：16F 帧缓冲在个别驱动上可能不可渲染，静默渲染是未定义行为
    gl.bindFramebuffer(gl.FRAMEBUFFER, fboV);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) ok = false;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  }
  function draw(p) {
    const loc = attribLoc(p, 'aPos');
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function pass(p, tex, sw, sh, dw, dh, fbo, dx, dy) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.viewport(0, 0, dw, dh);
    gl.useProgram(p);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.uniform1i(uniformLoc(p, 'uSrc'), 0);
    gl.uniform2f(uniformLoc(p, 'uSrcSize'), sw, sh);
    gl.uniform2f(uniformLoc(p, 'uDstSize'), dw, dh);
    const du = uniformLoc(p, 'uDir');
    if (du) gl.uniform2f(du, dx, dy);
    draw(p);
  }
  return {
    get ok() { return ok && !!pLanc && !!pGauss && !!pUsm; },
    render(imgData, w, h) {
      if (!this.ok) return null;
      if (gl.isContextLost()) { ok = false; return null; }
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, imgData.data);
      pass(pLanc, srcTex, w, h, D, D, fboV, 0, 0);     // ① Lanczos 单趟 2D（49 tap）
      pass(pGauss, texV, D, D, D, D, fboB1, 1, 0);     // ② 高斯横向
      pass(pGauss, texB1, D, D, D, D, fboB2, 0, 1);    // ③ 高斯纵向
      // ⑤ USM 合成到默认帧缓冲：c + 0.6(c−b)，阈值 2/255
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, D, D);
      gl.useProgram(pUsm);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, texV);
      gl.uniform1i(uniformLoc(pUsm, 'uOrig'), 0);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, texB2);
      gl.uniform1i(uniformLoc(pUsm, 'uBlur'), 1);
      gl.uniform1f(uniformLoc(pUsm, 'uAmount'), 0.6);
      gl.uniform1f(uniformLoc(pUsm, 'uThresh'), 2.0 / 255.0);
      draw(pUsm);
      if (!_rp || _rp.length !== D * D * 4) _rp = new Uint8Array(D * D * 4);
      gl.readPixels(0, 0, D, D, gl.RGBA, gl.UNSIGNED_BYTE, _rp);
      const error = gl.getError();
      if (gl.isContextLost()) { ok = false; return null; }
      if (error !== gl.NO_ERROR) return null;
      const out = _outImg(), o = out.data;
      for (let y = 0; y < D; y++) {
        const sp = (D - 1 - y) * D * 4;
        o.set(_rp.subarray(sp, sp + D * 4), y * D * 4);
      }
      return out;
    },
    reset() {
      if (!gl) return;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    }
  };
})();
try { window.glz_status(GLZ.ok ? 1 : 0); } catch (e) {}
"""

# ------------------------- 页面 -------------------------
def page_html(cfg):
    lens_w, lens_h = lens_dimensions(
        cfg["diameter"], cfg.get("shape", "circle"), cfg.get("rect_height"))
    shape_height = f"{lens_h / lens_w * 100:.12g}%"
    shape_radius = "0" if cfg.get("shape") == "rectangle" else "50%"
    return """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html, body {{ margin:0; width:100%; height:100%; background:transparent; overflow:hidden; }}
body {{ position:relative; }}
#lens {{ width:100%; height:{shape_height}; border-radius:{shape_radius}; overflow:hidden;
         position:absolute; left:0; top:0; bottom:0; margin:auto 0;
         box-sizing:border-box; cursor:default; transform-origin:center center;
         transform:scale({scale});   /* 首屏就应用 CFG 尺寸，不能等第一次滚轮才初始化 */
         border:{bw}px {bs} {bc}; }}   /* 普通 resize 走 transform 缩放；全屏由单独入口管理 */
#view {{ position:absolute; inset:0; width:100%; height:100%; }}
</style></head><body>
<div id="lens"><canvas id="view" width="{d}" height="{d}"></canvas></div>
<script>
const GL_VS_GLSL = {gl_vs};
const GLZ_LANCZOS_FS = {glz_lanczos};
const GLZ_GAUSS_FS = {glz_gauss};
const GLZ_USM_FS = {glz_usm};
const NIS_EDGE_FS_GLSL = {nis_edge};
const NIS_SCALE_FS_GLSL = {nis_scale};
const NIS_COEF_SCALER_B64 = {nis_coef_scaler};
const NIS_COEF_USM_B64 = {nis_coef_usm};
const D = {d};   // Canvas 与普通宿主的基准尺寸；全屏仅改变宿主和 CSS 输出尺寸
let lensShape = {shape};
const src = document.createElement('canvas');   // 原始尺寸离屏画布
const srcCtx = src.getContext('2d');
const ctx = document.getElementById('view').getContext('2d');
let lastId = 0;
let screenPixelSize = false;
function setSize(width, height, shape, screenSized) {{
  const lens = document.getElementById('lens');
  screenPixelSize = !!screenSized;
  const outputWidth = screenPixelSize ? width : D;
  const outputHeight = screenPixelSize ? height : D;
  const smoothing = ctx.imageSmoothingEnabled;
  if (ctx.canvas.width !== outputWidth) ctx.canvas.width = outputWidth;
  if (ctx.canvas.height !== outputHeight) ctx.canvas.height = outputHeight;
  ctx.imageSmoothingEnabled = smoothing;
  lens.style.transform = screenSized ? 'none' : 'scale(' + width / D + ')';
  lens.style.height = screenSized ? '100%' :
    (shape === 'rectangle' ? height / width * 100 + '%' : '100%');
}}
function setShape(shape, width, height, screenSized) {{
  lensShape = shape;
  setSize(width, height, shape, screenSized);
  document.getElementById('lens').style.borderRadius = shape === 'rectangle' ? '0' : '50%';
}}
{glz_js}
{nis_js}
let markerMode = '{marker}';   // cross=红十；cursor/none=抓图帧中的真实光标
function setMarker(m) {{ markerMode = m; drawSrc(src); }}
function lensCenter() {{              // 可见区域（lens 元素）的真实屏幕中心，反算回 canvas 坐标。
  // 不用 D/2：transform 缩放下 origin/视口的解析在个别环境有偏差，按包围盒算是几何真值。
  const lc = document.getElementById('lens').getBoundingClientRect();
  const cc = ctx.canvas.getBoundingClientRect();
  return {{
    x: (lc.left + lc.width / 2 - cc.left) / cc.width * ctx.canvas.width,
    y: (lc.top + lc.height / 2 - cc.top) / cc.height * ctx.canvas.height
  }};
}}
function drawMarker() {{
  if (markerMode !== 'cross') return;
  const c = lensCenter();
  ctx.strokeStyle = 'rgba(255,59,48,0.9)'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(c.x-10, c.y); ctx.lineTo(c.x+10, c.y);
  ctx.moveTo(c.x, c.y-10); ctx.lineTo(c.x, c.y+10); ctx.stroke();
}}
function drawSrc(source) {{
  ctx.imageSmoothingQuality = 'high';   // smoothing 开关由 setSmoothing 统一控制
  ctx.globalCompositeOperation = 'copy';
  ctx.drawImage(source, 0, 0, ctx.canvas.width, ctx.canvas.height);   // 整帧替换，不混合旧光标
  ctx.globalCompositeOperation = 'source-over';
  drawMarker();
}}
let lastSc = null;   // 放大算法档：切换时重置 WebGL 输出与 src 画布，防残留/花屏
let _imgW = 0, _imgH = 0, _img = null;
function getImg(w, h) {{   // ImageData 复用：每帧 new ImageData 是 GC 压力主源之一，
  if (!_img || _imgW !== w || _imgH !== h) {{   // 偶发几帧不更新多为 JS GC 停顿诱发
    _img = new ImageData(w, h);
    _imgW = w; _imgH = h;
  }}
  return _img;
}}
function routeFrameImg(id, img, w, h) {{
  let out = null;
  if (!screenPixelSize) {{
    if (lastSc === 'gllanczos' && GLZ.ok) out = GLZ.render(img, w, h);
    if (lastSc === 'nis' && NIS.ok) out = NIS.render(img, w, h);
    if (!out && lastSc !== 'gllanczos' && GLZ.ok) out = GLZ.render(img, w, h);
    if (!out && lastSc !== 'nis' && NIS.ok) out = NIS.render(img, w, h);
  }}
  if (out) {{
    if (src.width !== D || src.height !== D) {{ src.width = D; src.height = D; }}
    srcCtx.putImageData(out, 0, 0);   // 同步回读结果，不依赖 GL canvas 呈现
    drawSrc(src);
    return;
  }}
  if (src.width !== w || src.height !== h) {{ src.width = w; src.height = h; }}
  srcCtx.putImageData(img, 0, 0);
  drawSrc(src);
}}
function onFrame(id, mode, b64, w, h, sc) {{
  if (id < lastId) return;   // 异步解压完成点仍用 <：当前帧完成时 lastId 已等于 id
  lastId = id;
  if (sc !== lastSc) {{
    if (lastSc !== null) {{ GLZ.reset(); NIS.reset(); src.width = 1; src.height = 1; }}
    lastSc = sc;
  }}
  if (mode === 'deflate') {{                    // zlib L1：原生 DecompressionStream 解压
    const bin = atob(b64), n = bin.length;
    const bytes = new Uint8Array(n);
    for (let i = 0; i < n; i++) bytes[i] = bin.charCodeAt(i);
    new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate')))
      .arrayBuffer().then(ab => {{
        if (id < lastId) return;   // 当前帧解压完成时 lastId==id，<= 会误杀
        const u8 = new Uint8Array(ab);
        const img = getImg(w, h);
        const d = img.data;   // 解码+换序+写缓冲一次循环完成，零中间大对象
        for (let i = 0; i < d.length; i += 4) {{
          d[i] = u8[i + 2]; d[i + 1] = u8[i + 1]; d[i + 2] = u8[i]; d[i + 3] = 255;
        }}
        routeFrameImg(id, img, w, h);
      }}).catch(() => {{}});
    return;
  }}
  const bin = atob(b64), n = bin.length;
  const img = getImg(w, h);
  const d = img.data;   // BGRA->RGBA 与写缓冲合并为一次循环
  for (let i = 0; i < n; i += 4) {{
    d[i] = bin.charCodeAt(i + 2); d[i + 1] = bin.charCodeAt(i + 1);
    d[i + 2] = bin.charCodeAt(i); d[i + 3] = 255;
  }}
  routeFrameImg(id, img, w, h);
}}
function setSmoothing(on) {{ ctx.imageSmoothingEnabled = !!on; }}
function setBorder(w, style, color) {{
  document.getElementById('lens').style.border =
    w > 0 ? w + 'px ' + style + ' ' + color : 'none';
}}
// ---- Alt 交互：滚轮调倍数；右键调尺寸；左键拖动；左键双击切换屏幕尺寸 ----
(function() {{
  const lens = document.getElementById('lens');
  lens.addEventListener('wheel', function(e) {{
    if (!e.altKey) return;
    e.preventDefault();
    window.zoom_by(e.deltaY > 0 ? -0.25 : 0.25);   // 上滚=放大
  }}, {{passive: false}});
  let gesture = null;
  let lastLeftDown = 0;
  const doubleClickMs = {double_click_ms};
  function endGesture(pointerId) {{
    if (!gesture || (pointerId !== undefined && gesture.id !== pointerId)) return;
    const id = gesture.id;
    gesture = null;
    try {{ lens.releasePointerCapture(id); }} catch (_) {{}}
  }}
  lens.addEventListener('pointerdown', function(e) {{
    if (!e.altKey || (e.button !== 0 && e.button !== 2)) return;
    endGesture();   // 新按键总是丢弃上一种手势，避免丢失 pointerup 后串台
    if (e.button === 0) {{
      const now = performance.now();
      const isDouble = now - lastLeftDown <= doubleClickMs;
      lastLeftDown = isDouble ? 0 : now;
      if (isDouble) {{
        window.toggle_screen_lens();
        e.preventDefault();
        return;
      }}
    }}
    if (e.button === 2) {{
      gesture = {{
        kind: 'resize', button: 2, id: e.pointerId,
        x: e.clientX, y: e.clientY, accX: 0, accY: 0
      }};
      try {{ lens.setPointerCapture(e.pointerId); }} catch (_) {{}}
      e.preventDefault();
    }} else if (e.button === 0) {{
      gesture = {{kind: 'move', button: 0, id: e.pointerId}};
      try {{ lens.setPointerCapture(e.pointerId); }} catch (_) {{}}
      window.begin_drag();
      e.preventDefault();
    }}
  }});
  lens.addEventListener('pointermove', function(e) {{
    if (!gesture || e.pointerId !== gesture.id) return;
    const held = gesture.button === 0 ? (e.buttons & 1) : (e.buttons & 2);
    if (!e.altKey || !held) {{
      endGesture(e.pointerId);
      return;
    }}
    if (gesture.kind === 'move') {{
      window.drag_to();
      return;
    }}
    const dx = e.clientX - gesture.x, dy = e.clientY - gesture.y;
    gesture.x = e.clientX; gesture.y = e.clientY;
    if (lensShape === 'rectangle') {{
      gesture.accX += dx; gesture.accY += dy;
      let dw = 0, dh = 0;
      while (gesture.accX >= 30) {{ gesture.accX -= 30; dw++; }}
      while (gesture.accX <= -30) {{ gesture.accX += 30; dw--; }}
      while (gesture.accY <= -30) {{ gesture.accY += 30; dh++; }}
      while (gesture.accY >= 30) {{ gesture.accY -= 30; dh--; }}
      if (dw || dh) window.rectangle_resize(dw, dh);
    }} else {{
      gesture.accX += dx - dy;
      let steps = 0;
      while (gesture.accX >= 30) {{ gesture.accX -= 30; steps++; }}
      while (gesture.accX <= -30) {{ gesture.accX += 30; steps--; }}
      if (steps) window.circle_resize(steps);
    }}
  }});
  lens.addEventListener('pointerup', function(e) {{
    endGesture(e.pointerId);
  }});
  lens.addEventListener('pointercancel', function(e) {{ endGesture(e.pointerId); }});
  window.addEventListener('blur', function() {{ endGesture(); }});
  window.addEventListener('keyup', function(e) {{
    if (e.key === 'Alt') endGesture();
  }});
  lens.addEventListener('contextmenu', function(e) {{ if (e.altKey) e.preventDefault(); }});
}})();
</script></body></html>""".format(d=DMAX, bw=cfg["border_width"], marker=cfg["marker"],
                                   double_click_ms=user32.GetDoubleClickTime(),
                                   shape=json.dumps(cfg.get("shape", "circle")),
                                   shape_height=shape_height, shape_radius=shape_radius,
                                   scale=lens_w / DMAX,
                                   bs=cfg["border_style"], bc=cfg["border_color"],
                                   gl_vs=json.dumps(GL_VS_GLSL),
                                   glz_lanczos=json.dumps(GLZ_LANCZOS_FS),
                                   glz_gauss=json.dumps(GLZ_GAUSS_FS),
                                   glz_usm=json.dumps(GLZ_USM_FS),
                                   glz_js=GLZ_JS.replace("__D__", str(DMAX)),
                                   nis_edge=json.dumps(NIS_EDGE_FS),
                                   nis_scale=json.dumps(NIS_SCALE_FS),
                                   nis_coef_scaler=json.dumps(NIS_COEF_SCALER_B64),
                                   nis_coef_usm=json.dumps(NIS_COEF_USM_B64),
                                   nis_js=NIS_JS.replace("__D__", str(DMAX)))

# ------------------------- 主程序 -------------------------
def main():
    if "--admin" in sys.argv[1:]:
        if is_running_as_admin():
            print("[admin] 当前已是管理员权限", flush=True)
        elif relaunch_as_admin():
            return

    running: bool = True           # 显式标注 bool，避免 Pylance 字面量窄化
    visible = True                 # 实际是否显示
    manual_hidden = False          # 非 PPT 全屏下用户按快捷键隐藏
    manual_wake = False            # PPT 全屏下用户按快捷键唤醒
    click_through = True
    render_click_through_hwnds = set()
    lens_render_hwnds = set()
    tooltip_guard_ref = {"guard": None}
    last_render_click_through_sync = 0.0
    frame_id = 0
    inflight = 0
    lock = threading.Lock()
    stats = {"cap": 0.0, "enc": 0.0, "blt": 0.0, "dib": 0.0, "n": 0, "skip": 0, "trip": 0,
             "reskip": 0, "blt_max": 0.0, "t0": time.perf_counter()}   # perf_log 累计; reskip=无变化跳过的帧数
    enc_state = {"probe_n": 0, "probe_ratio": 0.0, "mode": "raw"}  # auto 探测
    frame_evt = threading.Event()   # resize/调倍数后请求立即补一帧（不等低频间隔）
    last_pos = None            # 光标静止降频：上次抓取时的光标位置
    last_grab = 0.0            # 上次抓取时刻
    prev_frame = None          # 上一帧独立缓冲，供哨兵随机化对比
    hot_blocks = {}            # 变化热度 {块索引: 热度}：热区多投采样点，冷却衰减
    hot_grid = [0]             # 上次哨兵 grid（块布局变则热度表失效）
    system_cursor_hidden = False
    cursor_hide_request = [False]
    recording_cursor_cache = {"ready": False}
    cursor_event = threading.Event()
    cursor_show_event = threading.Event()
    cursor_hide_event = threading.Event()
    renderer_available = {"gllanczos": False, "nis": False}
    renderer_reported = set()
    screen_lens = {"active": False, "saved": None}

    def scale_order():
        order = [name for name in ("gllanczos", "nis") if renderer_available[name]]
        return order or ["js"]

    def reconcile_scale():
        if len(renderer_reported) < 2:
            return
        order = scale_order()
        if CFG["scale"] not in order:
            CFG["scale"] = order[0]
            frame_evt.set()
            print(f"[scale] 自动选择 {CFG['scale']}", flush=True)

    def hide_system_cursor(hide):
        """普通模式直接请求 Mag；录屏可见时等待 proxy 完成出圈交接后再显示。"""
        nonlocal system_cursor_hidden
        hide = bool(hide)
        if hide != system_cursor_hidden:
            point = wt.POINT()
            user32.GetCursorPos(ctypes.byref(point))
            _log_cursor(f"boundary hide={hide} recordable={not wda_state[0]} "
                        f"pos=({point.x},{point.y})")
        allow_recording = (
            visible and CFG["hide_system_cursor"] and
            (CFG["show_cursor"] or CFG["marker"] == "cross") and
            not wda_state[0] and recording_cursor.ok)
        hold_until_handoff = bool(
            allow_recording and system_cursor_hidden and
            not recording_cursor.show_allowed)
        effective_hide = hide or (not hide and hold_until_handoff)
        if allow_recording and not recording_cursor_cache["ready"]:
            # GDI／精灵缓存只由抓屏线程预载；proxy 工作线程不得并发修改缓存。
            cursor_ctx.preload_system_cursors()
            recording_cursor_cache["ready"] = True
        recording_cursor.set_enabled(allow_recording and recording_cursor_cache["ready"])
        cursor_hide_request[0] = effective_hide
        cursor_event.set()
        if effective_hide:
            if not system_cursor_hidden:
                print("[cursor] 系统真实指针=隐藏", flush=True)
            system_cursor_hidden = True
            return
        if system_cursor_hidden:
            if wda_state[0]:
                user32.SystemParametersInfoW(0x0057, 0, None, 0)   # SPI_SETCURSORS
                pt = wt.POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                user32.SetCursorPos(pt.x, pt.y)
            system_cursor_hidden = False
            print("[cursor] 系统真实指针=显示", flush=True)

    print(f"livezoom v{__version__}  (Ctrl+Alt+H 显示/隐藏, Ctrl+Alt+M PPT全屏唤醒, "
          f"fps={CFG['fps']})", flush=True)
    _log_cursor(f"startup version={__version__}")
    _log_word_submenu(f"START version={__version__} pid={os.getpid()}")
    _log_tooltip(
        f"START version={__version__} pid={os.getpid()} "
        f"office_processes={sorted(_OFFICE_PROCESS_NAMES)}")
    print(f"[word-menu-log] {WORD_SUBMENU_LOG_PATH}", flush=True)
    print(f"[tooltip-log] {TOOLTIP_LOG_PATH}", flush=True)

    cursor_ctx = CursorCtx()               # 唯一光标合成点，定时刷新动画图像
    wgc = WGCapture()                      # 全帧纯桌面；真实光标仅由 CursorCtx 合成
    print(f"[capture] WGC 可用={wgc.ok}", flush=True)

    win = FramelessWindow(
        width=DMAX, height=DMAX,
        min_width=DMAX, min_height=DMAX,
        resizable=False, transparent=True, topmost=True,
        app_name="livezoom",
    )
    view = win.view
    host_hwnd = view.get_native_handle(pyminiwebview.NATIVE_HANDLE_KIND_UI_WINDOW)
    win.set_click_through(True)
    # 把镜头排除出屏幕捕获：截区滑入镜头自身时不会把红边框/十字线递归放大（全红反馈）。
    # WDA_EXCLUDEFROMCAPTURE 需 Win10 2004+；录屏可见时由背景过滤防止自捕获。
    wda_state = [False]   # 持有人：托盘「录屏可见」选项运行时切换
    if CFG.get("exclude_from_capture", True) and hasattr(user32, "SetWindowDisplayAffinity"):
        wda_state[0] = bool(user32.SetWindowDisplayAffinity(host_hwnd, 0x11))
    print(f"[lens] exclude-from-capture: {wda_state[0]}"
          f"{'' if CFG.get('exclude_from_capture', True) else '（已按配置关闭，录屏软件可拍到放大镜）'}",
          flush=True)
    _log_cursor(f"startup recordable={not wda_state[0]}")
    recording_cursor = RecordingCursorGuard(
        cursor_ctx, cursor_show_event, cursor_hide_request, cursor_event,
        cursor_hide_event)
    def get_host():
        return host_hwnd

    window_filter = AsyncWindowFilter(
        get_host, lambda: running, lambda: visible and not wda_state[0],
        cursor_hide_request, cursor_event,
        get_proxy=lambda: recording_cursor.hwnd,
        cursor_show_event=cursor_show_event,
        cursor_hide_event=cursor_hide_event,
        get_render_hwnds=lambda: lens_render_hwnds)

    def set_lens_visible(on):
        user32.ShowWindow(get_host(), 4 if on else 0)   # SW_SHOWNOACTIVATE / SW_HIDE

    def set_lens_pos_size(x, y, d):
        user32.SetWindowPos(get_host(), None, x, y, d, d, SWP_NOZORDER | SWP_NOACTIVATE)

    def apply_click_through(on):
        nonlocal click_through, last_render_click_through_sync
        changed = on != click_through
        if changed:
            click_through = on
            win.set_click_through(on)
        now = time.perf_counter()
        if not changed and now - last_render_click_through_sync < 0.25:
            return
        last_render_click_through_sync = now
        # WebView 是独立顶层窗口，不继承宿主的 WS_EX_TRANSPARENT；两层必须同步。
        rc = wt.RECT()
        if user32.GetWindowRect(get_host(), ctypes.byref(rc)):
            rect = (rc.left, rc.top, rc.right, rc.bottom)
            discovered = set(_lens_exclusion_list(
                get_host(), rect, known_render_hwnds=lens_render_hwnds))
            discovered.discard(get_host())
            new_render_hwnds = discovered - lens_render_hwnds
            lens_render_hwnds.update(discovered)
            render_click_through_hwnds.update(discovered)
            if new_render_hwnds:
                handles = ", ".join(
                    f"0x{int(hwnd):X}" for hwnd in sorted(new_render_hwnds))
                print(f"[filter] WebView 渲染窗已锁定: {handles}", flush=True)
        for hwnd in tuple(render_click_through_hwnds):
            try:
                set_native_click_through(hwnd, on)
            except _NATIVE_ERRORS:
                render_click_through_hwnds.discard(hwnd)

    # 静止启动阶段矩形精确，先缓存 WebView 顶层句柄；拖动期间不再重新要求
    # 四个边界仅差数像素，避免高 DPI 或调度抖动造成单帧自捕获。
    apply_click_through(True)

    def resize_lens(d, rect_height=None):
        # 普通尺寸调整只改 CSS transform，不动窗口几何；全屏入口单独管理宿主矩形。
        # 内容净放大倍数=zoom，与镜头尺寸无关。lens 元素物理宽度恒为 DMAX*s
        # （WebView2 做不做 DPI 补偿都成立：CSS 尺寸乘 DPI 缩放比后还原），故 s=d/DMAX。
        if screen_lens["active"]:
            restore_screen_lens()
        d = clamp(int(d), DMIN, DMAX)
        CFG["diameter"] = d
        if rect_height is not None:
            CFG["rect_height"] = clamp(int(rect_height), 1, DMAX)
        width, height = lens_dimensions(d, CFG["shape"], CFG.get("rect_height"))
        def _do():
            call_js(view, "setSize", width, height, CFG["shape"])
            frame_evt.set()                    # 立即补一帧，低频态下不留空窗
        view.dispatch(_do)

    def set_lens_shape(shape):
        if shape not in ("circle", "rectangle"):
            return
        if screen_lens["active"]:
            restore_screen_lens()
        CFG["shape"] = shape
        width, height = lens_dimensions(
            CFG["diameter"], shape, CFG.get("rect_height"))
        def _do():
            call_js(view, "setShape", shape, width, height)
            frame_evt.set()
        view.dispatch(_do)

    def restore_screen_lens():
        saved = screen_lens["saved"]
        if not screen_lens["active"] or saved is None:
            return
        screen_lens["active"] = False
        screen_lens["saved"] = None
        print("[lens] 还原屏幕尺寸", flush=True)
        rect = saved["rect"]
        user32.SetWindowPos(
            get_host(), None, rect.left, rect.top,
            rect.right - rect.left, rect.bottom - rect.top,
            SWP_NOZORDER | SWP_NOACTIVATE)
        CFG["rect_height"] = saved["rect_height"]
        resize_lens(saved["diameter"], saved["rect_height"])
        if CFG["shape"] != saved["shape"]:
            set_lens_shape(saved["shape"])
        frame_evt.set()

    def toggle_screen_lens():
        if screen_lens["active"]:
            restore_screen_lens()
            return
        point = wt.POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            return
        monitor = user32.MonitorFromPoint(point, 1)
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return
        bounds = info.rcMonitor
        width, height = bounds.right - bounds.left, bounds.bottom - bounds.top
        if width < DMIN or height < 1:
            return
        current = wt.RECT()
        if not user32.GetWindowRect(get_host(), ctypes.byref(current)):
            return
        screen_lens["saved"] = {
            "rect": current,
            "diameter": CFG["diameter"],
            "rect_height": CFG.get("rect_height"),
            "shape": CFG["shape"],
        }
        if not user32.SetWindowPos(
                get_host(), None, bounds.left, bounds.top, width, height,
                SWP_NOZORDER | SWP_NOACTIVATE):
            screen_lens["saved"] = None
            return
        screen_lens["active"] = True
        CFG.update(shape="rectangle", diameter=width, rect_height=height)
        print(f"[lens] 屏幕尺寸 {width}x{height}", flush=True)
        def _do():
            call_js(view, "setShape", "rectangle", width, height, True)
            frame_evt.set()
        view.dispatch(_do)

    win.bridge.expose(toggle_screen_lens, name="toggle_screen_lens")

    def clamp_zoom(z):
        return max(1.0, min(3.0, float(z)))   # 上限统一 3x：托盘、滚轮和 bridge 共用

    # ---- Bridge：供将来设置面板调用 ----
    def _set_zoom(z):
        CFG["zoom"] = clamp_zoom(z)
        frame_evt.set()                        # 所有调倍入口统一立即补帧，低频态不留旧画面

    def _zoom_by(dz):
        _set_zoom(round((float(CFG["zoom"]) + float(dz)) * 4) / 4)

    def _circle_resize(steps):
        if CFG["shape"] == "circle":
            resize_lens(CFG["diameter"] + int(steps) * 20)

    def _rectangle_resize(dw, dh):
        if CFG["shape"] != "rectangle":
            return
        width, height = lens_dimensions(
            CFG["diameter"], "rectangle", CFG.get("rect_height"))
        resize_lens(width + int(dw) * 20, height + int(dh) * 20)

    win.bridge.expose(_set_zoom, name="set_zoom")
    win.bridge.expose(_circle_resize, name="circle_resize")
    win.bridge.expose(_rectangle_resize, name="rectangle_resize")
    def _renderer_status(name, ok):
        renderer_available[name] = bool(ok)
        renderer_reported.add(name)
        reconcile_scale()

    def _glz_status(ok):
        print(f"[glz] WebGL2 可用={bool(ok)}", flush=True)
        _renderer_status("gllanczos", ok)
    win.bridge.expose(_glz_status, name="glz_status")
    def _nis_status(status):
        print(f"[nis] {status}", flush=True)
        _renderer_status("nis", status == "ok")
    win.bridge.expose(_nis_status, name="nis_status")
    win.bridge.expose(_zoom_by, name="zoom_by")
    drag_off = [0, 0]   # 拖动起点：鼠标屏幕坐标 - 窗口左上角

    def begin_drag():
        rect = wt.RECT()
        pt = wt.POINT()
        user32.GetWindowRect(get_host(), ctypes.byref(rect))
        user32.GetCursorPos(ctypes.byref(pt))
        drag_off[0] = pt.x - rect.left
        drag_off[1] = pt.y - rect.top

    def drag_to():
        # 直接读取 Per-Monitor V2 物理坐标，跨不同 DPI 屏幕时不使用 CSS/DIP 换算。
        if screen_lens["active"]:
            return
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        virtual_x, virtual_y = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
        virtual_w, virtual_h = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
        window_x = pt.x - drag_off[0]
        window_y = pt.y - drag_off[1]
        limit_left, limit_top, limit_right, limit_bottom = lens_window_drag_limits(
            virtual_x, virtual_y, virtual_w, virtual_h,
            CFG["diameter"], CFG["shape"], CFG.get("rect_height")
        )
        window_x = clamp(window_x, limit_left, limit_right)
        window_y = clamp(window_y, limit_top, limit_bottom)
        user32.SetWindowPos(get_host(), None, window_x, window_y, 0, 0,
                            SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOSIZE)
    win.bridge.expose(begin_drag, name="begin_drag")
    win.bridge.expose(drag_to, name="drag_to")
    win.bridge.expose(lambda d: resize_lens(int(d)), name="set_diameter")
    win.bridge.expose(lambda on: (CFG.update(smoothing=bool(on)),
                                  call_js(view, "setSmoothing", bool(on))), name="set_smoothing")
    win.bridge.expose(lambda w, s, c: (CFG.update(border_width=int(w), border_style=s, border_color=c),
                                       call_js(view, "setBorder", int(w), s, c)),
                      name="set_border")

    # ---- 抓屏推送线程 ----
    def capture_loop():
        nonlocal frame_id, inflight, visible, last_pos, last_grab, prev_frame
        _enable_thread_per_monitor_v2()
        was_high = False          # 已确认的稳定频率状态；本轮检测结果写回这里
        stable_since = None       # 高频下首个“哨兵未命中且 bytes 相同”的时刻
        high_reason = "mouse"     # 进入高频的原因：mouse / content / cursor
        last_n = 0                # 上一段打印时的帧数（区间速率用）
        last_t = stats["t0"]
        fps_tick_n = 0            # 1s 实时 fps：循环 tick 数
        fps_tick_proc = 0         # 1s 实时 fps：实际处理帧数
        fps_tick_t = time.perf_counter()
        while running:
            # noinspection PyBroadException
            try:
              t0 = time.perf_counter()
              if visible:
                  # 按住 Alt 时临时取消穿透，允许拖动/滚轮/右键（松开后恢复）。
                  # LL 钩子已做即时翻转，这里是兜底；apply_click_through 幂等，双路无害。
                  alt_held = _drag_modifier_held()
                  apply_click_through(not alt_held)

                  d = CFG["diameter"]
                  z = max(1.0, float(CFG["zoom"]))
                  lens_w, lens_h = lens_dimensions(
                      d, CFG["shape"], CFG.get("rect_height"))
                  w = max(8, int(lens_w / z))
                  h = max(8, int(lens_h / z))
                  cur = wt.POINT()
                  user32.GetCursorPos(ctypes.byref(cur))
                  lr = wt.RECT()
                  user32.GetWindowRect(get_host(), ctypes.byref(lr))
                  inside_lens = point_in_lens(
                      cur.x, cur.y, lr, CFG["diameter"], CFG["shape"], CFG.get("rect_height"))
                  should_hide = (CFG["hide_system_cursor"] and inside_lens and
                                 (CFG["show_cursor"] or CFG["marker"] == "cross"))
                  recording_cursor.sync(
                      lr, CFG["shape"], CFG["diameter"], CFG.get("rect_height"))
                  cursor_ctx.poll_scheme(0.01 if system_cursor_hidden else 0.25)
                  hide_system_cursor(should_hide)
                  monitor = user32.MonitorFromPoint(cur, 1)
                  mi = MONITORINFOEXW(); mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
                  if user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
                      bounds = mi.rcMonitor
                  else:
                      bounds = wt.RECT(
                          user32.GetSystemMetrics(76), user32.GetSystemMetrics(77),
                          user32.GetSystemMetrics(76) + user32.GetSystemMetrics(78),
                          user32.GetSystemMetrics(77) + user32.GetSystemMetrics(79))
                  # 截区不跨显示器：WGC 会话只采集指针所在屏幕，边缘处保持完整 w×h。
                  x = clamp(cur.x - w // 2, bounds.left, bounds.right - w)
                  y = clamp(cur.y - h // 2, bounds.top, bounds.bottom - h)
                  # high：哨兵命中则继续；未命中再由 bytes 复核，连续静默后才降 low。
                  # low：只按 low_interval 抓帧，由 bytes 精确比较负责立即升 high。
                  now = time.perf_counter()
                  moved = (cur.x, cur.y) != last_pos
                  cursor_animated = cursor_ctx.poll_animation()
                  if moved:
                      high_reason = "mouse"
                  elif cursor_animated:
                      high_reason = "cursor"
                  is_high = was_high or moved or cursor_animated
                  need = (is_high or now - last_grab >= CFG["low_interval"]
                          or frame_evt.is_set())
                  # 录屏可见模式保持 WDA_NONE；重叠截区使用排除镜头后的 DWM 背景，
                  # Magnification 不可用时回退 PrintWindow，不切换采集属性。
                  recordable = not wda_state[0]
                  overlap = False
                  if recordable:
                      # 整个宿主窗口（含透明环）都由背景泵过滤，判定范围保持一致。
                      overlap = not (x + w <= lr.left or x >= lr.right or
                                     y + h <= lr.top or y >= lr.bottom)
                  window_filter.fast = overlap
                  with lock:
                      busy = inflight >= 2                   # 简单背压：UI 侧积压超过 2 帧就丢帧
                  if need and busy:
                      stats["skip"] += 1
                  # 停摆看门狗：>3s 无新帧时强制诊断一次（freeze 根因不靠猜）
                  if now - stats.setdefault("last_frame_t", now) > 3.0 and visible:
                      if not stats.get("wd_warned"):
                          stats["wd_warned"] = True
                          print(f"[watchdog] 帧停摆 {now - stats['last_frame_t']:.1f}s："
                                f"need={need} busy={busy} inflight={inflight} "
                                f"visible={visible} frame_id={frame_id}", flush=True)

                  if need and not busy:
                      t1 = time.perf_counter()
                      raw = wgc.grab(x, y, w, h)
                      if raw is None:
                          time.sleep(0.005)   # 首帧未至；主路径不再回退 GDI BitBlt
                          continue
                      # grab 返回独立的扁平 BGRA 字节串，无需 reshape 或额外转换。
                      if overlap and not window_filter.apply(raw, x, y, w, h, get_host()):
                          time.sleep(0.005)   # 等后台背景覆盖当前镜头矩形，不发布错位残影帧
                          continue
                      # 非边缘时 cur-x/y 恒为截区中心；动画只更新 sprite 图像。
                      cursor_ctx.composite(raw, x, y, w, h, cur.x, cur.y)
                      capture_source = wgc
                      force = frame_evt.is_set()          # 强制帧标志须在 clear 之前取
                      frame_evt.clear()
                      g_now = sentinel_grid_for(w)
                      if g_now != hot_grid[0]:
                          hot_blocks.clear()   # 块布局变化（尺寸或 grid 自适应），旧热度失效
                          hot_grid[0] = g_now
                      prev_ok = prev_frame is not None and len(prev_frame) == len(raw)
                      identical = False
                      next_high = is_high
                      if prev_ok and is_high:
                          changed = sentinel_diff(raw, prev_frame, w, h, hot=hot_blocks)
                          if changed:
                              stable_since = None
                          else:
                              # 哨兵未命中只代表“可能静止”；bytes 相同才开始累计静默。
                              identical = raw == prev_frame
                              if identical:
                                  if stable_since is None:
                                      stable_since = now
                                  next_high = (now - stable_since < CFG["stable_delay"])
                              else:
                                  stable_since = None
                                  next_high = True
                      elif prev_ok:
                          # low 不做随机采样；任意像素不同立即升频。
                          stable_since = None
                          identical = raw == prev_frame
                          next_high = not identical
                          if next_high:
                              high_reason = "content"
                      else:
                          stable_since = None
                      if prev_ok and next_high:
                          stats["trip"] += 1
                      if next_high != was_high:
                          print(f"[freq] {'high' if next_high else 'low'} ({high_reason})", flush=True)
                          was_high = next_high
                      if prev_frame is not None and len(prev_frame) != len(raw):
                          hot_blocks.clear()   # 截区尺寸变化，旧热度对应的块布局失效
                      if not identical:
                          prev_frame = raw   # WGC 每帧返回独立缓冲，后续仅读取，无需再复制整帧
                      if identical and not force:
                          last_pos = (cur.x, cur.y)
                          last_grab = now
                          stats["reskip"] += 1
                          time.sleep(max(0.0, (1.0 / CFG["fps"] if visible else CFG["low_interval"])
                                         - (time.perf_counter() - t0)))
                          continue
                      last_pos = (cur.x, cur.y)
                      last_grab = now
                      t2 = time.perf_counter()
                      mode, payload = encode_frame(raw, enc_state)
                      t3 = time.perf_counter()
                      stats["cap"] += t2 - t1
                      stats["enc"] += t3 - t2
                      stats["blt"] += capture_source.last_blt
                      stats["blt_max"] = max(stats["blt_max"], capture_source.last_blt)
                      stats["dib"] += capture_source.last_dib
                      stats["n"] += 1
                      if CFG["perf_log"] and stats["n"] % 300 == 0:
                          n = stats["n"]
                          eff = (n - last_n) / max(1e-9, now - last_t)   # 区间速率，非累积
                          last_n, last_t = n, now
                          state = "high" if was_high else "low"
                          rss = _rss_mb()
                          if rss > 1500:
                              # 内存安全阀：超过阈值就明确报告采集帧引用异常
                              if wgc.ok:
                                  print(f"[mem-wd] RSS {rss:.0f}MB 超限，请检查采集帧引用", flush=True)
                          print(f"[perf] frames={n} ({eff:.1f}fps {state}, skip={stats['skip']}, trip={stats['trip']}, reskip={stats['reskip']}, rss={rss:.0f}MB)  "
                                f"capture={stats['cap']/n*1000:.2f}ms "
                                f"(blt={stats['blt']/n*1000:.2f} max={stats['blt_max']*1000:.0f}ms "
                                f"dib={stats['dib']/n*1000:.2f})  "
                                f"encode={stats['enc']/n*1000:.2f}ms", flush=True)
                      frame_id += 1
                      with lock:
                          inflight += 1
                      fid = frame_id
                      def send(_fid=fid, _mode=mode, _payload=payload, _w=w, _h=h):
                          nonlocal inflight
                          try:   # 整体包 try：Ctrl+C 也可能落在 finally 的抢锁上，那里在外层接不到
                              try:
                                  call_js(view, "onFrame", _fid, _mode, _payload, _w, _h, CFG["scale"])
                              finally:
                                  with lock:
                                      inflight -= 1
                          except KeyboardInterrupt:
                              pass   # 本函数在原生消息循环的 ctypes 回调里执行，
                                     # 异常穿出 FFI 边界会被吞并打印 traceback，必须就地捕获
                      try:
                          view.dispatch(send)
                      # noinspection PyBroadException
                      except Exception:              # dispatch 失败归还计数，防背压永久卡死
                          with lock:
                              inflight -= 1
                          raise
                      stats["last_frame_t"] = time.perf_counter()
                      stats["wd_warned"] = False
                      fps_tick_proc += 1
              else:
                  hide_system_cursor(False)
              interval = 1.0 / CFG["fps"] if visible else CFG["low_interval"]
              elapsed = time.perf_counter() - t0
              fps_tick_n += 1
              _now = time.perf_counter()
              if _now - fps_tick_t >= 1.0:
                  print(f"[fps] {fps_tick_proc/(_now-fps_tick_t):5.1f} proc/s | "
                        f"{fps_tick_n/(_now-fps_tick_t):5.1f} tick/s | "
                        f"{'high' if was_high else 'low'}", flush=True)
                  fps_tick_n = 0; fps_tick_proc = 0; fps_tick_t = _now
              time.sleep(max(0.0, interval - elapsed))
            except Exception:
                traceback.print_exc()
                time.sleep(0.2)   # 异常后降频重试，避免全速热循环刷屏（评审 #2）


    # ---- PPT 全屏状态机 ----
    def state_loop():
        nonlocal visible, manual_hidden, manual_wake
        _enable_thread_per_monitor_v2()
        ppt_fs_prev = None
        while running:
            # noinspection PyBroadException
            try:
                ppt_fs = foreground_is_ppt_fullscreen()
                if ppt_fs != ppt_fs_prev:                  # 状态翻转时清掉手动覆盖
                    ppt_fs_prev = ppt_fs
                    manual_hidden = manual_wake = False
                want = (not ppt_fs) and not manual_hidden
                if ppt_fs:
                    want = manual_wake
                if want != visible:
                    visible = want
                    print(f"[vis] {'show' if want else 'hide'} (ppt_fs={ppt_fs}, "
                          f"manual_hidden={manual_hidden}, wake={manual_wake})", flush=True)
                    view.dispatch(lambda w=want: set_lens_visible(w))
                # 可见性看门狗：状态机认为该显示但窗口实际不可见（异常隐藏/外部
                # 干扰/WebView 崩溃后的灵异消失）时自动恢复并留证据。
                # 启动宽限 1.5s：窗口初始 show 前的瞬间不算异常
                if (visible and time.perf_counter() - stats["t0"] > 1.5
                        and not user32.IsWindowVisible(get_host())):
                    print("[lens-wd] 窗口异常不可见，强制恢复", flush=True)
                    user32.ShowWindow(get_host(), 4)
                guard = tooltip_guard_ref["guard"]
                if guard is not None:
                    guard.fallback_raise_if_needed()
                    guard.safety_raise_for_office()
            except Exception:
                traceback.print_exc()
            time.sleep(0.3)

    # ---- 全局快捷键线程（RegisterHotKey 到本线程消息队列） ----
    def on_hotkey(toggle):   # wake 分支已由 toggle=False 表达，原 wake 形参从未被读取
        nonlocal manual_hidden, manual_wake
        if toggle:
            if foreground_is_ppt_fullscreen():
                print("[hotkey] PPT 全屏中：显示/隐藏被忽略（Ctrl+Alt+M 临时唤醒）", flush=True)
            else:
                manual_hidden = not manual_hidden
        else:
            manual_wake = not manual_wake

    def on_tray_cmd(cmd):
        if cmd == ID_TRAY_TOGGLE:
            on_hotkey(True)
        elif cmd == ID_TRAY_ZIN:
            _set_zoom(float(CFG["zoom"]) + 0.5)
            print(f"[zoom] {CFG['zoom']}", flush=True)
        elif cmd == ID_TRAY_ZOUT:
            _set_zoom(float(CFG["zoom"]) - 0.5)
            print(f"[zoom] {CFG['zoom']}", flush=True)
        elif cmd == ID_TRAY_DIN:
            resize_lens(CFG["diameter"] + 50)
        elif cmd == ID_TRAY_DOUT:
            resize_lens(CFG["diameter"] - 50)
        elif cmd == ID_TRAY_SHAPE:
            shape = "rectangle" if CFG["shape"] == "circle" else "circle"
            set_lens_shape(shape)
            print(f"[shape] {shape}", flush=True)
        elif cmd == ID_TRAY_ENC:
            CFG["encode"] = "raw" if CFG["encode"] == "deflate" else "deflate"
            print(f"[encode] mode={CFG['encode']}", flush=True)
        elif cmd == ID_TRAY_SCALE:
            order = scale_order()
            cur = CFG["scale"] if CFG["scale"] in order else order[0]
            CFG["scale"] = order[(order.index(cur) + 1) % len(order)]
            frame_evt.set()   # 立即补帧，切换瞬间不留旧档画面
            print(f"[scale] {CFG['scale']}", flush=True)
        elif cmd == ID_TRAY_SMOOTH:
            CFG["smoothing"] = not CFG["smoothing"]
            view.dispatch(lambda: call_js(view, "setSmoothing", CFG["smoothing"]))
            print(f"[smooth] {CFG['smoothing']}", flush=True)
        elif cmd == ID_TRAY_CURSOR:
            CFG["show_cursor"] = not CFG["show_cursor"]
            frame_evt.set()
            print(f"[cursor] show={CFG['show_cursor']}", flush=True)
        elif cmd == ID_TRAY_HIDE_CURSOR:
            CFG["hide_system_cursor"] = not CFG["hide_system_cursor"]
            print(f"[cursor] hide-system={CFG['hide_system_cursor']}", flush=True)
        elif cmd == ID_TRAY_LOG:
            enabled = not CFG["cursor_log"]
            _set_cursor_log_enabled(enabled)
            print(f"[cursor-log] {'开启' if enabled else '关闭'}", flush=True)
        elif cmd == ID_TRAY_EXCLUDE:
            # 只在用户切换选项时改变 WDA；录屏可见期间由背景过滤承担自捕获防护。
            wda_state[0] = not wda_state[0]
            if hasattr(user32, "SetWindowDisplayAffinity"):
                user32.SetWindowDisplayAffinity(get_host(), 0x11 if wda_state[0] else 0)
            CFG["exclude_from_capture"] = wda_state[0]
            _log_cursor(f"record mode changed recordable={not wda_state[0]} "
                        f"system_hidden={system_cursor_hidden}")
            print(f"[lens] exclude-from-capture → {wda_state[0]}",
                  flush=True)
            hide_system_cursor(system_cursor_hidden)
        elif cmd == ID_TRAY_BORDER:
            requested = not CFG["capture_border"]
            try:
                actual = wgc.set_border_required(requested)
            except _NATIVE_ERRORS as e:
                print(f"[capture] 屏幕采集黄边切换失败: {e}", flush=True)
            else:
                CFG["capture_border"] = requested if actual is None else actual
                print(f"[capture] 屏幕采集黄边={'开启' if CFG['capture_border'] else '关闭'}"
                      f"{'（采集尚未就绪，将在启动时应用）' if actual is None else ''}", flush=True)
                if actual is not None and actual != requested:
                    print("[capture] 系统策略保留了黄边，请求值未生效", flush=True)
        elif cmd == ID_TRAY_WAKE:
            on_hotkey(False)   # 与 Ctrl+Alt+M 等价：PPT 全屏期间临时唤醒
        elif cmd == ID_TRAY_MARKER:
            CFG["marker"] = "cursor" if CFG["marker"] == "cross" else "cross"
            view.dispatch(lambda: call_js(view, "setMarker", CFG["marker"]))
            print(f"[marker] {CFG['marker']}", flush=True)
        elif cmd == ID_TRAY_EXIT:
            view.dispatch(lambda: view.terminate())

    def control_loop():
        def try_reg(fid, mods, virtual_key):
            # 标准导出名优先，保留 W/A 名称以兼容异常的用户态导出环境。
            for name in ("RegisterHotKey", "RegisterHotKeyW", "RegisterHotKeyA"):
                fn = getattr(user32, name, None)
                if fn is None:
                    continue
                fn.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
                fn.restype = wt.BOOL
                if fn(None, fid, mods, virtual_key):
                    return name
            return None
        # 托盘：RegisterHotKey 不可用机器上的主控入口
        tray = None
        try:
            def build_extra_menu(menu):
                shape_names = {"circle": "圆形", "rectangle": "矩形"}
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_SHAPE,
                                   "放大器形状：" + shape_names.get(CFG["shape"], "圆形")
                                   + "（点击切换）")
                flag = 0x0008 if CFG["encode"] == "deflate" else 0x0000   # MF_CHECKED
                label = "deflate 压缩"
                if CFG["encode"] == "auto":
                    label += f"（auto→{enc_state['mode']}）"
                user32.AppendMenuW(menu, flag, ID_TRAY_ENC, label)
                scale_names = {
                    "js": "JS 平滑（自动回退）",
                    "gllanczos": "GL-Lanczos+USM（默认）",
                    "nis": "NVIDIA NIS（实验，1～3x）",
                }
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_SCALE,
                                   "放大算法：" + scale_names.get(CFG["scale"], CFG["scale"])
                                   + "（点击切换）")
                flag = 0x0008 if CFG["smoothing"] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_SMOOTH, "平滑放大")
                flag = 0x0008 if CFG["show_cursor"] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_CURSOR, "显示居中鼠标指针")
                flag = 0x0008 if CFG["hide_system_cursor"] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_HIDE_CURSOR,
                                   "进入放大镜区域时隐藏系统真实指针")
                flag = 0x0008 if CFG["cursor_log"] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_LOG, "光标诊断日志（高频写入）")
                flag = 0x0008 if wda_state[0] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_EXCLUDE,
                                   "对录屏软件隐身（EV/OBS 拍不到放大镜）")
                flag = 0x0008 if CFG["capture_border"] else 0x0000
                user32.AppendMenuW(menu, flag, ID_TRAY_BORDER, "屏幕四周黄色采集边框")
                marker_names = {"cross": "红十", "cursor": "居中鼠标指针", "none": "无"}
                user32.AppendMenuW(menu, 0x0000, ID_TRAY_MARKER,
                                   "中心标记：" + marker_names.get(CFG["marker"], "居中鼠标指针")
                                   + "（点击切换）")
            tray = TrayIcon(f"livezoom v{__version__}（左键 显示/隐藏，右键 菜单）",
                            on_click=lambda: on_hotkey(True),
                            on_command=on_tray_cmd,
                            on_build_menu=build_extra_menu)
        except _NATIVE_ERRORS as e:
            print(f"[tray] 托盘创建失败: {e}", flush=True)
        # 热键：优先 RegisterHotKey，导出不存在的系统降级 WH_KEYBOARD_LL 钩子
        r1 = try_reg(HOTKEY_TOGGLE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_H)
        r2 = try_reg(HOTKEY_WAKE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_M)
        print(f"[hotkey] toggle={r1} wake={r2}", flush=True)
        registered = {VK_H: bool(r1), VK_M: bool(r2)}
        if not all(registered.values()):
            print("[hotkey] 部分热键注册失败，用 WH_KEYBOARD_LL 钩子兜底", flush=True)

            def _on_alt(down):
                view.dispatch(lambda d=down: apply_click_through(not d))

            def _on_ll_key(virtual_key):
                if not registered[virtual_key]:  # 已注册成功的热键仍走 WM_HOTKEY，避免双触发
                    on_hotkey(virtual_key == VK_H)

            if install_ll_hook(_on_ll_key, on_alt=_on_alt):
                print("[hotkey] LL 钩子已安装（含拖动键即时穿透切换）", flush=True)
            else:
                print("[hotkey] LL 钩子安装失败，已注册热键与托盘仍可用", flush=True)
        # 提示创建后立即把镜头盖回上方；state_loop 只处理仍未盖住的异常情况。
        tooltip_guard = TooltipHitThroughGuard(
            recording_cursor, lambda: visible, get_host)
        tooltip_guard_ref["guard"] = tooltip_guard
        tooltip_guard.install()
        if not install_mouse_ll_hook(
                tooltip_guard.raise_for_office_pointer):
            print("[office] 点击快路径钩子安装失败", flush=True)
        msg = wt.MSG()
        try:
            while True:
                if not bool(running):   # bool() 阻断 Pylance 字面量窄化，防误报不可达
                    break
                if user32.GetMessageW(ctypes.byref(msg), None, 0, 0) <= 0:
                    break
                if msg.message == 0x0312:                  # WM_HOTKEY
                    if msg.wParam == HOTKEY_TOGGLE:
                        on_hotkey(True)
                    elif msg.wParam == HOTKEY_WAKE:
                        on_hotkey(False)
                user32.TranslateMessage(ctypes.byref(msg))  # 托盘窗口消息需要分发
                user32.DispatchMessageW(ctypes.byref(msg))
                if tray:
                    tray.dispatch_commands()
        finally:
            tooltip_guard_ref["guard"] = None
            tooltip_guard.close()
            for vk, hotkey_id in ((VK_H, HOTKEY_TOGGLE), (VK_M, HOTKEY_WAKE)):
                if registered[vk]:
                    user32.UnregisterHotKey(None, hotkey_id)
            if _LL_HOOK:
                user32.UnhookWindowsHookEx(_LL_HOOK)
            if _MOUSE_LL_HOOK:
                user32.UnhookWindowsHookEx(_MOUSE_LL_HOOK)
            if tray:
                tray.close()

    tids = {}   # 线程原生 ID（control_loop 用于接收退出通知）
    def control_loop_tid():
        _enable_thread_per_monitor_v2()
        tids["control"] = threading.get_native_id()
        control_loop()
    threads = [threading.Thread(target=capture_loop, daemon=True),
               threading.Thread(target=state_loop, daemon=True),
               threading.Thread(target=control_loop_tid, daemon=True),
               threading.Thread(target=window_filter.run, daemon=True)]
    for t in threads:
        t.start()

    # 初始位置：放在光标右下方
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
    min_x, min_y, max_x, max_y = lens_window_drag_limits(
        vx, vy, vw, vh, CFG["diameter"], CFG["shape"], CFG.get("rect_height"))
    # 鼠标靠近右/下边缘启动时，默认 +40 会把整个可见区域推出屏幕。
    start_x = clamp(pt.x + 40, min_x, max_x)
    start_y = clamp(pt.y + 40, min_y, max_y)
    set_lens_pos_size(start_x, start_y, DMAX)

    # Ctrl+C / 关控制台时走正常退出路径（view.terminate），从源头杜绝回调内的
    # KeyboardInterrupt（那类异常穿出 FFI 边界只打 traceback、拦不干净）。
    # 处理器返回 True 表示事件已处理，Python 默认的 SIGINT 处理器不再触发。
    _ctrl_cb = ctypes.WINFUNCTYPE(wt.BOOL, wt.DWORD)(lambda evt: (
        view.dispatch(lambda: view.terminate()), True)[1] if evt in (0, 2) else False)
    kernel32.SetConsoleCtrlHandler(ctypes.cast(_ctrl_cb, ctypes.c_void_p), True)

    view.set_html(page_html(CFG))
    call_js(view, "setSmoothing", CFG["smoothing"])
    try:
        win.run()
    except KeyboardInterrupt:
        pass                               # Ctrl+C 同样转入下面的统一清理
    finally:
      try:   # 清理段也可能被 Ctrl+C 打断（消息泵在 FFI 调用中），整体兜底
        running = False
        _log_cursor("application cleanup begin")
        # 通知 control_loop 退出：GetMessageW 收到 WM_QUIT 返回后，其清理段
        # （卸载 LL 钩子、移除托盘图标）才真正执行；join 等全部线程落定再关 GDI 对象，
        # 避免 0.05s 盲等不够、抓屏线程还在用已删除句柄的竞态
        if "control" in tids:
            user32.PostThreadMessageW(tids["control"], WM_QUIT, 0, 0)
        for _t in threads:
            _t.join(timeout=2.0)   # 隐藏期单轮 sleep 可达 low_interval，超时留余量
        hide_system_cursor(False)
        recording_cursor.close()
        cursor_ctx.close()
        wgc.close()
        kernel32.SetConsoleCtrlHandler(ctypes.cast(_ctrl_cb, ctypes.c_void_p), False)
        # 显式走库的完整关闭顺序：宿主、WebView 和窗口类依次注销。
        # 只 DestroyWindow 宿主会把 WebView 类注销拖到解释器析构阶段，
        # 触发 Chromium "Chrome_WidgetWin_0 Error=1411/1412" 噪音。
        try:
            win.close()
        except Exception:
            try:
                user32.DestroyWindow(get_host())
            except Exception:
                pass
        qmsg = wt.MSG()
        for _ in range(200):
            if not user32.PeekMessageW(ctypes.byref(qmsg), None, 0, 0, 0x0001):  # PM_REMOVE
                break
            user32.TranslateMessage(ctypes.byref(qmsg))
            user32.DispatchMessageW(ctypes.byref(qmsg))
            if qmsg.message == WM_QUIT:
                break
            time.sleep(0.005)
      except KeyboardInterrupt:
        pass
      finally:
        _log_cursor("application cleanup finished")
        _close_cursor_log()
        _close_word_submenu_log()
        _close_tooltip_log()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("[exit] KeyboardInterrupt 在 __main__ 层拦截", flush=True)
    finally:
        winmm.timeEndPeriod(1)
        _restore_system_cursors_best_effort()
