param(
    [switch]$SkipClean
)

$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

$VenvDir = Join-Path $ProjectDir ".venv"
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"
$PyInstaller = Join-Path $VenvDir "Scripts\pyinstaller.exe"

if (-not (Test-Path $VenvPy)) {
    Write-Host "Creating virtual environment..."
    python -m venv $VenvDir
}

if (-not (Test-Path $PyInstaller)) {
    Write-Host "Installing requirements and PyInstaller..."
    & $VenvPy -m pip install -r (Join-Path $ProjectDir "requirements.txt") pyinstaller
}

$IconPath = Join-Path $ProjectDir "kitten.ico"
if (-not (Test-Path $IconPath)) {
    Write-Host "Generating kitten.ico..."
    & $VenvPy -c "import os, sys; os.environ['QT_QPA_PLATFORM']='offscreen'; sys.path.insert(0, r'$ProjectDir'); from pathlib import Path; from PyQt6.QtWidgets import QApplication; from cat_pkg.control_panel import save_kitten_ico; app = QApplication([]); save_kitten_ico(Path(r'$IconPath'))"
}

# Never remove an existing portable installation or its user data.
$ReleaseRoot = Join-Path $ProjectDir ("releases\\" + (Get-Date -Format "yyyyMMdd-HHmmss-fff"))
New-Item -ItemType Directory -Path $ReleaseRoot | Out-Null
$StageDistRoot = $ReleaseRoot
$env:GINGERKITTEN_DATA_DIR = ""

$PyInstallerArgs = @(
    "--specpath", $ReleaseRoot,
    "--workpath", (Join-Path $ProjectDir "build"),
    "--noconfirm",
    "--windowed",
    "--onedir",
    "--distpath", $StageDistRoot,
    "--name", "GingerKitten",
    "--icon", $IconPath,
    "--paths", $ProjectDir,
    "--collect-submodules", "winrt",
    "--exclude-module", "tkinter",
    "--exclude-module", "numpy",
    "--exclude-module", "PIL",
    "--exclude-module", "PyQt6.QtQml",
    "--exclude-module", "PyQt6.QtQuick",
    "--exclude-module", "PyQt6.QtSvg",
    "--exclude-module", "PyQt6.QtXml",
    "--exclude-module", "unittest",
    "--exclude-module", "pydoc"
)
if (-not $SkipClean) {
    $PyInstallerArgs += "--clean"
}
$PyInstallerArgs += (Join-Path $ProjectDir "main_kitten.py")

Write-Host "Building GingerKitten.exe with PyInstaller..."
& $PyInstaller @PyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE"
}

$DistDir = Join-Path $StageDistRoot "GingerKitten"

# Remove unused Qt translations & heavy unused DLLs/imageformats (verified via smoke test)
$PrunePaths = @(
    "_internal\PyQt6\Qt\translations",
    "_internal\PyQt6\Qt6\translations",
    "_internal\PyQt6\Qt6\bin\opengl32sw.dll",
    "_internal\PyQt6\Qt6\bin\Qt6Qml.dll",
    "_internal\PyQt6\Qt6\bin\Qt6Quick.dll",
    "_internal\PyQt6\Qt6\bin\Qt6Svg.dll",
    "_internal\PyQt6\Qt6\bin\Qt6Pdf.dll"
)
foreach ($Rel in $PrunePaths) {
    $Target = Join-Path $DistDir $Rel
    if (Test-Path $Target) {
        Write-Host "Pruning $Rel..."
        Remove-Item -Recurse -Force $Target
    }
}

$ImgFmtDir = Join-Path $DistDir "_internal\PyQt6\Qt6\plugins\imageformats"
if (Test-Path $ImgFmtDir) {
    Get-ChildItem $ImgFmtDir -File | Where-Object { $_.Name -ne "qico.dll" } | ForEach-Object {
        Write-Host "Pruning unused imageformat $($_.Name)..."
        Remove-Item -Force $_.FullName
    }
}

Copy-Item -LiteralPath (Join-Path $ProjectDir "voice") -Destination (Join-Path $DistDir "voice") -Recurse

# Pre-generate WAVs into data\sounds
$SoundsDir = Join-Path $DistDir "data\sounds"
Write-Host "Pre-generating procedural cat sounds in $SoundsDir..."
& $VenvPy -c "import sys; sys.path.insert(0, r'$ProjectDir'); from pathlib import Path; from cat_pkg.sounds import generate_all_sounds; files = generate_all_sounds(Path(r'$SoundsDir'), overwrite=True); print(f'Generated {len(files)} WAVs')"
if ($LASTEXITCODE -ne 0) {
    throw "Sound generation failed with exit code $LASTEXITCODE"
}

# Write README_How_To_Use.txt
$ReadmePath = Join-Path $DistDir "README_How_To_Use.txt"
$ReadmeText = @"
GingerKitten — Portable Windows Desktop Companion
=================================================

How to Start
------------
1. If Windows SmartScreen blocks the extracted app:
   Right-click GingerKitten.exe -> Properties -> check "Unblock" -> OK.
2. Double-click GingerKitten.exe (no Python or admin rights needed).
3. Your kitten will appear on the taskbar! Use the system tray icon or
   right-click the kitten anytime to open the Control Panel & Settings.

