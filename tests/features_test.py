"""Offscreen end-to-end feature test, soak test, and static API audit for GingerKitten."""

from __future__ import annotations

import ast
import os
import random
import sys
import tempfile
import traceback
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QEnterEvent, QImage, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QLineEdit,
    QMenu,
    QPushButton,
)

from cat_pkg.cat_config import FEATURE_LABELS, SettingsManager, set_data_dir_override
from cat_pkg.local_telemetry import TelemetrySnapshot
from cat_pkg.pet_state import CLOSET_ITEMS, PetProfileManager
from cat_pkg.sounds import generate_all_sounds
from cat_pkg.window import DesktopCatOverlayApp
from cat_pkg.window_tracker import WindowLedge


def run_static_api_audit(overlay: DesktopCatOverlayApp) -> list[str]:
    """Parse window.py and control_panel.py via AST and verify every called method/attribute exists."""
    targets = {
        "brain": overlay.brain,
        "renderer": overlay.renderer,
        "sounds": overlay.sounds,
        "sound_player": overlay.sounds,
        "telemetry": overlay.brain.telemetry,
        "pet_profile": overlay.pet_profile,
    }
    checked: list[str] = []
    missing: list[str] = []

    for rel_path in ("cat_pkg/window.py", "cat_pkg/control_panel.py"):
        src_path = PROJECT_ROOT / rel_path
        tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=str(src_path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Attribute):
                continue
            target_name: str | None = None
            if isinstance(node.value, ast.Name) and node.value.id in targets:
                target_name = node.value.id
            elif (
                isinstance(node.value, ast.Attribute)
                and isinstance(node.value.value, ast.Name)
                and node.value.value.id == "self"
                and node.value.attr in targets
            ):
                target_name = node.value.attr
            elif (
                isinstance(node.value, ast.Attribute)
                and isinstance(node.value.value, ast.Attribute)
                and isinstance(node.value.value.value, ast.Name)
                and node.value.value.value.id == "self"
                and node.value.value.attr == "brain"
                and node.value.attr == "telemetry"
            ):
                target_name = "telemetry"

            if target_name is not None:
                obj = targets[target_name]
                label = f"{rel_path}:{node.lineno} {target_name}.{node.attr}"
                checked.append(label)
                if not hasattr(obj, node.attr):
                    missing.append(label)

    assert not missing, f"Static API audit found missing attributes/methods: {missing}"
    assert len(checked) >= 25, f"Expected >=25 audited API references, got {len(checked)}"
    return checked


def _walk_and_trigger_menu(menu: QMenu, triggered: list[str]) -> None:
    """Recursively trigger all enabled, non-Quit actions in a QMenu."""
    for act in menu.actions():
        sub = act.menu()
        if sub is not None:
            _walk_and_trigger_menu(sub, triggered)
            continue
        text = act.text().strip()
        if not text or not act.isEnabled() or act.isSeparator():
            continue
        if act.objectName() == "quit_kitten" or text.lower() == "quit":
            continue
        triggered.append(text)
        act.trigger()


