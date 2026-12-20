"""Non-blocking Win32 window edge detector for un-maximized windows and small-over-large overlap detection."""

from __future__ import annotations

import os
import sys
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowLedge:
    """Logical-pixel top edge and bounds of an un-maximized window the kitten can stand on."""

    hwnd: int
    left: float
    top: float
    right: float
    bottom: float
    title: str = ""

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def area(self) -> float:
        return max(0.0, self.width) * max(0.0, self.height)


def find_overlapping_small_window(
    ledges: list[WindowLedge],
    work_area: tuple[float, float, float, float] | None = None,
) -> WindowLedge | None:
    """Given un-maximized ledges in top-to-bottom Z-order, return the topmost small window over a larger one."""
    wa_area = 0.0
    if work_area is not None:
        wa_area = max(0.0, (work_area[2] - work_area[0]) * (work_area[3] - work_area[1]))

    n = len(ledges)
    for i in range(n):
        top_w = ledges[i]
        top_area = top_w.area
        if top_area <= 0.0:
            continue
        # Ignore near-fullscreen borderless windows as the "small" top target
        if wa_area > 0.0 and top_area >= wa_area * 0.82:
            continue
        for j in range(i + 1, n):
            under_w = ledges[j]
            under_area = under_w.area
            if under_area <= 0.0:
                continue
            # Ignore stretched near-fullscreen windows pretending to be un-maximized background
            if wa_area > 0.0 and under_area >= wa_area * 0.90:
                continue
            if top_area >= under_area * 0.75:
                continue
            ix0 = max(top_w.left, under_w.left)
            iy0 = max(top_w.top, under_w.top)
            ix1 = min(top_w.right, under_w.right)
            iy1 = min(top_w.bottom, under_w.bottom)
            if (ix1 - ix0) >= 40.0 and (iy1 - iy0) >= 30.0:
                return top_w
    return None


class WindowEdgeDetector:
    """Enumerates qualifying un-maximized windows in Z-order on a background worker thread."""

    def __init__(self, refresh_interval_sec: float = 0.25) -> None:
        self._refresh_interval = float(refresh_interval_sec)
        self._lock = threading.Lock()
        self._ledges: list[WindowLedge] = []
        self._ledge_by_hwnd: dict[int, WindowLedge] = {}
        self._overlapping_small: WindowLedge | None = None
        self._work_area = (0.0, 0.0, 1920.0, 1040.0)
        self._origin = (0, 0)
        self._dpr = 1.0
        self._last_request_ts = 0.0

        self._wake_event = threading.Event()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def update_screen_info(self, left: float, top: float, right: float, bottom: float, dpr: float, origin=(0, 0)) -> None:
        """Receive logical work-area and DPR snapshot from the GUI thread."""
        with self._lock:
            if self._origin != origin or self._dpr != dpr or self._work_area != (left, top, right, bottom):
                self._ledges.clear()
                self._ledge_by_hwnd.clear()
                self._overlapping_small = None
                self._last_request_ts = 0
            self._origin = origin
            self._work_area = (float(left), float(top), float(right), float(bottom))
            self._dpr = max(0.5, float(dpr))

    def start(self) -> None:
        if sys.platform != "win32":
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_worker,
            name="KittenWindowTracker",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def request_refresh(self, interval=None) -> None:
        """Ask the worker thread to refresh window ledges (throttled to ~0.25 s)."""
        now = time.monotonic()
        if (now - self._last_request_ts) >= (interval or self._refresh_interval):
            self._last_request_ts = now
            self._wake_event.set()

    def get_ledges(self) -> list[WindowLedge]:
        with self._lock:
            return list(self._ledges)

    def get_ledge(self, hwnd: int) -> WindowLedge | None:
        with self._lock:
            return self._ledge_by_hwnd.get(hwnd)

    def get_overlapping_small_window(self) -> WindowLedge | None:
        with self._lock:
            return self._overlapping_small

    def set_test_ledges(self, ledges: list[WindowLedge]) -> None:
        """Inject synthetic Z-ordered ledges for offscreen unit testing."""
        with self._lock:
            work_area = self._work_area
        overlap = find_overlapping_small_window(ledges, work_area=work_area)
        with self._lock:
            self._ledges = list(ledges)
            self._ledge_by_hwnd = {l.hwnd: l for l in ledges}
            self._overlapping_small = overlap

    def _run_worker(self) -> None:
        while not self._stop_event.is_set():
            self._wake_event.wait()
            self._wake_event.clear()
            if self._stop_event.is_set():
                break
            try:
                with self._lock:
                    work_area = self._work_area
                    dpr = self._dpr
                    origin = self._origin
                ledges = self._enumerate_ledges(work_area, dpr, origin)
                overlap = find_overlapping_small_window(ledges, work_area=work_area)
                with self._lock:
                    if (work_area, dpr, origin) != (self._work_area, self._dpr, self._origin):
                        continue
                    self._ledges = ledges
                    self._ledge_by_hwnd = {l.hwnd: l for l in ledges}
                    self._overlapping_small = overlap
            except Exception:
                pass

    @staticmethod
    def _enumerate_ledges(work_area: tuple[float, float, float, float], dpr: float, origin=(0, 0)) -> list[WindowLedge]:
        if sys.platform != "win32":
            return []
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        own_pid = os.getpid()

        wa_left, wa_top, wa_right, wa_bottom = work_area
        DWMWA_EXTENDED_FRAME_BOUNDS = 9
        DWMWA_CLOAKED = 14
        GWL_EXSTYLE = -20
        WS_EX_TOOLWINDOW = 0x00000080

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        results: list[WindowLedge] = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _enum_cb(hwnd: int, _lparam: int) -> bool:
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                # Strictly ignore minimized and maximized windows
                if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
                    return True

                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == own_pid:
                    return True

                ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                if ex_style & WS_EX_TOOLWINDOW:
                    return True

                cloaked = ctypes.c_int(0)
                if dwmapi.DwmGetWindowAttribute(
                    hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
                ) == 0 and cloaked.value != 0:
                    return True

                rect = RECT()
                hr = dwmapi.DwmGetWindowAttribute(
                    hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
                )
                if hr != 0:
                    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                        return True

                left, top, right, bottom = logical_rect(rect, origin, dpr)

                width = right - left
                height = bottom - top
                if width < 140 or height < 80:
                    return True

                if top < wa_top + 88 or top > wa_bottom - 24:
                    return True
                if right < wa_left + 80 or left > wa_right - 80:
                    return True

                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                tbuf = ctypes.create_unicode_buffer(min(length + 1, 128))
                user32.GetWindowTextW(hwnd, tbuf, len(tbuf))
                title = tbuf.value.strip()
                if not title or title in (
                    "Program Manager",
                    "Windows Input Experience",
                    "Windows Shell Experience Host",
                    "Search",
                    "NVIDIA GeForce Overlay",
                ):
                    return True

                results.append(
                    WindowLedge(
                        hwnd=int(hwnd),
                        left=max(wa_left, left),
                        top=top,
                        right=min(wa_right, right),
                        bottom=bottom,
                        title=title,
                    )
                )
            except Exception:
                pass
            return len(results) < 20

        cb = WNDENUMPROC(_enum_cb)
        user32.EnumWindows(cb, 0)
        return results

def logical_rect(rect, origin, dpr):
    """Qt on Windows scales distances within each screen, preserving its desktop origin."""
    x, y = origin
    return (x + (rect.left - x) / dpr, y + (rect.top - y) / dpr,
            x + (rect.right - x) / dpr, y + (rect.bottom - y) / dpr)
