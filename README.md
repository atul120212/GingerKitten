# GingerKitten

A desktop cat for **Windows 10 and 11 (x64)**. GingerKitten walks along the taskbar, hops onto window edges and curls up for a nap. Pet it, toss yarn or unlock a new hat as you earn friendship XP.

![GingerKitten poses and aura colors on light and dark desktops](aura-preview.png)

[Getting started](#getting-started) | [Controls](#controls) | [Run from source](#run-from-source) | [Build an EXE](#build-an-exe) | [Troubleshooting](#troubleshooting)

## Getting started

If you have **GingerKitten.exe**, save it in a folder you plan to keep and double-click it. The standalone edition includes Python, Qt and the cat's voice recordings. Give it a few seconds to unpack and generate sounds on the first launch.

Look for the kitten near the taskbar. Right-click it to open the control panel, choose a personality, adjust size and movement, or change the glow and sound volume. You can also open the control panel from the system tray.

If you downloaded the repository's **Source code** ZIP, extract it and follow [Run from source](#run-from-source). Compiled files are excluded from Git.

## Controls

| Gesture | Action |
| --- | --- |
| Click | Pet the kitten |
| Drag and release | Move the kitten to another window or monitor |
| Double-click | Toss a yarn ball |
| Middle-click | Give a treat |
| Right-click | Open the emoji menu for treats, toys, accessories and settings |
| Right-click and choose Quit | Save progress and close the app |

Try **Toys & Tricks** for the laser pointer and feather wand. Choose **Movement Mode** to keep the kitten on the taskbar or make it stay put. To bring a hidden kitten back, use **Center Kitten on Taskbar** in the tray menu.

## Run from source

Install **64-bit Python 3.12** with the Windows Python launcher. Open PowerShell in the extracted or cloned project folder and run these commands once.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Double-click **Run Cat.bat**. To see startup errors in a terminal, run the following command instead.

```powershell
.\.venv\Scripts\python.exe main_kitten.py
```

Keep the `voice` and `cat_pkg` folders alongside `main_kitten.py`. Quit other copies before switching between editions.

## Build an EXE

With 64-bit Python 3.12 installed, double-click **Build Standalone.bat**. It prepares the Python environment, installs build dependencies and runs [build_single.py](build_single.py). The first build needs internet access for missing packages.

The builder checks the EXE in an isolated folder, renders a frame and tests recorded audio. After it passes, find **`standalone\GingerKitten.exe`**. This is the only file needed to run the standalone app. For a folder-based build or release instructions, see the [release guide](docs/RELEASING.md).

## Saves and privacy

| Edition | Default save folder |
| --- | --- |
| Standalone EXE | `%LOCALAPPDATA%\GingerKitten\data` |
| Source checkout | `data` in the project folder |
| Portable folder | `data` beside the portable EXE |

If the preferred folder is unwritable, the app tries other writable locations. Set `GINGERKITTEN_DATA_DIR` to choose a custom folder. To move a profile, quit the kitten and back up both folders first. Copy `pet_profile.json`, `pet_profile.json.bak` and `kitten_settings.json` if present, then start the new copy.

The kitten uses foreground app names and window titles, idle time, typing rhythm and media playback to react to activity on your PC. Typing detection counts key-state changes locally without saving the text you type. You can disable typing sync and music reactions in the control panel. Optional login startup uses the current user's Windows Run registry entry.

## Troubleshooting

- **No kitten appears.** Check the tray, including hidden icons. Launching the same copy again requests that it recenter. If startup failed, check `kitten_startup_error.log` or `kitten.log` in the save folder.
- **No sound.** Check Mute Sounds and volume. Meeting mode can silence previews, and quiet hours reduce calls. For source builds, check that the WAV files are in `voice`.
- **Build cannot replace the EXE.** Quit the standalone kitten and run the builder again.
- **Windows warns about an unsigned file.** Check where the file came from and compare its SHA-256 hash with the publisher's release notes if available. You can also build from reviewed source.
- **Removing the app.** Disable auto-start in the kitten menu before quitting and deleting the EXE. Keep the save folder if you want to retain progress.

## Contributing and licensing

See [Contributing](CONTRIBUTING.md) for the code map, tests and reporting guidelines. Read the [security policy](SECURITY.md) before reporting a vulnerability.

The code and original artwork use [GPL-3.0-only](LICENSE). Edited voice recordings use **CC BY-SA 3.0**. See [recording credits and edits](voice/CREDITS.txt). Third-party dependencies retain their respective licenses.
