"""Configuration, portable data paths, autostart, and signal file helpers."""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

APP_NAME = "GingerKitten"
MUTEX_NAME = r"Local\GingerKittenCompanion_SingleInstance_v1"
AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

FEATURE_LABELS: list[tuple[str, str]] = [
    ("treats_feeding", "Treats & Feeding"),
    ("toys_laser_feather", "Laser & Feather Toys"),
    ("hats_closet", "Hats & Accessories Closet"),
    ("typing_sync", "Typing Sync (Paw Taps)"),
    ("music_grooving", "Music Grooving"),
    ("cozy_bed", "Cozy Plush Bed"),
    ("wellness_nudges", "Wellness Nudges"),
    ("friendship_xp", "Friendship XP & Leveling"),
]

DEFAULT_FEATURES: dict[str, bool] = {key: True for key, _ in FEATURE_LABELS}

DEFAULT_SETTINGS: dict[str, Any] = {
    "aura_mode": "auto",
    "aura_intensity": 50,
    "aura_period": 5,
    "sound_volume": 55,
    "sound_frequency": "quiet",
    "battery_saver": False,
    "pet_size": "medium",
    "pet_muted": False,
    "pet_movement_mode": "smart",
    "fur_theme_mode": "auto",
    "idle_threshold_seconds": 180,
    "very_focused_streak_seconds": 360,
    "wellness_reminder_minutes": 50,
    "wellness_reminders_enabled": True,
    "pet_auto_start_enabled": False,
    "pet_features": copy.deepcopy(DEFAULT_FEATURES),
}

_DATA_DIR_OVERRIDE: Path | None = None
_DATA_DIR_LOCK = threading.Lock()


def get_app_root() -> Path:
    """Return the directory containing the executable or main script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_voice_dir() -> Path:
    """Prefer embedded recordings, falling back to the portable folder layout."""
    bundled = Path(__file__).resolve().parent.parent / "voice"
    return bundled if bundled.is_dir() else get_app_root() / "voice"


def _is_dir_writable(directory: Path) -> bool:
    """Check if directory can be created and written to safely."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".write_probe_{os.getpid()}_{threading.get_ident()}.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def set_data_dir_override(path: str | Path | None) -> None:
    """Override the data directory (intended for tests or CLI)."""
    global _DATA_DIR_OVERRIDE
    with _DATA_DIR_LOCK:
        _DATA_DIR_OVERRIDE = Path(path).resolve() if path is not None else None


def get_data_dir() -> Path:
    """Resolve a writable data directory with portable -> LocalAppData -> temp fallback."""
    with _DATA_DIR_LOCK:
        if _DATA_DIR_OVERRIDE is not None:
            _DATA_DIR_OVERRIDE.mkdir(parents=True, exist_ok=True)
            return _DATA_DIR_OVERRIDE

    env_override = os.environ.get("GINGERKITTEN_DATA_DIR", "").strip()
    if env_override:
        p = Path(env_override).expanduser().resolve()
        if _is_dir_writable(p):
            return p

    candidates = [
        get_app_root() / "data",
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APP_NAME / "data",
        Path(tempfile.gettempdir()) / APP_NAME / "data",
    ]
    for candidate in candidates:
        if _is_dir_writable(candidate):
            return candidate

    # Last resort: temp dir path without probe
    fallback = Path(tempfile.gettempdir()) / APP_NAME / "data"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def get_sounds_dir() -> Path:
    """Return directory for synthesized WAV files (preferring bundled read-only if present)."""
    data_sounds = get_data_dir() / "sounds"
    if data_sounds.exists() and any(data_sounds.glob("*.wav")):
        return data_sounds
    bundled = get_app_root() / "data" / "sounds"
    if bundled.exists() and any(bundled.glob("*.wav")):
        return bundled
    data_sounds.mkdir(parents=True, exist_ok=True)
    return data_sounds


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically write JSON to disk via temporary file replacement."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.stem}_", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


