"""Local non-intrusive sensors: zero-keylog typing rhythm & WinRT media detection."""

from __future__ import annotations

import asyncio
import sys
import threading
import time
from collections import deque

# Standard printable/editing virtual keys; transitions are counted without storing key identities.
_TRACKED_VKS: tuple[int, ...] = (
    (0x08, 0x09, 0x0D, 0x20)
    + tuple(range(0x30, 0x3A))  # 0-9
    + tuple(range(0x41, 0x5B))  # A-Z
    + (0xBA, 0xBB, 0xBC, 0xBD, 0xBE, 0xBF, 0xC0, 0xDB, 0xDC, 0xDD, 0xDE)
)


class ZeroKeylogTypingDetector:
    """Detects typing activity and cadence from key-state transitions without logging keys."""

    def __init__(self, window_sec: float = 2.5) -> None:
        self._window_sec = float(window_sec)
        self._prev_down: dict[int, bool] = {vk: False for vk in _TRACKED_VKS}
        self._timestamps: deque[float] = deque(maxlen=256)
        self._user32 = None
        if sys.platform == "win32":
            try:
                import ctypes

                self._user32 = ctypes.windll.user32
            except Exception:
                self._user32 = None

    def poll(self, now: float | None = None) -> tuple[bool, float]:
        """Poll key transitions and return (is_typing, keys_per_second)."""
        ts = time.monotonic() if now is None else float(now)
        if self._user32 is not None:
            get_key = self._user32.GetAsyncKeyState
            for vk in _TRACKED_VKS:
                try:
                    down = bool(get_key(vk) & 0x8000)
                except Exception:
                    down = False
                if down and not self._prev_down[vk]:
                    self._timestamps.append(ts)
                self._prev_down[vk] = down

        cutoff = ts - self._window_sec
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()

        count = len(self._timestamps)
        if count == 0:
            return False, 0.0
        cps = count / self._window_sec
        is_typing = (ts - self._timestamps[-1]) <= 1.25 and count >= 1
        return is_typing, cps


class BackgroundMusicDetector:
    """Polls Windows media transport controls on a dedicated worker thread with one reusable loop."""

    def __init__(self, poll_interval_sec: float = 4.0) -> None:
        self._poll_interval = float(poll_interval_sec)
        self._lock = threading.Lock()
        self._is_playing = False
        self._available = True
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if sys.platform != "win32":
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_worker,
            name="KittenMusicDetector",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def is_playing(self) -> bool:
        with self._lock:
            return self._is_playing

    def _set_playing(self, playing: bool) -> None:
        with self._lock:
            self._is_playing = bool(playing)

    def _run_worker(self) -> None:
        # Lazy import of WinRT and asyncio on the worker thread to keep startup fast.
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as SessionManager,
                GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
            )
        except Exception:
            with self._lock:
                self._available = False
                self._is_playing = False
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        async def _check_playing() -> bool:
            mgr = await SessionManager.request_async()
            if mgr is None:
                return False
            sessions = mgr.get_sessions()
            if sessions is None:
                return False
            for session in sessions:
                try:
                    info = session.get_playback_info()
                    if info is not None and info.playback_status == PlaybackStatus.PLAYING:
                        return True
                except Exception:
                    continue
            return False

        try:
            while not self._stop_event.is_set():
                try:
                    playing = loop.run_until_complete(_check_playing())
                    self._set_playing(playing)
                except Exception:
                    self._set_playing(False)
                self._stop_event.wait(self._poll_interval)
        finally:
            try:
                loop.close()
            except Exception:
                pass
