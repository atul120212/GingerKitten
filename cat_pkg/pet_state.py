"""Persistent friendship profile, XP/levels, hearts, treats, and closet state."""

from __future__ import annotations

import math
import logging
import json
import threading
import time
from pathlib import Path
from typing import Any

from .cat_config import atomic_write_json, get_data_dir

PERSONALITIES = ("Curious", "Playful", "Sleepy", "Affectionate")
log = logging.getLogger("GingerKitten")

CLOSET_ITEMS: list[tuple[str, str, int]] = [
    ("none", "None", 1),
    ("bowtie", "Silk Sakura Bowtie", 1),
    ("sprout", "Leaf Sprout", 1),
    ("scarf", "Striped Scarf", 1),
    ("party", "Party Hat", 2),
    ("shades", "Sun-Shades", 2),
    ("wizard", "Starry Wizard Hat", 3),
    ("crown", "Royal Gold Crown", 5),
]

CLOSET_BY_ID: dict[str, tuple[str, str, int]] = {item[0]: item for item in CLOSET_ITEMS}

LEVEL_TITLES: list[tuple[int, str]] = [
    (8, "Grandmaster Floof"),
    (5, "Royal Focus Guardian"),
    (4, "Purrfect Coder"),
    (3, "Focus Buddy"),
    (2, "Playful Paws"),
    (1, "Curious Kitten"),
]

HEART_DECAY_INTERVAL_SEC = 4 * 3600  # 1 heart decays after 4 hours without care
PRODUCTIVE_REWARD_INTERVAL_SEC = 600.0  # 10 minutes = +15 XP & +1 treat


def xp_for_next_level(level: int) -> int:
    """XP required to advance from `level` to `level + 1`."""
    lvl = max(1, int(level))
    return 60 + (lvl - 1) * 45


def title_for_level(level: int) -> str:
    """Return the bond title for the given level."""
    lvl = max(1, int(level))
    for threshold, title in LEVEL_TITLES:
        if lvl >= threshold:
            return title
    return "Curious Kitten"


