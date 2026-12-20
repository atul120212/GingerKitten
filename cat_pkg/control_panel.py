"""Control panel window, dark neon QSS theme, and programmatic icon/ICO builder."""

from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QCloseEvent,
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .cat_config import (
    FEATURE_LABELS,
    SettingsManager,
    is_pet_autostart_registered,
    set_pet_autostart,
)
from .pet_state import CLOSET_ITEMS, PetProfileManager
from .theme import THEMES, to_qcolor

KITTEN_UI_QSS = """
QWidget#KittenControlPanel, QScrollArea#KittenScroll, QWidget#KittenScrollContent {
    background-color: #0f172a;
    color: #f1f5f9;
    font-family: "Segoe UI";
    font-size: 13px;
}
QFrame#KittenCard {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 11px;
}
QLabel {
    color: #f1f5f9;
}
QLabel#MutedLabel {
    color: #94a3b8;
    font-size: 12px;
}
QPushButton {
    background-color: #27354d;
    color: #f1f5f9;
    border: 1px solid #475569;
    border-radius: 7px;
    padding: 6px 11px;
    font-size: 12.5px;
    font-weight: 700;
}
QPushButton:hover {
    background-color: #334155;
    border-color: #fb923c;
}
QPushButton:pressed {
    background-color: #1e293b;
}
QPushButton[primary="true"] {
    background-color: #ea580c;
    border-color: #fb923c;
    color: #ffffff;
}
QPushButton[primary="true"]:hover {
    background-color: #f97316;
    border-color: #fdba74;
}
QPushButton:checked {
    background-color: #059669;
    border-color: #10b981;
    color: #ffffff;
}
QPushButton:disabled {
    background-color: #1e293b;
    color: #64748b;
    border-color: #334155;
}
QLineEdit, QComboBox, QSpinBox {
    background-color: #0f172a;
    color: #f1f5f9;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 5px 8px;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #1e293b;
    color: #f1f5f9;
    selection-background-color: #ea580c;
    border: 1px solid #fb923c;
}
QProgressBar {
    background-color: #0f172a;
    border: 1px solid #475569;
    border-radius: 6px;
    text-align: center;
    color: #fff7ed;
    font-weight: 700;
    height: 16px;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ea580c, stop:1 #fb923c);
    border-radius: 5px;
}
QCheckBox {
    spacing: 8px;
    color: #f1f5f9;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #475569;
    background-color: #0f172a;
}
QCheckBox::indicator:checked {
    background-color: #ea580c;
    border-color: #fb923c;
}
QMenu {
    background-color: rgba(24, 18, 16, 246);
    color: #fff7ed;
    border: 1.5px solid #fb923c;
    border-radius: 10px;
    padding: 6px;
    font-family: "Segoe UI";
    font-size: 13px;
}
QMenu::item {
    padding: 6px 24px 6px 14px;
    border-radius: 6px;
    margin: 1px 2px;
}
QMenu::item:selected {
    background-color: rgba(249, 115, 22, 75);
    color: #ffffff;
}
QMenu::item:disabled {
    color: #fdba74;
    font-weight: 600;
    background-color: transparent;
}
QMenu::separator {
    height: 1px;
    background: rgba(251, 146, 60, 55);
    margin: 5px 10px;
}
"""
NEON_DARK_QSS = KITTEN_UI_QSS


