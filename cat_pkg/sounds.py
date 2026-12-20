"""Procedural WAV sound synthesis and non-blocking playback for GingerKitten."""

from __future__ import annotations

import array
import math
import os
import random
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QUrl
from PyQt6.QtMultimedia import QSoundEffect

from .cat_config import get_voice_dir, get_sounds_dir

SAMPLE_RATE = 44100

# 10 sound categories x 2 pitch variants (20 WAVs) covering every vocalization and prop sound.
SOUND_SPECS: dict[str, list[tuple[str, float]]] = {
    "meow_soft": [("meow_soft_0.wav", 0.94), ("meow_soft_1.wav", 1.06)],
    "meow_sweet": [("meow_sweet_0.wav", 0.96), ("meow_sweet_1.wav", 1.07)],
    "meow_tiny": [("meow_tiny_0.wav", 0.97), ("meow_tiny_1.wav", 1.08)],
    "meow_cozy": [("meow_cozy_0.wav", 0.95), ("meow_cozy_1.wav", 1.05)],
    "meow_double": [("meow_double_0.wav", 0.96), ("meow_double_1.wav", 1.06)],
    "trill": [("trill_0.wav", 0.95), ("trill_1.wav", 1.06)],
    "mrrp": [("mrrp_0.wav", 0.96), ("mrrp_1.wav", 1.06)],
    "purr": [("purr_0.wav", 0.95), ("purr_1.wav", 1.05)],
    "lap": [("lap_0.wav", 0.95), ("lap_1.wav", 1.07)],
    "chew": [("chew_0.wav", 0.94), ("chew_1.wav", 1.08)],
}

CATEGORY_ALIASES: dict[str, str] = {
    "meow": "meow_sweet",
    "soft": "meow_soft",
    "sweet": "meow_sweet",
    "tiny": "meow_tiny",
    "cozy": "meow_cozy",
    "double": "meow_double",
    "flow": "trill",
    "celebrate": "trill",
    "level_up": "trill",
    "milk": "lap",
    "drink": "lap",
    "eat": "chew",
    "fish": "chew",
    "cookie": "chew",
}


def _normalize_to_int16(samples: list[float], peak_level: float = 0.78) -> array.array:
    """Normalize float samples to signed 16-bit PCM array."""
    peak = 0.0
    for s in samples:
        a = abs(s)
        if a > peak:
            peak = a
    scale = (32767.0 * peak_level / peak) if peak > 1e-6 else 0.0
    pcm = array.array("h")
    for s in samples:
        val = int(s * scale)
        if val > 32767:
            val = 32767
        elif val < -32768:
            val = -32768
        pcm.append(val)
    return pcm


def _biquad_bandpass_coeffs(freq: float, q: float, sr: int) -> tuple[float, float, float, float, float]:
    """Compute normalized biquad bandpass filter coefficients (constant skirt gain)."""
    w0 = 2.0 * math.pi * max(40.0, min(freq, sr * 0.45)) / sr
    cos_w0 = math.cos(w0)
    alpha = math.sin(w0) / (2.0 * max(0.5, q))
    a0 = 1.0 + alpha
    b0 = alpha / a0
    b1 = 0.0
    b2 = -alpha / a0
    a1 = (-2.0 * cos_w0) / a0
    a2 = (1.0 - alpha) / a0
    return b0, b1, b2, a1, a2


def _synth_vocal_segment(
    duration: float,
    f0_start: float,
    f0_mid: float,
    f0_end: float,
    formant_start: float,
    formant_end: float,
    q: float = 4.2,
    breath: float = 0.06,
    vibrato_hz: float = 0.0,
    vibrato_depth: float = 0.0,
    rng: random.Random | None = None,
) -> list[float]:
    """Synthesize a glottal-pulse vocal segment filtered by a time-varying resonant biquad."""
    sr = SAMPLE_RATE
    n = max(1, int(duration * sr))
    out: list[float] = [0.0] * n
    rand = rng or random.Random(42)

    phase = 0.0
    x1 = x2 = y1 = y2 = 0.0
    b0 = b1 = b2 = a1 = a2 = 0.0

    sin = math.sin
    exp = math.exp
    pi2 = 2.0 * math.pi

    for i in range(n):
        u = i / n
        # Smooth quadratic pitch contour
        if u < 0.42:
            k = u / 0.42
            f0 = f0_start + (f0_mid - f0_start) * (1.0 - (1.0 - k) * (1.0 - k))
        else:
            k = (u - 0.42) / 0.58
            f0 = f0_mid + (f0_end - f0_mid) * (k * k)

        if vibrato_hz > 0.0:
            f0 += vibrato_depth * sin(pi2 * vibrato_hz * (i / sr))

        phase += f0 / sr
        if phase >= 1.0:
            phase -= 1.0

        # Asymmetric glottal pulse (rich in harmonics, warm fundamental)
        if phase < 0.38:
            g = sin(math.pi * (phase / 0.38))
        elif phase < 0.55:
            g = -0.35 * sin(math.pi * ((phase - 0.38) / 0.17))
        else:
            g = 0.0
        glottal = g + 0.18 * sin(pi2 * phase) + breath * (rand.random() * 2.0 - 1.0)

        # Update biquad coefficients every 32 samples for efficiency
        if (i & 31) == 0:
            formant = formant_start + (formant_end - formant_start) * u
            b0, b1, b2, a1, a2 = _biquad_bandpass_coeffs(formant, q, sr)

        y = b0 * glottal + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1 = x1, glottal
        y2, y1 = y1, y

        # Envelope: gentle attack, warm decay
        attack = 1.0 - exp(-u * 18.0)
        release = 1.0 - (u ** 3.2)
        env = attack * max(0.0, release)
        out[i] = (y * 1.35 + 0.22 * sin(pi2 * phase) * env) * env

    return out