Mouse Interactions
------------------
- Left-click: Pet your kitten (+4 XP, +1 heart)
- Click & drag: Pick up and drop onto taskbar or an un-maximized window
- Double-click: Toss a bouncy yarn ball (+8 XP)
- Middle-click: Drop a salmon treat (+15 XP)
- Right-click: Context menu (treats, toys, hats closet, themes, size, quit)
- Hover: Shows name, level, hearts, XP bar, and treat jar count

Features
--------
- Sits silently while you work; explores ~2.5s after you pause
- Big jump onto smaller overlapping un-maximized windows
- Focus-reactive fur themes (Classic Ginger, Snowy Sakura flow glow, Coral, Tawny)
- Music grooving & meeting-aware auto-muting (Teams / Zoom / Meet / Webex)
- Wellness stretch/hydration nudges & cozy bolster bed naps
- Hats & accessories unlocked as you bond and level up

Sound
-----
Open System in the Control Panel for volume, frequency and previews.
Quiet reduces incidental calls. From 10 pm to 7 am local time, optional
calls pause and other sounds are softer. Meetings silence previews too.
Recording credits and CC BY-SA 3.0 terms are in voice/CREDITS.txt.

Aura
----
Choose Automatic by mood, a fixed color or Off in the Control Panel.
Set intensity and seconds per pulse. Deep focus uses Moonlight Lavender.

Personality and power
---------------------
Open the Control Panel to choose Curious, Playful, Sleepy or Affectionate.
Battery saver reduces frame rates and window checks. Drag between screens
or right-click and choose Move to display when multiple displays are connected.

Profiles and upgrades
---------------------
Quit the previous kitten before upgrading. Copy pet_profile.json,
pet_profile.json.bak and kitten_settings.json from its data folder into
the new data folder before launching. Keep the old copy until verified.
A damaged profile is retained with a .corrupt suffix. The backup holds
the previous save. The app checkpoints progress every 30 seconds and on exit.

Local activity
--------------
The app checks foreground window titles, idle time, typing rhythm and
media playback locally. It does not save typed text. Profile and settings
use data beside the executable when writable, otherwise LocalAppData or
a temporary folder. GINGERKITTEN_DATA_DIR overrides this location.
"@
Set-Content -Path $ReadmePath -Value $ReadmeText -Encoding UTF8

# Run smoke test on frozen executable (verify pruned Qt runtime works cleanly)
$ExePath = Join-Path $DistDir "GingerKitten.exe"
Write-Host "Running frozen smoke test..."
$Smoke = Start-Process -FilePath $ExePath -ArgumentList "--smoke-test" -WindowStyle Hidden -Wait -PassThru
if ($Smoke.ExitCode -ne 0) {
    throw "Frozen GingerKitten.exe --smoke-test failed with exit code $($Smoke.ExitCode)"
}

# Clean up any stray json/log/pid/stop/crashlog files from data\
$DistDataDir = Join-Path $DistDir "data"
Get-ChildItem -Path $DistDataDir -File | Where-Object {
    $_.Extension -in @(".json", ".log", ".pid", ".stop", ".center") -or $_.Name -eq "kitten_native_crashlog"
} | Remove-Item -Force

# Zip with forward-slash entry names using Python zipfile
$ZipPath = Join-Path $ReleaseRoot "GingerKitten_Portable.zip"
Write-Host "Creating $ZipPath with forward-slash entries..."
& $VenvPy -c "
import zipfile
from pathlib import Path

dist_dir = Path(r'$DistDir')
zip_path = Path(r'$ZipPath')
if zip_path.exists():
    zip_path.unlink()

with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for item in sorted(dist_dir.rglob('*')):
        if item.is_file():
            arcname = 'GingerKitten/' + item.relative_to(dist_dir).as_posix()
            zf.write(item, arcname)
print('Built zip:', zip_path, zip_path.stat().st_size, 'bytes')
"
if ($LASTEXITCODE -ne 0) {
    throw "Zip packaging failed"
}

# Unzip into a fresh temporary folder and smoke-test that copy
Write-Host "Verifying clean unzip + smoke test..."
& $VenvPy -c "
import subprocess, tempfile, zipfile
from pathlib import Path

zip_path = Path(r'$ZipPath')
with tempfile.TemporaryDirectory(prefix='gk_verify_') as tmp:
    tmp_path = Path(tmp)
    with zipfile.ZipFile(zip_path, 'r') as zf:
        bad = [n for n in zf.namelist() if '\\\\' in n]
        assert not bad, f'Backslashes found in zip entries: {bad[:5]}'
        zf.extractall(tmp_path)
    exe = tmp_path / 'GingerKitten' / 'GingerKitten.exe'
    assert exe.exists(), 'GingerKitten.exe missing in unzipped archive'
    res = subprocess.run([str(exe), '--smoke-test'], cwd=str(exe.parent))
    assert res.returncode == 0, f'Unzipped smoke test exited with {res.returncode}'
print('Verified clean unzip + GingerKitten.exe --smoke-test exit code 0!')
"
if ($LASTEXITCODE -ne 0) {
    throw "Unzipped verification failed"
}

Write-Host "Portable folder: $DistDir"
Write-Host "Packaging complete: $ZipPath"
