"""Themes, exact RGBA palettes, theme blending, and size presets for GingerKitten."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Tuple

from PyQt6.QtGui import QColor

RGBA = Tuple[int, int, int, int]

SIZE_PRESETS: dict[str, int] = {
    "small": 96,
    "medium": 128,
    "large": 165,
}


def canvas_size_for_preset(size_name: str) -> tuple[int, int]:
    """Return (canvas_w, canvas_h) = (int(char_px * 1.95), int(char_px * 1.62)) -> 249x207 at medium."""
    char_px = SIZE_PRESETS.get(size_name, SIZE_PRESETS["medium"])
    return int(char_px * 1.95), int(char_px * 1.62)


def to_qcolor(col: RGBA | tuple[int, int, int]) -> QColor:
    """Convert an RGB/RGBA tuple to QColor."""
    if len(col) == 3:
        return QColor(col[0], col[1], col[2], 255)
    return QColor(col[0], col[1], col[2], col[3])


def _lerp_int(a: int, b: int, t: float) -> int:
    return max(0, min(255, int(round(a + (b - a) * t))))


def _lerp_rgba(c1: RGBA, c2: RGBA, t: float) -> RGBA:
    return (
        _lerp_int(c1[0], c2[0], t),
        _lerp_int(c1[1], c2[1], t),
        _lerp_int(c1[2], c2[2], t),
        _lerp_int(c1[3], c2[3], t),
    )


@dataclass(frozen=True)
class KittenTheme:
    """Color palette and aura parameters for the chibi kitten."""

    fur_light: RGBA
    fur_main: RGBA
    fur_shade: RGBA
    fur_far_leg: RGBA
    white_marking: RGBA
    inner_ear: RGBA
    outline: RGBA
    eye_dark: RGBA
    cheek_blush: RGBA
    aura_inner: RGBA
    aura_outer: RGBA
    sparkle_col: RGBA
    aura_strength: float


THEMES: dict[str, KittenTheme] = {
    "good_focus": KittenTheme(
        fur_light=(253, 184, 99, 255),
        fur_main=(248, 154, 54, 255),
        fur_shade=(226, 118, 30, 255),
        fur_far_leg=(209, 101, 22, 255),
        white_marking=(255, 250, 242, 255),
        inner_ear=(253, 222, 204, 255),
        outline=(74, 29, 9, 255),
        eye_dark=(42, 16, 6, 255),
        cheek_blush=(244, 95, 72, 75),
        aura_inner=(251, 146, 180, 0),
        aura_outer=(253, 224, 110, 0),
        sparkle_col=(244, 246, 255, 235),
        aura_strength=0.0,
    ),
    "very_focused": KittenTheme(
        fur_light=(255, 252, 247, 255),
        fur_main=(253, 238, 222, 255),
        fur_shade=(244, 204, 174, 255),
        fur_far_leg=(228, 176, 142, 255),
        white_marking=(255, 255, 255, 255),
        inner_ear=(253, 164, 186, 255),
        outline=(88, 40, 28, 255),
        eye_dark=(48, 20, 18, 255),
        cheek_blush=(251, 113, 148, 138),
        aura_inner=(196, 181, 253, 255),
        aura_outer=(224, 231, 255, 255),
        sparkle_col=(255, 255, 255, 255),
        aura_strength=1.0,
    ),
    "distracted": KittenTheme(
        fur_light=(254, 190, 178, 255),
        fur_main=(248, 132, 122, 255),
        fur_shade=(224, 92, 88, 255),
        fur_far_leg=(198, 70, 68, 255),
        white_marking=(255, 246, 245, 255),
        inner_ear=(254, 215, 180, 255),
        outline=(78, 26, 28, 255),
        eye_dark=(48, 14, 18, 255),
        cheek_blush=(225, 29, 72, 100),
        aura_inner=(251, 113, 133, 0),
        aura_outer=(251, 191, 36, 0),
        sparkle_col=(244, 246, 255, 200),
        aura_strength=0.0,
    ),
    "idle": KittenTheme(
        fur_light=(226, 182, 138, 255),
        fur_main=(206, 148, 96, 255),
        fur_shade=(178, 118, 68, 255),
        fur_far_leg=(158, 98, 52, 255),
        white_marking=(246, 241, 234, 255),
        inner_ear=(238, 204, 190, 255),
        outline=(64, 34, 20, 250),
        eye_dark=(48, 24, 14, 255),
        cheek_blush=(232, 110, 96, 65),
        aura_inner=(148, 163, 184, 0),
        aura_outer=(148, 163, 184, 0),
        sparkle_col=(226, 232, 240, 180),
        aura_strength=0.0,
    ),
}


def resolve_target_theme(fur_theme_mode: str, focus_tier: str) -> KittenTheme:
    """Resolve the target KittenTheme given fur_theme_mode and focus_tier."""
    if fur_theme_mode == "ginger":
        return THEMES["good_focus"]
    if fur_theme_mode == "sakura":
        return THEMES["very_focused"]
    return THEMES.get(focus_tier, THEMES["good_focus"])


def blend_themes(cur: KittenTheme, target: KittenTheme, t: float) -> KittenTheme:
    """Smoothly cross-fade between two KittenTheme palettes."""
    t_clamped = max(0.0, min(1.0, float(t)))
    if t_clamped <= 0.0:
        return cur
    if t_clamped >= 1.0:
        return target
    return KittenTheme(
        fur_light=_lerp_rgba(cur.fur_light, target.fur_light, t_clamped),
        fur_main=_lerp_rgba(cur.fur_main, target.fur_main, t_clamped),
        fur_shade=_lerp_rgba(cur.fur_shade, target.fur_shade, t_clamped),
        fur_far_leg=_lerp_rgba(cur.fur_far_leg, target.fur_far_leg, t_clamped),
        white_marking=_lerp_rgba(cur.white_marking, target.white_marking, t_clamped),
        inner_ear=_lerp_rgba(cur.inner_ear, target.inner_ear, t_clamped),
        outline=_lerp_rgba(cur.outline, target.outline, t_clamped),
        eye_dark=_lerp_rgba(cur.eye_dark, target.eye_dark, t_clamped),
        cheek_blush=_lerp_rgba(cur.cheek_blush, target.cheek_blush, t_clamped),
        aura_inner=_lerp_rgba(cur.aura_inner, target.aura_inner, t_clamped),
        aura_outer=_lerp_rgba(cur.aura_outer, target.aura_outer, t_clamped),
        sparkle_col=_lerp_rgba(cur.sparkle_col, target.sparkle_col, t_clamped),
        aura_strength=cur.aura_strength + (target.aura_strength - cur.aura_strength) * t_clamped,
    )

AURA_COLORS = {
    "lavender": ((196, 181, 253), (224, 231, 255)),
    "rose": ((251, 147, 183), (255, 218, 238)),
    "pink": ((249, 185, 219), (245, 208, 254)),
    "moonlight": ((147, 197, 253), (207, 250, 254)),
    "mint": ((110, 231, 183), (204, 251, 241)),
    "silver": ((213, 224, 255), (255, 241, 255)),
}


def aura_theme(theme, mode, intensity, pose, mood, focused, playing, celebrating):
    strength = intensity / 100
    color = mode
    if mode == "off" or not intensity:
        return replace(theme, aura_strength=0.)
    if mode == "auto":
        if celebrating:
            color = "silver"
        elif pose == "petted":
            color = "rose"
        elif pose == "sleep":
            color = "moonlight"
            strength *= .55
        elif playing:
            color = "mint"
        elif focused or theme.aura_strength:
            color = "lavender"
        elif mood == "Delighted":
            color = "pink"
        else:
            return replace(theme, aura_strength=0.)
    inner, outer = AURA_COLORS[color]
    return replace(theme, aura_inner=(*inner, 255), aura_outer=(*outer, 255),
                   sparkle_col=(255, 255, 255, 255), aura_strength=strength)