def render_kitten_icon_pixmap(size: int) -> QPixmap:
    """Draw a crisp chibi ginger kitten badge icon at `size x size` pixels."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    s = size / 64.0
    theme = THEMES["good_focus"]
    outline_col = to_qcolor(theme.outline)
    pen = QPen(outline_col, max(1.2, 2.2 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    # Dark rounded tile matching Section 10 tray/window icon
    p.setPen(QPen(QColor(251, 146, 60), max(1.0, 2.0 * s)))
    p.setBrush(QColor(15, 23, 42))
    p.drawRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 14 * s, 14 * s)

    # Ears + pink inner ears
    p.setPen(pen)
    p.setBrush(to_qcolor(theme.fur_main))
    for side in (-1.0, 1.0):
        ear = QPainterPath()
        ear.moveTo(32 * s + side * 8 * s, 20 * s)
        ear.lineTo(32 * s + side * 19 * s, 9 * s)
        ear.lineTo(32 * s + side * 21 * s, 27 * s)
        ear.closeSubpath()
        p.drawPath(ear)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(253, 164, 186))
        iear = QPainterPath()
        iear.moveTo(32 * s + side * 10 * s, 20 * s)
        iear.lineTo(32 * s + side * 17.5 * s, 12.5 * s)
        iear.lineTo(32 * s + side * 18.5 * s, 24 * s)
        iear.closeSubpath()
        p.drawPath(iear)
        p.restore()

    # Chibi head
    p.setBrush(to_qcolor(theme.fur_main))
    p.drawEllipse(QRectF(12 * s, 17 * s, 40 * s, 34 * s))

    # Muzzle
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(to_qcolor(theme.white_marking))
    p.drawEllipse(QRectF(21 * s, 35 * s, 22 * s, 13 * s))

    # Forehead stripes
    p.setBrush(to_qcolor(theme.fur_shade))
    p.drawRoundedRect(QRectF(30.5 * s, 17 * s, 3 * s, 8 * s), 1.5 * s, 1.5 * s)
    p.drawRoundedRect(QRectF(25 * s, 18 * s, 2.5 * s, 6 * s), 1.2 * s, 1.2 * s)
    p.drawRoundedRect(QRectF(36.5 * s, 18 * s, 2.5 * s, 6 * s), 1.2 * s, 1.2 * s)

    # Eyes + highlights
    p.setBrush(to_qcolor(theme.eye_dark))
    p.drawEllipse(QPointF(24 * s, 32 * s), 3.6 * s, 4.1 * s)
    p.drawEllipse(QPointF(40 * s, 32 * s), 3.6 * s, 4.1 * s)
    p.setBrush(QColor(255, 255, 255))
    p.drawEllipse(QPointF(22.8 * s, 30.6 * s), 1.4 * s, 1.4 * s)
    p.drawEllipse(QPointF(38.8 * s, 30.6 * s), 1.4 * s, 1.4 * s)

    # Blush + pink nose
    blush = to_qcolor(theme.cheek_blush)
    blush.setAlpha(170)
    p.setBrush(blush)
    p.drawEllipse(QPointF(18.5 * s, 38 * s), 3.6 * s, 2.2 * s)
    p.drawEllipse(QPointF(45.5 * s, 38 * s), 3.6 * s, 2.2 * s)
    p.setBrush(QColor(244, 124, 128))
    p.drawEllipse(QPointF(32 * s, 37.5 * s), 2.2 * s, 1.6 * s)

    p.end()
    return pm


def build_kitten_icon() -> QIcon:
    """Build a multi-size QIcon for the app window and system tray."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128):
        icon.addPixmap(render_kitten_icon_pixmap(sz))
    return icon


def save_kitten_ico(path: Path) -> Path:
    """Write a multi-size Windows .ico file (PNG-encoded ICO frames) without Pillow."""
    sizes = (16, 24, 32, 48, 64, 128, 256)
    png_blobs: list[tuple[int, bytes]] = []
    for sz in sizes:
        pm = render_kitten_icon_pixmap(sz)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "PNG")
        png_blobs.append((sz, bytes(buf.data())))

    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = bytearray()
    payload = bytearray()
    for sz, data in png_blobs:
        dim = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        payload.extend(data)
        offset += len(data)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + bytes(entries) + bytes(payload))
    return path


