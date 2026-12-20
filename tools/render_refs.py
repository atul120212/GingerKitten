"""Offscreen reference sheet renderer for visually inspecting poses, themes, hats, and frame cost."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PyQt6.QtGui import QColor, QFont, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from cat_pkg.chibi_renderer import ChibiKawaiiRenderer, RenderState
from cat_pkg.pet_state import CLOSET_ITEMS
from cat_pkg.theme import THEMES

DEFAULT_OUT_DIR = PROJECT_ROOT / "build" / "references"


def render_pose_sheet(out_path: Path, size_name: str = "medium", facing_left: bool = True) -> float:
    """Render all major poses & props to a contact sheet PNG and return average ms/frame."""
    r = ChibiKawaiiRenderer(size_name)
    cases: list[tuple[str, dict]] = [
        ("sit", {"pose": "sit", "anim_time": 0.25}),
        ("sit_hover", {"pose": "sit", "is_hovered": True, "hover_pill_text": "Mochi • Lv5 • ♥♥♥ • 4 treats", "xp_progress": 0.68}),
        ("walk", {"pose": "walk", "anim_time": 0.35}),
        ("run", {"pose": "run", "anim_time": 0.22}),
        ("jump", {"pose": "jump", "anim_time": 0.20}),
        ("play_yarn", {"pose": "play", "toy_kind": "yarn", "toy_local_x": -52.0, "toy_local_y": 0.0, "anim_time": 0.35}),
        ("stretch", {"pose": "stretch", "anim_time": 0.30}),
        ("dangle", {"pose": "dangle", "anim_time": 0.25, "accessory": "bowtie"}),
        ("sleep_bed", {"pose": "sleep", "in_bed": True, "anim_time": 0.60}),
        ("petted", {"pose": "petted", "anim_time": 0.45, "accessory": "sprout"}),
        ("celebrate", {"pose": "celebrate", "theme": THEMES["very_focused"], "anim_time": 0.50, "accessory": "crown"}),
        ("coding", {"pose": "coding", "is_typing": True, "anim_time": 0.30, "accessory": "shades"}),
        ("eat_fish", {"pose": "eat", "treat_kind": "fish", "anim_time": 0.25}),
        ("eat_cookie", {"pose": "eat", "treat_kind": "cookie", "anim_time": 0.40}),
        ("drink_milk", {"pose": "drink", "treat_kind": "milk", "anim_time": 0.35}),
        ("chase_laser", {"pose": "chase", "toy_kind": "laser", "toy_local_x": -58.0, "toy_local_y": -10.0, "accessory": "wizard"}),
        ("chase_feather", {"pose": "chase", "toy_kind": "feather", "toy_local_x": -54.0, "toy_local_y": -16.0, "accessory": "party"}),
        ("nudge_bubble", {"pose": "nudge", "bubble_text": "Time to drink water!", "bubble_alpha": 1.0, "accessory": "scarf"}),
        ("sakura_music", {"pose": "sit", "theme": THEMES["very_focused"], "is_music": True, "anim_time": 0.40}),
        ("meow_blink", {"pose": "sit", "is_vocalizing": True, "is_blinking": True, "anim_time": 0.20}),
    ]
    for _lbl, kw in cases:
        kw.setdefault("facing_left", facing_left)

    cols = 4
    rows = (len(cases) + cols - 1) // cols
    sheet = QImage(r.canvas_w * cols, r.canvas_h * rows, QImage.Format.Format_ARGB32)
    sheet.fill(QColor(34, 38, 52))
    p = QPainter(sheet)
    lbl_font = QFont("Segoe UI", 9)

    # Warmup cache on a scratch image (not on cell 0 of the contact sheet!)
    scratch = QImage(r.canvas_w, r.canvas_h, QImage.Format.Format_ARGB32)
    scratch.fill(0)
    sp = QPainter(scratch)
    r.render(sp, RenderState())
    sp.end()
    t0 = time.perf_counter()
    for idx, (label, kw) in enumerate(cases):
        col = idx % cols
        row = idx // cols
        p.save()
        p.translate(col * r.canvas_w, row * r.canvas_h)
        r.render(p, RenderState(**kw))
        p.setFont(lbl_font)
        p.setPen(QColor(226, 232, 240))
        p.drawText(8, r.canvas_h - 6, label)
        p.restore()
    avg_ms = (time.perf_counter() - t0) * 1000.0 / len(cases)
    p.end()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(out_path))
    return avg_ms


def render_theme_hat_matrix(out_path: Path, size_name: str = "medium") -> None:
    """Render contact sheet of 4 themes x 8 hats + both facing directions."""
    r = ChibiKawaiiRenderer(size_name)
    theme_names = ("good_focus", "very_focused", "distracted", "idle")
    hats = [item[0] for item in CLOSET_ITEMS]

    cols = len(hats)
    rows = len(theme_names)
    sheet = QImage(r.canvas_w * cols, r.canvas_h * rows, QImage.Format.Format_ARGB32)
    sheet.fill(QColor(28, 32, 46))
    p = QPainter(sheet)
    lbl_font = QFont("Segoe UI", 8)

    for row, tname in enumerate(theme_names):
        for col, hid in enumerate(hats):
            p.save()
            p.translate(col * r.canvas_w, row * r.canvas_h)
            st = RenderState(
                pose="sit",
                theme=THEMES[tname],
                accessory=hid,
                facing_left=(col % 2 == 0),
                anim_time=0.35,
            )
            r.render(p, st)
            p.setFont(lbl_font)
            p.setPen(QColor(226, 232, 240))
            p.drawText(6, r.canvas_h - 5, f"{tname[:4]}:{hid}")
            p.restore()
    p.end()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(out_path))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render GingerKitten visual reference PNGs")
    parser.add_argument("--size", default="medium", choices=("small", "medium", "large"))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    args = parser.parse_args(argv)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    _ = app
    out_dir = Path(args.out_dir)

    avg_ms = render_pose_sheet(out_dir / f"poses_{args.size}_left.png", args.size, facing_left=True)
    render_pose_sheet(out_dir / f"poses_{args.size}_right.png", args.size, facing_left=False)
    render_theme_hat_matrix(out_dir / f"matrix_{args.size}.png", args.size)
    print(f"Rendered refs for size={args.size} ({avg_ms:.2f} ms/frame)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
