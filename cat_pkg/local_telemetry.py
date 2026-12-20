"""In-RAM local focus, idle, and meeting telemetry sensor (zero network, zero logging)."""

from __future__ import annotations

import os
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .live_senses import BackgroundMusicDetector, ZeroKeylogTypingDetector

_MEETING_KEYWORDS = (
    "microsoft teams",
    "zoom meeting",
    "zoom workplace",
    "google meet",
    "meet.google.com",
    "cisco webex",
    "webex",
    "huddle",
)
_MEETING_PROCESSES = (
    "ms-teams.exe",
    "teams.exe",
    "zoom.exe",
    "webex.exe",
    "ciscowebexstart.exe",
)

_PRODUCTIVE_PROCESSES = (
    "code.exe",
    "code - insiders.exe",
    "cursor.exe",
    "windsurf.exe",
    "devenv.exe",
    "pycharm64.exe",
    "idea64.exe",
    "clion64.exe",
    "webstorm64.exe",
    "sublime_text.exe",
    "notepad++.exe",
    "windowsterminal.exe",
    "wt.exe",
    "powershell.exe",
    "pwsh.exe",
    "cmd.exe",
    "obsidian.exe",
    "notion.exe",
    "winword.exe",
    "excel.exe",
    "powerpnt.exe",
    "onenote.exe",
    "figma.exe",
    "blender.exe",
    "acrord32.exe",
)
_PRODUCTIVE_TITLE_HINTS = (
    "visual studio",
    "pycharm",
    "github",
    "gitlab",
    "stackoverflow",
    "documentation",
    "docs",
    "terminal",
    "powershell",
    "localhost",
    "jupyter",
    "colab",
    "figma",
    "notion",
    "obsidian",
)

_ENTERTAINMENT_PROCESSES = (
    "steam.exe",
    "steamwebhelper.exe",
    "epicgameslauncher.exe",
    "vlc.exe",
    "netflix.exe",
)
_ENTERTAINMENT_TITLE_HINTS = (
    "youtube",
    "netflix",
    "twitch",
    "tiktok",
    "instagram",
    "reddit",
    "prime video",
    "disney+",
    "hulu",
    "9gag",
)


@dataclass(frozen=True)
class TelemetrySnapshot:
    """Immutable snapshot of local activity state passed to ChibiCatBrain each frame."""

    focus_tier: str = "good_focus"
    idle_seconds: float = 0.0
    productive_streak_seconds: float = 0.0
    distracted_seconds: float = 0.0
    app_switches_3m: int = 0
    is_in_meeting: bool = False
    is_typing: bool = False
    typing_cps: float = 0.0
    is_music_playing: bool = False
    foreground_category: str = "neutral"


def _get_win32_idle_seconds() -> float:
    if sys.platform != "win32":
        return 0.0
    try:
        import ctypes
        from ctypes import wintypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick_now = ctypes.windll.kernel32.GetTickCount()
            elapsed_ms = (tick_now - lii.dwTime) & 0xFFFFFFFF
            return elapsed_ms / 1000.0
    except Exception:
        pass
    return 0.0


def _get_win32_foreground_info() -> tuple[str, str]:
    """Return (lowercase_process_name, lowercase_window_title) in RAM only."""
    if sys.platform != "win32":
        return "", ""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return "", ""

        length = user32.GetWindowTextLengthW(hwnd)
        title = ""
        if length > 0:
            buf = ctypes.create_unicode_buffer(min(length + 1, 512))
            user32.GetWindowTextW(hwnd, buf, len(buf))
            title = buf.value.lower()

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        proc_name = ""
        if pid.value and pid.value != os.getpid():
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if handle:
                try:
                    size = wintypes.DWORD(512)
                    pbuf = ctypes.create_unicode_buffer(512)
                    if kernel32.QueryFullProcessImageNameW(handle, 0, pbuf, ctypes.byref(size)):
                        proc_name = Path(pbuf.value).name.lower()
                finally:
                    kernel32.CloseHandle(handle)
        return proc_name, title
    except Exception:
        return "", ""


def classify_foreground(proc_name: str, title: str) -> str:
    """Classify foreground activity into meeting, entertainment, productive, or neutral."""
    if proc_name in _MEETING_PROCESSES or any(kw in title for kw in _MEETING_KEYWORDS):
        return "meeting"
    if proc_name in _ENTERTAINMENT_PROCESSES or any(kw in title for kw in _ENTERTAINMENT_TITLE_HINTS):
        return "entertainment"
    if proc_name in _PRODUCTIVE_PROCESSES or any(kw in title for kw in _PRODUCTIVE_TITLE_HINTS):
        return "productive"
    return "neutral"