def _synth_meow_double(pitch_scale: float) -> list[float]:
    seg1 = _synth_vocal_segment(
        0.16, 560 * pitch_scale, 760 * pitch_scale, 620 * pitch_scale,
        1100 * pitch_scale, 1650 * pitch_scale, q=4.5, rng=random.Random(11),
    )
    gap = [0.0] * int(0.065 * SAMPLE_RATE)
    seg2 = _synth_vocal_segment(
        0.24, 540 * pitch_scale, 720 * pitch_scale, 480 * pitch_scale,
        1050 * pitch_scale, 1450 * pitch_scale, q=4.2, rng=random.Random(12),
    )
    return seg1 + gap + seg2


def _synth_trill(pitch_scale: float) -> list[float]:
    return _synth_vocal_segment(
        0.34,
        440 * pitch_scale,
        660 * pitch_scale,
        740 * pitch_scale,
        980 * pitch_scale,
        1720 * pitch_scale,
        q=4.8,
        breath=0.04,
        vibrato_hz=28.0,
        vibrato_depth=36.0 * pitch_scale,
        rng=random.Random(21),
    )


def _synth_mrrp(pitch_scale: float) -> list[float]:
    return _synth_vocal_segment(
        0.21,
        410 * pitch_scale,
        590 * pitch_scale,
        690 * pitch_scale,
        900 * pitch_scale,
        1580 * pitch_scale,
        q=4.5,
        breath=0.05,
        vibrato_hz=24.0,
        vibrato_depth=24.0 * pitch_scale,
        rng=random.Random(31),
    )


def _synth_purr(pitch_scale: float) -> list[float]:
    sr = SAMPLE_RATE
    duration = 0.65
    n = int(duration * sr)
    out: list[float] = [0.0] * n
    rng = random.Random(55)
    lp = 0.0
    sin = math.sin
    pi2 = 2.0 * math.pi
    base_hz = 26.5 * pitch_scale
    for i in range(n):
        t = i / sr
        u = i / n
        env = math.sin(math.pi * u) ** 0.7
        noise = rng.random() * 2.0 - 1.0
        lp = lp * 0.94 + noise * 0.06
        mod = 0.5 + 0.5 * sin(pi2 * base_hz * t)
        breath_cycle = 0.65 + 0.35 * sin(pi2 * 1.6 * t)
        tone = 0.25 * sin(pi2 * 52.0 * pitch_scale * t)
        out[i] = (lp * 1.8 * mod + tone) * breath_cycle * env
    return out


def _synth_lap(pitch_scale: float) -> list[float]:
    sr = SAMPLE_RATE
    duration = 0.38
    n = int(duration * sr)
    out: list[float] = [0.0] * n
    rng = random.Random(71)
    # Two soft wet tongue-lap pulses
    for pulse_start in (0.02, 0.20):
        start_i = int(pulse_start * sr)
        pulse_len = int(0.085 * sr)
        for j in range(pulse_len):
            idx = start_i + j
            if idx >= n:
                break
            u = j / pulse_len
            freq = (520.0 + 950.0 * (u ** 0.65)) * pitch_scale
            env = math.sin(math.pi * u) * math.exp(-u * 2.8)
            splash = (rng.random() * 2.0 - 1.0) * 0.35 * math.exp(-u * 6.0)
            out[idx] += (0.65 * math.sin(2.0 * math.pi * freq * (j / sr)) + splash) * env
    return out


