# Building a Windows release

Use a clean Windows x64 checkout with 64-bit Python 3.12. Run the [contributor checks](../CONTRIBUTING.md#check-your-change) before packaging. Keep the repository's source, recordings, credits and license together.

## Choose a package

| Format | PowerShell command from the project root | Output |
| --- | --- | --- |
| Single EXE | `& '.\Build Standalone.bat'` | `standalone\GingerKitten.exe` |
| Portable ZIP | `.\build_exe.ps1` | `releases\<timestamp>\GingerKitten_Portable.zip` |

The single-file builder uses PyInstaller and tests the EXE with a temporary user profile before replacing the previous output. For automation, pass `--no-pause` to the batch file. The portable builder expects a project-local virtual environment. Follow the [source setup](../README.md#run-from-source) first. It tests both the built directory and a fresh extraction. Users of this edition must extract the whole ZIP and keep its contents together.

## Verify and publish manually

1. Check the Windows tests on the intended commit. Build from that commit and record the Python and package versions with `.\.venv\Scripts\python.exe -m pip freeze`.
2. Test on a clean Windows account without Python. Check the tray, emoji menu, audio, a second launch, Quit and saved progress after reopening. Record the Windows versions actually tested.
3. Confirm that no personal settings, logs, profiles or signing keys are included. Check the source tag, [license](../LICENSE), [voice credits](../voice/CREDITS.txt) and notices for the dependency versions shipped.
4. Calculate the checksum of each final asset after signing, if applicable.

   ```powershell
   Get-FileHash .\standalone\GingerKitten.exe -Algorithm SHA256
   ```

5. Create a GitHub release from the tested commit with a version tag. Attach the EXE and any optional portable ZIP, provide the matching source and license notices, and include the checksums, changes, signing status and known issues. Keep binaries out of commits.
6. Download the published asset and compare its hash with the one in the release notes.

The Windows workflow runs checks only. It does not publish releases.