class PetProfileManager:
    """Thread-safe persistent friendship profile backed by data/pet_profile.json."""

    def __init__(self, profile_path: Path | None = None) -> None:
        self._lock = threading.RLock()
        self._path = profile_path or (get_data_dir() / "pet_profile.json")
        self._data: dict[str, Any] = self._default_data()
        self.dirty = False
        self.save_failed = False
        self._backup = self._path.with_suffix(".json.bak")
        self._previous = None
        self.load()

    @staticmethod
    def _default_data() -> dict[str, Any]:
        return {
            "personality": "Curious",
            "pets": 0, "games": 0, "last_seen": 0.0,
            "energy": 80.0, "happiness": 65.0,
            "name": "Mochi",
            "xp": 0,
            "level": 1,
            "hearts": 3,
            "treats": 3,
            "treats_fed_total": 0,
            "equipped_hat": "none",
            "unlock_all_hats": False,
            "productive_work_bank_sec": 0.0,
            "last_heart_decay_ts": time.time(),
        }

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> dict[str, Any]:
        with self._lock:
            defaults = self._default_data()
            merged = defaults.copy()
            self._previous = None
            for source in (self._path, self._backup):
                try:
                    raw = json.loads(source.read_text(encoding="utf-8"))
                    if not isinstance(raw, dict) or not defaults.keys() & raw.keys():
                        raise ValueError("Unrecognized profile")
                except FileNotFoundError:
                    continue
                except (ValueError, RecursionError):
                    log.warning("Damaged profile at %s", source)
                    if source == self._path:
                        source.rename(source.with_name(f"{source.name}.{time.time_ns()}.corrupt"))
                    continue
                for key, default in defaults.items():
                    value = raw.get(key, default)
                    if isinstance(default, bool):
                        if isinstance(value, bool):
                            merged[key] = value
                    elif isinstance(default, str):
                        if isinstance(value, str):
                            merged[key] = value
                    else:
                        try:
                            n = float(value)
                            if math.isfinite(n) and 0 <= n <= 10**12:
                                merged[key] = type(default)(n)
                        except (ValueError, TypeError, OverflowError):
                            pass
                if source == self._path:
                    self._previous = merged.copy()
                break
            merged["name"] = self._sanitize_name(merged["name"])
            merged["level"] = max(1, min(1000000, merged["level"]))
            merged["xp"] = min(100000000, merged["xp"])
            merged["hearts"] = min(5, merged["hearts"])
            for key in ("energy", "happiness"):
                merged[key] = min(100., merged[key])
            if merged["personality"] not in PERSONALITIES:
                merged["personality"] = PERSONALITIES[0]
            if merged["equipped_hat"] not in CLOSET_BY_ID:
                merged["equipped_hat"] = "none"
            self._data = merged
            self.decay_hearts_if_needed(save_now=False)
            self.dirty = self._previous != merged
            return merged.copy()

    def set_personality(self, name: str) -> None:
        if name in PERSONALITIES:
            with self._lock:
                self._data["personality"] = name
                self.save()

    def update_mood(self, seconds: float, action: str) -> None:
        with self._lock:
            d = self._data
            rate = 0.6 if action == "sleep" else (-0.12 if action in ("run", "play", "chase") else -0.025)
            d["energy"] = min(100., max(0., d["energy"] + rate * seconds))
            d["happiness"] += (60 - d["happiness"]) * (1 - math.exp(-seconds / 900))
            d["last_seen"] = time.time()
            self.dirty = True

    def flush(self) -> None:
        with self._lock:
            if self.dirty:
                self.save()

    @staticmethod
    def _sanitize_name(name: Any) -> str:
        s = str(name or "").strip()
        if not s:
            return "Mochi"
        return s[:16]

    def save(self) -> None:
        with self._lock:
            try:
                atomic_write_json(self._backup, self._previous or self._data)
                atomic_write_json(self._path, self._data)
                self._previous = self._data.copy()
                self.dirty = self.save_failed = False
            except OSError:
                self.dirty = True
                if not self.save_failed:
                    log.exception("Could not save kitten profile")
                self.save_failed = True

    def snapshot(self) -> dict[str, Any]:
        """Return a thread-safe copy of the profile plus derived fields."""
        with self._lock:
            snap = self._data.copy()
            snap["mood"] = ("Drowsy" if snap["energy"] < 25 else
                            "Delighted" if snap["happiness"] >= 80 else
                            "Playful" if snap["energy"] > 85 else "Content")
            snap["display_name"] = snap["name"][:10]
            snap["xp_next"] = xp_for_next_level(snap["level"])
            snap["title"] = title_for_level(snap["level"])
            return snap

    def set_name(self, name: str) -> str:
        with self._lock:
            clean = self._sanitize_name(name)
            self._data["name"] = clean
            self.save()
            return clean

    def add_xp(self, amount: int, enabled: bool = True) -> int:
        """Add XP and return number of levels gained."""
        if not enabled or amount <= 0:
            return 0
        with self._lock:
            self._data["xp"] += int(amount)
            leveled = 0
            while True:
                needed = xp_for_next_level(self._data["level"])
                if self._data["xp"] >= needed:
                    self._data["xp"] -= needed
                    self._data["level"] += 1
                    leveled += 1
                else:
                    break
            self.save()
            return leveled

    def add_hearts(self, delta: int) -> int:
        with self._lock:
            self._data["hearts"] = max(0, min(5, self._data["hearts"] + int(delta)))
            self._data["last_heart_decay_ts"] = time.time()
            self.save()
            return self._data["hearts"]

    def decay_hearts_if_needed(self, now: float | None = None, save_now: bool = True) -> int:
        """Slowly decay hearts if the kitten hasn't received care for a long time."""
        with self._lock:
            ts = time.time() if now is None else float(now)
            last_ts = float(self._data.get("last_heart_decay_ts", ts))
            elapsed = max(0.0, ts - last_ts)
            steps = int(elapsed // HEART_DECAY_INTERVAL_SEC)
            if steps > 0:
                self._data["hearts"] = max(0, self._data["hearts"] - steps)
                self._data["last_heart_decay_ts"] = last_ts + steps * HEART_DECAY_INTERVAL_SEC
                if save_now:
                    self.save()
            return self._data["hearts"]

    def record_pet(self, xp_enabled: bool = True) -> int:
        """Handle petting: +4 XP, +1 heart. Returns levels gained."""
        with self._lock:
            self._data["hearts"] = min(5, self._data["hearts"] + 1)
            self._data["last_heart_decay_ts"] = time.time()
            self._data["pets"] += 1
            self._data["happiness"] = min(100, self._data["happiness"] + 8)
            leveled = self.add_xp(4, enabled=xp_enabled)
            if not xp_enabled:
                self.save()
            return leveled

    def record_yarn_play(self, xp_enabled: bool = True) -> int:
        """Handle yarn play: +8 XP. Returns levels gained."""
        with self._lock:
            self._data["last_heart_decay_ts"] = time.time()
            self._data["games"] += 1
            self._data["happiness"] = min(100, self._data["happiness"] + 12)
            if not xp_enabled:
                self.save()
                return 0
            return self.add_xp(8, enabled=True)

    def feed_treat(self, xp_enabled: bool = True, consume_jar: bool = True) -> tuple[bool, int]:
        """Feed a treat: +15 XP, consumes 1 treat if jar has any (or grants gracefully if empty=False).

        Returns (had_treat, levels_gained).
        """
        with self._lock:
            if consume_jar and self._data["treats"] <= 0:
                return False, 0
            if consume_jar:
                self._data["treats"] = max(0, self._data["treats"] - 1)
            self._data["energy"] = min(100, self._data["energy"] + 12)
            self._data["happiness"] = min(100, self._data["happiness"] + 6)
            self._data["treats_fed_total"] += 1
            self._data["hearts"] = min(5, self._data["hearts"] + 1)
            self._data["last_heart_decay_ts"] = time.time()
            leveled = self.add_xp(15, enabled=xp_enabled)
            if not xp_enabled:
                self.save()
            return True, leveled

    def add_treats(self, count: int) -> int:
        with self._lock:
            self._data["treats"] = max(0, self._data["treats"] + int(count))
            self.save()
            return self._data["treats"]

    def add_productive_seconds(self, seconds: float, xp_enabled: bool = True) -> tuple[int, int]:
        """Accumulate productive work seconds; every 10 min awards +15 XP and +1 treat.

        Returns (treats_earned, levels_gained).
        """
        if seconds <= 0:
            return 0, 0
        with self._lock:
            self.dirty = True
            self._data["productive_work_bank_sec"] += float(seconds)
            rewards = int(self._data["productive_work_bank_sec"] // PRODUCTIVE_REWARD_INTERVAL_SEC)
            if rewards <= 0:
                return 0, 0
            self._data["productive_work_bank_sec"] -= rewards * PRODUCTIVE_REWARD_INTERVAL_SEC
            self._data["treats"] += rewards
            leveled = self.add_xp(15 * rewards, enabled=xp_enabled)
            if not xp_enabled:
                self.save()
            return rewards, leveled

    def is_hat_unlocked(self, hat_id: str) -> bool:
        with self._lock:
            if hat_id not in CLOSET_BY_ID:
                return False
            if self._data.get("unlock_all_hats", False):
                return True
            _, _, req_lvl = CLOSET_BY_ID[hat_id]
            return self._data["level"] >= req_lvl

    def equip_hat(self, hat_id: str) -> bool:
        with self._lock:
            if not self.is_hat_unlocked(hat_id):
                return False
            self._data["equipped_hat"] = hat_id
            self.save()
            return True

    def set_unlock_all_hats(self, unlocked: bool) -> None:
        with self._lock:
            self._data["unlock_all_hats"] = bool(unlocked)
            self.save()