def _synth_chew(pitch_scale: float) -> list[float]:
    sr = SAMPLE_RATE
    duration = 0.36
    n = int(duration * sr)
    out: list[float] = [0.0] * n
    rng = random.Random(88)
    for crunch_start in (0.015, 0.135, 0.255):
        start_i = int(crunch_start * sr)
        crunch_len = int(0.065 * sr)
        hp_prev = 0.0
        for j in range(crunch_len):
            idx = start_i + j
            if idx >= n:
                break
            u = j / crunch_len
            env = math.exp(-u * 5.2) * (1.0 - math.exp(-u * 35.0))
            white = rng.random() * 2.0 - 1.0
            hp = white - 0.72 * hp_prev
            hp_prev = white
            thump = 0.3 * math.sin(2.0 * math.pi * 240.0 * pitch_scale * (j / sr))
            out[idx] += (hp * 0.85 + thump) * env
    return out


def _synthesize_category(category: str, pitch_scale: float) -> list[float]:
    if category == "meow_soft":
        return _synth_vocal_segment(
            0.30, 390 * pitch_scale, 470 * pitch_scale, 340 * pitch_scale,
            820 * pitch_scale, 1150 * pitch_scale, q=3.8, rng=random.Random(1),
        )
    if category == "meow_sweet":
        return _synth_vocal_segment(
            0.32, 520 * pitch_scale, 690 * pitch_scale, 490 * pitch_scale,
            1050 * pitch_scale, 1520 * pitch_scale, q=4.3, rng=random.Random(2),
        )
    if category == "meow_tiny":
        return _synth_vocal_segment(
            0.22, 680 * pitch_scale, 890 * pitch_scale, 740 * pitch_scale,
            1350 * pitch_scale, 1950 * pitch_scale, q=4.8, rng=random.Random(3),
        )
    if category == "meow_cozy":
        return _synth_vocal_segment(
            0.46, 430 * pitch_scale, 560 * pitch_scale, 380 * pitch_scale,
            880 * pitch_scale, 1280 * pitch_scale, q=4.0,
            vibrato_hz=5.5, vibrato_depth=12.0, rng=random.Random(4),
        )
    if category == "meow_double":
        return _synth_meow_double(pitch_scale)
    if category == "trill":
        return _synth_trill(pitch_scale)
    if category == "mrrp":
        return _synth_mrrp(pitch_scale)
    if category == "purr":
        return _synth_purr(pitch_scale)
    if category == "lap":
        return _synth_lap(pitch_scale)
    if category == "chew":
        return _synth_chew(pitch_scale)
    return _synth_vocal_segment(
        0.28, 500 * pitch_scale, 640 * pitch_scale, 460 * pitch_scale,
        1000 * pitch_scale, 1450 * pitch_scale,
    )


