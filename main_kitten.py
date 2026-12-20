"""Entry point for GingerKitten desktop companion."""

from __future__ import annotations

import argparse
import faulthandler
import logging
import logging.handlers
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

from cat_pkg.cat_config import MUTEX_NAME, get_data_dir, write_signal

_NATIVE_CRASH_HANDLE = None


def _setup_logging_and_guards() -> logging.Logger:
    global _NATIVE_CRASH_HANDLE
    data_dir = get_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)

    # Enable native faulthandler log
    try:
        crash_path = data_dir / "kitten_native_crashlog"
        _NATIVE_CRASH_HANDLE = open(crash_path, "a", encoding="utf-8")
        faulthandler.enable(file=_NATIVE_CRASH_HANDLE, all_threads=True)
    except OSError:
        pass

    logger = logging.getLogger("GingerKitten")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        try:
            handler = logging.handlers.RotatingFileHandler(
                data_dir / "kitten.log",
                maxBytes=512 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            logger.addHandler(handler)
        except OSError:
            pass

    def _excepthook(exc_type, exc_value, exc_tb) -> None:
        tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.error("Unhandled exception:\n%s", tb_text)

    sys.excepthook = _excepthook
    return logger


def _write_startup_error(msg: str) -> None:
    try:
        err_path = get_data_dir() / "kitten_startup_error.log"
        err_path.parent.mkdir(parents=True, exist_ok=True)
        with open(err_path, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except OSError:
        pass


def _acquire_single_instance_mutex():
    """Return Windows mutex handle if primary instance, or None if already running."""
    if sys.platform != "win32":
        return object()
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    ERROR_ALREADY_EXISTS = 183
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        if handle:
            kernel32.CloseHandle(handle)
        return None
    return handle


def _run_smoke_test() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtGui import QImage, QPainter
    from PyQt6.QtWidgets import QApplication

    from cat_pkg.window import DesktopCatOverlayApp

    app = QApplication.instance() or QApplication(sys.argv[:1])
    overlay = DesktopCatOverlayApp(app=app, start_sensors=False)
    overlay.brain.step(0.016, cursor_screen_pos=(300.0, 300.0))
    cw, ch = overlay.renderer.get_canvas_size()
    img = QImage(cw, ch, QImage.Format.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    overlay.renderer.render(p, overlay.brain.render_state)
    p.end()
    overlay.control_panel.refresh_from_state()
    from PyQt6.QtCore import QUrl, QEventLoop, QTimer
    from PyQt6.QtMultimedia import QSoundEffect
    from cat_pkg.cat_config import get_voice_dir

    directory = get_voice_dir()
    effect = QSoundEffect()
    effect.setMuted(True)
    names = {stem for variants in overlay.sounds.EVENTS.values() for stem in variants}
    for name in sorted(names):
        path = directory / (name + ".wav")
        if not path.is_file():
            raise FileNotFoundError(path)
        effect.setSource(QUrl.fromLocalFile(str(path)))
        if effect.status() == QSoundEffect.Status.Loading:
            loop = QEventLoop()
            effect.statusChanged.connect(loop.quit)
            QTimer.singleShot(3000, loop.quit)
            loop.exec()
            effect.statusChanged.disconnect(loop.quit)
        if effect.status() != QSoundEffect.Status.Ready:
            raise ValueError(f"Audio decode failed for {name}")
    overlay.window.stop_loop()
    overlay.sounds.stop()
    overlay.control_panel.allow_close()
    overlay.control_panel.close()
    overlay.window.close()
    if overlay.tray_icon is not None:
        overlay.tray_icon.hide()
    return 0


def _relaunch_self() -> None:
    if getattr(sys, "frozen", False):
        cmd = [sys.executable]
    else:
        cmd = [sys.executable, str(Path(__file__).resolve())]
    creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(cmd, creationflags=creationflags)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GingerKitten Desktop Companion")
    parser.add_argument("--dismiss", action="store_true", help="Ask running instance to quit")
    parser.add_argument("--restart", action="store_true", help="Dismiss running instance and relaunch")
    parser.add_argument("--smoke-test", action="store_true", help="Render one frame, build control panel, and exit")
    args = parser.parse_args(argv)

    logger = _setup_logging_and_guards()

    if args.dismiss:
        write_signal("kitten.stop")
        return 0

    if args.restart:
        write_signal("kitten.stop")
        time.sleep(0.9)
        _relaunch_self()
        return 0

    if args.smoke_test:
        try:
            return _run_smoke_test()
        except Exception:
            tb = traceback.format_exc()
            _write_startup_error(f"Smoke test failed:\n{tb}")
            logger.error("Smoke test failed:\n%s", tb)
            return 1

    mutex_handle = _acquire_single_instance_mutex()
    if mutex_handle is None:
        write_signal("kitten.center")
        return 0

    try:
        from PyQt6.QtWidgets import QApplication
        from cat_pkg.window import DesktopCatOverlayApp

        app = QApplication(sys.argv)
        overlay = DesktopCatOverlayApp(app=app, start_sensors=True)
        overlay.start()
        return app.exec()
    except Exception:
        tb = traceback.format_exc()
        _write_startup_error(tb)
        logger.critical("Fatal startup error:\n%s", tb)
        return 1
    finally:
        if sys.platform == "win32" and mutex_handle:
            try:
                import ctypes

                ctypes.windll.kernel32.CloseHandle(mutex_handle)
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
