"""ChibiCatBrain: physics, state machine, telemetry reactions, toys, treats, and public API."""

from __future__ import annotations

import math
from dataclasses import replace
import random
import time
from typing import Any

from .cat_config import SettingsManager
from .chibi_renderer import RenderState
from .local_telemetry import LocalTelemetrySensor, TelemetrySnapshot
from .pet_state import PetProfileManager
from .sounds import CatSoundPlayer
from .theme import aura_theme, THEMES, KittenTheme, blend_themes, resolve_target_theme
from .window_tracker import WindowEdgeDetector, WindowLedge

GRAVITY = 1480.0
SMALL_JUMP_VY = -310.0
JUMP_VY = SMALL_JUMP_VY
WORK_PAUSE_SECONDS = 2.5

_PET_BUBBLES = (
    "Purrrr~ ♥",
    "Mrrp! Happy!",
    "So cozy~",
    "Nyaa~ ♥",
    "Headpats!!",
)

_MEOW_CATEGORIES = ("meow_soft", "meow_sweet", "meow_tiny", "meow_cozy", "meow_double")


class ChibiCatBrain:
    """Frame-by-frame physics, state machine, and feature controller for GingerKitten."""

    def __init__(
        self,
        canvas_w: int = 249,
        canvas_h: int = 207,
        sound_player: CatSoundPlayer | None = None,
        movement_mode: str = "smart",
        settings: SettingsManager | None = None,
        pet_profile: PetProfileManager | None = None,
        telemetry: LocalTelemetrySensor | None = None,
        window_tracker: WindowEdgeDetector | None = None,
    ) -> None:
        self.canvas_w = int(canvas_w)
        self.canvas_h = int(canvas_h)
        self.settings = settings or SettingsManager()
        self.pet_profile = pet_profile or PetProfileManager()
        self.sound_player = sound_player or CatSoundPlayer(
            muted=bool(self.settings.get("pet_muted", False)),
        )
        self.telemetry = telemetry or LocalTelemetrySensor(
            idle_threshold_sec=float(self.settings.get("idle_threshold_seconds", 180)),
            very_focused_streak_sec=float(self.settings.get("very_focused_streak_seconds", 360)),
            typing_enabled_fn=lambda: self.feat("typing_sync"),
            music_enabled_fn=lambda: self.feat("music_grooving"),
        )
        self.window_tracker = window_tracker or WindowEdgeDetector()

        # Screen work area in Qt logical pixels
        self.work_left = 0.0
        self.work_top = 0.0
        self.work_right = 1920.0
        self.work_bottom = 1040.0
        self.dpr = 1.0

        # Physics state (x, y are window top-left in logical pixels)
        self.x = (self.work_right - self.canvas_w) * 0.5
        self.y = self.work_bottom - self.canvas_h
        self.vx = 0.0
        self.target_vx = 0.0
        self.vy = 0.0
        self.facing_left = False
        self.in_air = False
        self.is_dragging = False
        self.is_hovered = False

        # Ledge riding & window-overlap big jump state
        self.current_ledge_hwnd: int | None = None
        self._last_ledge_rect: tuple[float, float] | None = None
        self._last_overlap_hwnd: int | None = None
        self._was_working_quietly = False
        self._manual_action_until = 0.0

        # Drag tracking
        self._drag_offset_x = 0.0
        self._drag_offset_y = 0.0
        self._drag_vx = 0.0
        self._drag_vy = 0.0

        # State machine
        self.action = "sit"
        self.action_timer = 4.0
        self.anim_time = 0.0
        self.squash_x = 1.0
        self.squash_y = 1.0
        self.gaze_x = 0.0
        self.gaze_y = 0.0

        # Blinking, hover perk & vocal mouth
        self._stride = 0.0
        self._mood_elapsed = 0.0
        self._blink_cooldown = 3.2
        self._blink_timer = 0.0
        self._last_pet = -30.
        self._pending_purr = 0.
        self._last_interaction = -3601.
        self._food_sound_delay = 0.
        self._vocal_timer = 0.0
        self._hover_amount = 0.0

        # Bubbles & celebration bursts
        self.bubble_text = ""
        self._bubble_timer = 0.0
        self._bubble_duration = 3.0
        self._level_up_timer = 0.0
        self._heart_burst_timer = 0.0

        # Props, toys, treats
        self.active_treat = ""
        self.active_toy = ""
        self._toy_timer = 0.0
        self.toy_local_x = 40.0
        self.toy_local_y = 0.0
        self._yarn_vx = 0.0
        self._yarn_vy = 0.0
        self._yarn_angle = 0.0

        # Focus & wellness timers
        self._preview_flow_timer = 0.0
        self._wellness_elapsed = 0.0
        self._productive_xp_accum = 0.0
        self._last_telemetry = TelemetrySnapshot()
        self.current_theme: KittenTheme = THEMES["good_focus"]

        # Settings cache
        self.movement_mode = movement_mode if movement_mode in ("smart", "taskbar_only", "stay") else "smart"
        self.fur_theme_mode = str(self.settings.get("fur_theme_mode", "auto"))
        self.wellness_minutes = int(self.settings.get("wellness_reminder_minutes", 50))
        self.wellness_enabled = bool(self.settings.get("wellness_reminders_enabled", True))
        self._features_cache: dict[str, bool] = {}
        self._reload_features()

        self.render_state = RenderState(theme=self.current_theme)

    # ------------------------------------------------------------------
    # Sensors & Settings Lifecycle
    # ------------------------------------------------------------------
    def start_sensors(self) -> None:
        self.telemetry.start()
        self.window_tracker.start()

    def stop_sensors(self) -> None:
        self.telemetry.stop()
        self.window_tracker.stop()

    def feat(self, key: str) -> bool:
        return bool(self._features_cache.get(key, True))

    def _reload_features(self) -> None:
        self.aura_mode = self.settings.get("aura_mode")
        self.aura_intensity = self.settings.get("aura_intensity")
        self.aura_period = self.settings.get("aura_period")
        self.battery_saver = bool(self.settings.get("battery_saver", False))
        self._features_cache = dict(self.settings.get("pet_features", {}))
        self.movement_mode = str(self.settings.get("pet_movement_mode", self.movement_mode))
        if self.movement_mode not in ("smart", "taskbar_only", "stay"):
            self.movement_mode = "smart"
        self.fur_theme_mode = str(self.settings.get("fur_theme_mode", "auto"))
        self.wellness_minutes = int(self.settings.get("wellness_reminder_minutes", 50))
        self.wellness_enabled = bool(self.settings.get("wellness_reminders_enabled", True))
        self.sound_player.configure(self.settings.get("sound_volume"), self.settings.get("sound_frequency"))
        self.sound_player.set_muted(bool(self.settings.get("pet_muted", False)))
        self.telemetry.update_thresholds(
            float(self.settings.get("idle_threshold_seconds", 180)),
            float(self.settings.get("very_focused_streak_seconds", 360)),
        )
        if self.movement_mode != "smart":
            self.current_ledge_hwnd = None
            self._last_ledge_rect = None

    def update_work_area(self, left: float, top: float, right: float, bottom: float, dpr: float = 1.0, origin=(0, 0)) -> None:
        self.work_left = float(left)
        self.work_top = float(top)
        self.work_right = max(self.work_left + self.canvas_w + 10.0, float(right))
        self.work_bottom = max(self.work_top + self.canvas_h + 10.0, float(bottom))
        self.dpr = max(0.5, float(dpr))
        self.window_tracker.update_screen_info(self.work_left, self.work_top, self.work_right, self.work_bottom, self.dpr, origin)
        self._clamp_to_work_area()

    def update_canvas_dimensions(self, canvas_w: int, canvas_h: int) -> None:
        old_bottom = self.y + self.canvas_h
        old_cx = self.x + self.canvas_w * 0.5
        self.canvas_w = int(canvas_w)
        self.canvas_h = int(canvas_h)
        self.x = old_cx - self.canvas_w * 0.5
        self.y = old_bottom - self.canvas_h
        self._clamp_to_work_area()

    def _foot_offset_from_top(self) -> float:
        # Renderer places feet at canvas_h - 14 * (u/128), keep window bottom flush with ground
        return float(self.canvas_h)

    def _top_headroom_px(self) -> float:
        """Transparent empty canvas above the cat's head/ears that can safely sit above work_top."""
        return max(0.0, self.canvas_h - 102.0 * (self.canvas_h / 207.0))

    def _taskbar_top_y(self) -> float:
        return self.work_bottom - self.canvas_h

    def _clamp_to_work_area(self) -> None:
        min_x = self.work_left
        max_x = max(min_x, self.work_right - self.canvas_w)
        allow_high = self.current_ledge_hwnd is not None or self.in_air
        min_y = self.work_top - (self._top_headroom_px() if allow_high else 0.0)
        max_y = max(min_y, self.work_bottom - self.canvas_h)
        if not math.isfinite(self.x) or not math.isfinite(self.y):
            self.center_on_screen()
            return
        self.x = max(min_x, min(max_x, self.x))
        if self.y < min_y:
            self.y = min_y
            if self.vy < 0.0:
                self.vy = 0.0
        elif self.y > max_y:
            self.y = max_y

    def desired_fps(self) -> int:
        if (
            self.in_air
            or self.is_dragging
            or self.is_hovered
            or bool(self.active_toy)
            or self.action in ("walk", "run", "jump", "dangle", "play", "chase", "celebrate", "stretch")
        ):
            return 30 if self.battery_saver else 60
        if self.action == "sleep" and not self.bubble_text:
            return 6 if self.battery_saver else 10
        if self.action == "sit" and not self.bubble_text:
            return 12 if self.battery_saver else 20
        return 20 if self.battery_saver else 30

    # ------------------------------------------------------------------
    # Public Actions & Tricks
    # ------------------------------------------------------------------
    def center_on_screen(self) -> None:
        self.current_ledge_hwnd = None
        self._last_ledge_rect = None
        self.is_dragging = False
        self.in_air = False
        self.vx = 0.0
        self.target_vx = 0.0
        self.vy = 0.0
        self.x = self.work_left + (self.work_right - self.work_left - self.canvas_w) * 0.5
        self.y = self._taskbar_top_y()
        self.action = "sit"
        self.action_timer = 3.5
        self.squash_x, self.squash_y = 1.12, 0.88
        self.set_bubble("Back on taskbar! ♥", 2.2)

    def set_bubble(self, text: str, duration: float = 3.0) -> None:
        self.bubble_text = str(text)
        self._bubble_duration = max(0.5, float(duration))
        self._bubble_timer = self._bubble_duration

    def _play_sound(self, category: str) -> None:
        if self._last_telemetry.is_in_meeting:
            return
        self._last_interaction = self.anim_time
        if self.sound_player.play(category) and category not in ("lap", "chew", "nap", "purr"):
            self._vocal_timer = 0.35

    def _grant_level_celebration(self, levels_gained: int) -> None:
        if levels_gained <= 0:
            return
        self._level_up_timer = 3.5
        self.action = "celebrate"
        self.action_timer = 2.6
        self.set_bubble("Level Up! ★", 3.5)
        self._play_sound("level_up")

    def pet_cat(self) -> None:
        self.active_treat = ""
        self.action = "petted"
        self.action_timer = 2.4
        self.squash_x, self.squash_y = 1.18, 0.84
        self._heart_burst_timer = 2.4
        leveled = self.pet_profile.record_pet(xp_enabled=self.feat("friendship_xp"))
        if not leveled:
            if self.anim_time - self._last_pet < 6:
                self._pending_purr = 1.5
            elif self.anim_time - self._last_interaction > 1800:
                self._play_sound("greeting")
            else:
                self._play_sound("pet")
        self._last_pet = self.anim_time
        if leveled > 0:
            self._grant_level_celebration(leveled)
        else:
            self.set_bubble(random.choice(_PET_BUBBLES), 2.4)

    def feed_treat(self, kind: str = "fish") -> bool:
        if not self.feat("treats_feeding"):
            self.set_bubble("Treats feature is off", 2.0)
            return False
        kind_norm = kind if kind in ("fish", "milk", "cookie") else "fish"
        had_treat, leveled = self.pet_profile.feed_treat(
            xp_enabled=self.feat("friendship_xp"),
            consume_jar=True,
        )
        if not had_treat:
            self.set_bubble("Treat jar empty! Focus to earn more~", 2.8)
            self._play_sound("mrrp")
            return False

        self.active_toy = ""
        self.active_treat = kind_norm
        if kind_norm == "milk":
            self.action = "drink"
            self.action_timer = 3.2
            self.set_bubble("Lapping yummy milk~", 2.8)
            self._food_sound_delay = 0.22
        elif kind_norm == "cookie":
            self.action = "eat"
            self.action_timer = 3.0
            self.set_bubble("Cronch! Catnip cookie!", 2.8)
            self._food_sound_delay = 0.22
        else:
            self.action = "eat"
            self.action_timer = 3.0
            self.set_bubble("Nom nom salmon! ♥", 2.8)
            self._food_sound_delay = 0.22
        self.squash_x, self.squash_y = 1.12, 0.90
        if leveled > 0:
            self._grant_level_celebration(leveled)
        return True

    def toggle_laser_pointer(self) -> None:
        if not self.feat("toys_laser_feather"):
            self.set_bubble("Toys feature is off", 2.0)
            return
        if self.active_toy == "laser":
            self.stop_toy()
            return
        self.active_treat = ""
        self.active_toy = "laser"
        self._toy_timer = 18.0
        self.toy_local_x = 52.0
        self.toy_local_y = 0.0
        self.action = "chase"
        self.action_timer = 18.0
        self.set_bubble("Ooh! Red dot!!", 2.2)
        self._play_sound("mrrp")

    def start_feather_wand(self) -> None:
        if not self.feat("toys_laser_feather"):
            self.set_bubble("Toys feature is off", 2.0)
            return
        self.active_treat = ""
        self.active_toy = "feather"
        self._toy_timer = 18.0
        self.toy_local_x = 46.0
        self.toy_local_y = -12.0
        self.action = "chase"
        self.action_timer = 18.0
        self.set_bubble("Feather wand!!", 2.2)
        self._play_sound("play")

    def stop_toy(self) -> None:
        self.active_toy = ""
        self._toy_timer = 0.0
        if self.action in ("chase", "play"):
            self.action = "sit"
            self.action_timer = 3.0

    def start_orb_play(self) -> None:
        self.active_treat = ""
        self.active_toy = "yarn"
        self._toy_timer = 8.0
        self.toy_local_x = 48.0 if not self.facing_left else -48.0
        self.toy_local_y = -40.0
        self._yarn_vx = -120.0 if self.facing_left else 120.0
        self._yarn_vy = -240.0
        self.action = "play"
        self.action_timer = 4.5
        self.squash_x, self.squash_y = 1.14, 0.88
        leveled = self.pet_profile.record_yarn_play(xp_enabled=self.feat("friendship_xp"))
        self._play_sound("play")
        if leveled > 0:
            self._grant_level_celebration(leveled)
        else:
            self.set_bubble("Yarn ball!! +8 XP", 2.4)

    def start_bed_nap(self) -> None:
        self.active_toy = ""
        self.active_treat = ""
        self.vx = 0.0
        self.action = "sleep"
        self.action_timer = 14.0
        self._manual_action_until = self.anim_time + 14.0
        self.set_bubble("Zzz... cozy nap~", 2.5)
        self._play_sound("nap")

    def trigger_jump(self, vx: float = 0.0, vy: float = SMALL_JUMP_VY) -> None:
        if self.is_dragging:
            return
        self.current_ledge_hwnd = None
        self._last_ledge_rect = None
        self.in_air = True
        self.vx = max(-110.0, min(110.0, float(vx)))
        self.vy = max(-360.0, float(vy))
        self.action = "jump"
        self.action_timer = 1.2
        self.squash_x, self.squash_y = 0.88, 1.14
        self._play_sound("mrrp")

    def _big_jump_to_ledge(self, target: WindowLedge, bubble: str = "Big hop~!") -> None:
        """Perform a clean ballistic big jump arc onto `target` window ledge."""
        min_allow_y = self.work_top - self._top_headroom_px()
        target_cx = (target.left + target.right) * 0.5
        target_x = max(target.left + 16.0, min(target.right - self.canvas_w - 16.0, target_cx - self.canvas_w * 0.5))
        target_y = max(min_allow_y + 4.0, target.top - self.canvas_h)
        dx = target_x - self.x
        self.facing_left = dx < 0
        self.current_ledge_hwnd = None
        self._last_ledge_rect = None
        self.in_air = True

        # Choose apex safely below high-window headroom so we don't hit the ceiling
        available_headroom = max(12.0, min(target_y, self.y) - min_allow_y - 4.0)
        overshoot = min(65.0, available_headroom)
        apex_y = min(self.y, target_y) - overshoot
        rise_h = max(40.0, self.y - apex_y)
        drop_h = max(8.0, target_y - apex_y)

        self.vy = -math.sqrt(2.0 * GRAVITY * rise_h)
        t_up = abs(self.vy) / GRAVITY
        t_down = math.sqrt(2.0 * drop_h / GRAVITY)
        t_flight = max(0.25, t_up + t_down)
        self.vx = max(-650.0, min(650.0, dx / t_flight))
        self.target_vx = 0.0

        self.action = "jump"
        self.action_timer = t_flight + 0.5
        self.squash_x, self.squash_y = 0.82, 1.22
        if bubble:
            self.set_bubble(bubble, 1.8)
        if not (self._last_telemetry.is_typing or self._last_telemetry.idle_seconds < WORK_PAUSE_SECONDS):
            self._play_sound("mrrp")

    def hop_to_qualifying_window(self) -> bool:
        if self.movement_mode != "smart":
            self.set_bubble("Smart movement is off", 2.2)
            return False
        ledges = self.window_tracker.get_ledges()
        if not ledges:
            self.trigger_jump(vx=random.choice((-60.0, 60.0)), vy=SMALL_JUMP_VY)
            self.set_bubble("Boing!", 1.8)
            return False

        target: WindowLedge = random.choice(ledges)
        self._big_jump_to_ledge(target, bubble="Hop~!")
        return True

    def equip_accessory(self, hat_id: str) -> bool:
        if not self.feat("hats_closet"):
            return False
        ok = self.pet_profile.equip_hat(hat_id)
        if ok:
            self.squash_x, self.squash_y = 1.10, 0.92
            self.set_bubble("New look! ♥", 2.0)
        return ok

    def do_trick(self, name: str) -> None:
        if name == "jump":
            self.trigger_jump(vx=random.choice((-60.0, 60.0)))
        elif name == "hop_window":
            self.hop_to_qualifying_window()
        elif name == "laser":
            self.toggle_laser_pointer()
        elif name == "feather":
            self.start_feather_wand()
        elif name == "bed_nap":
            self.start_bed_nap()
        elif name == "play":
            self.start_orb_play()
        elif name == "meow":
            self._play_sound(random.choice(_MEOW_CATEGORIES))
            self.set_bubble(random.choice(("Meow~!", "Mrrp?", "Nya~ ♥")), 2.2)
            self.squash_x, self.squash_y = 1.08, 0.93
        elif name == "coding":
            self.active_toy = ""
            self.active_treat = ""
            self.vx = 0.0
            self.action = "coding"
            self.action_timer = 6.0
            self._manual_action_until = self.anim_time + 6.0
            self.set_bubble("Tip-tap coding~", 2.4)
        elif name == "stretch":
            self.active_toy = ""
            self.active_treat = ""
            self.vx = 0.0
            self.action = "stretch"
            self.action_timer = 3.2
            self._manual_action_until = self.anim_time + 3.2
            self.set_bubble("Biiig stretch~!", 2.4)
            self._play_sound("mrrp")
        elif name == "preview_flow":
            self._preview_flow_timer = 8.0
            self._level_up_timer = 2.0
            self.set_bubble("Sakura Flow Mode! ✨", 3.0)
            self._play_sound("trill")
        elif name == "feed_fish":
            self.feed_treat("fish")
        elif name == "feed_milk":
            self.feed_treat("milk")
        elif name == "feed_cookie":
            self.feed_treat("cookie")

    # ------------------------------------------------------------------
    # Mouse Dragging
    # ------------------------------------------------------------------
    def start_drag(self, screen_x: float, screen_y: float) -> None:
        self.is_dragging = True
        self.in_air = True
        self.current_ledge_hwnd = None
        self._last_ledge_rect = None
        self.active_treat = ""
        self._drag_offset_x = float(screen_x) - self.x
        self._drag_offset_y = float(screen_y) - self.y
        self._drag_vx = 0.0
        self._drag_vy = 0.0
        self.vx = 0.0
        self.vy = 0.0
        self.action = "dangle"
        self.action_timer = 999.0
        self.squash_x, self.squash_y = 0.90, 1.14
        self.set_bubble("Wheee~!", 1.8)
        self._play_sound("pickup")

    def move_drag(self, screen_x: float, screen_y: float, dt: float = 0.016) -> None:
        if not self.is_dragging:
            return
        new_x = float(screen_x) - self._drag_offset_x
        new_y = float(screen_y) - self._drag_offset_y
        safe_dt = max(0.004, float(dt))
        inst_vx = (new_x - self.x) / safe_dt
        inst_vy = (new_y - self.y) / safe_dt
        self._drag_vx = self._drag_vx * 0.65 + inst_vx * 0.35
        self._drag_vy = self._drag_vy * 0.65 + inst_vy * 0.35
        if abs(new_x - self.x) > 1.0:
            self.facing_left = new_x < self.x
        self.x = new_x
        self.y = new_y
        self._clamp_to_work_area()

    def end_drag(self) -> None:
        if not self.is_dragging:
            return
        self.is_dragging = False
        self.in_air = True
        self.vx = max(-520.0, min(520.0, self._drag_vx * 0.45))
        self.vy = max(-420.0, min(420.0, self._drag_vy * 0.45))
        self.action = "jump"
        self.action_timer = 1.5

    # ------------------------------------------------------------------
    # Frame Step (< 1 ms)
    # ------------------------------------------------------------------
    def step(
        self,
        dt: float,
        telemetry: TelemetrySnapshot | None = None,
        cursor_screen_pos: tuple[float, float] | None = None,
    ) -> RenderState:
        dt = max(0.004, min(0.18 if self.action == "sleep" and not self.in_air else 0.085, float(dt)))
        self.anim_time += dt

        if telemetry is None:
            telemetry = self.telemetry.get_snapshot()
        self._last_telemetry = telemetry
        self.sound_player.update_context(telemetry.is_in_meeting, telemetry.focus_tier == "very_focused")
        if self._pending_purr > 0:
            self._pending_purr -= dt
            if self.action != "petted" or telemetry.is_in_meeting or self.sound_player.is_muted():
                self._pending_purr = 0
            elif self.sound_player.play("purr"):
                self._pending_purr = 0
        if self._food_sound_delay > 0:
            self._food_sound_delay -= dt
            if self._food_sound_delay <= 0 and self.action in ("eat", "drink"):
                self._play_sound("lap" if self.action == "drink" else "chew")

        # Accumulate productive work -> XP & treats every 10 productive minutes
        if telemetry is not None:
            prod_delta = self.telemetry.consume_productive_seconds()
            if prod_delta > 0.0:
                treats_earned, leveled = self.pet_profile.add_productive_seconds(
                    prod_delta, xp_enabled=self.feat("friendship_xp")
                )
                if treats_earned > 0 and leveled == 0:
                    self.set_bubble(f"+{treats_earned} Treat earned! 🐟", 2.8)
                if leveled > 0:
                    self._grant_level_celebration(leveled)

        # Refresh window tracker occasionally in smart mode
        if self.movement_mode == "smart":
            riding = self.current_ledge_hwnd is not None or self.in_air or self.is_dragging
            interval = 0.1 if riding else (2.0 if self.action == "sleep" else 0.4)
            self.window_tracker.request_refresh(interval * (2 if self.battery_saver else 1))

        # Timers
        if self._bubble_timer > 0.0:
            self._bubble_timer = max(0.0, self._bubble_timer - dt)
            if self._bubble_timer == 0.0:
                self.bubble_text = ""
        if self._level_up_timer > 0.0:
            self._level_up_timer = max(0.0, self._level_up_timer - dt)
        if self._heart_burst_timer > 0.0:
            self._heart_burst_timer = max(0.0, self._heart_burst_timer - dt)
        if self._vocal_timer > 0.0:
            self._vocal_timer = max(0.0, self._vocal_timer - dt)
        if self._preview_flow_timer > 0.0:
            self._preview_flow_timer = max(0.0, self._preview_flow_timer - dt)

        # Blinking timer
        if self._blink_timer > 0.0:
            self._blink_timer = max(0.0, self._blink_timer - dt)
        else:
            self._blink_cooldown -= dt
            if self._blink_cooldown <= 0.0:
                self._blink_timer = 0.14
                self._blink_cooldown = random.uniform(2.6, 5.8)

        # Spring squash/stretch back to (1, 1) and smooth hover ear perk
        spring = 1 - math.exp(-dt * 12.0)
        self.squash_x += (1.0 - self.squash_x) * spring
        self.squash_y += (1.0 - self.squash_y) * spring
        target_hover = 1.0 if self.is_hovered else 0.0
        self._hover_amount += (target_hover - self._hover_amount) * min(1.0, dt * 10.0)

        # Eye gaze eased smoothly toward mouse cursor
        if cursor_screen_pos is not None:
            cat_cx = self.x + self.canvas_w * 0.5
            cat_cy = self.y + self.canvas_h * 0.45
            dx = (cursor_screen_pos[0] - cat_cx) / 220.0
            dy = (cursor_screen_pos[1] - cat_cy) / 180.0
            if self.facing_left:
                dx = -dx
            tgx = max(-1.0, min(1.0, dx))
            tgy = max(-1.0, min(1.0, dy))
            gaze_k = 1 - math.exp(-dt * 12.0)
            self.gaze_x += (tgx - self.gaze_x) * gaze_k
            self.gaze_y += (tgy - self.gaze_y) * gaze_k

        # Theme cross-fade
        effective_tier = "very_focused" if self._preview_flow_timer > 0.0 else telemetry.focus_tier
        target_theme = resolve_target_theme(self.fur_theme_mode, effective_tier)


        # Wellness reminder timer
        if self.wellness_enabled and self.feat("wellness_nudges") and telemetry.focus_tier != "idle":
            self._wellness_elapsed += dt
            if self._wellness_elapsed >= max(60.0, self.wellness_minutes * 60.0):
                self._wellness_elapsed = 0.0
                if not self.is_dragging and not self.in_air and not self.active_toy:
                    self.action = "nudge"
                    self.action_timer = 4.5
                    self.set_bubble("Time to drink water & stretch! 💧", 4.5)
                    self._play_sound("nudge")
        elif telemetry.focus_tier == "idle":
            self._wellness_elapsed = 0.0

        # Active toy updates
        self._step_toys(dt, cursor_screen_pos)

        # Big jump immediately when a small un-maximized window overlaps another un-maximized window
        if self.movement_mode == "smart" and not self.is_dragging and not self.in_air:
            overlap = self.window_tracker.get_overlapping_small_window()
            if overlap is not None:
                if overlap.hwnd != self._last_overlap_hwnd and overlap.hwnd != self.current_ledge_hwnd:
                    self._last_overlap_hwnd = overlap.hwnd
                    self._big_jump_to_ledge(overlap, bubble="Big jump~!")
            else:
                self._last_overlap_hwnd = None

        # Physics / ledge riding / state machine
        if not self.is_dragging:
            self._step_physics(dt)
            self._step_behavior_state(dt, telemetry)

        # Derive paw cadence from distance traveled to avoid sliding at low speeds.
        if not self.in_air and not self.is_dragging:
            self._stride = (self._stride + abs(self.vx) * dt / (12 if self.action in ("run", "chase") else 8.5)) % math.tau
        self._mood_elapsed += dt
        if self._mood_elapsed >= 1.0:
            self.pet_profile.update_mood(self._mood_elapsed, self.action)
            self._mood_elapsed = 0.0
        # Build RenderState
        snap = self.pet_profile.snapshot()
        target_theme = aura_theme(
            target_theme, self.aura_mode, self.aura_intensity, self._pose_for_action(), snap["mood"],
            effective_tier == "very_focused", bool(self.active_toy) or self.action in ("play", "chase"),
            self._level_up_timer > 0 or self.action == "celebrate",
        )
        if self.current_theme.aura_strength < .01:
            self.current_theme = replace(self.current_theme, aura_inner=target_theme.aura_inner,
                                         aura_outer=target_theme.aura_outer)
        elif not target_theme.aura_strength:
            target_theme = replace(target_theme, aura_inner=self.current_theme.aura_inner,
                                   aura_outer=self.current_theme.aura_outer)
        self.current_theme = blend_themes(self.current_theme, target_theme, 1 - math.exp(-5 * dt))
        hearts_str = "♥" * snap["hearts"] if snap["hearts"] > 0 else "0♥"
        pill = f"{snap['display_name']} • Lv{snap['level']} • {hearts_str} • {snap['treats']} treats"
        bubble_alpha = 1.0
        if self._bubble_timer > 0.0 and self._bubble_timer < 0.4:
            bubble_alpha = self._bubble_timer / 0.4

        in_bed = self.feat("cozy_bed") and (self.action == "sleep")
        is_music = self.feat("music_grooving") and telemetry.is_music_playing and not telemetry.is_in_meeting

        self.render_state = RenderState(
            pose=self._pose_for_action(),
            aura_period=self.aura_period,
            aura_enabled=self.aura_mode != "off" and self.aura_intensity > 0,
            stride=self._stride,
            mood=snap["mood"],
            curious=snap["personality"] == "Curious",
            facing_left=self.facing_left,
            anim_time=self.anim_time,
            squash_x=self.squash_x,
            squash_y=self.squash_y,
            theme=self.current_theme,
            accessory=snap["equipped_hat"] if self.feat("hats_closet") else "none",
            is_blinking=self._blink_timer > 0.0,
            is_vocalizing=self._vocal_timer > 0.0,
            is_hovered=self.is_hovered,
            hover_amount=self._hover_amount,
            is_typing=self.feat("typing_sync") and telemetry.is_typing,
            is_music=is_music,
            in_bed=in_bed,
            treat_kind=self.active_treat if self.action in ("eat", "drink") else "",
            toy_kind=self.active_toy,
            toy_local_x=self.toy_local_x,
            toy_local_y=self.toy_local_y,
            yarn_angle=self._yarn_angle,
            gaze_x=self.gaze_x,
            gaze_y=self.gaze_y,
            bubble_text=self.bubble_text,
            bubble_alpha=bubble_alpha if self.bubble_text else 0.0,
            level_up_timer=self._level_up_timer,
            heart_burst_timer=self._heart_burst_timer,
            hover_pill_text=pill,
            xp_progress=snap["xp"] / max(1, snap["xp_next"]),
            top_safe_y=max(0.0, self.work_top - self.y),
        )
        return self.render_state

    def _pose_for_action(self) -> str:
        if self.is_dragging:
            return "dangle"
        if self.in_air:
            return "jump"
        return self.action

    def _step_toys(self, dt: float, cursor_screen_pos: tuple[float, float] | None) -> None:
        if not self.active_toy:
            return
        self._toy_timer -= dt
        if self._toy_timer <= 0.0:
            self.stop_toy()
            return

        if self.active_toy in ("laser", "feather"):
            if cursor_screen_pos is not None:
                cx = self.x + self.canvas_w * 0.5
                cy = self.y + self.canvas_h * 0.65
                tx = max(-self.canvas_w * 0.42, min(self.canvas_w * 0.42, cursor_screen_pos[0] - cx))
                ty = max(-self.canvas_h * 0.45, min(20.0, cursor_screen_pos[1] - cy))
                self.toy_local_x += (tx - self.toy_local_x) * min(1.0, dt * 14.0)
                self.toy_local_y += (ty - self.toy_local_y) * min(1.0, dt * 14.0)
                # Gently move toward cursor if movement is allowed
                if self.movement_mode != "stay" and not self.in_air:
                    dx = cursor_screen_pos[0] - cx
                    if abs(dx) > 35.0:
                        self.facing_left = dx < 0
                        self.vx = max(-180.0, min(180.0, dx * 1.4))
                    else:
                        self.vx = 0.0
            else:
                self.toy_local_x = math.sin(self.anim_time * 3.0) * 52.0
                self.toy_local_y = math.cos(self.anim_time * 4.2) * 14.0
        elif self.active_toy == "yarn":
            self._yarn_vy += 920.0 * dt
            self.toy_local_x += self._yarn_vx * dt
            self.toy_local_y += self._yarn_vy * dt
            self._yarn_angle += (self._yarn_vx * 0.06) * dt
            if self.toy_local_y > 0.0:
                self.toy_local_y = 0.0
                self._yarn_vy = -abs(self._yarn_vy) * 0.58
                self._yarn_vx *= 0.82
                if abs(self._yarn_vy) < 30.0:
                    self._yarn_vy = 0.0
            limit_x = self.canvas_w * 0.38
            if abs(self.toy_local_x) > limit_x:
                self.toy_local_x = math.copysign(limit_x, self.toy_local_x)
                self._yarn_vx = -self._yarn_vx * 0.75

    def _step_physics(self, dt: float) -> None:
        # Ride current window ledge if still valid
        if self.current_ledge_hwnd is not None and not self.in_air:
            ledge = self.window_tracker.get_ledge(self.current_ledge_hwnd)
            if ledge is None or self.movement_mode != "smart":
                self.current_ledge_hwnd = None
                self._last_ledge_rect = None
                self.in_air = True
            else:
                if self._last_ledge_rect is not None:
                    dx = ledge.left - self._last_ledge_rect[0]
                    dy = ledge.top - self._last_ledge_rect[1]
                    self.x += dx
                    self.y += dy
                self._last_ledge_rect = (ledge.left, ledge.top)
                self.y = ledge.top - self.canvas_h
                cat_cx = self.x + self.canvas_w * 0.5
                if cat_cx < ledge.left + 8.0 or cat_cx > ledge.right - 8.0:
                    self.current_ledge_hwnd = None
                    self._last_ledge_rect = None
                    self.in_air = True

        if self.in_air:
            prev_bottom = self.y + self.canvas_h
            self.vy += GRAVITY * dt
            self.x += self.vx * dt
            self.y += self.vy * dt

            impact = min(0.22, max(0.04, self.vy / 3200))
            # Check window ledge landings while falling
            if self.vy > 0.0 and self.movement_mode == "smart":
                cat_cx = self.x + self.canvas_w * 0.5
                new_bottom = self.y + self.canvas_h
                for ledge in self.window_tracker.get_ledges():
                    if ledge.left + 16.0 <= cat_cx <= ledge.right - 16.0:
                        if prev_bottom <= ledge.top + 14.0 and new_bottom >= ledge.top:
                            self.y = ledge.top - self.canvas_h
                            self.vy = 0.0
                            self.vx *= 0.25
                            self.in_air = False
                            self.current_ledge_hwnd = ledge.hwnd
                            self._last_ledge_rect = (ledge.left, ledge.top)
                            self.squash_x, self.squash_y = 1 + impact, 1 - impact * 0.9
                            if self.action == "jump":
                                self.action = "sit"
                                self.action_timer = 2.5
                            break

            # Taskbar ground collision
            ground_y = self._taskbar_top_y()
            if self.in_air and self.y >= ground_y:
                self.y = ground_y
                self.vy = 0.0
                self.vx = 0.0
                self.in_air = False
                self.squash_x, self.squash_y = 1 + impact, 1 - impact * 0.9
                if self.action == "jump":
                    self.action = "sit"
                    self.action_timer = 2.5
        else:
            # Smooth start/stop acceleration & deceleration on ground or ledge
            if self.movement_mode == "stay":
                self.target_vx = 0.0
                self.vx = 0.0
            elif self.action in ("walk", "run", "chase"):
                if abs(self.target_vx) < 1.0 and abs(self.vx) > 1.0:
                    self.target_vx = self.vx
                self.vx += (self.target_vx - self.vx) * (1 - math.exp(-dt * 10.0))
            else:
                self.target_vx = 0.0
                self.vx += (0.0 - self.vx) * min(1.0, dt * 14.0)

            if abs(self.vx) > 0.5:
                self.x += self.vx * dt
                if self.vx < -1.0:
                    self.facing_left = True
                elif self.vx > 1.0:
                    self.facing_left = False

                # Bounce at screen edges or ledge edges
                if self.x <= self.work_left:
                    self.x = self.work_left
                    self.vx = abs(self.vx)
                    self.target_vx = abs(self.target_vx)
                    self.facing_left = False
                elif self.x >= self.work_right - self.canvas_w:
                    self.x = self.work_right - self.canvas_w
                    self.vx = -abs(self.vx)
                    self.target_vx = -abs(self.target_vx)
                    self.facing_left = True

                if self.current_ledge_hwnd is not None:
                    ledge = self.window_tracker.get_ledge(self.current_ledge_hwnd)
                    if ledge is not None:
                        min_lx = max(self.work_left, ledge.left - self.canvas_w * 0.2)
                        max_lx = min(self.work_right - self.canvas_w, ledge.right - self.canvas_w * 0.8)
                        if self.x <= min_lx:
                            self.x = min_lx
                            self.vx = abs(self.vx)
                            self.target_vx = abs(self.target_vx)
                            self.facing_left = False
                        elif self.x >= max_lx:
                            self.x = max_lx
                            self.vx = -abs(self.vx)
                            self.target_vx = -abs(self.target_vx)
                            self.facing_left = True

        self._clamp_to_work_area()

    def _step_behavior_state(self, dt: float, telemetry: TelemetrySnapshot) -> None:
        if self.in_air or self.is_dragging:
            return

        manual_active = self.anim_time < self._manual_action_until
        is_working = telemetry.is_typing or telemetry.idle_seconds < WORK_PAUSE_SECONDS

        # While the user is actively working (< 2.5s since last keyboard/mouse input),
        # sit silently unless handling a direct user interaction (toy, treat, pet, celebrate, manual trick).
        if is_working:
            if (
                not manual_active
                and not self.active_toy
                and not self.active_treat
                and self.action not in ("petted", "celebrate", "nudge")
            ):
                if self.action != "sit":
                    self.squash_x, self.squash_y = 1.06, 0.94
                self.action = "sit"
                self.target_vx = 0.0
                self.vx = 0.0
                self.action_timer = 0.4
                self._was_working_quietly = True
                return
        elif self._was_working_quietly:
            # User paused for 2.5+ seconds -> wake up and start moving!
            self._was_working_quietly = False
            if self.action == "sit" and not self.active_toy and not self.active_treat:
                self._choose_next_action(telemetry, force_move=True)
                return

        # Idle tier gently curls kitten to sleep
        if telemetry.focus_tier == "idle" and self.action not in ("sleep", "eat", "drink", "petted", "celebrate"):
            self.vx = 0.0
            self.action = "sleep"
            self.action_timer = 10.0
            return

        self.action_timer -= dt
        if self.action_timer > 0.0:
            return

        # Pick next autonomous behavior
        self.active_treat = ""
        self._choose_next_action(telemetry)

    def _choose_next_action(self, telemetry: TelemetrySnapshot, force_move: bool = False) -> None:
        if self.active_toy:
            self.action = "chase" if self.active_toy in ("laser", "feather") else "play"
            self.action_timer = 3.0
            return

        hour = time.localtime().tm_hour
        late_night = hour >= 22 or hour < 6

        if self.movement_mode == "stay":
            choices = [("sit", 50), ("stretch", 20), ("sleep", 30 if late_night else 20)]
        elif force_move:
            # After 2-3s work pause, immediately start moving (walk or small jump)
            choices = [("walk", 65), ("jump", 20), ("stretch", 15)]
        else:
            tier = telemetry.focus_tier
            if tier == "very_focused":
                choices = [("walk", 40), ("sit", 30), ("stretch", 15), ("jump", 15)]
            elif tier == "distracted":
                choices = [("walk", 35), ("run", 20), ("jump", 20), ("sit", 15), ("stretch", 10)]
            elif tier == "idle":
                choices = [("sleep", 70), ("sit", 20), ("stretch", 10)]
            else:
                choices = [
                    ("walk", 42),
                    ("sit", 26),
                    ("jump", 14),
                    ("stretch", 10),
                    ("sleep", 8),
                ]

        memory = self.pet_profile.snapshot()
        preferences = {
            "Playful": {"jump": 2.2, "run": 2.0, "walk": 1.2},
            "Sleepy": {"sleep": 3.5, "stretch": 1.7, "jump": 0.4},
            "Curious": {"walk": 1.5, "jump": 1.2},
            "Affectionate": {"sit": 2.0, "stretch": 1.5},
        }[memory["personality"]]
        if memory["mood"] == "Drowsy" and not force_move:
            preferences.update(sleep=6, run=0.2, jump=0.3)
            if not any(name == "sleep" for name, _ in choices):
                choices.append(("sleep", 12))
        elif memory["mood"] == "Delighted":
            preferences["jump"] = preferences.get("jump", 1) * 1.5
        names, weights = zip(*choices)
        weights = [weight * preferences.get(name, 1) for name, weight in choices]
        chosen = random.choices(names, weights=weights, k=1)[0]

        if chosen == "jump":
            self.trigger_jump(vx=random.choice((-55.0, 55.0)), vy=SMALL_JUMP_VY)
            return

        self.action = chosen
        if chosen == "walk":
            self.target_vx = random.choice((-68.0, 68.0))
            if memory["personality"] == "Affectionate" and abs(self.gaze_x) > 0.3:
                self.target_vx = math.copysign(58, -self.gaze_x if self.facing_left else self.gaze_x)
            self.facing_left = self.target_vx < 0
            self.action_timer = random.uniform(2.5, 5.5)
        elif chosen == "run":
            self.target_vx = random.choice((-135.0, 135.0))
            self.facing_left = self.target_vx < 0
            self.action_timer = random.uniform(1.8, 3.2)
        elif chosen == "sleep":
            self.target_vx = 0.0
            self.action_timer = random.uniform(8.0, 16.0)
        elif chosen == "stretch":
            self.target_vx = 0.0
            self.action_timer = 2.8
        elif chosen == "coding":
            self.target_vx = 0.0
            self.action_timer = random.uniform(3.5, 6.5)
        else:
            self.target_vx = 0.0
            self.action_timer = random.uniform(2.5, 5.0)
