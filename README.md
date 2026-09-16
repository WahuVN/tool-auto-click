# WAHU Auto Clicker & Macro Studio

A Windows desktop automation tool built with Python/Tkinter for normal, authorized input automation. It includes an auto-clicker, keyboard/mouse macro recorder, editable timeline, reusable presets, configurable global hotkeys, and a versioned JSON format.

## Highlights

- **Macro timeline/editor** — record keyboard and mouse actions, then edit, reorder, duplicate, or remove individual steps.
- **Auto-click modes** — click at the current cursor or at a fixed X/Y position captured from the mouse.
- **Repeat controls** — run until stopped or stop after a configured number of macro loops/clicks.
- **Playback speed** — scale macro hold/gap timing and auto-click interval from `0.1x` to `10x`.
- **Global hotkeys** — configurable start/stop, emergency stop, exit, recorder toggle, and timing adjustment keys.
- **Emergency cancellation** — event-driven workers wake immediately on stop; a held synthetic key is released in `finally` during cancellation.
- **Foreground guard** — optionally allow playback only while the selected application/game is active.
- **Import/export** — versioned JSON schema (`wahu.windows-auto-clicker`, current version `2`) with legacy migration and rejection of unsupported future schemas.
- **Safer persistence** — settings are written atomically with temp-file + `fsync` + replace semantics.
- **Keyboard access** — `Ctrl+S` saves settings, `Ctrl+O` imports a macro, `Ctrl+E` exports, and `Esc` triggers emergency stop while the app is focused.
- **Portable package path** — PyInstaller build script produces a single Windows executable.

The tool does **not** implement anti-detection, input evasion, CAPTCHA bypass, or service/game protection bypasses. Use automation only where you are permitted to do so.

## Requirements

- Windows 10/11
- Python 3.11+

```powershell
python -m pip install -r requirements.txt
```

## Run

```powershell
python auto_combo.py
```

Or use `01_AUTO_COMBO.bat`. The repository menu remains available through `00_MENU_AUTO_CLICK.bat`.

## Playback controls

The **Chế độ phát** section controls behavior shared by the macro and auto-click engines:

- **Tốc độ**: `1.0` is recorded/default timing; larger values run faster and smaller values run slower.
- **Lặp**: `until_stopped` runs until explicitly stopped; `count` stops after the requested number of macro loops or clicks.
- **Vị trí auto-click**: `cursor` clicks wherever the pointer currently is; `fixed` uses the configured X/Y coordinates.
- **Lấy vị trí chuột** captures the current pointer position and switches the auto-clicker to fixed mode.

## Default global hotkeys

| Action | Default |
| --- | --- |
| Toggle macro | `F6` |
| Toggle auto-click | `F7` |
| Emergency stop | `F8` |
| Decrease delay | `F9` |
| Exit | `F10` |
| Increase delay | `F11` |
| Toggle recorder | `Right Arrow` |

All bindings can be changed in the UI. Hotkeys must be unique.

## Macro JSON format

Saved settings and exported macros use a versioned document. A minimal example:

```json
{
  "schema": "wahu.windows-auto-clicker",
  "schema_version": 2,
  "speed_multiplier": 1.0,
  "repeat_mode": "until_stopped",
  "repeat_count": 1,
  "click_position_mode": "cursor",
  "fixed_x": 0,
  "fixed_y": 0,
  "steps": [
    {"type": "key", "value": "1", "hold": 0.04, "gap": 0.05}
  ]
}
```

Existing unversioned configuration files are treated as legacy v1 and migrated in memory. Documents from a newer unsupported schema version fail closed instead of being interpreted silently.

## Tests

```powershell
python -m unittest discover -s tests -v
python -m compileall -q auto_combo.py macro_core.py nine_router_image.py tests
```

CI runs the tests, compile check, and a PyInstaller packaging smoke test on Windows.

## Build a portable EXE

Install PyInstaller once:

```powershell
python -m pip install pyinstaller
```

Then run:

```powershell
build.bat
```

Output: `dist\WAHU-Auto-Clicker.exe`.

## Project layout

```text
auto_combo.py          Windows GUI, recording, hotkeys, playback workers
macro_core.py          Schema migration, validation, atomic JSON persistence
combo_config.json      Persisted/default macro configuration
build.bat              Portable Windows packaging
requirements.txt       Runtime dependencies
tests/                 Unit tests
.github/workflows/     Windows CI + packaging smoke
```

## Reference/provenance note

The UX upgrade was informed by feature-level review of PyMacroRecord and a modern autoclicker reference. PyMacroRecord is GPL-3.0 and the reviewed modern autoclicker clone did not expose a root `LICENSE` file at audit time, so their source code was **not copied**. The implementation in this repository is first-principles code.

The separate `nine_router_image.py` helper is experimental and is not required for the macro application.