class SettingsManager:
    """Thread-safe persistent settings manager backed by data/kitten_settings.json."""

    def __init__(self, settings_path: Path | None = None) -> None:
        self._lock = threading.RLock()
        self._path = settings_path or (get_data_dir() / "kitten_settings.json")
        self._settings: dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> dict[str, Any]:
        with self._lock:
            merged = copy.deepcopy(DEFAULT_SETTINGS)
            if self._path.exists():
                try:
                    raw = json.loads(self._path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        for k, v in raw.items():
                            if k == "pet_features" and isinstance(v, dict):
                                merged["pet_features"].update(
                                    {fk: bool(fv) for fk, fv in v.items() if fk in DEFAULT_FEATURES}
                                )
                            elif k in merged:
                                merged[k] = v
                except (OSError, ValueError, TypeError):
                    pass
            if not isinstance(merged["pet_features"], dict):
                merged["pet_features"] = DEFAULT_FEATURES.copy()
            for key in ("idle_threshold_seconds", "very_focused_streak_seconds"):
                try:
                    merged[key] = max(1, min(86400, int(merged[key])))
                except (TypeError, ValueError, OverflowError):
                    merged[key] = DEFAULT_SETTINGS[key]
            from .theme import AURA_COLORS
            if merged["aura_mode"] not in ("auto", "off", *AURA_COLORS):
                merged["aura_mode"] = "auto"
            for key, low, high in (("aura_intensity", 0, 100), ("aura_period", 2, 10)):
                value = merged[key]
                merged[key] = max(low, min(high, value)) if type(value) is int else DEFAULT_SETTINGS[key]
            volume = merged["sound_volume"]
            merged["sound_volume"] = min(100, max(0, volume)) if type(volume) is int else 55
            if merged["sound_frequency"] not in ("quiet", "normal", "chatty"):
                merged["sound_frequency"] = "quiet"
            # Sanitize enum/numeric ranges
            if merged["pet_size"] not in ("small", "medium", "large"):
                merged["pet_size"] = "medium"
            if merged["pet_movement_mode"] not in ("smart", "taskbar_only", "stay"):
                merged["pet_movement_mode"] = "smart"
            if merged["fur_theme_mode"] not in ("auto", "ginger", "sakura"):
                merged["fur_theme_mode"] = "auto"
            merged["pet_muted"] = bool(merged["pet_muted"])
            merged["wellness_reminders_enabled"] = bool(merged["wellness_reminders_enabled"])
            merged["pet_auto_start_enabled"] = bool(merged["pet_auto_start_enabled"])
            try:
                merged["wellness_reminder_minutes"] = max(5, min(240, int(merged["wellness_reminder_minutes"])))
            except (TypeError, ValueError, OverflowError):
                merged["wellness_reminder_minutes"] = 50
            self._settings = merged
            return copy.deepcopy(self._settings)

    def save(self) -> None:
        with self._lock:
            try:
                atomic_write_json(self._path, self._settings)
            except OSError:
                import logging
                logging.getLogger("GingerKitten").exception("Could not save settings")

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self._settings.get(key, default))

    def get_all(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._settings)

    def set(self, key: str, value: Any, save_now: bool = True) -> None:
        with self._lock:
            if key == "pet_features" and isinstance(value, dict):
                feats = copy.deepcopy(self._settings.get("pet_features", DEFAULT_FEATURES))
                for fk, fv in value.items():
                    if fk in DEFAULT_FEATURES:
                        feats[fk] = bool(fv)
                self._settings["pet_features"] = feats
            else:
                self._settings[key] = value
            if save_now:
                self.save()

    def set_feature(self, key: str, enabled: bool, save_now: bool = True) -> None:
        with self._lock:
            feats = self._settings.setdefault("pet_features", copy.deepcopy(DEFAULT_FEATURES))
            feats[key] = bool(enabled)
            if save_now:
                self.save()

    def is_feature_enabled(self, key: str) -> bool:
        with self._lock:
            feats = self._settings.get("pet_features", DEFAULT_FEATURES)
            return bool(feats.get(key, True))


def get_autostart_command() -> str:
    """Return the Windows Run command string for GingerKitten."""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    main_script = get_app_root() / "main_kitten.py"
    python_exe = Path(sys.executable).resolve()
    # Prefer pythonw.exe if present to avoid a console window on login
    pythonw = python_exe.with_name("pythonw.exe")
    exe_to_use = pythonw if pythonw.exists() else python_exe
    return f'"{exe_to_use}" "{main_script}"'


def set_pet_autostart(enabled: bool) -> bool:
    """Register or remove HKCU Run autostart entry. Returns True on success."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            AUTOSTART_REG_PATH,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_READ,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, get_autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def is_pet_autostart_registered() -> bool:
    """Return True if the HKCU Run autostart entry for GingerKitten exists."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            AUTOSTART_REG_PATH,
            0,
            winreg.KEY_READ,
        ) as key:
            val, _ = winreg.QueryValueEx(key, APP_NAME)
            return bool(val)
    except OSError:
        return False


def signal_file_path(signal_name: str) -> Path:
    """Return path to a signal file inside data/ (e.g. kitten.stop, kitten.center)."""
    return get_data_dir() / signal_name


def write_signal(signal_name: str) -> Path:
    """Create a signal file to notify the running instance."""
    p = signal_file_path(signal_name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(str(os.getpid()), encoding="utf-8")
    return p


def consume_signal(signal_name: str, directory: Path | None = None) -> bool:
    """Return True and remove the signal file if it exists."""
    p = directory / signal_name if directory else signal_file_path(signal_name)
    if not p.exists():
        return False
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass
    return True


def clear_signals() -> None:
    """Remove leftover signal files on startup/shutdown."""
    for name in ("kitten.stop", "kitten.center"):
        try:
            signal_file_path(name).unlink(missing_ok=True)
        except OSError:
            pass
