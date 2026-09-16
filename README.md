# Windows Auto Clicker / Macro Recorder

A lightweight Windows desktop macro tool built with Python, tkinter, `keyboard`, `mouse`, and `pydirectinput`.

The app can record keyboard/mouse actions, replay timed sequences, manage reusable combo presets, and optionally restrict playback to a selected foreground application.

## Highlights

- Record real keyboard and mouse input into editable macro steps.
- Replay key presses and mouse clicks with per-step hold/gap timing.
- Global hotkeys for start/stop, emergency stop, exit, recording toggle, and delay tuning.
- Multiple named macro presets stored in JSON.
- Foreground-process guard to prevent accidental playback in the wrong application.
- Delay scaling for quick timing adjustments.
- Background worker threads with explicit stop events.
- Small tested helper layer for virtual-key resolution, path normalization, and step copying.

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

Or use the included Windows launchers:

- `00_MENU_AUTO_CLICK.bat`
- `01_AUTO_COMBO.bat`
- `03_CAI_DEPENDENCY.bat`

## Default hotkeys

| Action | Key |
| --- | --- |
| Toggle macro | `F6` |
| Toggle auto-click | `F7` |
| Emergency stop | `F8` |
| Decrease delay | `F9` |
| Exit | `F10` |
| Increase delay | `F11` |
| Toggle recorder | `Right Arrow` |

All bindings can be changed in the UI.

## Safety behavior

The optional foreground guard checks the active process path/window before sending input. The emergency-stop hotkey disables both macro and auto-click workers immediately.

Use automation only where you are allowed to do so. Applications and online services may prohibit macros or synthetic input.

## Tests

```powershell
python -m unittest discover -s tests -v
```

CI also runs a compile check on Windows.

## Project layout

```text
auto_combo.py          Main GUI and macro engine
combo_config.json      Example/default macro configuration
requirements.txt       Runtime dependencies
tests/                 Helper tests
.github/workflows/     Windows CI
```

## Notes

The repository also contains a small experimental image-API client used during development; it is not required for the macro application.

---

Vietnamese note: công cụ hỗ trợ ghi/phát lại chuỗi phím và click, chỉnh delay, lưu nhiều bộ combo và có khóa theo cửa sổ đang dùng.