def write_wav_atomic(path: Path, samples: list[float]) -> None:
    """Write normalized 44.1 kHz mono 16-bit WAV atomically using *.part rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = _normalize_to_int16(samples)
    part_path = path.with_suffix(".wav.part")
    with wave.open(str(part_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    os.replace(part_path, path)


def generate_all_sounds(sounds_dir: Path | None = None, overwrite: bool = False) -> list[Path]:
    """Ensure all procedural WAV files exist in `sounds_dir`."""
    target_dir = sounds_dir or get_sounds_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    for category, variants in SOUND_SPECS.items():
        for filename, pitch_scale in variants:
            out_path = target_dir / filename
            if out_path.exists() and not overwrite:
                created.append(out_path)
                continue
            samples = _synthesize_category(category, pitch_scale)
            write_wav_atomic(out_path, samples)
            created.append(out_path)
    return created


class CatSoundPlayer:
    """Single voice channel shared by interactions, previews and ambience."""

    EVENTS = {
        "greeting": ("call_0", "call_2", "call_4"),
        "pet": ("roll_0", "roll_2", "roll_5"),
        "play": ("chirp_0", "chirp_1", "chirp_2", "chirp_3"),
        "pickup": ("chirp_1", "chirp_3"),
        "nap": ("purr_1", "purr_2"),
        "purr": ("purr_0", "purr_1", "purr_2"),
        "trill": ("roll_1", "roll_3", "roll_4"),
        "level_up": ("bright_0", "call_1"),
        "mrrp": ("chirp_0", "chirp_2", "roll_0"),
        "meow_soft": ("call_2", "call_4"),
        "meow_tiny": ("bright_0", "call_2"),
        "meow_sweet": ("call_0", "call_3", "bright_0"),
        "meow_cozy": ("call_4", "call_3"),
        "meow_double": ("call_1", "call_0"),
    }
    OPTIONAL = {"pickup": .18, "play": .55, "nap": .65, "nudge": .25}
    GAPS = {"purr": 10, "nap": 20, "play": 5, "pickup": 15, "mrrp": 4, "pet": 2}


    def __init__(
        self,
        sounds_dir: Path | None = None,
        muted: bool = False,
        min_gap_sec: float = 0.45,
        in_meeting_fn: Callable[[], bool] | None = None,
        auto_generate: bool = True,
    ) -> None:
        self._lock = threading.Lock()
        self._sounds_dir = sounds_dir or get_sounds_dir()
        self._muted = bool(muted)
        self._min_gap_sec = float(min_gap_sec)
        self._in_meeting_fn = in_meeting_fn
        self._last_play_ts = 0.0
        self._last_variant = {}
        self._last_event = {}
        self._previous = None
        self._voice = get_voice_dir()
        self._effect = QSoundEffect()
        self._effect.statusChanged.connect(self._check_status)
        self._gain = 1.0
        self.volume = 55
        self.frequency = "quiet"
        self.focused = False
        self._gen_thread: threading.Thread | None = None
        if auto_generate:
            self.ensure_generated_async()

    @property
    def sounds_dir(self) -> Path:
        return self._sounds_dir

    def set_muted(self, muted: bool) -> None:
        with self._lock:
            self._muted = bool(muted)
        if muted:
            self.stop()

    def configure(self, volume, frequency):
        self.volume = volume
        self.frequency = frequency
        self._effect.setVolume(self._gain * volume / 100)
        if not volume:
            self.stop()

    def update_context(self, meeting, focused):
        self.focused = focused
        if meeting and self._effect.isPlaying():
            self.stop()

    def _check_status(self):
        if self._effect.status() == QSoundEffect.Status.Error:
            import logging
            logging.getLogger("GingerKitten").warning("Audio error loading %s", self._effect.source().fileName())

    def is_muted(self) -> bool:
        with self._lock:
            return self._muted

    def ensure_generated_async(self) -> None:
        missing = any(
            not (self._sounds_dir / fn).exists()
            for variants in SOUND_SPECS.values()
            for fn, _ in variants
        )
        if not missing:
            return
        if self._gen_thread is not None and self._gen_thread.is_alive():
            return

        def _worker() -> None:
            try:
                generate_all_sounds(self._sounds_dir, overwrite=False)
            except Exception:
                pass

        self._gen_thread = threading.Thread(target=_worker, name="KittenSoundSynth", daemon=True)
        self._gen_thread.start()

    def play(self, category: str, force: bool = False) -> bool:
        if self.is_muted() or not self.volume or (self._in_meeting_fn and self._in_meeting_fn()):
            return False
        event = category if category in self.EVENTS else CATEGORY_ALIASES.get(category, category)
        now = time.monotonic()
        night = time.localtime().tm_hour not in range(7, 22)
        if not force:
            if event in self.OPTIONAL or event == "greeting":
                if night or self.focused:
                    return False
                factor = {"quiet": .55, "normal": 1, "chatty": 1.6}[self.frequency]
                if event in self.OPTIONAL and random.random() > self.OPTIONAL[event] * factor:
                    return False
            if now - self._last_play_ts < self._min_gap_sec or self._effect.isPlaying():
                return False
            gap = self.GAPS.get(event, 1.0)
            if now - self._last_event.get(event, -100) < gap:
                return False

        key = "mrrp" if event == "nudge" else event
        paths = [self._voice / (stem + ".wav") for stem in self.EVENTS.get(key, ())]
        available = [path for path in paths if path.is_file()]
        if not available:
            fallback = {"pet": "mrrp", "nap": "purr", "level_up": "trill",
                        "play": "meow_tiny", "pickup": "meow_tiny", "greeting": "meow_soft"}
            variants = SOUND_SPECS.get(fallback.get(key, key), ())
            available = [self._sounds_dir / name for name, _ in variants if (self._sounds_dir / name).is_file()]
        if not available:
            return False
        fresh = [path for path in available if path != self._previous]
        choices = [path for path in fresh if path != self._last_variant.get(event)]
        path = random.choice(choices or fresh or available)
        self._gain = .45 if event in ("chew", "lap") else 1.
        if night and not force:
            self._gain *= .55
        if force:
            self.stop()
        self._effect.setVolume(self._gain * self.volume / 100)
        self._effect.setSource(QUrl.fromLocalFile(str(path.resolve())))
        self._effect.play()
        self._previous = self._last_variant[event] = path
        self._last_event[event] = self._last_play_ts = now
        return True

    def stop(self) -> None:
        self._effect.stop()
