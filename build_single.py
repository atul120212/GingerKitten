"""Build and validate the Windows x64 single-file release."""
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent


def build():
    if sys.platform != "win32" or platform.machine().lower() != "amd64" or sys.maxsize <= 2**32:
        raise SystemExit("Use 64-bit Python on Windows x64.")
    output = ROOT / "standalone"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="kitten_build_", dir=output) as folder:
        work = Path(folder)
        dist = work / "isolated"
        hook = work / "profile.py"
        hook.write_text(
            'import os\n'
            'if os.environ.get("LOCALAPPDATA") and not os.environ.get("GINGERKITTEN_DATA_DIR"):\n'
            '    os.environ["GINGERKITTEN_DATA_DIR"] = os.path.join(os.environ["LOCALAPPDATA"], "GingerKitten", "data")\n',
            encoding="utf-8",
        )
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--onefile", "--windowed",
            "--name", "GingerKitten", "--icon", ROOT / "kitten.ico",
            "--runtime-hook", hook, "--collect-submodules", "winrt",
            "--add-data", f"{ROOT}/voice/*.wav;voice", "--add-data", f"{ROOT}/voice/CREDITS.txt;voice",
            "--add-data", f"{ROOT}/LICENSE;.", "--exclude-module", "tkinter",
            "--specpath", work, "--workpath", work / "build", "--distpath", dist,
            "--log-level", "WARN", ROOT / "main_kitten.py",
        ], cwd=ROOT, check=True)
        exe = dist / "GingerKitten.exe"
        if list(dist.iterdir()) != [exe]:
            raise RuntimeError("Expected a single standalone executable")
        print("Testing the isolated EXE and bundled audio...", flush=True)
        env = os.environ.copy()
        for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "GINGERKITTEN_DATA_DIR", "QT_PLUGIN_PATH"):
            env.pop(key, None)
        env["LOCALAPPDATA"] = str(work / "test_profile")
        env["PATH"] = os.pathsep.join([os.path.join(os.environ["SYSTEMROOT"], "System32"), os.environ["SYSTEMROOT"]])
        result = subprocess.run([exe, "--smoke-test"], cwd=dist, env=env, timeout=120)
        profile = work / "test_profile" / "GingerKitten" / "data"
        if result.returncode or not (profile / "kitten.log").exists():
            error = profile / "kitten_startup_error.log"
            if error.exists():
                print(error.read_text(encoding="utf-8"))
            raise RuntimeError(f"Standalone test failed (exit {result.returncode})")
        target = output / exe.name
        exe.replace(target)
        print(f"Verified {target} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
