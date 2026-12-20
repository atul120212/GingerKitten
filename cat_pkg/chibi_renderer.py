"""Thick-outlined cel-shaded vector 'sticker' style chibi kitten renderer."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QImage,
    QColor,
    QFont,
    QFontDatabase,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from .theme import KittenTheme, SIZE_PRESETS, THEMES, canvas_size_for_preset, to_qcolor


@dataclass
class RenderState:
    """All visual inputs consumed by ChibiKawaiiRenderer.render()."""

    pose: str = "sit"
    aura_enabled: bool = True
    aura_period: float = 5.
    mood: str = "Content"
    curious: bool = False
    stride: float | None = None
    facing_left: bool = False
    anim_time: float = 0.0
    squash_x: float = 1.0
    squash_y: float = 1.0
    theme: KittenTheme = field(default_factory=lambda: THEMES["good_focus"])
    accessory: str = "none"
    is_blinking: bool = False
    is_vocalizing: bool = False
    is_hovered: bool = False
    hover_amount: float = 0.0
    is_typing: bool = False
    is_music: bool = False
    in_bed: bool = False
    treat_kind: str = ""  # "fish" | "milk" | "cookie"
    toy_kind: str = ""  # "laser" | "feather" | "yarn"
    toy_local_x: float = 0.0
    toy_local_y: float = 0.0
    yarn_angle: float = 0.0
    gaze_x: float = 0.0
    gaze_y: float = 0.0
    bubble_text: str = ""
    bubble_alpha: float = 0.0
    level_up_timer: float = 0.0
    heart_burst_timer: float = 0.0
    hover_pill_text: str = ""
    xp_progress: float = 0.0
    ground_offset_y: float = 0.0
    top_safe_y: float = 0.0


class ChibiKawaiiRenderer:
    """Pure-QPainter cel-shaded sticker-style chibi kitten renderer."""

    def __init__(self, size_name: str = "medium") -> None:
        self._size_name = size_name if size_name in SIZE_PRESETS else "medium"
        self.char_px: int = SIZE_PRESETS[self._size_name]
        self.u: float = self.char_px / 128.0
        self.canvas_w, self.canvas_h = canvas_size_for_preset(self._size_name)

        self._cached_u: float = -1.0
        self._bubble_font: QFont | None = None
        self._pill_font: QFont | None = None
        self._zzz_font: QFont | None = None
        self._head_cache: dict[tuple[float, int, int, int], tuple[QPainterPath, QPainterPath, QPainterPath, QPainterPath]] = {}
        self._sit_cache: dict[float, tuple[QPainterPath, QPainterPath, QPainterPath, QPainterPath, QPainterPath]] = {}
        self._star_path: QPainterPath | None = None
        self._heart_path: QPainterPath | None = None
        self._ensure_cached_assets()

    def set_size(self, size_name: str) -> tuple[int, int]:
        if size_name not in SIZE_PRESETS:
            size_name = "medium"
        self._size_name = size_name
        self.char_px = SIZE_PRESETS[size_name]
        self.u = self.char_px / 128.0
        self.canvas_w, self.canvas_h = canvas_size_for_preset(size_name)
        self._ensure_cached_assets()
        return self.canvas_w, self.canvas_h

    def get_canvas_size(self) -> tuple[int, int]:
        return self.canvas_w, self.canvas_h

    def _ensure_cached_assets(self) -> None:
        if self._cached_u == self.u:
            return
        self._cached_u = self.u
        u = self.u

        if not QFontDatabase.families():
            for font_path in (
                r"C:\Windows\Fonts\segoeui.ttf",
                r"C:\Windows\Fonts\segoeuib.ttf",
                r"C:\Windows\Fonts\arial.ttf",
            ):
                try:
                    QFontDatabase.addApplicationFont(font_path)
                except Exception:
                    pass

        self._bubble_font = QFont("Segoe UI", max(7, int(round(9.0 * u))), QFont.Weight.DemiBold)
        self._pill_font = QFont("Segoe UI", max(7, int(round(8.5 * u))), QFont.Weight.DemiBold)
        self._zzz_font = QFont("Segoe UI", max(8, int(round(11.0 * u))), QFont.Weight.Bold)

        star = QPainterPath()
        star.moveTo(0, -1.0)
        star.quadTo(0.18, -0.18, 1.0, 0.0)
        star.quadTo(0.18, 0.18, 0.0, 1.0)
        star.quadTo(-0.18, 0.18, -1.0, 0.0)
        star.quadTo(-0.18, -0.18, 0.0, -1.0)
        self._star_path = star

        heart = QPainterPath()
        heart.moveTo(0, 0.35)
        heart.cubicTo(-0.85, -0.25, -0.55, -0.95, 0.0, -0.35)
        heart.cubicTo(0.55, -0.95, 0.85, -0.25, 0.0, 0.35)
        self._heart_path = heart

    # ------------------------------------------------------------------
    # Main Render Entry
    # ------------------------------------------------------------------
    def render(self, painter: QPainter, state: RenderState) -> None:
        self._ensure_cached_assets()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        u = self.u
        cx = self.canvas_w * 0.5
        ground_y = self.canvas_h - 7.5 * u + state.ground_offset_y
        theme = state.theme
        t = state.anim_time
        pose = state.pose

        outline_col = to_qcolor(theme.outline)
        pen_main = QPen(outline_col, 2.45 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        pen_small = QPen(outline_col, 2.1 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        pen_smile = QPen(outline_col, 1.9 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        pen_arc = QPen(outline_col, 2.3 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

        # 2. Ground Shadow (when not on the bed)
        on_bed = state.in_bed or pose == "sleep"
        if not on_bed and pose != "dangle":
            self._draw_ground_shadow(painter, cx, ground_y, u, state)

        # 3. Cozy Rose-Terracotta Bolster Bed (behind sleeping/lounging cat)
        if on_bed:
            self._draw_bolster_bed(painter, cx, ground_y, u, outline_col)

        glow = state.aura_enabled and theme.aura_strength > .005
        args = (state, cx, ground_y, on_bed, pen_main, pen_small, pen_smile, pen_arc)
        if glow:
            ratio = painter.device().devicePixelRatioF()
            layer = QImage(math.ceil(self.canvas_w * ratio), math.ceil(self.canvas_h * ratio),
                           QImage.Format.Format_ARGB32_Premultiplied)
            layer.setDevicePixelRatio(ratio)
            layer.fill(0)
            with QPainter(layer) as rig:
                rig.setRenderHints(painter.renderHints())
                head = self._paint_cat(rig, *args)
            self._draw_aura(painter, layer, state, head)
            painter.drawImage(0, 0, layer)
        else:
            self._paint_cat(painter, *args)

        # 5. Toys (yarn ball, laser dot, feather wand)
        if state.toy_kind == "yarn":
            self._draw_yarn_ball(painter, cx, ground_y, u, state, pen_main, pen_small)
        elif state.toy_kind == "laser":
            self._draw_laser_dot(painter, cx + state.toy_local_x, ground_y - 16.0 * u + state.toy_local_y, u, t)
        elif state.toy_kind == "feather":
            self._draw_feather_wand(painter, cx + state.toy_local_x, ground_y - 22.0 * u + state.toy_local_y, u, t, pen_main)

        # 6. Floating Particles (Zzz, music notes, hearts, celebrate sparkles)
        if pose == "sleep":
            self._draw_zzz(painter, cx + 24.0 * u, ground_y - 46.0 * u, u, t, outline_col)
        if state.is_music:
            self._draw_music_notes(painter, cx, ground_y - 78.0 * u, u, t)
        if pose == "petted" or state.heart_burst_timer > 0.0:
            self._draw_floating_hearts(painter, cx, ground_y - 74.0 * u, u, t, theme)
        if state.aura_enabled and (pose == "celebrate" or state.level_up_timer > 0.0):
            self._draw_sparkles(painter, cx, ground_y - 48.0 * u, u, t, theme, count=6, radius=42.0 * u)

        # 7. Speech Bubble & Hover Pill (never mirrored, respect top_safe_y on high windows)
        safe_top = max(0.0, state.top_safe_y)
        if state.bubble_text and state.bubble_alpha > 0.02:
            self._draw_speech_bubble(painter, cx, safe_top + 8.0 * u, u, state.bubble_text, state.bubble_alpha, outline_col)
        if state.is_hovered and state.hover_pill_text:
            self._draw_hover_pill(painter, cx, safe_top + 6.0 * u, u, state.hover_pill_text, state.xp_progress, outline_col)

    # ------------------------------------------------------------------
    # Ground Shadow & Focus Aura
    # ------------------------------------------------------------------
    def _draw_ground_shadow(self, painter: QPainter, cx: float, ground_y: float, u: float, state: RenderState) -> None:
        airborne = state.pose == "jump"
        if state.pose in ("sit", "eat", "drink", "petted", "coding", "celebrate", "nudge"):
            rx = 34.0 * u * state.squash_x
        else:
            rx = 46.0 * u * state.squash_x
        if airborne:
            rx *= 0.68
        ry = 5.5 * u
        center = QPointF(cx + 2.0 * u, ground_y + 1.0 * u)
        grad = QRadialGradient(center, rx)
        c_mid = QColor(40, 25, 15, 38 if airborne else 72)
        c_75 = QColor(40, 25, 15, 14 if airborne else 26)
        c_edge = QColor(40, 25, 15, 0)
        grad.setColorAt(0.0, c_mid)
        grad.setColorAt(0.75, c_75)
        grad.setColorAt(1.0, c_edge)
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(center, rx, ry)
        painter.restore()

    def _paint_cat(self, painter, state, cx, ground_y, on_bed, pen_main, pen_small, pen_smile, pen_arc):
        u, t, theme, pose = self.u, state.anim_time, state.theme, state.pose
        # 4. Cat Rig (drawn facing LEFT at (cx, ground_y), mirrored via scale(-1, 1) to face right)
        if pose == "sleep":
            b = 0.027 * math.sin(1.65 * t) + 0.005 * math.sin(3.3 * t)
        else:
            b = 0.014 * math.sin(2.6 * t + 0.2 * math.sin(t * 0.6))
        sx = state.squash_x * (1.0 - 0.4 * b)
        sy = state.squash_y * (1.0 + b)
        if pose == "petted":
            sx *= 1.12
            sy *= 0.89

        painter.save()
        pose_lift = -4.5 * u if on_bed else (-8.0 * u if pose == "dangle" else 0.0)
        painter.translate(cx, ground_y + pose_lift)
        if not state.facing_left:
            painter.scale(-1.0, 1.0)
        painter.scale(sx, sy)

        if pose == "sleep":
            head_pos = self._draw_sleep_pose(painter, u, t, theme, pen_main, pen_small, pen_smile, pen_arc, state)
        elif pose in ("walk", "run", "jump", "play", "stretch", "dangle", "chase"):
            head_pos = self._draw_four_legged_pose(painter, u, t, pose, theme, pen_main, pen_small, pen_smile, pen_arc, state)
        else:
            head_pos = self._draw_sitting_pose(painter, u, t, pose, theme, pen_main, pen_small, pen_smile, pen_arc, state)

        # Dish placed at (-26u, 1.5u) in front of the left-facing cat
        if state.treat_kind in ("fish", "milk", "cookie") and pose in ("eat", "drink"):
            self._draw_food_dish(painter, -26.0 * u, 1.5 * u, u, state.treat_kind, pen_main, pen_small, t)

        painter.restore()
        return (cx + head_pos[0] * sx * (1 if state.facing_left else -1),
                ground_y + pose_lift + head_pos[1] * sy)

    def _draw_aura(self, painter, layer, state, head):
        # Filter the actual pose at low resolution, then interpolate its alpha back to canvas size.
        smooth = Qt.TransformationMode.SmoothTransformation
        mask = layer.scaled(32, 27, Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
        # Successive interpolation softens sharp corners around ears and paws.
        for width, height in ((49, 41), (21, 18), (37, 31), (18, 15), (48, 40)):
            mask = mask.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
        mask.setDevicePixelRatio(1)
        gradient = QLinearGradient(0., 24., 0., 40.)
        gradient.setColorAt(0, to_qcolor(state.theme.aura_inner))
        gradient.setColorAt(1, to_qcolor(state.theme.aura_outer))
        with QPainter(mask) as tint:
            tint.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            tint.fillRect(mask.rect(), gradient)
        phase = math.tau * state.anim_time / state.aura_period
        strength = state.theme.aura_strength
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(strength * (.66 + .08 * math.sin(phase)))
        painter.drawImage(QRectF(0, -3*self.u, self.canvas_w, self.canvas_h), mask)
        if state.pose != "sleep" and not state.level_up_timer:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("white"))
            for side in (-1, 1):
                flash = (.5 + .5 * math.cos(phase + side * 1.35)) ** 2
                painter.setOpacity(min(1., strength * 1.8) * flash)
                painter.save()
                painter.translate(head[0] + side * 29 * self.u,
                                  head[1] - (19 + side * 7 + 2 * flash) * self.u)
                scale = (1.6 + 2 * flash) * self.u
                painter.scale(scale, scale)
                painter.drawPath(self._star_path)
                painter.restore()
        painter.restore()

    # ------------------------------------------------------------------
    # Section 3: The Head (3/4 view, wide and cute, cached united paths)
    # ------------------------------------------------------------------
    def _get_head_paths(self, u: float, perk_q: int, chew_q: int, flick: int = 0) -> tuple[QPainterPath, QPainterPath, QPainterPath, QPainterPath]:
        key = (u, perk_q, chew_q, flick)
        cached = self._head_cache.get(key)
        if cached is not None:
            return cached

        perk = (perk_q / 20.0) * 2.2 * u
        left_perk = perk + max(0, flick) * 0.7 * u
        right_perk = perk + max(0, -flick) * 0.7 * u
        chew = chew_q / 10.0
        hw = (44.0 + 4.5 * chew) * u
        hh = 35.0 * u

        head_rect = QPainterPath()
        head_rect.addRoundedRect(QRectF(-hw * 0.5, -hh * 0.48, hw, hh), 16.5 * u, 15.5 * u)

        l_ear = QPainterPath()
        l_ear.moveTo(-20.5 * u, -6.0 * u)
        l_ear.quadTo(-23.0 * u, -27.5 * u - left_perk, -18.0 * u, -28.5 * u - left_perk)
        l_ear.quadTo(-10.0 * u, -24.0 * u, -6.5 * u, -14.0 * u)
        l_ear.closeSubpath()

        r_ear = QPainterPath()
        r_ear.moveTo(4.0 * u, -14.0 * u)
        r_ear.quadTo(11.5 * u, -25.0 * u, 18.5 * u, -29.0 * u - right_perk)
        r_ear.quadTo(23.5 * u, -27.5 * u - right_perk, 20.5 * u, -5.0 * u)
        r_ear.closeSubpath()

        united_head = head_rect.united(l_ear).united(r_ear)

        # Inner ear triangles
        inner_ears = QPainterPath()
        inner_ears.moveTo(-17.8 * u, -11.5 * u)
        inner_ears.lineTo(-17.6 * u, -24.0 * u - left_perk * 0.8)
        inner_ears.lineTo(-9.8 * u, -15.0 * u)
        inner_ears.closeSubpath()
        inner_ears.moveTo(8.5 * u, -15.0 * u)
        inner_ears.lineTo(17.8 * u, -24.5 * u - right_perk * 0.8)
        inner_ears.lineTo(17.8 * u, -11.0 * u)
        inner_ears.closeSubpath()

        # White muzzle = union of 3 ellipses centered around face_cx = -1.5u (facing left)
        face_cx = -1.5 * u
        e1 = QPainterPath()
        e1.addEllipse(QPointF(face_cx - 3.8 * u, 8.2 * u), 6.2 * u, 5.2 * u)
        e2 = QPainterPath()
        e2.addEllipse(QPointF(face_cx + 3.8 * u, 8.2 * u), 6.2 * u, 5.2 * u)
        e3 = QPainterPath()
        e3.addEllipse(QPointF(face_cx, 11.5 * u), 8.5 * u, 5.8 * u)
        muzzle = e1.united(e2).united(e3)

        # Extra eating cheek puffs path
        puffs = QPainterPath()
        puffs.addEllipse(QPointF(-15.5 * u, 7.5 * u), 6.0 * u, 4.8 * u)
        puffs.addEllipse(QPointF(13.5 * u, 7.5 * u), 6.0 * u, 4.8 * u)

        res = (united_head, inner_ears, muzzle, puffs)
        self._head_cache[key] = res
        return res

    def _draw_head(
        self,
        painter: QPainter,
        hx: float,
        hy: float,
        tilt_deg: float,
        u: float,
        theme: KittenTheme,
        pen_main: QPen,
        pen_small: QPen,
        pen_smile: QPen,
        pen_arc: QPen,
        state: RenderState,
        eyes_override: str | None = None,
    ) -> None:
        t = state.anim_time
        hover_amt = 1.0 if state.is_hovered else max(0.0, min(1.0, state.hover_amount))
        perk_q = int(round(hover_amt * 20))
        chew = max(0.0, math.sin(t * 14.0)) if state.pose == "eat" else 0.0
        chew_q = int(round(chew * 10))

        united_head, inner_ears, muzzle, puffs = self._get_head_paths(
            u, perk_q, chew_q,
            round(3 * (max(0, math.cos(1.13*t))**40 - max(0, math.sin(0.81*t))**50))
            if state.pose != "sleep" else 0,
        )
        face_cx = -1.5 * u
        hw = (44.0 + 4.5 * (chew_q / 10.0)) * u

        painter.save()
        painter.translate(hx, hy)
        painter.rotate(tilt_deg)

        # Clipped fill inside united head + ears
        painter.save()
        painter.setClipPath(united_head)
        grad = QRadialGradient(QPointF(-3.0 * u, -8.0 * u), 0.68 * hw)
        grad.setColorAt(0.0, to_qcolor(theme.fur_light))
        grad.setColorAt(0.62, to_qcolor(theme.fur_main))
        grad.setColorAt(1.0, to_qcolor(theme.fur_shade))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(united_head)

        # Inner ears
        painter.setBrush(to_qcolor(theme.inner_ear))
        painter.drawPath(inner_ears)

        # Three forehead tabby stripes (fur_shade at 65% alpha, width 2u, round caps)
        stripe_col = to_qcolor(theme.fur_shade)
        stripe_col.setAlpha(int(255 * 0.65))
        painter.setPen(QPen(stripe_col, 2.0 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(-1.5 * u, -15.5 * u), QPointF(-1.5 * u, -10.5 * u))
        painter.drawLine(QPointF(-5.5 * u, -14.5 * u), QPointF(-4.5 * u, -11.0 * u))
        painter.drawLine(QPointF(2.5 * u, -14.5 * u), QPointF(1.5 * u, -11.0 * u))

        # White muzzle
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(to_qcolor(theme.white_marking))
        painter.drawPath(muzzle)

        # Eating cheek puffs
        if chew_q > 1:
            painter.setBrush(to_qcolor(theme.fur_light))
            painter.drawPath(puffs)

        # Cheek blush ellipses (stronger when hovering, petting, eating)
        blush = to_qcolor(theme.cheek_blush)
        if state.is_hovered or state.pose in ("petted", "eat", "celebrate"):
            blush.setAlpha(min(220, int(blush.alpha() * 1.45) + 30))
        painter.setBrush(blush)
        painter.drawEllipse(QPointF(face_cx - 12.5 * u, 7.2 * u), 5.2 * u, 3.4 * u)
        painter.drawEllipse(QPointF(face_cx + 12.5 * u, 7.2 * u), 5.2 * u, 3.4 * u)
        painter.restore()

        # Whole united head thick outline
        painter.setPen(pen_main)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(united_head)

        # Whiskers (3 per side, 2.1u)
        painter.setPen(pen_small)
        painter.drawLine(QPointF(-19.5 * u, 4.5 * u), QPointF(-25.5 * u, 3.2 * u))
        painter.drawLine(QPointF(-19.8 * u, 7.8 * u), QPointF(-26.2 * u, 7.8 * u))
        painter.drawLine(QPointF(-19.0 * u, 11.0 * u), QPointF(-24.8 * u, 12.4 * u))
        painter.drawLine(QPointF(18.5 * u, 4.8 * u), QPointF(24.2 * u, 3.6 * u))
        painter.drawLine(QPointF(18.0 * u, 8.8 * u), QPointF(24.8 * u, 8.2 * u))
        painter.drawLine(QPointF(18.0 * u, 11.2 * u), QPointF(23.5 * u, 12.6 * u))

        # Eyes
        eye_mode = eyes_override
        if eye_mode is None:
            if state.pose in ("petted", "celebrate", "eat", "drink"):
                eye_mode = "squint"
            elif state.pose == "sleep" or state.is_blinking:
                eye_mode = "blink"
            else:
                eye_mode = "normal"

        gx = max(-1.3, min(1.3, state.gaze_x * 1.3)) * u
        gy = max(-1.0, min(1.0, state.gaze_y * 1.0)) * u
        eye_specs = ((face_cx - 8.2 * u, 2.2 * u, 4.3 * u), (face_cx + 8.2 * u, 2.2 * u, 4.5 * u))

        if eye_mode == "squint":
            painter.setPen(pen_arc)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for ex, ey, er in eye_specs:
                arc = QPainterPath()
                arc.moveTo(ex - er, ey + 1.2 * u)
                arc.quadTo(ex, ey - 4.2 * u, ex + er, ey + 1.2 * u)
                painter.drawPath(arc)
        elif eye_mode == "blink":
            painter.setPen(pen_arc)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for ex, ey, er in eye_specs:
                arc = QPainterPath()
                arc.moveTo(ex - er, ey + 0.5 * u)
                arc.quadTo(ex, ey + 3.0 * u, ex + er, ey + 0.5 * u)
                painter.drawPath(arc)
        else:
            for ex, ey, er in eye_specs:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(to_qcolor(theme.eye_dark))
                painter.drawEllipse(QPointF(ex + gx * 0.4, ey + gy * 0.4), er, er)
                painter.setBrush(QColor(255, 255, 255, 252))
                painter.drawEllipse(QPointF(ex - 1.4 * u + gx * 0.7, ey - 1.4 * u + gy * 0.7), 1.65 * u, 1.65 * u)

        # Nose (inverted triangle in outline color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(to_qcolor(theme.outline))
        nose = QPainterPath()
        nose.moveTo(face_cx - 2.1 * u, 5.2 * u)
        nose.lineTo(face_cx + 2.1 * u, 5.2 * u)
        nose.lineTo(face_cx, 7.7 * u)
        nose.closeSubpath()
        painter.drawPath(nose)

        # Mouth
        sy = 7.5 * u
        if state.pose == "drink":
            lap = 0.5 + 0.5 * math.sin(t * 11.0)
            t_len = (3.5 + 8.0 * lap) * u
            painter.setPen(QPen(to_qcolor(theme.outline), 1.5 * u))
            painter.setBrush(QColor(251, 113, 148))
            tongue = QPainterPath()
            tongue.moveTo(face_cx - 2.4 * u, sy + 1.0 * u)
            tongue.lineTo(face_cx + 2.4 * u, sy + 1.0 * u)
            tongue.cubicTo(
                face_cx + 2.6 * u, sy + 1.0 * u + t_len,
                face_cx - 2.6 * u, sy + 1.0 * u + t_len,
                face_cx - 2.4 * u, sy + 1.0 * u,
            )
            painter.drawPath(tongue)
            painter.setPen(QPen(QColor(225, 29, 72, 165), 1.2 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(face_cx, sy + 2.0 * u), QPointF(face_cx, sy + t_len * 0.72))
        elif state.is_vocalizing or (state.pose == "eat" and math.sin(t * 14.0) > 0.0):
            mouth_open = (2.6 + 1.4 * abs(math.sin(t * 16.0))) * u
            painter.setPen(QPen(to_qcolor(theme.outline), 1.5 * u))
            painter.setBrush(QColor(244, 114, 140, 240))
            painter.drawEllipse(QPointF(face_cx, sy + 2.6 * u), 2.8 * u, mouth_open)
        else:
            painter.setPen(pen_smile)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            mouth = QPainterPath()
            mouth.moveTo(face_cx - 5.0 * u, sy + 1.0 * u)
            mouth.quadTo(face_cx - 2.5 * u, sy + 4.2 * u, face_cx, sy + 0.8 * u)
            mouth.quadTo(face_cx + 2.5 * u, sy + 4.2 * u, face_cx + 5.0 * u, sy + 1.0 * u)
            painter.drawPath(mouth)

        # Head-anchored hats (shades, sprout, party, wizard, crown)
        self._draw_head_hat(painter, u, state.accessory, pen_main, pen_small, perk_q / 20.0 * 2.2 * u)
        painter.restore()

    # ------------------------------------------------------------------
    # Shared S-Curved White-Tipped Tail
    # ------------------------------------------------------------------
    def _draw_s_tail(
        self,
        painter: QPainter,
        base_x: float,
        base_y: float,
        u: float,
        swish_deg: float,
        theme: KittenTheme,
        pen_main: QPen,
        scale_len: float = 1.0,
    ) -> None:
        painter.save()
        painter.translate(base_x, base_y)
        painter.rotate(swish_deg)
        s = u * scale_len
        tail = QPainterPath()
        tail.moveTo(0, 0)
        tail.cubicTo(14.0 * s, -3.0 * s, 22.0 * s, -22.0 * s, 14.0 * s, -34.0 * s)
        tail.cubicTo(9.0 * s, -41.0 * s, 1.0 * s, -36.0 * s, 6.0 * s, -28.0 * s)
        tail.cubicTo(13.0 * s, -18.0 * s, 6.0 * s, -7.0 * s, -2.0 * s, -5.0 * s)
        tail.closeSubpath()

        painter.setPen(pen_main)
        painter.setBrush(to_qcolor(theme.fur_main))
        painter.drawPath(tail)

        painter.save()
        painter.setClipPath(tail)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(to_qcolor(theme.white_marking))
        painter.drawEllipse(QPointF(11.0 * s, -34.0 * s), 8.5 * s, 8.5 * s)
        painter.restore()

        painter.setPen(pen_main)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(tail)
        painter.restore()

    # ------------------------------------------------------------------
    # Section 4: Sitting Pose (default idle, coding, eat, drink, petted, celebrate, nudge)
    # ------------------------------------------------------------------
    def _get_sitting_paths(self, u: float) -> tuple[QPainterPath, QPainterPath, QPainterPath, QPainterPath, QPainterPath]:
        cached = self._sit_cache.get(u)
        if cached is not None:
            return cached

        # Smooth sitting pear torso united cleanly with far front leg, near front leg, and tucked hind foot
        torso = QPainterPath()
        torso.moveTo(-13.5 * u, -18.0 * u)
        torso.cubicTo(-13.0 * u, -33.0 * u, -6.0 * u, -38.0 * u, 2.0 * u, -37.5 * u)
        torso.cubicTo(13.0 * u, -37.0 * u, 21.0 * u, -23.0 * u, 20.0 * u, -7.0 * u)
        torso.cubicTo(19.5 * u, -1.5 * u, 14.5 * u, 0.5 * u, 6.0 * u, 0.5 * u)
        torso.lineTo(-10.0 * u, 0.5 * u)
        torso.cubicTo(-14.5 * u, 0.5 * u, -14.5 * u, -8.0 * u, -13.5 * u, -18.0 * u)
        torso.closeSubpath()

        # Far front leg tucked gently along the front-left chest line
        far_leg = QPainterPath()
        far_leg.moveTo(-14.0 * u, -22.0 * u)
        far_leg.quadTo(-16.5 * u, -10.0 * u, -15.5 * u, -2.5 * u)
        far_leg.cubicTo(-15.5 * u, 0.8 * u, -8.5 * u, 0.8 * u, -8.0 * u, -2.5 * u)
        far_leg.lineTo(-8.0 * u, -16.0 * u)
        far_leg.closeSubpath()

        # Near front leg blending smoothly down from the shoulder
        near_leg = QPainterPath()
        near_leg.moveTo(-3.5 * u, -21.0 * u)
        near_leg.quadTo(-4.2 * u, -10.0 * u, -4.0 * u, -2.0 * u)
        near_leg.cubicTo(-4.0 * u, 1.2 * u, 3.8 * u, 1.2 * u, 4.0 * u, -2.0 * u)
        near_leg.quadTo(4.5 * u, -11.0 * u, 4.0 * u, -21.0 * u)
        near_leg.closeSubpath()

        # Tucked hind paw peeking smoothly forward beside the rear haunch
        hind_paw = QPainterPath()
        hind_paw.addRoundedRect(QRectF(5.5 * u, -5.0 * u, 10.5 * u, 5.6 * u), 2.8 * u, 2.8 * u)

        body = torso.united(far_leg).united(near_leg).united(hind_paw)

        shade_band = QPainterPath()
        shade_band.addEllipse(QPointF(16.5 * u, -13.0 * u), 12.0 * u, 17.0 * u)

        chest_bib = QPainterPath()
        chest_bib.moveTo(-10.5 * u, -33.0 * u)
        chest_bib.cubicTo(-12.5 * u, -22.0 * u, -10.0 * u, -13.0 * u, -4.5 * u, -13.0 * u)
        chest_bib.cubicTo(1.0 * u, -13.0 * u, 3.5 * u, -21.0 * u, 1.0 * u, -33.0 * u)
        chest_bib.closeSubpath()

        res = (body, shade_band, chest_bib, far_leg, near_leg)
        self._sit_cache[u] = res
        return res

    def _draw_sitting_pose(
        self,
        painter: QPainter,
        u: float,
        t: float,
        pose: str,
        theme: KittenTheme,
        pen_main: QPen,
        pen_small: QPen,
        pen_smile: QPen,
        pen_arc: QPen,
        state: RenderState,
    ) -> tuple[float, float]:
        body, shade_band, chest_bib, _far_leg, _near_leg = self._get_sitting_paths(u)

        # S-curved upright tail curling behind the back
        swish_speed = 2.5
        swish_amp = {"Delighted": 10, "Drowsy": 2, "Playful": 8}.get(state.mood, 5.5)
        self._draw_s_tail(painter, 16.5 * u, -7.0 * u, u, math.sin(t * swish_speed) * swish_amp + 5 * state.hover_amount * math.sin(t * 6.2), theme, pen_main)

        # 1. Unified sitting silhouette (torso + legs + tucked hind paw)
        painter.save()
        painter.setClipPath(body)
        grad = QLinearGradient(QPointF(0, -38.0 * u), QPointF(0, 0))
        grad.setColorAt(0.0, to_qcolor(theme.fur_light))
        grad.setColorAt(0.40, to_qcolor(theme.fur_main))
        grad.setColorAt(1.0, to_qcolor(theme.fur_main))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(body)

        # Subtle far-leg shading on left edge
        painter.setBrush(to_qcolor(theme.fur_far_leg))
        painter.drawRect(QRectF(-17.0 * u, -24.0 * u, 7.5 * u, 26.0 * u))

        # Back haunch shade band
        painter.setBrush(to_qcolor(theme.fur_shade))
        painter.drawPath(shade_band)

        # Flank tabby stripes
        stripe_col = to_qcolor(theme.fur_shade)
        stripe_col.setAlpha(185)
        painter.setPen(QPen(stripe_col, 2.1 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(10.0 * u, -24.0 * u), QPointF(16.5 * u, -26.0 * u))
        painter.drawLine(QPointF(11.0 * u, -18.5 * u), QPointF(18.0 * u, -20.5 * u))

        # Fluffy white chest bib
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(to_qcolor(theme.white_marking))
        painter.drawPath(chest_bib)

        # White paw socks neatly aligned at the bottom (far leg, near leg, hind paw)
        painter.drawEllipse(QPointF(-11.8 * u, -2.0 * u), 4.5 * u, 3.2 * u)
        painter.drawEllipse(QPointF(0.0 * u, -2.0 * u), 4.6 * u, 3.3 * u)
        painter.drawEllipse(QPointF(10.5 * u, -2.0 * u), 5.2 * u, 3.2 * u)
        painter.restore()

        # Thick outer silhouette outline
        painter.setPen(pen_main)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(body)

        # Clean natural interior contour lines (matching reference photo!)
        painter.setPen(pen_small)
        # Left inner leg seam (separating far paw from chest)
        l_seam = QPainterPath()
        l_seam.moveTo(-8.2 * u, -0.2 * u)
        l_seam.quadTo(-8.6 * u, -8.5 * u, -7.8 * u, -14.5 * u)
        painter.drawPath(l_seam)

        # Near front leg contour (open smoothly at the shoulder, no harsh pill top!)
        n_front = QPainterPath()
        n_front.moveTo(-3.6 * u, -0.2 * u)
        n_front.quadTo(-4.2 * u, -9.0 * u, -3.2 * u, -15.5 * u)
        painter.drawPath(n_front)
        n_back = QPainterPath()
        n_back.moveTo(4.0 * u, -0.2 * u)
        n_back.quadTo(4.5 * u, -7.5 * u, 3.8 * u, -13.0 * u)
        painter.drawPath(n_back)

        # Haunch thigh crease arc + tucked hind paw top line
        haunch_arc = QPainterPath()
        haunch_arc.moveTo(6.8 * u, -11.5 * u)
        haunch_arc.quadTo(14.5 * u, -16.5 * u, 18.0 * u, -7.5 * u)
        painter.drawPath(haunch_arc)
        hind_top = QPainterPath()
        hind_top.moveTo(5.2 * u, -4.5 * u)
        hind_top.quadTo(10.5 * u, -5.8 * u, 15.0 * u, -2.5 * u)
        painter.drawPath(hind_top)

        # Optional animated raised paw overlay for coding / celebrate / nudge
        if pose in ("coding", "celebrate", "nudge"):
            if pose == "coding":
                spd = 20.0 if state.is_typing else 10.0
                tap = max(0.0, math.sin(t * spd)) * 4.5 * u
                paw_pos = (-9.5 * u, -4.5 * u - tap)
                rot_deg = 25.0
            elif pose == "celebrate":
                paw_pos = (-13.0 * u, -17.0 * u - abs(math.sin(t * 8.0)) * 3.0 * u)
                rot_deg = 122.0 + 12.0 * math.sin(t * 9.0)
            else:  # nudge
                paw_pos = (-11.5 * u, -12.0 * u)
                rot_deg = 98.0 + 8.0 * math.sin(t * 6.0)

            painter.save()
            painter.translate(paw_pos[0], paw_pos[1])
            painter.rotate(rot_deg)
            paw = QPainterPath()
            paw.addRoundedRect(QRectF(-3.4 * u, -5.5 * u, 6.8 * u, 11.0 * u), 3.4 * u, 3.4 * u)
            painter.setPen(pen_main)
            painter.setBrush(to_qcolor(theme.fur_main))
            painter.drawPath(paw)
            painter.save()
            painter.setClipPath(paw)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(to_qcolor(theme.white_marking))
            painter.drawEllipse(QPointF(0, 3.2 * u), 4.0 * u, 3.4 * u)
            painter.restore()
            painter.setPen(pen_main)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(paw)
            painter.restore()

        # Head nestled cleanly on torso
        head_x = -2.5 * u
        head_y = -44.5 * u
        tilt = (5.0 if state.curious else 2.5) * state.gaze_x * (0.35 + 0.65 * state.hover_amount)
        if state.mood == "Drowsy":
            head_y += (1.5 + math.sin(t * 1.8)) * u
        if pose in ("eat", "drink"):
            head_y += 7.0 * u + math.sin(t * 10.0) * 1.8 * u
            tilt = -8.0
        elif pose == "celebrate":
            head_y -= abs(math.sin(t * 8.0)) * 2.8 * u
            tilt = math.sin(t * 6.0) * 5.0
        elif state.is_music:
            head_y += math.sin(t * 7.5) * 2.0 * u
            tilt = math.sin(t * 3.75) * 5.0
        elif pose == "petted":
            tilt = 4.0 + math.sin(t * 4.0) * 2.5

        self._draw_head(painter, head_x, head_y, tilt, u, theme, pen_main, pen_small, pen_smile, pen_arc, state)
        self._draw_neckwear(painter, head_x + 1.0 * u, head_y + 18.0 * u, u, state.accessory, pen_main, pen_small)
        return (head_x, head_y)

    # ------------------------------------------------------------------
    # Section 5: Four-Legged Pose (walk, run, jump, play, stretch, dangle)
    # ------------------------------------------------------------------
    @staticmethod
    def _make_leg_path(pivot_x: float, pivot_y: float, angle_deg: float, length: float, width: float) -> QPainterPath:
        rad = math.radians(angle_deg)
        dx = math.sin(rad) * length
        dy = math.cos(rad) * length
        nx = math.cos(rad) * (width * 0.5)
        ny = -math.sin(rad) * (width * 0.5)
        p = QPainterPath()
        p.moveTo(pivot_x - nx, pivot_y - ny)
        p.lineTo(pivot_x + nx, pivot_y + ny)
        p.lineTo(pivot_x + dx + nx * 0.9, pivot_y + dy + ny * 0.9)
        p.quadTo(pivot_x + dx, pivot_y + dy + width * 0.55, pivot_x + dx - nx * 0.9, pivot_y + dy - ny * 0.9)
        p.closeSubpath()
        return p

    def _draw_four_legged_pose(
        self,
        painter: QPainter,
        u: float,
        t: float,
        pose: str,
        theme: KittenTheme,
        pen_main: QPen,
        pen_small: QPen,
        pen_smile: QPen,
        pen_arc: QPen,
        state: RenderState,
    ) -> tuple[float, float]:
        is_run = pose in ("run", "chase")
        phase = state.stride if state.stride is not None else t * (13.0 if is_run else 8.0)

        body_bob = 0.0
        pitch = 0.0
        if pose in ("walk", "run", "chase"):
            amp = (11.5 if is_run else 8.5) * u
            body_bob = -abs(math.sin(phase)) * (3.8 if is_run else 2.0) * u
            if is_run:
                pitch = math.sin(phase) * 4.0
            fl_dx = math.sin(phase) * amp
            fr_dx = -math.sin(phase) * amp
            bl_dx = -math.sin(phase) * amp
            br_dx = math.sin(phase) * amp
            fl_lift = max(0.0, math.cos(phase)) * 4.2 * u
            fr_lift = max(0.0, -math.cos(phase)) * 4.2 * u
            bl_lift = max(0.0, -math.cos(phase)) * 4.2 * u
            br_lift = max(0.0, math.cos(phase)) * 4.2 * u
        elif pose == "jump":
            pitch = -8.0 if math.sin(t * 4.0) < 0 else 7.0
            fl_dx = fr_dx = -11.0 * u
            bl_dx = br_dx = 11.0 * u
            fl_lift = fr_lift = bl_lift = br_lift = 3.0 * u
        elif pose == "play":
            pitch = 8.0
            body_bob = -abs(math.sin(t * 7.0)) * 2.5 * u
            fl_dx = -13.0 * u
            fl_lift = 9.0 * u
            fr_dx = -3.0 * u
            fr_lift = 0.0
            bl_dx = br_dx = 0.0
            bl_lift = br_lift = 0.0
        elif pose == "stretch":
            pitch = -9.0
            fl_dx = fr_dx = -13.0 * u
            fl_lift = fr_lift = 0.0
            bl_dx = br_dx = 0.0
            bl_lift = br_lift = 0.0
        else:  # dangle
            limp = math.sin(t * 9.0) * 3.5 * u
            fl_dx, fr_dx = -3.0 * u + limp, 2.0 * u - limp
            bl_dx, br_dx = -2.0 * u - limp, 3.0 * u + limp
            fl_lift = fr_lift = bl_lift = br_lift = -9.0 * u

        sh_x, sh_y = -15.0 * u, -21.0 * u
        hp_x, hp_y = 21.0 * u, -22.0 * u

        def leg_from_offset(px: float, py: float, dx: float, lift: float) -> QPainterPath:
            tx = px + dx
            ty = -lift
            ang = math.degrees(math.atan2(tx - px, max(4.0 * u, ty - py)))
            length = math.hypot(tx - px, ty - py)
            return self._make_leg_path(px, py, ang, max(8.0 * u, length), 8.2 * u)

        far_front = leg_from_offset(sh_x + 2.0 * u, sh_y, fr_dx, fr_lift)
        far_back = leg_from_offset(hp_x - 2.0 * u, hp_y, br_dx, br_lift)
        near_front = leg_from_offset(sh_x, sh_y, fl_dx, fl_lift)
        near_back = leg_from_offset(hp_x, hp_y, bl_dx, bl_lift)

        # Torso closed cubic path (exact Section 5 coordinates)
        torso = QPainterPath()
        torso.moveTo(-25.0 * u, -27.0 * u)
        torso.cubicTo(-22.0 * u, -40.0 * u, 8.0 * u, -41.0 * u, 26.0 * u, -34.0 * u)
        torso.cubicTo(34.0 * u, -29.0 * u, 33.0 * u, -16.0 * u, 23.0 * u, -14.0 * u)
        torso.cubicTo(8.0 * u, -12.0 * u, -10.0 * u, -12.0 * u, -22.0 * u, -16.0 * u)
        torso.cubicTo(-27.0 * u, -19.0 * u, -26.0 * u, -25.0 * u, -25.0 * u, -27.0 * u)
        torso.closeSubpath()

        painter.save()
        painter.translate(0.0, body_bob)
        painter.rotate(pitch)

        # 1. Far-side legs (fur_far_leg + white sock)
        for fleg in (far_back, far_front):
            painter.save()
            painter.setClipPath(fleg)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(to_qcolor(theme.fur_far_leg))
            painter.drawPath(fleg)
            painter.setBrush(to_qcolor(theme.white_marking))
            painter.drawRect(QRectF(-40.0 * u, -6.5 * u, 80.0 * u, 16.0 * u))
            painter.restore()
            painter.setPen(pen_main)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(fleg)

        # 2. Upright S-curved white-tipped tail at (27u, -29u)
        tail_swish = math.sin(t * (10.0 if is_run else 4.0)) * 9.0 + (22.0 if is_run else 0.0)
        self._draw_s_tail(painter, 27.0 * u, -29.0 * u, u, tail_swish, theme, pen_main)

        # 3. Torso UNITED with near front and near hind legs
        united_body = torso.united(near_front).united(near_back)

        painter.save()
        painter.setClipPath(united_body)
        grad = QLinearGradient(QPointF(0, -41.0 * u), QPointF(0, -4.0 * u))
        grad.setColorAt(0.0, to_qcolor(theme.fur_light))
        grad.setColorAt(0.35, to_qcolor(theme.fur_main))
        grad.setColorAt(1.0, to_qcolor(theme.fur_main))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(united_body)

        # Flat belly shade band
        belly_shade = QPainterPath()
        belly_shade.moveTo(-26.0 * u, -20.0 * u)
        belly_shade.quadTo(2.0 * u, -17.0 * u, 29.0 * u, -19.0 * u)
        belly_shade.lineTo(32.0 * u, -10.0 * u)
        belly_shade.lineTo(-28.0 * u, -10.0 * u)
        belly_shade.closeSubpath()
        painter.setBrush(to_qcolor(theme.fur_shade))
        painter.drawPath(belly_shade)

        # Tabby stripes on back & flank
        stripe_col = to_qcolor(theme.fur_shade)
        stripe_col.setAlpha(185)
        painter.setPen(QPen(stripe_col, 2.3 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for sx in (-6.0 * u, 2.0 * u, 10.0 * u):
            painter.drawLine(QPointF(sx, -39.0 * u), QPointF(sx + 1.5 * u, -30.5 * u))

        # White sock on lower part of near legs + chest bib
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(to_qcolor(theme.white_marking))
        painter.drawRect(QRectF(-40.0 * u, -6.5 * u, 80.0 * u, 16.0 * u))
        painter.drawEllipse(QPointF(-20.0 * u, -24.0 * u), 8.5 * u, 9.5 * u)
        painter.restore()

        painter.setPen(pen_main)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(united_body)

        # 4. Head at front with small bob
        hx = -21.0 * u
        hy = -44.0 * u + body_bob * 0.25
        self._draw_head(painter, hx, hy, -pitch * 0.4, u, theme, pen_main, pen_small, pen_smile, pen_arc, state)
        self._draw_neckwear(painter, hx + 3.0 * u, hy + 18.0 * u, u, state.accessory, pen_main, pen_small)
        painter.restore()
        return (hx, hy)

    # ------------------------------------------------------------------
    # Section 6: Sleeping Pose + Rose-Terracotta Bolster Bed
    # ------------------------------------------------------------------
    def _draw_bolster_bed(
        self, painter: QPainter, cx: float, ground_y: float, u: float, outline_col: QColor
    ) -> None:
        painter.save()
        bed_pen = QPen(outline_col, 2.45 * 0.9 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(bed_pen)
        outer = QRectF(cx - 50.0 * u, ground_y - 26.0 * u, 100.0 * u, 28.0 * u)
        grad = QLinearGradient(outer.topLeft(), outer.bottomLeft())
        grad.setColorAt(0.0, QColor(244, 114, 150))
        grad.setColorAt(1.0, QColor(214, 75, 112))
        painter.setBrush(QBrush(grad))
        painter.drawRoundedRect(outer, 12.0 * u, 11.0 * u)

        # Soft cream inner pillow
        painter.setPen(QPen(outline_col, 1.6 * u))
        painter.setBrush(QColor(255, 244, 232))
        inner = QRectF(cx - 37.0 * u, ground_y - 20.5 * u, 74.0 * u, 17.0 * u)
        painter.drawRoundedRect(inner, 9.0 * u, 8.0 * u)
        painter.restore()

    def _draw_sleep_pose(
        self,
        painter: QPainter,
        u: float,
        t: float,
        theme: KittenTheme,
        pen_main: QPen,
        pen_small: QPen,
        pen_smile: QPen,
        pen_arc: QPen,
        state: RenderState,
    ) -> tuple[float, float]:
        # Curled loaf bean body
        loaf = QPainterPath()
        loaf.addRoundedRect(QRectF(-27.0 * u, -30.0 * u, 60.0 * u, 30.0 * u), 15.5 * u, 14.5 * u)

        painter.save()
        painter.setClipPath(loaf)
        grad = QLinearGradient(QPointF(0, -28.0 * u), QPointF(0, 0))
        grad.setColorAt(0.0, to_qcolor(theme.fur_light))
        grad.setColorAt(0.45, to_qcolor(theme.fur_main))
        grad.setColorAt(1.0, to_qcolor(theme.fur_shade))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(loaf)
        stripe_col = to_qcolor(theme.fur_shade)
        stripe_col.setAlpha(185)
        painter.setPen(QPen(stripe_col, 2.3 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for sx in (0.0, 7.0 * u, 14.0 * u):
            painter.drawLine(QPointF(sx, -28.0 * u), QPointF(sx + 2.0 * u, -20.0 * u))
        painter.restore()

        painter.setPen(pen_main)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(loaf)

        # Wrapped tail across front with white tip
        tail = QPainterPath()
        tail.moveTo(26.0 * u, -7.0 * u)
        tail.quadTo(10.0 * u, 4.0 * u, -6.0 * u, -2.0 * u)
        tail.quadTo(-11.0 * u, -5.0 * u, -5.0 * u, -9.0 * u)
        tail.quadTo(10.0 * u, -4.0 * u, 23.0 * u, -13.0 * u)
        tail.closeSubpath()
        painter.save()
        painter.setClipPath(tail)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(to_qcolor(theme.fur_main))
        painter.drawPath(tail)
        painter.setBrush(to_qcolor(theme.white_marking))
        painter.drawEllipse(QPointF(-6.0 * u, -5.0 * u), 5.5 * u, 4.5 * u)
        painter.restore()
        painter.setPen(pen_main)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(tail)

        # Head tucked down with closed eyes
        hx, hy = -15.0 * u, -20.0 * u
        self._draw_head(
            painter, hx, hy, -6.0, u, theme, pen_main, pen_small, pen_smile, pen_arc, state, eyes_override="blink"
        )
        return (hx, hy)

    # ------------------------------------------------------------------
    # Section 8: Hats & Neckwear
    # ------------------------------------------------------------------
    def _draw_head_hat(
        self, painter: QPainter, u: float, accessory: str, pen_main: QPen, pen_small: QPen, perk: float
    ) -> None:
        if accessory not in ("sprout", "party", "shades", "wizard", "crown"):
            return
        painter.save()
        painter.setPen(pen_main)
        if accessory == "sprout":
            stem = QPen(QColor(34, 139, 64), 2.2 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(stem)
            painter.drawLine(QPointF(0, -16.5 * u), QPointF(0, -27.5 * u))
            painter.setPen(pen_main)
            painter.setBrush(QColor(110, 212, 86))
            for sx in (-1.0, 1.0):
                leaf = QPainterPath()
                leaf.moveTo(0, -26.5 * u)
                leaf.quadTo(sx * 10.5 * u, -34.0 * u, sx * 11.0 * u, -25.0 * u)
                leaf.quadTo(sx * 5.0 * u, -21.0 * u, 0, -26.5 * u)
                painter.drawPath(leaf)
        elif accessory == "party":
            # Blue cone hat with polka dots, yellow stripes and pink pom-pom
            cone = QPainterPath()
            cone.moveTo(-10.5 * u, -15.5 * u)
            cone.lineTo(0, -39.5 * u)
            cone.lineTo(10.5 * u, -15.5 * u)
            cone.closeSubpath()
            painter.save()
            painter.setClipPath(cone)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(59, 130, 246))
            painter.drawPath(cone)
            # Yellow stripes
            painter.setPen(QPen(QColor(250, 204, 21), 2.4 * u))
            painter.drawLine(QPointF(-9 * u, -21 * u), QPointF(9 * u, -24 * u))
            painter.drawLine(QPointF(-6 * u, -29 * u), QPointF(6 * u, -31 * u))
            # Polka dots
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 230))
            for dx, dy in ((-4, -18), (3, -19), (0, -26), (-2, -33)):
                painter.drawEllipse(QPointF(dx * u, dy * u), 1.6 * u, 1.6 * u)
            painter.restore()
            painter.setPen(pen_main)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(cone)
            painter.setBrush(QColor(251, 113, 148))
            painter.drawEllipse(QPointF(0, -40.5 * u), 3.8 * u, 3.8 * u)
        elif accessory == "shades":
            face_cx = -1.5 * u
            painter.setBrush(QColor(20, 20, 28, 242))
            painter.drawRoundedRect(QRectF(face_cx - 14.5 * u, -3.0 * u, 12.5 * u, 9.5 * u), 3.5 * u, 3.5 * u)
            painter.drawRoundedRect(QRectF(face_cx + 2.0 * u, -3.0 * u, 12.5 * u, 9.5 * u), 3.5 * u, 3.5 * u)
            painter.drawLine(QPointF(face_cx - 2.0 * u, 0.5 * u), QPointF(face_cx + 2.0 * u, 0.5 * u))
            # Glossy diagonal highlight
            painter.setPen(QPen(QColor(255, 255, 255, 175), 1.6 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(face_cx - 11.5 * u, -1.0 * u), QPointF(face_cx - 7.5 * u, 3.5 * u))
            painter.drawLine(QPointF(face_cx + 5.0 * u, -1.0 * u), QPointF(face_cx + 9.0 * u, 3.5 * u))
        elif accessory == "wizard":
            brim = QPainterPath()
            brim.addEllipse(QPointF(0, -16.5 * u), 19.0 * u, 5.0 * u)
            cone = QPainterPath()
            cone.moveTo(-11.5 * u, -16.5 * u)
            cone.quadTo(-3.0 * u, -38.0 * u, 8.5 * u, -43.5 * u)
            cone.quadTo(11.0 * u, -30.0 * u, 12.5 * u, -16.5 * u)
            cone.closeSubpath()
            painter.setBrush(QColor(79, 70, 229))
            painter.drawPath(cone)
            painter.drawPath(brim)
            if self._star_path is not None:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(253, 224, 71))
                for sx, sy, sc in ((-1.0 * u, -25.0 * u, 2.8 * u), (4.5 * u, -33.0 * u, 2.2 * u)):
                    painter.save()
                    painter.translate(sx, sy)
                    painter.scale(sc, sc)
                    painter.drawPath(self._star_path)
                    painter.restore()
        elif accessory == "crown":
            crown = QPainterPath()
            crown.moveTo(-11.0 * u, -16.0 * u)
            crown.lineTo(-13.0 * u, -30.0 * u)
            crown.lineTo(-5.0 * u, -23.0 * u)
            crown.lineTo(0, -33.5 * u)
            crown.lineTo(5.0 * u, -23.0 * u)
            crown.lineTo(13.0 * u, -30.0 * u)
            crown.lineTo(11.0 * u, -16.0 * u)
            crown.closeSubpath()
            painter.setBrush(QColor(250, 204, 21))
            painter.drawPath(crown)
            painter.setPen(QPen(pen_small.color(), 1.2 * u))
            painter.setBrush(QColor(239, 68, 68))
            painter.drawEllipse(QPointF(0, -21.0 * u), 2.5 * u, 2.5 * u)
        painter.restore()

    def _draw_neckwear(
        self, painter: QPainter, nx: float, ny: float, u: float, accessory: str, pen_main: QPen, pen_small: QPen
    ) -> None:
        if accessory not in ("bowtie", "scarf"):
            return
        painter.save()
        painter.translate(nx, ny)
        painter.setPen(pen_main)
        if accessory == "bowtie":
            painter.setBrush(QColor(251, 113, 148))
            for sx in (-1.0, 1.0):
                tri = QPainterPath()
                tri.moveTo(0, 0)
                tri.lineTo(sx * 9.5 * u, -5.0 * u)
                tri.lineTo(sx * 9.5 * u, 5.0 * u)
                tri.closeSubpath()
                painter.drawPath(tri)
            painter.setBrush(QColor(253, 164, 186))
            painter.drawEllipse(QPointF(0, 0), 3.4 * u, 3.4 * u)
        elif accessory == "scarf":
            tail = QPainterPath()
            tail.moveTo(4.0 * u, 2.0 * u)
            tail.lineTo(9.0 * u, 14.0 * u)
            tail.lineTo(1.0 * u, 14.0 * u)
            tail.lineTo(-2.0 * u, 2.0 * u)
            tail.closeSubpath()
            painter.setBrush(QColor(220, 38, 38))
            painter.drawPath(tail)
            collar = QRectF(-15.0 * u, -4.0 * u, 30.0 * u, 7.5 * u)
            painter.drawRoundedRect(collar, 3.5 * u, 3.5 * u)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(254, 226, 226))
            painter.drawRect(QRectF(-7.0 * u, -2.8 * u, 4.0 * u, 5.2 * u))
            painter.drawRect(QRectF(4.0 * u, -2.8 * u, 4.0 * u, 5.2 * u))
        painter.restore()

    # ------------------------------------------------------------------
    # Section 9: Props & Effects
    # ------------------------------------------------------------------
    def _draw_food_dish(
        self, painter: QPainter, x: float, y: float, u: float, kind: str, pen_main: QPen, pen_small: QPen, t: float
    ) -> None:
        painter.save()
        painter.translate(x, y)
        painter.setPen(pen_main)
        # Warm milk in a PINK bowl; salmon fish or catnip cookie on a LIGHT-BLUE dish
        bowl_col = QColor(244, 114, 182) if kind == "milk" else QColor(147, 197, 253)
        bowl = QPainterPath()
        bowl.moveTo(-12.0 * u, -7.0 * u)
        bowl.lineTo(12.0 * u, -7.0 * u)
        bowl.lineTo(9.5 * u, 1.0 * u)
        bowl.quadTo(0, 4.0 * u, -9.5 * u, 1.0 * u)
        bowl.closeSubpath()
        painter.setBrush(bowl_col)
        painter.drawPath(bowl)

        if kind == "milk":
            painter.setPen(pen_small)
            painter.setBrush(QColor(255, 251, 240))
            painter.drawEllipse(QRectF(-10.5 * u, -10.0 * u, 21.0 * u, 6.0 * u))
        elif kind == "fish":
            bob = math.sin(t * 10.0) * 0.6 * u
            painter.translate(0, -7.0 * u + bob)
            painter.setBrush(QColor(251, 146, 120))
            fish = QPainterPath()
            fish.moveTo(-9.5 * u, 0)
            fish.quadTo(-1.5 * u, -6.5 * u, 6.5 * u, 0)
            fish.lineTo(11.0 * u, -4.0 * u)
            fish.lineTo(11.0 * u, 4.0 * u)
            fish.lineTo(6.5 * u, 0)
            fish.quadTo(-1.5 * u, 6.5 * u, -9.5 * u, 0)
            painter.drawPath(fish)
        else:  # catnip cookie
            painter.setBrush(QColor(180, 120, 72))
            painter.drawEllipse(QRectF(-7.5 * u, -11.5 * u, 15.0 * u, 9.5 * u))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(92, 60, 32))
            for dx, dy in ((-3.0, -7.5), (2.5, -8.5), (0.0, -5.5)):
                painter.drawEllipse(QPointF(dx * u, dy * u), 1.4 * u, 1.4 * u)
        painter.restore()

    def _draw_yarn_ball(
        self, painter: QPainter, cx: float, ground_y: float, u: float, state: RenderState, pen_main: QPen, pen_small: QPen
    ) -> None:
        yx = cx + state.toy_local_x
        yy = ground_y - 10.5 * u + state.toy_local_y
        painter.save()
        # Trailing cyan thread
        painter.setPen(QPen(QColor(14, 165, 233), 2.0 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        thread = QPainterPath()
        thread.moveTo(yx, yy + 5.0 * u)
        thread.cubicTo(yx - 14.0 * u, yy + 11.0 * u, cx - 10.0 * u, ground_y - 12.0 * u, cx, ground_y - 2.0 * u)
        painter.drawPath(thread)

        # Cyan circle with swirl
        painter.translate(yx, yy)
        painter.rotate(math.degrees(state.yarn_angle))
        r = 10.5 * u
        painter.setPen(pen_main)
        painter.setBrush(QColor(56, 189, 248))
        painter.drawEllipse(QPointF(0, 0), r, r)
        painter.setPen(QPen(QColor(2, 132, 199), 1.6 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(QRectF(-r * 0.75, -r * 0.45, r * 1.5, r * 0.9), 20 * 16, 145 * 16)
        painter.drawArc(QRectF(-r * 0.45, -r * 0.75, r * 0.9, r * 1.5), -40 * 16, 150 * 16)
        painter.restore()

    def _draw_laser_dot(self, painter: QPainter, x: float, y: float, u: float, t: float) -> None:
        painter.save()
        pulse = 1.0 + 0.16 * math.sin(t * 14.0)
        rad = 9.5 * u * pulse
        grad = QRadialGradient(QPointF(x, y), rad)
        grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        grad.setColorAt(0.28, QColor(239, 68, 68, 240))
        grad.setColorAt(1.0, QColor(239, 68, 68, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(QPointF(x, y), rad, rad)
        painter.restore()

    def _draw_feather_wand(
        self, painter: QPainter, x: float, y: float, u: float, t: float, pen_main: QPen
    ) -> None:
        painter.save()
        painter.translate(x, y)
        painter.rotate(math.sin(t * 6.0) * 12.0)
        # Thin grey string
        painter.setPen(QPen(QColor(148, 163, 184), 1.6 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(0, 0), QPointF(18.0 * u, -24.0 * u))
        # Pastel blue + pink feather pair
        painter.setPen(QPen(pen_main.color(), 1.8 * u))
        for ang, col in ((-22, QColor(147, 197, 253)), (18, QColor(249, 168, 212))):
            painter.save()
            painter.rotate(ang)
            painter.setBrush(col)
            painter.drawEllipse(QRectF(-4.8 * u, -2.0 * u, 9.6 * u, 17.0 * u))
            painter.restore()
        painter.restore()

    def _draw_zzz(self, painter: QPainter, x: float, y: float, u: float, t: float, outline_col: QColor) -> None:
        painter.save()
        painter.setFont(self._zzz_font)
        for i, ch in enumerate(("z", "Z", "Z")):
            phase = (t * 0.65 + i * 0.33) % 1.0
            alpha = max(0, min(255, int(255 * math.sin(math.pi * phase))))
            c = QColor(outline_col.red(), outline_col.green(), outline_col.blue(), alpha)
            painter.setPen(c)
            painter.drawText(QPointF(x + phase * 14.0 * u + i * 5.0 * u, y - phase * 22.0 * u), ch)
        painter.restore()

    def _draw_music_notes(self, painter: QPainter, cx: float, cy: float, u: float, t: float) -> None:
        painter.save()
        for i in range(3):
            phase = (t * 0.9 + i * 0.35) % 1.0
            alpha = max(0, min(255, int(255 * math.sin(math.pi * phase))))
            col = QColor(244, 114, 182, alpha) if i % 2 else QColor(250, 204, 21, alpha)
            nx = cx + (-20.0 + i * 20.0) * u + math.sin(t * 4.0 + i) * 4.0 * u
            ny = cy - phase * 22.0 * u
            painter.setPen(QPen(col, 1.8 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(col)
            painter.drawEllipse(QPointF(nx, ny), 2.9 * u, 2.2 * u)
            painter.drawLine(QPointF(nx + 2.4 * u, ny), QPointF(nx + 2.4 * u, ny - 9.5 * u))
            if i == 1:
                painter.drawEllipse(QPointF(nx + 7.0 * u, ny - 1.5 * u), 2.9 * u, 2.2 * u)
                painter.drawLine(QPointF(nx + 9.4 * u, ny - 1.5 * u), QPointF(nx + 9.4 * u, ny - 11.0 * u))
                painter.drawLine(QPointF(nx + 2.4 * u, ny - 9.5 * u), QPointF(nx + 9.4 * u, ny - 11.0 * u))
            else:
                flag = QPainterPath()
                flag.moveTo(nx + 2.4 * u, ny - 9.5 * u)
                flag.quadTo(nx + 7.5 * u, ny - 7.0 * u, nx + 6.0 * u, ny - 2.5 * u)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(flag)
        painter.restore()

    def _draw_floating_hearts(
        self, painter: QPainter, cx: float, cy: float, u: float, t: float, theme: KittenTheme
    ) -> None:
        if self._heart_path is None:
            return
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            phase = (t * 1.1 + i * 0.33) % 1.0
            alpha = max(0, min(255, int(240 * math.sin(math.pi * phase))))
            c = QColor(239, 68, 68, alpha) if i % 2 == 0 else QColor(244, 114, 182, alpha)
            painter.setBrush(c)
            painter.save()
            painter.translate(cx + (-16.0 + i * 16.0) * u, cy - phase * 24.0 * u)
            painter.scale(7.5 * u, 7.5 * u)
            painter.drawPath(self._heart_path)
            painter.restore()
        painter.restore()

    def _draw_sparkles(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        u: float,
        t: float,
        theme: KittenTheme,
        count: int = 5,
        radius: float = 36.0,
    ) -> None:
        if self._star_path is None:
            return
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        base_col = to_qcolor(theme.sparkle_col)
        for i in range(count):
            ang = (2.0 * math.pi * i / count) + t * 0.9
            twinkle = 0.4 + 0.6 * abs(math.sin(t * 3.8 + i * 1.3))
            px = cx + math.cos(ang) * radius
            py = cy + math.sin(ang) * radius * 0.72
            c = QColor(base_col.red(), base_col.green(), base_col.blue(), int(235 * twinkle))
            painter.setBrush(c)
            painter.save()
            painter.translate(px, py)
            sc = (4.2 + 2.6 * twinkle) * u
            painter.scale(sc, sc)
            painter.drawPath(self._star_path)
            painter.restore()
        painter.restore()

    def _draw_speech_bubble(
        self,
        painter: QPainter,
        cx: float,
        top_y: float,
        u: float,
        text: str,
        alpha: float,
        outline_col: QColor,
    ) -> None:
        painter.save()
        painter.setFont(self._bubble_font)
        msg = text[:32]
        fm = painter.fontMetrics()
        tw = min(self.canvas_w - 16.0 * u, fm.horizontalAdvance(msg) + 18.0 * u)
        th = fm.height() + 9.0 * u
        bx = max(8.0 * u, min(self.canvas_w - tw - 8.0 * u, cx - tw * 0.5))
        by = max(4.0 * u, top_y)

        a = max(0, min(255, int(246 * alpha)))
        bg = QColor(255, 251, 244, a)
        border = QColor(outline_col.red(), outline_col.green(), outline_col.blue(), a)
        painter.setPen(QPen(border, 2.0 * u, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(bg)

        rect = QRectF(bx, by, tw, th)
        painter.drawRoundedRect(rect, 9.5 * u, 9.5 * u)

        tri = QPainterPath()
        tri.moveTo(cx - 4.5 * u, by + th - 0.5 * u)
        tri.lineTo(cx, by + th + 5.5 * u)
        tri.lineTo(cx + 4.5 * u, by + th - 0.5 * u)
        painter.drawPath(tri)

        painter.setPen(border)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, msg)
        painter.restore()

    def _draw_hover_pill(
        self,
        painter: QPainter,
        cx: float,
        y: float,
        u: float,
        text: str,
        xp_progress: float,
        outline_col: QColor,
    ) -> None:
        painter.save()
        painter.setFont(self._pill_font)
        fm = painter.fontMetrics()
        w = min(self.canvas_w - 10.0 * u, fm.horizontalAdvance(text) + 18.0 * u)
        h = fm.height() + 8.0 * u
        rect = QRectF(cx - w * 0.5, y, w, h)

        pill_path = QPainterPath()
        pill_path.addRoundedRect(rect, 9.5 * u, 9.5 * u)

        painter.setPen(QPen(outline_col, 2.0 * u))
        painter.setBrush(QColor(255, 251, 244, 246))
        painter.drawPath(pill_path)

        # Thin orange XP progress line along the bottom edge (clipped inside pill)
        prog = max(0.0, min(1.0, float(xp_progress)))
        if prog > 0.01:
            painter.save()
            painter.setClipPath(pill_path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(249, 115, 22, 235))
            painter.drawRect(QRectF(rect.left(), rect.bottom() - 2.6 * u, rect.width() * prog, 2.6 * u))
            painter.restore()

        painter.setPen(outline_col)
        painter.drawText(rect.adjusted(0, 0, 0, -1.5 * u), Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()
