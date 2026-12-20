"""Transparent overlay window, tray icon, context menu, and DesktopCatOverlayApp."""

from __future__ import annotations

import gc
import math
import time
from typing import Callable

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QAction, QActionGroup, QCursor, QMouseEvent, QPainter, QPaintEvent
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from .behavior import ChibiCatBrain
from .cat_config import (
    SettingsManager,
    clear_signals,
    get_data_dir,
    consume_signal,
    is_pet_autostart_registered,
    set_pet_autostart,
)
from .chibi_renderer import ChibiKawaiiRenderer
from .control_panel import KittenControlPanel, NEON_DARK_QSS, build_kitten_icon
from .pet_state import CLOSET_ITEMS, PetProfileManager
from .sounds import CatSoundPlayer


_ACCESSORY_EMOJI = {
    "none": "🚫", "bowtie": "🎀", "sprout": "🌱", "scarf": "🧣",
    "party": "🥳", "shades": "😎", "wizard": "🧙", "crown": "👑",
}


class ChibiCatWindow(QWidget):
    """Frameless, transparent, always-on-top overlay hosting the chibi kitten."""

    def __init__(
        self,
        brain: ChibiCatBrain,
        renderer: ChibiKawaiiRenderer,
        settings: SettingsManager,
        pet_profile: PetProfileManager,
        on_open_panel: Callable[[], None] | None = None,
        on_settings_changed: Callable[[], None] | None = None,
        on_quit: Callable[[], None] | None = None,
        autostart_setter: Callable[[bool], bool] = set_pet_autostart,
        autostart_checker: Callable[[], bool] = is_pet_autostart_registered,
    ) -> None:
        super().__init__()
        self.brain = brain
        self.renderer = renderer
        self.settings = settings
        self.pet_profile = pet_profile
        self._on_open_panel = on_open_panel
        self._on_settings_changed = on_settings_changed
        self._on_quit = on_quit
        self._autostart_setter = autostart_setter
        self._autostart_checker = autostart_checker

        self.setWindowTitle("GingerKitten")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        cw, ch = self.renderer.get_canvas_size()
        self.setFixedSize(cw, ch)
        self._signal_dir = get_data_dir()
        self._next_error = 0.
        self._display = None
        self._sync_screen_geometry()
        self.brain.center_on_screen()
        self.move(int(round(self.brain.x)), int(round(self.brain.y)))

        # Mouse interaction tracking
        self._left_pressed = False
        self._press_global_pos = QPoint()
        self._drag_started = False
        self._ignore_next_release = False
        self._last_move_ts = time.monotonic()

        # Main animation timer & timers for signals/raise
        self._last_tick_ts = time.monotonic()
        self._signal_accum = 0.0
        self._raise_accum = 0.0
        self._current_interval_ms = 16

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._on_tick)

    def start_loop(self) -> None:
        self._last_tick_ts = time.monotonic()
        self._timer.start()

    def stop_loop(self) -> None:
        self._timer.stop()

    def _sync_screen_geometry(self, screen=None):
        screens = QApplication.screens()
        if screen not in screens:
            screen = self._display if self._display in screens else QApplication.primaryScreen()
        if screen is None:
            return
        changed = screen != self._display
        self._display = screen
        avail = screen.availableGeometry()
        origin = screen.geometry().topLeft()
        grounded = not (self.brain.is_dragging or self.brain.in_air or self.brain.current_ledge_hwnd)
        self.brain.update_work_area(
            avail.x(), avail.y(), avail.x() + avail.width(), avail.y() + avail.height(),
            screen.devicePixelRatio(), (origin.x(), origin.y()),
        )
        if changed and not self.brain.is_dragging:
            self.brain.center_on_screen()
        elif grounded:
            self.brain.y = self.brain.work_bottom - self.brain.canvas_h

    def _move_to_display(self, screen):
        self._sync_screen_geometry(screen)
        self.brain.center_on_screen()
        self.move(round(self.brain.x), round(self.brain.y))

    def _log_error(self):
        import logging
        now = time.monotonic()
        if now >= self._next_error:
            logging.getLogger("GingerKitten").exception("Overlay update failed")
            self._next_error = now + 30

    def reload_size(self) -> None:
        size_name = str(self.settings.get("pet_size", "medium"))
        cw, ch = self.renderer.set_size(size_name)
        self.setFixedSize(cw, ch)
        self.brain.update_canvas_dimensions(cw, ch)
        self.move(int(round(self.brain.x)), int(round(self.brain.y)))
        self.update()

    def _on_tick(self) -> None:
        try:
            now = time.monotonic()
            raw_dt = now - self._last_tick_ts
            self._last_tick_ts = now
            dt = max(0.004, min(0.18, raw_dt))

            # Signal file check every ~0.6 s
            self._signal_accum += dt
            if self._signal_accum >= 0.6:
                self._signal_accum = 0.0
                if consume_signal("kitten.stop", self._signal_dir):
                    if self._on_quit is not None:
                        self._on_quit()
                    return
                if consume_signal("kitten.center", self._signal_dir):
                    self._move_to_display(QApplication.screenAt(QCursor.pos()))

            # Re-raise every ~3 s to stay reliably above taskbar
            self._raise_accum += dt
            if self._raise_accum >= 3.0:
                self._raise_accum = 0.0
                self._sync_screen_geometry()
                if self.isVisible():
                    self.raise_()

            cpos = QCursor.pos()
            self.brain.step(dt, cursor_screen_pos=(float(cpos.x()), float(cpos.y())))

            nx = int(round(self.brain.x))
            ny = int(round(self.brain.y))
            if nx != self.x() or ny != self.y():
                self.move(nx, ny)

            target_ms = int(1000 / self.brain.desired_fps())
            if target_ms != self._current_interval_ms:
                self._current_interval_ms = target_ms
                self._timer.setInterval(target_ms)

            self.update()
        except Exception:
            self._log_error()

    def paintEvent(self, _event: QPaintEvent) -> None:
        try:
            painter = QPainter(self)
            try:
                self.renderer.render(painter, self.brain.render_state)
            finally:
                painter.end()
        except Exception:
            self._log_error()

    # ------------------------------------------------------------------
    # Mouse Interactions
    # ------------------------------------------------------------------
    def enterEvent(self, event) -> None:
        self.brain.is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.brain.is_hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        btn = event.button()
        gpos = event.globalPosition().toPoint()
        if btn == Qt.MouseButton.LeftButton:
            self._left_pressed = True
            self._drag_started = False
            self._ignore_next_release = False
            self._press_global_pos = gpos
            self._last_move_ts = time.monotonic()
            event.accept()
            return
        if btn == Qt.MouseButton.MiddleButton:
            self.brain.feed_treat("fish")
            self.update()
            event.accept()
            return
        if btn == Qt.MouseButton.RightButton:
            self._show_context_menu(gpos)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._left_pressed:
            gpos = event.globalPosition().toPoint()
            if not self._drag_started:
                dist = math.hypot(gpos.x() - self._press_global_pos.x(), gpos.y() - self._press_global_pos.y())
                if dist >= 6.0:
                    self._drag_started = True
                    self.brain.start_drag(float(self._press_global_pos.x()), float(self._press_global_pos.y()))
            if self._drag_started:
                now = time.monotonic()
                dt = max(0.004, min(0.08, now - self._last_move_ts))
                self._last_move_ts = now
                target = QApplication.screenAt(gpos)
                if target and target != self._display:
                    self._sync_screen_geometry(target)
                self.brain.move_drag(float(gpos.x()), float(gpos.y()), dt=dt)
                self.move(int(round(self.brain.x)), int(round(self.brain.y)))
                self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._left_pressed:
            self._left_pressed = False
            if self._drag_started:
                self._drag_started = False
                self.brain.end_drag()
            elif not self._ignore_next_release:
                self.brain.pet_cat()
            self._ignore_next_release = False
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._ignore_next_release = True
            self._drag_started = False
            self.brain.start_orb_play()
            self.update()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    # ------------------------------------------------------------------
    # Rich Context Menu
    # ------------------------------------------------------------------
    def build_context_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setStyleSheet(NEON_DARK_QSS)

        snap = self.pet_profile.snapshot()
        hearts_str = "♥" * snap["hearts"] + "♡" * (5 - snap["hearts"])
        header = QAction(
            f"{snap['display_name']} • Lv {snap['level']} {snap['title']} • {snap['xp']}/{snap['xp_next']} XP • {hearts_str}",
            menu,
        )
        header.setEnabled(False)
        menu.addAction(header)

        tier = self.brain.telemetry.get_snapshot().focus_tier.replace("_", " ").title()
        status_act = QAction(f"Focus: {tier}  |  Treat Jar: {snap['treats']} treats", menu)
        status_act.setEnabled(False)
        menu.addAction(status_act)
        menu.addSeparator()

        open_panel_act = menu.addAction("⚙️  Open Kitten Control Panel & Settings...")
        open_panel_act.triggered.connect(lambda: self._on_open_panel() if self._on_open_panel else None)

        # Feed Treat submenu
        feed_menu = menu.addMenu("🍽️  Feed Treat")
        feed_menu.addAction("🐟  Salmon Fish (+15 XP)").triggered.connect(lambda: self.brain.feed_treat("fish"))
        feed_menu.addAction("🥛  Warm Milk (+15 XP)").triggered.connect(lambda: self.brain.feed_treat("milk"))
        feed_menu.addAction("🍪  Catnip Cookie (+15 XP)").triggered.connect(lambda: self.brain.feed_treat("cookie"))

        # Toys & Tricks submenu
        tricks_menu = menu.addMenu("🧸  Toys & Tricks")
        tricks_menu.addAction("🔴  Laser Pointer").triggered.connect(lambda: self.brain.do_trick("laser"))
        tricks_menu.addAction("🪶  Feather Wand").triggered.connect(lambda: self.brain.do_trick("feather"))
        tricks_menu.addAction("🛑  Stop Toy").triggered.connect(lambda: self.brain.stop_toy())
        tricks_menu.addAction("🧶  Toss Yarn Ball (+8 XP)").triggered.connect(lambda: self.brain.do_trick("play"))
        tricks_menu.addSeparator()
        tricks_menu.addAction("🪟  Hop onto Window").triggered.connect(lambda: self.brain.do_trick("hop_window"))
        tricks_menu.addAction("🚀  Boing Jump").triggered.connect(lambda: self.brain.do_trick("jump"))
        tricks_menu.addAction("😺  Cute Meow").triggered.connect(lambda: self.brain.do_trick("meow"))
        tricks_menu.addAction("🛏️  Curl Up on Bed").triggered.connect(lambda: self.brain.do_trick("bed_nap"))
        tricks_menu.addAction("🙆  Big Stretch").triggered.connect(lambda: self.brain.do_trick("stretch"))
        tricks_menu.addAction("🌸  Preview Sakura Colour").triggered.connect(lambda: self.brain.do_trick("preview_flow"))

        # Hats & Accessories Closet submenu
        closet_menu = menu.addMenu("🎩  Hats & Accessories Closet")
        hat_group = QActionGroup(closet_menu)
        hat_group.setExclusive(True)
        for hat_id, label, req_lvl in CLOSET_ITEMS:
            unlocked = self.pet_profile.is_hat_unlocked(hat_id)
            icon = _ACCESSORY_EMOJI.get(hat_id, "🎩")
            label = f"{icon}  {label}"
            act = QAction(label if unlocked else f"{label} [Lv {req_lvl}]", closet_menu)
            act.setCheckable(True)
            act.setChecked(snap["equipped_hat"] == hat_id)
            act.setEnabled(unlocked)
            act.triggered.connect(lambda _chk=False, hid=hat_id: self.brain.equip_accessory(hid))
            hat_group.addAction(act)
            closet_menu.addAction(act)
        closet_menu.addSeparator()
        unlock_act = QAction("🔓  Unlock all", closet_menu)
        unlock_act.setCheckable(True)
        unlock_act.setChecked(bool(snap.get("unlock_all_hats", False)))
        unlock_act.toggled.connect(self._toggle_unlock_all)
        closet_menu.addAction(unlock_act)

        # Fur Color Theme submenu
        fur_menu = menu.addMenu("🎨  Fur Color Theme")
        fur_group = QActionGroup(fur_menu)
        fur_group.setExclusive(True)
        cur_fur = self.settings.get("fur_theme_mode", "auto")
        for fid, flabel in (("auto", "🔄  Auto (Follows Focus)"), ("ginger", "🐈  Classic Ginger"), ("sakura", "🌸  Snowy Sakura")):
            act = QAction(flabel, fur_menu)
            act.setCheckable(True)
            act.setChecked(cur_fur == fid)
            act.triggered.connect(lambda _chk=False, v=fid: self._apply_setting("fur_theme_mode", v))
            fur_group.addAction(act)
            fur_menu.addAction(act)

        # Movement Mode submenu
        move_menu = menu.addMenu("🐾  Movement Mode")
        move_group = QActionGroup(move_menu)
        move_group.setExclusive(True)
        cur_move = self.settings.get("pet_movement_mode", "smart")
        for mid, mlabel in (
            ("smart", "🧠  Smart (Taskbar + Windows)"),
            ("taskbar_only", "🚶  Taskbar Only"),
            ("stay", "📍  Stay Put"),
        ):
            act = QAction(mlabel, move_menu)
            act.setCheckable(True)
            act.setChecked(cur_move == mid)
            act.triggered.connect(lambda _chk=False, v=mid: self._apply_setting("pet_movement_mode", v))
            move_group.addAction(act)
            move_menu.addAction(act)

        # Kitten Size submenu
        size_menu = menu.addMenu("📏  Kitten Size")
        size_group = QActionGroup(size_menu)
        size_group.setExclusive(True)
        cur_size = self.settings.get("pet_size", "medium")
        for sid, slabel in (("small", "🐣  Small"), ("medium", "🐱  Medium"), ("large", "🦁  Large")):
            act = QAction(slabel, size_menu)
            act.setCheckable(True)
            act.setChecked(cur_size == sid)
            act.triggered.connect(lambda _chk=False, v=sid: self._apply_setting("pet_size", v))
            size_group.addAction(act)
            size_menu.addAction(act)

        menu.addSeparator()
        mute_act = QAction("🔇  Mute Sounds", menu)
        mute_act.setCheckable(True)
        mute_act.setChecked(bool(self.settings.get("pet_muted", False)))
        mute_act.toggled.connect(lambda chk: self._apply_setting("pet_muted", chk))
        menu.addAction(mute_act)

        autostart_act = QAction("🚀  Auto-start on Windows Login", menu)
        autostart_act.setCheckable(True)
        autostart_act.setChecked(self._autostart_checker() or bool(self.settings.get("pet_auto_start_enabled", False)))
        autostart_act.toggled.connect(self._toggle_autostart)
        menu.addAction(autostart_act)

        if len(QApplication.screens()) > 1:
            displays = menu.addMenu("🖥️  Move to display")
            for index, screen in enumerate(QApplication.screens(), 1):
                action = displays.addAction(f"🖥️  {index}  {screen.name()}")
                action.triggered.connect(lambda checked=False, target=screen: self._move_to_display(target))
        menu.addAction("🎯  Center Kitten on Taskbar").triggered.connect(self._center_now)
        menu.addSeparator()
        quit_act = menu.addAction("🚪  Quit")
        quit_act.setObjectName("quit_kitten")
        quit_act.triggered.connect(lambda: self._on_quit() if self._on_quit else None)
        return menu

    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = self.build_context_menu()
        menu.exec(global_pos)

    def _apply_setting(self, key: str, value: object) -> None:
        self.settings.set(key, value, save_now=True)
        if self._on_settings_changed is not None:
            self._on_settings_changed()

    def _toggle_unlock_all(self, checked: bool) -> None:
        self.pet_profile.set_unlock_all_hats(checked)
        if self._on_settings_changed is not None:
            self._on_settings_changed()

    def _toggle_autostart(self, checked: bool) -> None:
        self._autostart_setter(checked)
        self._apply_setting("pet_auto_start_enabled", checked)

    def _center_now(self) -> None:
        self._sync_screen_geometry()
        self.brain.center_on_screen()
        self.move(int(round(self.brain.x)), int(round(self.brain.y)))
        self.update()