class LocalTelemetrySensor:
    """Background telemetry sensor combining focus, idle, meeting, typing, and music."""

    def __init__(
        self,
        idle_threshold_sec: float = 180.0,
        very_focused_streak_sec: float = 360.0,
        typing_enabled_fn: Callable[[], bool] | None = None,
        music_enabled_fn: Callable[[], bool] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._idle_threshold = float(idle_threshold_sec)
        self._very_focused_streak = float(very_focused_streak_sec)
        self._typing_enabled_fn = typing_enabled_fn
        self._music_enabled_fn = music_enabled_fn

        self._typing = ZeroKeylogTypingDetector()
        self._music = BackgroundMusicDetector(poll_interval_sec=4.0)

        self._snapshot = TelemetrySnapshot()
        self._productive_bank_delta = 0.0
        self._override: TelemetrySnapshot | None = None

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        # State tracking
        self._last_fg_id = ("", "")
        self._switch_times: deque[float] = deque(maxlen=128)
        self._productive_streak = 0.0
        self._entertainment_streak = 0.0

    def update_thresholds(self, idle_threshold_sec: float, very_focused_streak_sec: float) -> None:
        with self._lock:
            self._idle_threshold = max(10.0, float(idle_threshold_sec))
            self._very_focused_streak = max(10.0, float(very_focused_streak_sec))

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._music_active = False
        self._thread = threading.Thread(
            target=self._run_loop,
            name="KittenLocalTelemetry",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def get_snapshot(self) -> TelemetrySnapshot:
        with self._lock:
            if self._override is not None:
                return self._override
            return self._snapshot

    def set_test_override(self, snapshot: TelemetrySnapshot | None) -> None:
        """Allow deterministic snapshot injection for tests."""
        with self._lock:
            self._override = snapshot

    def consume_productive_seconds(self) -> float:
        """Atomically read and reset accumulated productive seconds since last poll."""
        with self._lock:
            val = self._productive_bank_delta
            self._productive_bank_delta = 0.0
            return val

    def _run_loop(self) -> None:
        last_ts = time.monotonic()
        last_fg_poll = 0.0
        proc_name, title = "", ""
        category = "neutral"

        while not self._stop_event.is_set():
            try:
                now = time.monotonic()
                dt = max(0.01, min(1.0, now - last_ts))
                last_ts = now

                typing_on = True if self._typing_enabled_fn is None else bool(self._typing_enabled_fn())
                if typing_on:
                    is_typing, typing_cps = self._typing.poll(now)
                else:
                    is_typing, typing_cps = False, 0.0

                # Poll foreground window & idle at ~2 Hz to keep overhead negligible
                if (now - last_fg_poll) >= 0.5:
                    last_fg_poll = now
                    proc_name, title = _get_win32_foreground_info()
                    fg_id = (proc_name, title[:80])
                    if fg_id != self._last_fg_id and (proc_name or title):
                        if self._last_fg_id != ("", ""):
                            self._switch_times.append(now)
                        self._last_fg_id = fg_id
                    category = classify_foreground(proc_name, title)

                cutoff_3m = now - 180.0
                while self._switch_times and self._switch_times[0] < cutoff_3m:
                    self._switch_times.popleft()
                switches_3m = len(self._switch_times)

                idle_sec = _get_win32_idle_seconds()
                if is_typing:
                    idle_sec = 0.0

                with self._lock:
                    idle_thresh = self._idle_threshold
                    focused_thresh = self._very_focused_streak

                is_in_meeting = category == "meeting"
                is_idle = idle_sec >= idle_thresh

                if is_idle:
                    self._productive_streak = 0.0
                    self._entertainment_streak = 0.0
                elif category == "entertainment":
                    self._entertainment_streak += dt
                    self._productive_streak = max(0.0, self._productive_streak - dt * 1.5)
                elif category == "productive" or is_typing or is_in_meeting:
                    self._productive_streak += dt
                    self._entertainment_streak = 0.0
                else:
                    # Neutral active work keeps a steady pace
                    self._productive_streak += dt * 0.5
                    self._entertainment_streak = max(0.0, self._entertainment_streak - dt * 0.5)

                if is_idle:
                    tier = "idle"
                elif self._entertainment_streak > 45.0 or switches_3m >= 10:
                    tier = "distracted"
                elif self._productive_streak >= focused_thresh:
                    tier = "very_focused"
                else:
                    tier = "good_focus"

                music_on = True if self._music_enabled_fn is None else bool(self._music_enabled_fn())
                if music_on != self._music_active:
                    if music_on:
                        self._music.start()
                    else:
                        self._music.stop()
                    self._music_active = music_on
                is_music = self._music.is_playing() if music_on else False

                snap = TelemetrySnapshot(
                    focus_tier=tier,
                    idle_seconds=idle_sec,
                    productive_streak_seconds=self._productive_streak,
                    distracted_seconds=self._entertainment_streak,
                    app_switches_3m=switches_3m,
                    is_in_meeting=is_in_meeting,
                    is_typing=is_typing,
                    typing_cps=typing_cps,
                    is_music_playing=is_music,
                    foreground_category=category,
                )

                with self._lock:
                    self._snapshot = snap
                    if not is_idle and tier in ("good_focus", "very_focused"):
                        self._productive_bank_delta += dt
            except Exception:
                pass

            self._stop_event.wait(0.25 if self.get_snapshot().focus_tier == "idle" else 0.08)
        self._music.stop()
