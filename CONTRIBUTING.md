# Contributing to GingerKitten

Bug reports, accessibility improvements, animation refinements and Windows compatibility fixes are welcome.

## Make a change

1. Fork the repository, clone your fork and follow the [Windows setup instructions](README.md#run-from-source).
2. Create a branch with `git switch -c fix/short-description`.
3. Keep each change focused and add a regression test for a bug when possible.
4. Run the checks below, push your branch and open a pull request describing what changed and how you tested it.

## Where to work

| Area | Files under `cat_pkg/` |
| --- | --- |
| Movement, actions and window ledges | `behavior.py`, `window_tracker.py` |
| Drawing, poses and colors | `chibi_renderer.py`, `theme.py` |
| Overlay and controls | `window.py`, `control_panel.py` |
| Saves and preferences | `pet_state.py`, `cat_config.py` |
| Activity detection and sound | `live_senses.py`, `local_telemetry.py`, `sounds.py` |

## Check your change

Run from the project root in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tests\features_test.py
.\.venv\Scripts\python.exe main_kitten.py --smoke-test
```

The feature suite uses temporary profiles and a simulated autostart setting. The smoke test checks Qt rendering and recorded audio decoding. For visual changes, run `.\.venv\Scripts\python.exe tools\render_refs.py --size medium` and inspect the sheets in `build/references`. Check the live overlay on light and dark backgrounds.

## Packaging and automation

The Windows workflow runs unit, feature and smoke tests on pushes and pull requests. The feature suite exercises the right-click menu, so keep the Quit action's object name stable when changing its label. For changes to recording paths or packaging, also run the [standalone build](docs/RELEASING.md).

A normal checkout uses its own `.venv` and `data`. An ignored `.local-kitten-paths` marker enables compatibility with a neighboring `GingerKitten` installation on an existing development PC. Leave this marker out of releases and tests.

## Reports and assets

For bugs, include Windows and Python versions, reproduction steps, expected behavior and actual behavior. For display issues, include monitor layout and scaling. Remove personal details from logs and screenshots. Keep profiles, settings and generated builds out of commits.

Submit code under GPL-3.0-only. For new recordings, include the creator, source URL, license and edits in `voice/CREDITS.txt` and confirm permission to redistribute the edits under CC BY-SA 3.0.