class DesktopCatOverlayApp:
    """Top-level coordinator wiring brain, renderer, overlay window, tray icon, and control panel."""

    def __init__(
        self,
        app: QApplication,
        settings: SettingsManager | None = None,
        pet_profile: PetProfileManager | None = None,
        start_sensors: bool = True,
        autostart_setter: Callable[[bool], bool] = set_pet_autostart,
        autostart_checker: Callable[[], bool] = is_pet_autostart_registered,
    ) -> None:
        self.app = app
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setApplicationName("GingerKitten")
        self.app.setWindowIcon(build_kitten_icon())

        self.settings = settings or SettingsManager()
        self.pet_profile = pet_profile or PetProfileManager()
        self.sounds = CatSoundPlayer(muted=bool(self.settings.get("pet_muted", False)))
        self.renderer = ChibiKawaiiRenderer(str(self.settings.get("pet_size", "medium")))

        cw, ch = self.renderer.get_canvas_size()
        self.brain = ChibiCatBrain(
            canvas_w=cw,
            canvas_h=ch,
            sound_player=self.sounds,
            movement_mode=str(self.settings.get("pet_movement_mode", "smart")),
            settings=self.settings,
            pet_profile=self.pet_profile,
        )
        # Wire meeting-aware muting into sound player
        self.sounds._in_meeting_fn = lambda: self.brain.telemetry.get_snapshot().is_in_meeting

        self.control_panel = KittenControlPanel(
            settings=self.settings,
            pet_profile=self.pet_profile,
            brain=self.brain,
            on_settings_changed=self.on_settings_changed,
            on_center_requested=self._center_kitten,
            autostart_setter=autostart_setter,
            autostart_checker=autostart_checker,
        )

        self.window = ChibiCatWindow(
            brain=self.brain,
            renderer=self.renderer,
            settings=self.settings,
            pet_profile=self.pet_profile,
            on_open_panel=self.open_control_panel,
            on_settings_changed=self.on_settings_changed,
            on_quit=self.shutdown,
            autostart_setter=autostart_setter,
            autostart_checker=autostart_checker,
        )

        self.tray_icon: QSystemTrayIcon | None = None
        self._setup_tray()

        self._closed = False
        self._checkpoint = QTimer(self.window)
        self._checkpoint.setInterval(30000)
        self._checkpoint.timeout.connect(self._save_progress)
        if start_sensors:
            self.brain.start_sensors()

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(build_kitten_icon(), self.app)
        tray.setToolTip("GingerKitten — Desktop Companion")

        menu = QMenu()
        menu.setStyleSheet(NEON_DARK_QSS)
        menu.addAction("Open Control Panel").triggered.connect(self.open_control_panel)
        menu.addAction("Center Kitten on Taskbar").triggered.connect(self._center_kitten)
        menu.addSeparator()
        menu.addAction("Feed Salmon").triggered.connect(lambda: self.brain.feed_treat("fish"))
        menu.addAction("Serve Milk").triggered.connect(lambda: self.brain.feed_treat("milk"))
        menu.addAction("Toggle Laser").triggered.connect(lambda: self.brain.toggle_laser_pointer())
        menu.addSeparator()
        menu.addAction("Quit").triggered.connect(self.shutdown)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self.tray_icon = tray

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_control_panel()

    def open_control_panel(self) -> None:
        self.control_panel.refresh_from_state()
        self.control_panel.show()
        self.control_panel.raise_()
        self.control_panel.activateWindow()

    def _center_kitten(self) -> None:
        self.window._center_now()

    def on_settings_changed(self) -> None:
        self.brain._reload_features()
        self.window.reload_size()
        self.control_panel.refresh_from_state()

    def start(self) -> None:
        clear_signals()
        self.app.aboutToQuit.connect(self._finish)
        self._checkpoint.start()
        memory = self.pet_profile.snapshot()
        if memory["last_seen"] and time.time() - memory["last_seen"] > 3600:
            self.brain.set_bubble("More yarn?" if memory["games"] > memory["pets"] else "Welcome back!", 3)
        self.window.show()
        self.window.start_loop()
        # Reduce GC pauses during steady-state rendering
        gc.collect()
        if hasattr(gc, "freeze"):
            gc.freeze()
        gc.set_threshold(20000, 20, 20)

    def _save_progress(self):
        delta = self.brain.telemetry.consume_productive_seconds()
        if delta:
            self.pet_profile.add_productive_seconds(delta, self.brain.feat("friendship_xp"))
        self.pet_profile.flush()
        if self.pet_profile.save_failed:
            self.brain.set_bubble("Can't save progress", 4)

    def _finish(self):
        if self._closed:
            return
        self._closed = True
        self._checkpoint.stop()
        self.window.stop_loop()
        self.brain.stop_sensors()
        self.pet_profile.update_mood(0, self.brain.action)
        self._save_progress()

    def shutdown(self) -> None:
        try:
            self._finish()
            self.sounds.stop()
            if self.tray_icon is not None:
                self.tray_icon.hide()
            self.control_panel.allow_close()
            self.control_panel.close()
            self.window.close()
            clear_signals()
        finally:
            self.app.quit()