class KittenControlPanel(QWidget):
    """Scrollable settings and companion dashboard window."""

    def __init__(
        self,
        settings: SettingsManager,
        pet_profile: PetProfileManager,
        brain: object,
        on_settings_changed: Callable[[], None] | None = None,
        on_center_requested: Callable[[], None] | None = None,
        autostart_setter: Callable[[bool], bool] = set_pet_autostart,
        autostart_checker: Callable[[], bool] = is_pet_autostart_registered,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.pet_profile = pet_profile
        self.brain = brain
        self._on_settings_changed = on_settings_changed
        self._on_center_requested = on_center_requested
        self._autostart_setter = autostart_setter
        self._autostart_checker = autostart_checker
        self._force_close = False
        self._syncing_ui = False

        self.setObjectName("KittenControlPanel")
        self.setWindowTitle("GingerKitten — Companion Control Panel")
        self.setWindowIcon(build_kitten_icon())
        self.resize(470, 640)
        self.setStyleSheet(NEON_DARK_QSS)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setObjectName("KittenScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        content = QWidget()
        content.setObjectName("KittenScrollContent")
        self._root_layout = QVBoxLayout(content)
        self._root_layout.setContentsMargins(14, 14, 14, 14)
        self._root_layout.setSpacing(12)
        scroll.setWidget(content)

        self._build_bond_card()
        self._build_actions_card()
        self._build_look_card()
        self._build_hats_card()
        self._build_features_card()
        self._build_system_card()
        self._root_layout.addStretch(1)

        self.refresh_from_state()

    def allow_close(self) -> None:
        self._force_close = True

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if sys.platform == "win32":
            try:
                import ctypes

                hwnd = int(self.winId())
                val = ctypes.c_int(1)
                dwmapi = ctypes.windll.dwmapi
                if dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)) != 0:
                    dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
            except Exception:
                pass

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._force_close:
            event.ignore()
            self.hide()
            return
        super().closeEvent(event)

    @staticmethod
    def _make_card(title: str) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("KittenCard")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        lbl = QLabel(title)
        lbl.setStyleSheet("color: #fdba74; font-size: 13.5px; font-weight: 700;")
        lay.addWidget(lbl)
        return frame, lay

    def _build_bond_card(self) -> None:
        card, lay = self._make_card("Bond & Friendship")
        self._bond_summary = QLabel()
        self._bond_summary.setStyleSheet("font-weight: 600; color: #f1f5f9;")
        lay.addWidget(self._bond_summary)

        self._xp_bar = QProgressBar()
        lay.addWidget(self._xp_bar)

        self._hearts_label = QLabel()
        self._hearts_label.setObjectName("MutedLabel")
        lay.addWidget(self._hearts_label)

        row = QHBoxLayout()
        self._name_edit = QLineEdit()
        self._name_edit.setMaxLength(16)
        self._name_edit.setPlaceholderText("Kitten name...")
        self._save_name_btn = QPushButton("Save Name")
        self._save_name_btn.setProperty("primary", True)
        self._save_name_btn.clicked.connect(self._on_save_name)
        row.addWidget(self._name_edit, 1)
        row.addWidget(self._save_name_btn)
        lay.addLayout(row)
        self._root_layout.addWidget(card)

    def _build_actions_card(self) -> None:
        card, lay = self._make_card("Quick Treats, Toys & Placement")
        grid = QGridLayout()
        grid.setSpacing(7)
        actions: list[tuple[str, Callable[[], None], bool]] = [
            ("Feed Salmon", lambda: self.brain.feed_treat("fish"), True),
            ("Serve Milk", lambda: self.brain.feed_treat("milk"), False),
            ("Catnip Cookie", lambda: self.brain.feed_treat("cookie"), False),
            ("Laser Pointer", lambda: self.brain.toggle_laser_pointer(), True),
            ("Feather Wand", lambda: self.brain.do_trick("feather"), False),
            ("Yarn Ball", lambda: self.brain.start_orb_play(), False),
            ("Cozy Bed Nap", lambda: self.brain.start_bed_nap(), False),
            ("Hop to Window", lambda: self.brain.hop_to_qualifying_window(), False),
            ("Center on Taskbar", self._trigger_center, True),
        ]
        self.quick_action_buttons: list[QPushButton] = []
        for idx, (label, cb, is_primary) in enumerate(actions):
            btn = QPushButton(label)
            if is_primary:
                btn.setProperty("primary", True)
            btn.clicked.connect(lambda _checked=False, f=cb: self._run_brain_action(f))
            grid.addWidget(btn, idx // 3, idx % 3)
            self.quick_action_buttons.append(btn)
        lay.addLayout(grid)
        self._root_layout.addWidget(card)

    def _build_look_card(self) -> None:
        card, lay = self._make_card("Look & Movement")
        grid = QGridLayout()
        grid.setSpacing(8)

        grid.addWidget(QLabel("Fur Color Theme"), 0, 0)
        self.fur_combo = QComboBox()
        self.fur_combo.addItem("Auto (Focus Tier)", "auto")
        self.fur_combo.addItem("Classic Ginger", "ginger")
        self.fur_combo.addItem("Snowy Sakura", "sakura")
        self.fur_combo.currentIndexChanged.connect(self._on_look_changed)
        grid.addWidget(self.fur_combo, 0, 1)

        grid.addWidget(QLabel("Kitten Size"), 1, 0)
        self.size_combo = QComboBox()
        self.size_combo.addItem("Small", "small")
        self.size_combo.addItem("Medium", "medium")
        self.size_combo.addItem("Large", "large")
        self.size_combo.currentIndexChanged.connect(self._on_look_changed)
        grid.addWidget(self.size_combo, 1, 1)

        grid.addWidget(QLabel("Movement Mode"), 2, 0)
        self.move_combo = QComboBox()
        self.move_combo.addItem("Smart (Taskbar + Windows)", "smart")
        self.move_combo.addItem("Taskbar Only", "taskbar_only")
        self.move_combo.addItem("Stay Put", "stay")
        self.move_combo.currentIndexChanged.connect(self._on_look_changed)
        grid.addWidget(self.move_combo, 2, 1)
        from .pet_state import PERSONALITIES
        self.personality = QComboBox()
        self.personality.addItems(PERSONALITIES)
        self.personality.currentTextChanged.connect(self._personality_changed)
        grid.addWidget(QLabel("Personality"), 3, 0)
        grid.addWidget(self.personality, 3, 1)
        self.saver = QCheckBox("Battery saver")
        self.saver.toggled.connect(self._on_look_changed)
        grid.addWidget(self.saver, 4, 0, 1, 2)
        self.memory = QLabel()
        self.memory.setWordWrap(True)
        grid.addWidget(self.memory, 5, 0, 1, 2)
        self.aura_mode = QComboBox()
        for key, label in (("auto", "Automatic by mood"), ("lavender", "Moonlight Lavender"),
                           ("rose", "Rose Mist"), ("pink", "Sakura Pink"), ("moonlight", "Moonlight Blue"),
                           ("mint", "Mint"), ("silver", "Pearl Silver"), ("off", "Off")):
            self.aura_mode.addItem(label, key)
        self.aura_mode.currentIndexChanged.connect(self._on_look_changed)
        self.aura_intensity = QSpinBox()
        self.aura_intensity.setRange(0, 100)
        self.aura_intensity.setSuffix("%")
        self.aura_period = QSpinBox()
        self.aura_period.setRange(2, 10)
        self.aura_period.setSuffix(" s")
        for spin in (self.aura_intensity, self.aura_period):
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(self._on_look_changed)
        grid.addWidget(QLabel("Aura color"), 6, 0)
        grid.addWidget(self.aura_mode, 6, 1)
        grid.addWidget(QLabel("Aura intensity"), 7, 0)
        grid.addWidget(self.aura_intensity, 7, 1)
        grid.addWidget(QLabel("Time per pulse"), 8, 0)
        grid.addWidget(self.aura_period, 8, 1)

        lay.addLayout(grid)
        self._root_layout.addWidget(card)

    def _build_hats_card(self) -> None:
        card, lay = self._make_card("Hats & Accessories Closet")
        self.unlock_all_cb = QCheckBox("Unlock all hats & accessories")
        self.unlock_all_cb.toggled.connect(self._on_unlock_all_toggled)
        lay.addWidget(self.unlock_all_cb)

        grid = QGridLayout()
        grid.setSpacing(7)
        self.hat_buttons: dict[str, QPushButton] = {}
        for idx, (hat_id, label, req_lvl) in enumerate(CLOSET_ITEMS):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _checked=False, hid=hat_id: self._on_hat_clicked(hid))
            grid.addWidget(btn, idx // 2, idx % 2)
            self.hat_buttons[hat_id] = btn
        lay.addLayout(grid)
        self._root_layout.addWidget(card)

    def _build_features_card(self) -> None:
        card, lay = self._make_card("Feature Switches")
        self.feature_checkboxes: dict[str, QCheckBox] = {}
        for key, label in FEATURE_LABELS:
            cb = QCheckBox(label)
            cb.toggled.connect(lambda checked, fk=key: self._on_feature_toggled(fk, checked))
            lay.addWidget(cb)
            self.feature_checkboxes[key] = cb

        row = QHBoxLayout()
        self.wellness_enabled_cb = QCheckBox("Wellness reminder every")
        self.wellness_enabled_cb.toggled.connect(self._on_wellness_changed)
        self.wellness_spin = QSpinBox()
        self.wellness_spin.setRange(5, 240)
        self.wellness_spin.setSuffix(" min")
        self.wellness_spin.valueChanged.connect(self._on_wellness_changed)
        row.addWidget(self.wellness_enabled_cb)
        row.addWidget(self.wellness_spin)
        row.addStretch(1)
        lay.addLayout(row)
        self._root_layout.addWidget(card)

    def _build_system_card(self) -> None:
        card, lay = self._make_card("System")
        self.mute_cb = QCheckBox("Mute all cat sounds")
        self.mute_cb.toggled.connect(self._on_mute_toggled)
        lay.addWidget(self.mute_cb)
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QSlider
        row = QHBoxLayout()
        self.volume_label = QLabel("Volume")
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setTracking(False)
        self.volume.valueChanged.connect(self._sound_changed)
        row.addWidget(self.volume_label)
        row.addWidget(self.volume)
        lay.addLayout(row)
        self.frequency = QComboBox()
        for mode in ("Quiet", "Normal", "Chatty"):
            self.frequency.addItem(mode, mode.lower())
        self.frequency.currentIndexChanged.connect(self._sound_changed)
        row = QHBoxLayout()
        row.addWidget(QLabel("How often to vocalize"))
        row.addWidget(self.frequency)
        lay.addLayout(row)
        self.preview = QComboBox()
        for name, key in (("Greeting", "greeting"), ("Petting", "pet"), ("Play", "play"),
                          ("Purring", "purr"), ("Trill", "trill"), ("Level up", "level_up"),
                          ("Eating", "chew"), ("Drinking", "lap")):
            self.preview.addItem(name, key)
        row = QHBoxLayout()
        row.addWidget(self.preview)
        preview_button = QPushButton("Preview")
        preview_button.clicked.connect(lambda: self.brain.sound_player.play(self.preview.currentData(), force=True))
        row.addWidget(preview_button)
        lay.addLayout(row)

        self.autostart_cb = QCheckBox("Auto-start GingerKitten on Windows login")
        self.autostart_cb.toggled.connect(self._on_autostart_toggled)
        lay.addWidget(self.autostart_cb)
        self._root_layout.addWidget(card)

    # ------------------------------------------------------------------
    # State Sync & Event Handlers
    # ------------------------------------------------------------------
    def _personality_changed(self, name):
        if not self._syncing_ui:
            self.pet_profile.set_personality(name)
            self.refresh_from_state()

    def refresh_from_state(self) -> None:
        self._syncing_ui = True
        try:
            snap = self.pet_profile.snapshot()
            self.personality.setCurrentText(snap["personality"])
            self.saver.setChecked(bool(self.settings.get("battery_saver", False)))
            self.memory.setText(
                f"{snap['mood']}   •   Energy {snap['energy']:.0f}%   •   Joy {snap['happiness']:.0f}%\n"
                f"{snap['pets']} pets   •   {snap['games']} yarn games   •   {snap['treats_fed_total']} treats enjoyed"
            )
            self._bond_summary.setText(f"{snap['name']}  •  Level {snap['level']}  •  {snap['title']}")
            self._xp_bar.setMaximum(max(1, snap["xp_next"]))
            self._xp_bar.setValue(min(snap["xp"], snap["xp_next"]))
            self._xp_bar.setFormat(f"XP: {snap['xp']} / {snap['xp_next']}")
            hearts_full = "♥" * snap["hearts"]
            hearts_empty = "♡" * (5 - snap["hearts"])
            self._hearts_label.setText(f"Hearts: {hearts_full}{hearts_empty}   |   Treat Jar: {snap['treats']} treats")
            if not self._name_edit.hasFocus():
                self._name_edit.setText(snap["name"])

            self._set_combo_by_data(self.aura_mode, self.settings.get("aura_mode"))
            self.aura_intensity.setValue(self.settings.get("aura_intensity"))
            self.aura_period.setValue(self.settings.get("aura_period"))
            for spin in (self.aura_intensity, self.aura_period):
                spin.setEnabled(self.aura_mode.currentData() != "off")
            self._set_combo_by_data(self.fur_combo, self.settings.get("fur_theme_mode", "auto"))
            self._set_combo_by_data(self.size_combo, self.settings.get("pet_size", "medium"))
            self._set_combo_by_data(self.move_combo, self.settings.get("pet_movement_mode", "smart"))

            self.unlock_all_cb.setChecked(bool(snap.get("unlock_all_hats", False)))
            for hat_id, label, req_lvl in CLOSET_ITEMS:
                btn = self.hat_buttons[hat_id]
                unlocked = self.pet_profile.is_hat_unlocked(hat_id)
                btn.setEnabled(unlocked)
                btn.setChecked(snap["equipped_hat"] == hat_id)
                btn.setText(label if unlocked else f"{label} (Lv {req_lvl})")

            for key, cb in self.feature_checkboxes.items():
                cb.setChecked(self.settings.is_feature_enabled(key))

            self.wellness_enabled_cb.setChecked(bool(self.settings.get("wellness_reminders_enabled", True)))
            self.wellness_spin.setValue(int(self.settings.get("wellness_reminder_minutes", 50)))
            self.volume.setValue(self.settings.get("sound_volume"))
            self.volume_label.setText(f"Volume {self.volume.value()}%")
            self._set_combo_by_data(self.frequency, self.settings.get("sound_frequency"))
            self.mute_cb.setChecked(bool(self.settings.get("pet_muted", False)))

            reg = self._autostart_checker()
            self.autostart_cb.setChecked(reg or bool(self.settings.get("pet_auto_start_enabled", False)))
        finally:
            self._syncing_ui = False

    @staticmethod
    def _set_combo_by_data(combo: QComboBox, value: str) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _notify_changed(self) -> None:
        if self._on_settings_changed is not None:
            self._on_settings_changed()
        self.refresh_from_state()

    def _run_brain_action(self, fn: Callable[[], None]) -> None:
        fn()
        self.refresh_from_state()

    def _trigger_center(self) -> None:
        if self._on_center_requested is not None:
            self._on_center_requested()
        else:
            self.brain.center_on_screen()

    def _on_save_name(self) -> None:
        self.pet_profile.set_name(self._name_edit.text())
        self.brain.set_bubble(f"I'm {self.pet_profile.snapshot()['display_name']}!", 2.2)
        self.refresh_from_state()

    def _on_look_changed(self) -> None:
        if self._syncing_ui:
            return
        self.settings.set("aura_mode", self.aura_mode.currentData(), save_now=False)
        self.settings.set("aura_intensity", self.aura_intensity.value(), save_now=False)
        self.settings.set("aura_period", self.aura_period.value(), save_now=False)
        self.settings.set("battery_saver", self.saver.isChecked(), save_now=False)
        self.settings.set("fur_theme_mode", self.fur_combo.currentData(), save_now=False)
        self.settings.set("pet_size", self.size_combo.currentData(), save_now=False)
        self.settings.set("pet_movement_mode", self.move_combo.currentData(), save_now=True)
        self._notify_changed()

    def _on_unlock_all_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self.pet_profile.set_unlock_all_hats(checked)
        self.refresh_from_state()

    def _on_hat_clicked(self, hat_id: str) -> None:
        if self._syncing_ui:
            return
        self.brain.equip_accessory(hat_id)
        self.refresh_from_state()

    def _on_feature_toggled(self, key: str, checked: bool) -> None:
        if self._syncing_ui:
            return
        self.settings.set_feature(key, checked, save_now=True)
        self._notify_changed()

    def _on_wellness_changed(self) -> None:
        if self._syncing_ui:
            return
        self.settings.set("wellness_reminders_enabled", self.wellness_enabled_cb.isChecked(), save_now=False)
        self.settings.set("wellness_reminder_minutes", self.wellness_spin.value(), save_now=True)
        self._notify_changed()

    def _sound_changed(self):
        if self._syncing_ui:
            return
        self.settings.set("sound_volume", self.volume.value(), save_now=False)
        self.settings.set("sound_frequency", self.frequency.currentData())
        self._notify_changed()

    def _on_mute_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self.settings.set("pet_muted", checked, save_now=True)
        self._notify_changed()

    def _on_autostart_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self._autostart_setter(checked)
        self.settings.set("pet_auto_start_enabled", checked, save_now=True)
        self._notify_changed()