def main() -> int:
    caught_exceptions: list[str] = []

    def _fail_excepthook(exc_type, exc_value, exc_tb) -> None:
        tb = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        caught_exceptions.append(tb)
        print(tb, file=sys.stderr)

    sys.excepthook = _fail_excepthook

    with tempfile.TemporaryDirectory(prefix="gingerkitten_test_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        set_data_dir_override(tmp_path)

        # Stub registry autostart so tests never touch HKCU
        stub_autostart_state = {"enabled": False, "calls": 0}

        def stub_set_autostart(enabled: bool) -> bool:
            stub_autostart_state["calls"] += 1
            stub_autostart_state["enabled"] = bool(enabled)
            return True

        def stub_is_autostart() -> bool:
            return stub_autostart_state["enabled"]

        app = QApplication.instance() or QApplication(sys.argv[:1])
        settings = SettingsManager(tmp_path / "kitten_settings.json")
        profile = PetProfileManager(tmp_path / "pet_profile.json")
        # Generate sounds into temp data dir so sound playback paths are real
        wavs = generate_all_sounds(tmp_path / "sounds", overwrite=False)
        assert len(wavs) >= 16, f"Expected >=16 WAV files, got {len(wavs)}"

        overlay = DesktopCatOverlayApp(
            app=app,
            settings=settings,
            pet_profile=profile,
            start_sensors=False,
            autostart_setter=stub_set_autostart,
            autostart_checker=stub_is_autostart,
        )
        overlay.sounds._sounds_dir = tmp_path / "sounds"
        overlay.window.show()
        app.processEvents()

        # 1. Static API Audit
        audited = run_static_api_audit(overlay)
        print(f"[PASS] Static API audit verified {len(audited)} references")

        win = overlay.window
        brain = overlay.brain
        brain.window_tracker.set_test_ledges(
            [WindowLedge(hwnd=101, left=120.0, top=280.0, right=820.0, bottom=780.0, title="Test Editor")]
        )

        # Helper to render current state offscreen to verify no QPainter errors
        def render_frame() -> None:
            cw, ch = overlay.renderer.get_canvas_size()
            img = QImage(cw, ch, QImage.Format.Format_ARGB32)
            img.fill(0)
            p = QPainter(img)
            overlay.renderer.render(p, brain.render_state)
            p.end()

        # 2. Mouse interactions via QTest: hover, left-click, drag-drop, double-click, middle-click
        center_pt = QPoint(win.width() // 2, win.height() // 2)
        enter_ev = QEnterEvent(QPointF(center_pt), QPointF(center_pt), QPointF(win.mapToGlobal(center_pt)))
        QApplication.sendEvent(win, enter_ev)
        assert brain.is_hovered is True, "Hover enter did not set brain.is_hovered"
        brain.step(0.016)
        render_frame()

        leave_ev = QEvent(QEvent.Type.Leave)
        QApplication.sendEvent(win, leave_ev)
        assert brain.is_hovered is False, "Hover leave did not clear brain.is_hovered"

        # Left-click -> pet (+4 XP)
        xp_before = profile.snapshot()["xp"]
        QTest.mouseClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center_pt)
        app.processEvents()
        assert brain.action == "petted", f"Expected petted, got {brain.action}"
        assert profile.snapshot()["xp"] >= xp_before + 4 or profile.snapshot()["level"] > 1

        # Drag-and-drop (>= 6 px) -> dangle -> release -> jump/drop
        QTest.mousePress(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center_pt)
        QTest.mouseMove(win, center_pt + QPoint(24, -40))
        app.processEvents()
        assert brain.is_dragging is True, "Mouse drag >= 6 px did not start drag"
        assert brain.action == "dangle"
        brain.step(0.016)
        render_frame()
        QTest.mouseRelease(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center_pt + QPoint(24, -40))
        app.processEvents()
        assert brain.is_dragging is False
        assert brain.in_air is True

        # Double-click -> yarn ball (+8 XP)
        QTest.mouseDClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center_pt)
        app.processEvents()
        assert brain.active_toy == "yarn"
        brain.step(0.016)
        render_frame()

        # Middle-click -> drop salmon treat
        profile.add_treats(5)
        QTest.mouseClick(win, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, center_pt)
        app.processEvents()
        assert brain.active_treat == "fish"
        brain.step(0.016)
        render_frame()
        print("[PASS] Mouse interactions (hover, click, drag-drop, double-click, middle-click)")

        # 3. Every food
        profile.add_treats(10)
        for food in ("fish", "milk", "cookie"):
            ok = brain.feed_treat(food)
            assert ok, f"feed_treat({food!r}) returned False"
            brain.step(0.016)
            render_frame()
        print("[PASS] All treat foods (fish, milk, cookie)")

        # 4. Every do_trick name
        trick_names = (
            "jump",
            "hop_window",
            "laser",
            "feather",
            "bed_nap",
            "play",
            "meow",
            "coding",
            "stretch",
            "preview_flow",
            "feed_fish",
            "feed_milk",
            "feed_cookie",
        )
        for trick in trick_names:
            profile.add_treats(2)
            brain.do_trick(trick)
            brain.step(0.016)
            render_frame()
        print(f"[PASS] All {len(trick_names)} do_trick commands")

        # 5. Centering
        brain.x = -500.0
        brain.y = -500.0
        brain.center_on_screen()
        assert brain.work_left <= brain.x <= brain.work_right - brain.canvas_w
        assert brain.work_top <= brain.y <= brain.work_bottom - brain.canvas_h

        # 6. Every accessory
        profile.set_unlock_all_hats(True)
        for hat_id, _lbl, _lvl in CLOSET_ITEMS:
            assert brain.equip_accessory(hat_id), f"Failed to equip {hat_id}"
            brain.step(0.016)
            render_frame()
        print(f"[PASS] All {len(CLOSET_ITEMS)} accessories")

        # 7. All fur themes, sizes, movement modes, and mute
        for fur in ("auto", "ginger", "sakura"):
            settings.set("fur_theme_mode", fur)
            overlay.on_settings_changed()
            brain.step(0.05)
            render_frame()

        for sz in ("small", "medium", "large"):
            settings.set("pet_size", sz)
            overlay.on_settings_changed()
            brain.step(0.016)
            render_frame()

        for mode in ("smart", "taskbar_only", "stay"):
            settings.set("pet_movement_mode", mode)
            overlay.on_settings_changed()
            brain.step(0.05)
            render_frame()
        settings.set("pet_movement_mode", "smart")
        overlay.on_settings_changed()

        settings.set("pet_muted", True)
        overlay.on_settings_changed()
        assert overlay.sounds.is_muted() is True
        assert overlay.sounds.play("meow_sweet", force=True) is False
        settings.set("pet_muted", False)
        overlay.on_settings_changed()
        assert overlay.sounds.is_muted() is False
        print("[PASS] Fur themes, sizes, movement modes, and mute")

        # 8. Focus tiers, meeting, typing, and music flags
        tier_cases = [
            TelemetrySnapshot(focus_tier="good_focus", is_typing=True, typing_cps=4.2),
            TelemetrySnapshot(focus_tier="very_focused", is_music_playing=True),
            TelemetrySnapshot(focus_tier="distracted"),
            TelemetrySnapshot(focus_tier="idle", idle_seconds=220.0),
            TelemetrySnapshot(focus_tier="good_focus", is_in_meeting=True, is_music_playing=True),
        ]
        for snap in tier_cases:
            brain.telemetry.set_test_override(snap)
            for _ in range(5):
                brain.step(0.05)
            render_frame()
            if snap.is_in_meeting:
                assert overlay.sounds.play("meow_sweet", force=True) is False, "Should stay silent in meeting"
        brain.telemetry.set_test_override(None)
        print("[PASS] Focus tiers, meeting mute, typing sync, and music flags")

        # 8b. Work-quiet / 2.5s pause movement / small jumps / small-over-large window big jump
        settings.set("pet_size", "medium")
        overlay.on_settings_changed()
        brain.center_on_screen()
        brain.active_toy = ""
        brain.active_treat = ""
        brain._manual_action_until = 0.0
        brain.action = "walk"
        brain.vx = 68.0
        brain.telemetry.set_test_override(TelemetrySnapshot(focus_tier="good_focus", idle_seconds=0.5))
        brain.step(0.016)
        assert brain.action == "sit" and brain.vx == 0.0, "Kitten should sit silently while user is working"

        # Stop working for > 2.5 seconds -> kitten wakes and starts moving
        brain.telemetry.set_test_override(TelemetrySnapshot(focus_tier="good_focus", idle_seconds=3.0))
        brain.step(0.016)
        assert brain.action in ("walk", "jump", "stretch") or brain.in_air, f"Expected movement after 3s pause, got {brain.action}"

        # Normal autonomous/manual trigger_jump uses small jump impulse (no long leaps)
        brain.center_on_screen()
        brain.trigger_jump(vx=60.0)
        assert brain.in_air and abs(brain.vy) <= 360.0, f"Expected small jump vy <= 360, got {brain.vy}"
        for _ in range(100):
            brain.step(0.016)

        # Two overlapping un-maximized windows where top window is smaller -> immediate big jump even while working
        brain.center_on_screen()
        brain.telemetry.set_test_override(TelemetrySnapshot(focus_tier="good_focus", idle_seconds=0.2))
        small_top = WindowLedge(hwnd=201, left=260.0, top=340.0, right=620.0, bottom=580.0, title="Small Top")
        large_under = WindowLedge(hwnd=202, left=140.0, top=220.0, right=780.0, bottom=720.0, title="Large Under")
        brain.window_tracker.set_test_ledges([small_top, large_under])
        brain.step(0.016)
        assert brain.in_air and abs(brain.vy) >= 500.0, f"Expected big jump onto small overlapping window, got in_air={brain.in_air} vy={brain.vy}"
        for _ in range(180):
            brain.step(0.016)
        assert brain.current_ledge_hwnd == 201, f"Expected kitten to land on small top window 201, got {brain.current_ledge_hwnd}"
        assert brain.action == "sit" and brain.vx == 0.0, "Kitten should sit quietly on landed window while working"
        # High window near top of screen (top=120 < canvas_h=207) should also be landable without head clipping
        brain.center_on_screen()
        high_small = WindowLedge(hwnd=203, left=260.0, top=120.0, right=620.0, bottom=360.0, title="High Small")
        high_under = WindowLedge(hwnd=204, left=140.0, top=100.0, right=780.0, bottom=660.0, title="High Under")
        brain.window_tracker.set_test_ledges([high_small, high_under])
        brain.step(0.016)
        for _ in range(180):
            brain.step(0.016)
        assert brain.current_ledge_hwnd == 203, f"Expected kitten to land on high small window 203, got {brain.current_ledge_hwnd}"
        assert brain.render_state.top_safe_y > 0.0, "Expected top_safe_y > 0 when standing on high window"

        brain.window_tracker.set_test_ledges([WindowLedge(hwnd=101, left=120.0, top=280.0, right=820.0, bottom=780.0, title="Test Editor")])
        brain.telemetry.set_test_override(None)
        brain.center_on_screen()
        print("[PASS] Quiet-on-work, 2.5s pause movement, small jumps, and small-over-large window big jump")

        # 9. Right-click context menu: monkey-patch QMenu.exec to trigger all actions except Quit
        triggered_actions: list[str] = []
        orig_exec = QMenu.exec

        def mock_exec(self_menu: QMenu, *_args, **_kwargs):
            _walk_and_trigger_menu(self_menu, triggered_actions)
            return None

        QMenu.exec = mock_exec  # type: ignore[method-assign]
        try:
            QTest.mouseClick(win, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, center_pt)
            app.processEvents()
        finally:
            QMenu.exec = orig_exec  # type: ignore[method-assign]
        assert len(triggered_actions) >= 25, f"Expected >=25 menu actions triggered, got {len(triggered_actions)}"
        print(f"[PASS] Right-click menu triggered {len(triggered_actions)} actions")

        # 10. Control Panel: click/toggle every widget
        panel = overlay.control_panel
        panel.show()
        app.processEvents()

        # Rename
        name_edits = panel.findChildren(QLineEdit)
        assert name_edits
        name_edits[0].setText("Pumpkin")
        for btn in panel.findChildren(QPushButton):
            QTest.mouseClick(btn, Qt.MouseButton.LeftButton)
            app.processEvents()
        assert profile.snapshot()["name"] == "Pumpkin"

        for cb in panel.findChildren(QCheckBox):
            before = cb.isChecked()
            cb.toggle()
            app.processEvents()
            assert cb.isChecked() != before
            cb.toggle()
            app.processEvents()

        for combo in panel.findChildren(QComboBox):
            for idx in range(combo.count()):
                combo.setCurrentIndex(idx)
                app.processEvents()

        panel.wellness_spin.setValue(35)
        assert settings.get("wellness_reminder_minutes") == 35
        panel.aura_mode.setCurrentIndex(panel.aura_mode.findData("off"))
        assert not brain.step(.016).aura_enabled
        panel.aura_mode.setCurrentIndex(panel.aura_mode.findData("lavender"))
        panel.aura_intensity.setValue(65)
        panel.aura_period.setValue(6)
        for size in ("small", "medium", "large"):
            panel.size_combo.setCurrentIndex(panel.size_combo.findData(size))
            for _ in range(24):
                state = brain.step(.05)
            assert state.aura_enabled and state.aura_period == 6
            assert abs(state.theme.aura_strength - .65) < .01
            render_frame()
        saved = SettingsManager(settings.path)
        assert saved.get("aura_mode") == "lavender"
        assert saved.get("aura_intensity") == 65 and saved.get("aura_period") == 6
        panel.aura_mode.setCurrentIndex(panel.aura_mode.findData("auto"))
        print("[PASS] Aura controls, persistence and all sizes")

        # Reset size to medium & mute during soak so no audio spam
        settings.set("pet_size", "medium")
        settings.set("pet_muted", True)
        overlay.on_settings_changed()
        print("[PASS] Control panel widgets exercised")

        # 11. 6,000-frame soak test with random actions
        rng = random.Random(2026)
        profile.add_treats(200)
        for frame in range(6000):
            if frame % 120 == 0:
                choice = rng.choice(
                    [
                        lambda: brain.pet_cat(),
                        lambda: brain.feed_treat(rng.choice(("fish", "milk", "cookie"))),
                        lambda: brain.do_trick(rng.choice(trick_names)),
                        lambda: brain.equip_accessory(rng.choice([c[0] for c in CLOSET_ITEMS])),
                        lambda: brain.center_on_screen(),
                        lambda: brain.trigger_jump(vx=rng.uniform(-140, 140)),
                    ]
                )
                choice()
            cx = rng.uniform(brain.work_left, brain.work_right)
            cy = rng.uniform(brain.work_top, brain.work_bottom)
            brain.step(0.016, cursor_screen_pos=(cx, cy))
            if frame % 500 == 0:
                win.move(int(round(brain.x)), int(round(brain.y)))
                app.processEvents()

            assert win.isVisible(), f"Window vanished on frame {frame}"
            assert brain.work_left <= brain.x <= brain.work_right - brain.canvas_w + 1.0
            assert brain.work_top - brain._top_headroom_px() - 1.0 <= brain.y <= brain.work_bottom - brain.canvas_h + 1.0

        print("[PASS] 6,000-frame soak test completed with window visible and cat on-screen")

        # Checkpoints, exit flush, UI preferences and energy budgets.
        panel.personality.setCurrentText("Sleepy")
        panel.saver.setChecked(True)
        brain.action = "sleep"
        brain.is_hovered = brain.is_dragging = brain.in_air = False
        brain.active_toy = brain.bubble_text = ""
        assert brain.desired_fps() == 6
        panel.saver.setChecked(False)
        assert brain.desired_fps() == 10
        profile.add_productive_seconds(100)
        overlay._checkpoint.timeout.emit()
        saved = PetProfileManager(profile.path).snapshot()
        assert saved["personality"] == "Sleepy"
        assert saved["productive_work_bank_sec"] == profile.snapshot()["productive_work_bank_sec"]
        profile.add_productive_seconds(10)
        overlay._finish()
        assert PetProfileManager(profile.path).snapshot()["productive_work_bank_sec"] == profile.snapshot()["productive_work_bank_sec"]
        print("[PASS] Battery mode, personality, checkpoint and shutdown")
        # Clean shutdown without quitting process prematurely
        win.stop_loop()
        brain.stop_sensors()
        overlay.sounds.stop()
        panel.allow_close()
        panel.close()
        win.close()
        if overlay.tray_icon is not None:
            overlay.tray_icon.hide()
        app.processEvents()

    assert not caught_exceptions, f"Unhandled exceptions captured via sys.excepthook:\n{''.join(caught_exceptions)}"
    assert stub_autostart_state["calls"] > 0  # Verify stub used, never real registry
    print("ALL TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
