import ctypes
import ctypes.wintypes as wintypes
import json
import os
import sys
import threading
import time
import tkinter as tk
from queue import Empty, Queue
from tkinter import filedialog, messagebox, simpledialog, ttk

import keyboard
import pydirectinput

from macro_core import (
    atomic_write_json,
    clamp_speed,
    export_document,
    migrate_document,
    normalize_position,
    normalize_repeat,
)

try:
    import mouse
except Exception:
    mouse = None


APP_TITLE = "WAHU Auto Clicker & Macro Studio"
APP_DIR = (
    os.path.dirname(os.path.abspath(sys.executable))
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)
CONFIG_FILE = os.path.join(APP_DIR, "combo_config.json")
DEFAULT_COMBO_SET_NAME = "Combo hien tai"
MIN_DELAY = 0.0
DELAY_STEP_DEFAULT = 0.01

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


DEFAULT_STEPS = [
    {"type": "key", "value": "1", "hold": 0.04, "gap": 0.05},
    {"type": "key", "value": "2", "hold": 0.04, "gap": 0.05},
    {"type": "key", "value": "3", "hold": 0.04, "gap": 0.06},
    {"type": "key", "value": "e", "hold": 0.05, "gap": 0.08},
    {"type": "key", "value": "q", "hold": 0.05, "gap": 0.12},
]


DEFAULT_CONFIG = {
    "target_game_root": r"D:\Game\Wuthering Waves Game",
    "autoclick_interval": 0.08,
    "combo_loop_delay": 0.03,
    "speed_multiplier": 1.0,
    "repeat_mode": "until_stopped",
    "repeat_count": 1,
    "click_position_mode": "cursor",
    "fixed_x": 0,
    "fixed_y": 0,
    "hotkeys": {
        "combo": "f6",
        "click": "f7",
        "stop": "f8",
        "exit": "f10",
        "delay_up": "f11",
        "delay_down": "f9",
        "record_toggle": "right",
    },
    "steps": DEFAULT_STEPS,
}


VK_NAME_MAP = {
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "space": 0x20,
    "enter": 0x0D,
    "esc": 0x1B,
    "tab": 0x09,
}


def resolve_virtual_key_code(key_name: str) -> int | None:
    key = (key_name or "").strip().lower()
    if not key:
        return None

    if key in VK_NAME_MAP:
        return VK_NAME_MAP[key]

    if len(key) == 1 and key.isalpha():
        return ord(key.upper())

    if len(key) == 1 and key.isdigit():
        return ord(key)

    if key.startswith("f") and key[1:].isdigit():
        f_number = int(key[1:])
        if 1 <= f_number <= 24:
            return 0x6F + f_number

    return None


def get_foreground_process_path() -> str:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""

    process_id = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
    pid = process_id.value
    if not pid:
        return ""

    h_process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h_process:
        return ""

    try:
        buffer_length = wintypes.DWORD(4096)
        image_name = ctypes.create_unicode_buffer(buffer_length.value)
        ok = kernel32.QueryFullProcessImageNameW(
            h_process,
            0,
            image_name,
            ctypes.byref(buffer_length),
        )
        if not ok:
            return ""
        return image_name.value
    finally:
        kernel32.CloseHandle(h_process)


def get_foreground_window_title() -> str:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""

    text_length = user32.GetWindowTextLengthW(hwnd)
    if text_length <= 0:
        return ""

    text_buffer = ctypes.create_unicode_buffer(text_length + 1)
    user32.GetWindowTextW(hwnd, text_buffer, text_length + 1)
    return text_buffer.value


def normalize_windows_path(path: str) -> str:
    if not path:
        return ""

    normalized = os.path.normcase(os.path.normpath(path.strip()))
    if normalized.startswith("\\\\?\\"):
        normalized = normalized[4:]
    return normalized


def deep_copy_steps(steps: list[dict]) -> list[dict]:
    return [
        {
            "type": str(step.get("type", "key")).lower(),
            "value": str(step.get("value", "1")),
            "hold": float(step.get("hold", 0.04)),
            "gap": float(step.get("gap", 0.05)),
        }
        for step in steps
    ]


class AutoComboApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1280x820")
        self.root.minsize(1160, 720)

        self.state_lock = threading.Lock()
        self.log_queue: Queue[str] = Queue()
        self.pending_delay_ratios: Queue[float] = Queue()
        self.pending_record_toggle_requests: Queue[int] = Queue()
        self.hotkey_handlers: list[int] = []
        self.delay_step_value = DELAY_STEP_DEFAULT

        self.recording_active = False
        self.recording_status_var = tk.StringVar(value="KHONG GHI")
        self.recorded_actions: list[dict] = []
        self.record_keydown_map: dict[int, tuple[int, float]] = {}
        self.record_keyboard_hook = None
        self.record_mouse_hook = None
        self.record_ignore_keys: set[str] = set()
        self.record_toggle_vk: int | None = None
        self.record_toggle_key_down = False
        self.record_toggle_last_trigger = 0.0
        self.record_toggle_cooldown_seconds = 0.20

        self.combo_running = threading.Event()
        self.click_running = threading.Event()
        self.stop_all = threading.Event()
        self.combo_wake = threading.Event()
        self.click_wake = threading.Event()

        self.target_game_root = DEFAULT_CONFIG["target_game_root"]
        self.autoclick_interval = float(DEFAULT_CONFIG["autoclick_interval"])
        self.combo_loop_delay = float(DEFAULT_CONFIG["combo_loop_delay"])
        self.speed_multiplier = float(DEFAULT_CONFIG["speed_multiplier"])
        self.repeat_mode = str(DEFAULT_CONFIG["repeat_mode"])
        self.repeat_count = int(DEFAULT_CONFIG["repeat_count"])
        self.click_position_mode = str(DEFAULT_CONFIG["click_position_mode"])
        self.fixed_x = int(DEFAULT_CONFIG["fixed_x"])
        self.fixed_y = int(DEFAULT_CONFIG["fixed_y"])
        self.strict_game_check = True
        self.combo_steps = deep_copy_steps(DEFAULT_CONFIG["steps"])

        self.target_var = tk.StringVar(value=self.target_game_root)
        self.autoclick_var = tk.StringVar(value=str(self.autoclick_interval))
        self.combo_loop_var = tk.StringVar(value=str(self.combo_loop_delay))
        self.speed_var = tk.StringVar(value=str(self.speed_multiplier))
        self.repeat_mode_var = tk.StringVar(value=self.repeat_mode)
        self.repeat_count_var = tk.StringVar(value=str(self.repeat_count))
        self.click_position_mode_var = tk.StringVar(value=self.click_position_mode)
        self.fixed_x_var = tk.StringVar(value=str(self.fixed_x))
        self.fixed_y_var = tk.StringVar(value=str(self.fixed_y))
        self.strict_game_check_var = tk.BooleanVar(value=self.strict_game_check)
        self.foreground_info_var = tk.StringVar(value="-")

        hotkeys = DEFAULT_CONFIG["hotkeys"]
        self.hotkey_combo_var = tk.StringVar(value=hotkeys["combo"])
        self.hotkey_click_var = tk.StringVar(value=hotkeys["click"])
        self.hotkey_stop_var = tk.StringVar(value=hotkeys["stop"])
        self.hotkey_exit_var = tk.StringVar(value=hotkeys["exit"])
        self.hotkey_delay_up_var = tk.StringVar(value=hotkeys["delay_up"])
        self.hotkey_delay_down_var = tk.StringVar(value=hotkeys["delay_down"])
        self.hotkey_record_toggle_var = tk.StringVar(value=hotkeys["record_toggle"])

        self.delay_step_var = tk.StringVar(value=str(DELAY_STEP_DEFAULT))

        self.combo_sets: dict[str, dict] = {
            DEFAULT_COMBO_SET_NAME: {
                "autoclick_interval": self.autoclick_interval,
                "combo_loop_delay": self.combo_loop_delay,
                "steps": deep_copy_steps(self.combo_steps),
            }
        }
        self.combo_set_var = tk.StringVar(value=DEFAULT_COMBO_SET_NAME)

        self.step_type_var = tk.StringVar(value="key")
        self.step_value_var = tk.StringVar(value="1")
        self.step_click_button_var = tk.StringVar(value="left")
        self.step_hold_var = tk.StringVar(value="0.04")
        self.step_gap_var = tk.StringVar(value="0.05")

        self.status_var = tk.StringVar(value="San sang")
        self.combo_status_var = tk.StringVar(value="TAT")
        self.click_status_var = tk.StringVar(value="TAT")
        self.game_status_var = tk.StringVar(value="Khong ro")

        self.build_ui()
        self.step_type_var.trace_add("write", self.on_step_type_changed)
        self.sync_step_input_mode()
        self.refresh_steps_tree()

        self.load_config(silent=True)
        self.apply_settings_from_ui(show_message=False)
        self.apply_hotkeys(show_message=False)

        pydirectinput.PAUSE = 0
        pydirectinput.FAILSAFE = False

        self.combo_thread = threading.Thread(target=self.combo_worker, daemon=True)
        self.click_thread = threading.Thread(target=self.click_worker, daemon=True)
        self.combo_thread.start()
        self.click_thread.start()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Control-s>", lambda _event: self.save_config())
        self.root.bind("<Control-o>", lambda _event: self.import_macro())
        self.root.bind("<Control-e>", lambda _event: self.export_macro())
        self.root.bind("<Escape>", lambda _event: self.emergency_stop())
        self.root.after(120, self.process_log_queue)
        self.root.after(250, self.refresh_runtime_status)

        self.log("Da mo ung dung")

    def build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill="both", expand=True)

        top_frame = ttk.LabelFrame(outer, text="Game + Toc do", padding=10)
        top_frame.pack(fill="x")

        ttk.Label(top_frame, text="Thu muc game").grid(row=0, column=0, sticky="w")
        ttk.Entry(top_frame, textvariable=self.target_var, width=78).grid(
            row=0, column=1, sticky="we", padx=6
        )
        ttk.Button(top_frame, text="Chon thu muc", command=self.pick_game_folder).grid(row=0, column=2)

        ttk.Label(top_frame, text="Delay auto click (giay)").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(top_frame, textvariable=self.autoclick_var, width=20).grid(
            row=1, column=1, sticky="w", padx=6, pady=(8, 0)
        )

        ttk.Label(top_frame, text="Delay lap combo (giay)").grid(row=1, column=2, sticky="w", pady=(8, 0), padx=(12, 0))
        ttk.Entry(top_frame, textvariable=self.combo_loop_var, width=20).grid(
            row=1, column=3, sticky="w", padx=6, pady=(8, 0)
        )

        ttk.Button(top_frame, text="Ap dung", command=self.apply_settings_from_ui).grid(
            row=1, column=4, sticky="e", padx=(12, 0), pady=(8, 0)
        )

        ttk.Checkbutton(
            top_frame,
            text="Chi chay khi dung cua so game",
            variable=self.strict_game_check_var,
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        ttk.Label(top_frame, text="Cua so dang dung:").grid(row=2, column=2, sticky="w", padx=(12, 0), pady=(8, 0))
        ttk.Label(top_frame, textvariable=self.foreground_info_var).grid(row=2, column=3, columnspan=2, sticky="w", pady=(8, 0))

        top_frame.columnconfigure(1, weight=1)

        playback_frame = ttk.LabelFrame(outer, text="Che do phat", padding=10)
        playback_frame.pack(fill="x", pady=(10, 0))
        ttk.Label(playback_frame, text="Toc do").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            playback_frame,
            textvariable=self.speed_var,
            values=["0.5", "0.75", "1.0", "1.25", "1.5", "2.0", "3.0"],
            width=8,
        ).grid(row=0, column=1, padx=(4, 12), sticky="w")
        ttk.Label(playback_frame, text="Lap").grid(row=0, column=2, sticky="w")
        ttk.Combobox(
            playback_frame,
            textvariable=self.repeat_mode_var,
            values=["until_stopped", "count"],
            state="readonly",
            width=15,
        ).grid(row=0, column=3, padx=(4, 6), sticky="w")
        ttk.Entry(playback_frame, textvariable=self.repeat_count_var, width=8).grid(row=0, column=4, padx=(0, 12))
        ttk.Label(playback_frame, text="Vi tri auto-click").grid(row=0, column=5, sticky="w")
        ttk.Combobox(
            playback_frame,
            textvariable=self.click_position_mode_var,
            values=["cursor", "fixed"],
            state="readonly",
            width=10,
        ).grid(row=0, column=6, padx=(4, 6))
        ttk.Label(playback_frame, text="X").grid(row=0, column=7, sticky="e")
        ttk.Entry(playback_frame, textvariable=self.fixed_x_var, width=7).grid(row=0, column=8, padx=(4, 6))
        ttk.Label(playback_frame, text="Y").grid(row=0, column=9, sticky="e")
        ttk.Entry(playback_frame, textvariable=self.fixed_y_var, width=7).grid(row=0, column=10, padx=(4, 6))
        ttk.Button(playback_frame, text="Lay vi tri chuot", command=self.capture_cursor_position).grid(row=0, column=11, padx=(4, 6))
        ttk.Button(playback_frame, text="Ap dung", command=self.apply_settings_from_ui).grid(row=0, column=12)

        combo_set_frame = ttk.LabelFrame(outer, text="Bo combo", padding=10)
        combo_set_frame.pack(fill="x", pady=(10, 0))

        ttk.Label(combo_set_frame, text="Bo dang chon").grid(row=0, column=0, sticky="w")
        self.combo_set_combo = ttk.Combobox(
            combo_set_frame,
            textvariable=self.combo_set_var,
            state="readonly",
            width=30,
        )
        self.combo_set_combo.grid(row=0, column=1, padx=(6, 10), sticky="w")
        self.combo_set_combo.bind("<<ComboboxSelected>>", lambda _event: self.load_selected_combo_set())

        ttk.Button(combo_set_frame, text="Tai bo", command=self.load_selected_combo_set).grid(row=0, column=2, padx=(0, 6))
        ttk.Button(combo_set_frame, text="Luu bo hien tai", command=self.save_current_to_selected_combo_set).grid(
            row=0, column=3, padx=(0, 6)
        )
        ttk.Button(combo_set_frame, text="Tao bo moi", command=self.create_combo_set).grid(row=0, column=4, padx=(0, 6))
        ttk.Button(combo_set_frame, text="Xoa bo", command=self.delete_combo_set).grid(row=0, column=5)

        ttk.Separator(combo_set_frame, orient="horizontal").grid(row=1, column=0, columnspan=8, sticky="we", pady=(8, 8))

        ttk.Label(combo_set_frame, text="Ghi combo:").grid(row=2, column=0, sticky="w")
        ttk.Label(combo_set_frame, textvariable=self.recording_status_var).grid(row=2, column=1, sticky="w")
        ttk.Button(combo_set_frame, text="Bat dau ghi", command=self.start_recording_combo).grid(
            row=2, column=2, padx=(0, 6)
        )
        ttk.Button(combo_set_frame, text="Dung ghi va nap", command=self.stop_recording_combo).grid(
            row=2, column=3, padx=(0, 6)
        )
        ttk.Button(combo_set_frame, text="Huy ghi", command=self.cancel_recording_combo).grid(row=2, column=4)
        ttk.Label(combo_set_frame, text="(Mo game roi bam ghi, danh 1 combo, quay lai bam dung ghi)").grid(
            row=2, column=5, sticky="w"
        )

        hotkey_frame = ttk.LabelFrame(outer, text="Phim nong", padding=10)
        hotkey_frame.pack(fill="x", pady=(10, 0))

        ttk.Label(hotkey_frame, text="Bat/Tat Combo").grid(row=0, column=0, sticky="w")
        ttk.Entry(hotkey_frame, textvariable=self.hotkey_combo_var, width=10).grid(row=0, column=1, padx=(4, 12))

        ttk.Label(hotkey_frame, text="Bat/Tat Click").grid(row=0, column=2, sticky="w")
        ttk.Entry(hotkey_frame, textvariable=self.hotkey_click_var, width=10).grid(row=0, column=3, padx=(4, 12))

        ttk.Label(hotkey_frame, text="Dung khan cap").grid(row=0, column=4, sticky="w")
        ttk.Entry(hotkey_frame, textvariable=self.hotkey_stop_var, width=10).grid(row=0, column=5, padx=(4, 12))

        ttk.Label(hotkey_frame, text="Thoat").grid(row=0, column=6, sticky="w")
        ttk.Entry(hotkey_frame, textvariable=self.hotkey_exit_var, width=10).grid(row=0, column=7, padx=(4, 12))

        ttk.Label(hotkey_frame, text="Tang delay").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(hotkey_frame, textvariable=self.hotkey_delay_up_var, width=10).grid(row=1, column=1, padx=(4, 12), pady=(8, 0))

        ttk.Label(hotkey_frame, text="Giam delay").grid(row=1, column=2, sticky="w", pady=(8, 0))
        ttk.Entry(hotkey_frame, textvariable=self.hotkey_delay_down_var, width=10).grid(row=1, column=3, padx=(4, 12), pady=(8, 0))

        ttk.Label(hotkey_frame, text="Buoc tang/giam").grid(row=1, column=4, sticky="w", pady=(8, 0))
        ttk.Entry(hotkey_frame, textvariable=self.delay_step_var, width=10).grid(row=1, column=5, padx=(4, 12), pady=(8, 0))

        ttk.Label(hotkey_frame, text="Ghi combo toggle").grid(row=1, column=6, sticky="w", pady=(8, 0))
        ttk.Entry(hotkey_frame, textvariable=self.hotkey_record_toggle_var, width=10).grid(
            row=1, column=7, padx=(4, 12), pady=(8, 0)
        )

        ttk.Button(hotkey_frame, text="Ap dung phim nong", command=self.apply_hotkeys).grid(row=1, column=8, pady=(8, 0))

        edit_frame = ttk.LabelFrame(outer, text="Chinh sua buoc combo", padding=10)
        edit_frame.pack(fill="x", pady=(10, 0))

        ttk.Label(edit_frame, text="Kieu").grid(row=0, column=0, sticky="w")
        self.step_type_combo = ttk.Combobox(
            edit_frame,
            textvariable=self.step_type_var,
            values=["key", "click"],
            state="readonly",
            width=10,
        )
        self.step_type_combo.grid(row=0, column=1, padx=(4, 12), sticky="w")

        ttk.Label(edit_frame, text="Phim").grid(row=0, column=2, sticky="w")
        self.step_value_entry = ttk.Entry(edit_frame, textvariable=self.step_value_var, width=20)
        self.step_value_entry.grid(row=0, column=3, padx=(4, 12), sticky="w")

        ttk.Label(edit_frame, text="Nut chuot").grid(row=0, column=4, sticky="w")
        self.step_click_combo = ttk.Combobox(
            edit_frame,
            textvariable=self.step_click_button_var,
            values=["left", "right", "middle"],
            state="readonly",
            width=10,
        )
        self.step_click_combo.grid(row=0, column=5, padx=(4, 12), sticky="w")

        ttk.Label(edit_frame, text="Hold (giay)").grid(row=0, column=6, sticky="w")
        ttk.Entry(edit_frame, textvariable=self.step_hold_var, width=10).grid(row=0, column=7, padx=(4, 6))
        ttk.Button(edit_frame, text="-", width=3, command=lambda: self.adjust_step_field("hold", -self.get_delay_step())).grid(
            row=0, column=8
        )
        ttk.Button(edit_frame, text="+", width=3, command=lambda: self.adjust_step_field("hold", self.get_delay_step())).grid(
            row=0, column=9, padx=(2, 10)
        )

        ttk.Label(edit_frame, text="Gap (giay)").grid(row=0, column=10, sticky="w")
        ttk.Entry(edit_frame, textvariable=self.step_gap_var, width=10).grid(row=0, column=11, padx=(4, 6))
        ttk.Button(edit_frame, text="-", width=3, command=lambda: self.adjust_step_field("gap", -self.get_delay_step())).grid(
            row=0, column=12
        )
        ttk.Button(edit_frame, text="+", width=3, command=lambda: self.adjust_step_field("gap", self.get_delay_step())).grid(
            row=0, column=13, padx=(2, 10)
        )

        ttk.Button(edit_frame, text="Them buoc", command=self.add_step).grid(row=0, column=14, padx=(0, 6))
        ttk.Button(edit_frame, text="Cap nhat buoc", command=self.update_step).grid(row=0, column=15, padx=(0, 6))
        ttk.Button(edit_frame, text="Xoa form", command=self.clear_step_form).grid(row=0, column=16)

        ttk.Button(edit_frame, text="Click trai nhanh", command=lambda: self.set_click_type("left")).grid(
            row=1, column=5, sticky="w", pady=(8, 0), columnspan=2
        )
        ttk.Button(edit_frame, text="Click phai nhanh", command=lambda: self.set_click_type("right")).grid(
            row=1, column=7, sticky="w", pady=(8, 0), columnspan=2
        )
        ttk.Button(edit_frame, text="Cham hon +10%", command=lambda: self.scale_all_delays(1.10)).grid(
            row=1, column=10, sticky="w", pady=(8, 0), columnspan=2
        )
        ttk.Button(edit_frame, text="Nhanh hon -10%", command=lambda: self.scale_all_delays(0.90)).grid(
            row=1, column=12, sticky="w", pady=(8, 0), columnspan=2
        )
        ttk.Label(edit_frame, text="(Co the dung phim nong tang/giam delay de chinh nhanh)").grid(
            row=1, column=14, columnspan=3, sticky="w", pady=(8, 0)
        )

        list_frame = ttk.LabelFrame(outer, text="Danh sach buoc combo", padding=10)
        list_frame.pack(fill="both", expand=True, pady=(10, 0))

        columns = ("index", "type", "value", "hold", "gap")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=14)
        self.tree.heading("index", text="#")
        self.tree.heading("type", text="Kieu")
        self.tree.heading("value", text="Gia tri")
        self.tree.heading("hold", text="Hold (giay)")
        self.tree.heading("gap", text="Gap (giay)")

        self.tree.column("index", width=55, anchor="center")
        self.tree.column("type", width=100, anchor="center")
        self.tree.column("value", width=220, anchor="center")
        self.tree.column("hold", width=120, anchor="center")
        self.tree.column("gap", width=120, anchor="center")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)

        yscroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        yscroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=yscroll.set)

        actions_frame = ttk.Frame(outer)
        actions_frame.pack(fill="x", pady=(8, 0))

        ttk.Button(actions_frame, text="Xoa", command=self.remove_step).pack(side="left")
        ttk.Button(actions_frame, text="Len", command=self.move_step_up).pack(side="left", padx=(6, 0))
        ttk.Button(actions_frame, text="Xuong", command=self.move_step_down).pack(side="left", padx=(6, 0))
        ttk.Button(actions_frame, text="Nhan doi", command=self.duplicate_step).pack(side="left", padx=(6, 0))

        ttk.Separator(actions_frame, orient="vertical").pack(side="left", fill="y", padx=12)

        ttk.Button(actions_frame, text="Bat/Tat Combo", command=self.toggle_combo).pack(side="left")
        ttk.Button(actions_frame, text="Bat/Tat Click", command=self.toggle_click).pack(side="left", padx=(6, 0))
        ttk.Button(actions_frame, text="Dung khan cap", command=self.emergency_stop).pack(side="left", padx=(6, 0))

        ttk.Separator(actions_frame, orient="vertical").pack(side="left", fill="y", padx=12)

        ttk.Button(actions_frame, text="Luu cau hinh", command=self.save_config).pack(side="left")
        ttk.Button(actions_frame, text="Tai cau hinh", command=lambda: self.load_config(silent=False)).pack(
            side="left", padx=(6, 0)
        )
        ttk.Button(actions_frame, text="Xuat macro", command=self.export_macro).pack(side="left", padx=(6, 0))
        ttk.Button(actions_frame, text="Nhap macro", command=self.import_macro).pack(side="left", padx=(6, 0))

        status_frame = ttk.LabelFrame(outer, text="Trang thai", padding=10)
        status_frame.pack(fill="x", pady=(10, 0))

        ttk.Label(status_frame, text="Combo:").grid(row=0, column=0, sticky="w")
        ttk.Label(status_frame, textvariable=self.combo_status_var, width=8).grid(row=0, column=1, sticky="w")

        ttk.Label(status_frame, text="Auto Click:").grid(row=0, column=2, sticky="w", padx=(12, 0))
        ttk.Label(status_frame, textvariable=self.click_status_var, width=8).grid(row=0, column=3, sticky="w")

        ttk.Label(status_frame, text="Dang o cua so game:").grid(row=0, column=4, sticky="w", padx=(12, 0))
        ttk.Label(status_frame, textvariable=self.game_status_var, width=8).grid(row=0, column=5, sticky="w")

        ttk.Label(status_frame, text="Thong bao:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Label(status_frame, textvariable=self.status_var).grid(row=1, column=1, columnspan=5, sticky="w", pady=(8, 0))

        log_frame = ttk.LabelFrame(outer, text="Nhat ky", padding=8)
        log_frame.pack(fill="both", expand=False, pady=(10, 0))

        self.log_text = tk.Text(log_frame, height=8, wrap="word", state="disabled")
        self.log_text.pack(fill="both", expand=True)

        self.refresh_combo_set_combobox(select_name=self.combo_set_var.get())

    def parse_positive_float(self, raw: str, field_name: str) -> float:
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError(f"{field_name} phai la so") from exc

        if value < 0:
            raise ValueError(f"{field_name} phai >= 0")
        return value

    def get_delay_step(self) -> float:
        try:
            step = self.parse_positive_float(self.delay_step_var.get(), "Buoc tang/giam")
        except ValueError:
            step = DELAY_STEP_DEFAULT
            self.delay_step_var.set(str(DELAY_STEP_DEFAULT))

        if step == 0:
            step = DELAY_STEP_DEFAULT
            self.delay_step_var.set(str(DELAY_STEP_DEFAULT))
        return step

    def normalize_recorded_key(self, raw_name: str) -> str:
        if not raw_name:
            return ""

        name = raw_name.strip().lower()
        mapping = {
            "space": "space",
            "space bar": "space",
            "return": "enter",
            "esc": "esc",
            "left arrow": "left",
            "right arrow": "right",
            "up arrow": "up",
            "down arrow": "down",
        }

        if name in mapping:
            return mapping[name]

        if name.startswith("numpad "):
            suffix = name.replace("numpad ", "", 1).strip()
            if suffix.isdigit() and len(suffix) == 1:
                return suffix

        return name

    def build_record_ignore_keys(self) -> set[str]:
        ignore = {
            "alt",
            "alt gr",
            "left alt",
            "right alt",
            "tab",
            "shift",
            "left shift",
            "right shift",
            "ctrl",
            "left ctrl",
            "right ctrl",
            "windows",
            "left windows",
            "right windows",
            "menu",
            "caps lock",
            "num lock",
            "scroll lock",
        }

        mapping = self.build_hotkey_map()
        for key_name in mapping.values():
            if key_name:
                ignore.add(key_name.strip().lower())

        return ignore

    def start_recording_combo(self, show_popup: bool = True) -> None:
        if mouse is None:
            if show_popup:
                messagebox.showerror("Ghi combo", "Thieu thu vien mouse. Hay chay lai file run_auto_combo.bat")
            self.log("Khong bat duoc ghi: thieu thu vien mouse")
            return

        if self.recording_active:
            if show_popup:
                messagebox.showwarning("Ghi combo", "Dang ghi roi")
            return

        self.emergency_stop()
        self.recorded_actions = []
        self.record_keydown_map = {}
        self.record_ignore_keys = self.build_record_ignore_keys()

        try:
            self.record_keyboard_hook = keyboard.hook(self.on_record_keyboard_event)
            self.record_mouse_hook = mouse.hook(self.on_record_mouse_event)
        except Exception as error:
            self.unhook_recording_listeners()
            if show_popup:
                messagebox.showerror("Ghi combo", f"Khong the bat ghi: {error}")
            self.log(f"Khong bat duoc ghi: {error}")
            return

        self.recording_active = True
        self.recording_status_var.set("DANG GHI")
        self.set_status("Dang ghi... bam nut -> de ket thuc ghi")
        self.log("Bat dau ghi combo")

    def unhook_recording_listeners(self) -> None:
        if self.record_keyboard_hook is not None:
            try:
                keyboard.unhook(self.record_keyboard_hook)
            except Exception:
                pass
            self.record_keyboard_hook = None

        if mouse is not None and self.record_mouse_hook is not None:
            try:
                mouse.unhook(self.record_mouse_hook)
            except Exception:
                pass
            self.record_mouse_hook = None

    def cancel_recording_combo(self) -> None:
        if not self.recording_active:
            return

        self.recording_active = False
        self.unhook_recording_listeners()
        self.record_keydown_map = {}
        self.recorded_actions = []
        self.recording_status_var.set("KHONG GHI")
        self.set_status("Da huy ghi combo")
        self.log("Da huy ghi combo")

    def on_record_keyboard_event(self, event: object) -> None:
        if not self.recording_active:
            return

        event_type = getattr(event, "event_type", "")
        raw_name = str(getattr(event, "name", "") or "")
        key_name = self.normalize_recorded_key(raw_name)
        if not key_name:
            return

        if key_name in self.record_ignore_keys:
            return

        timestamp = float(getattr(event, "time", time.time()))
        scan_code = int(getattr(event, "scan_code", -1))

        if event_type == "down":
            if scan_code in self.record_keydown_map:
                return

            action = {
                "type": "key",
                "value": key_name,
                "start": timestamp,
                "hold": 0.07,
            }
            self.recorded_actions.append(action)
            self.record_keydown_map[scan_code] = (len(self.recorded_actions) - 1, timestamp)
        elif event_type == "up":
            if scan_code not in self.record_keydown_map:
                return

            action_index, down_time = self.record_keydown_map.pop(scan_code)
            hold = max(0.02, timestamp - down_time)
            if 0 <= action_index < len(self.recorded_actions):
                self.recorded_actions[action_index]["hold"] = round(hold, 3)

    def on_record_mouse_event(self, event: object) -> None:
        if not self.recording_active:
            return

        event_type = str(getattr(event, "event_type", "") or "")
        button_name = str(getattr(event, "button", "") or "").lower()

        if event_type != "down":
            return
        if button_name not in {"left", "right", "middle"}:
            return

        timestamp = float(getattr(event, "time", time.time()))
        action = {
            "type": "click",
            "value": button_name,
            "start": timestamp,
            "hold": 0.0,
        }
        self.recorded_actions.append(action)

    def convert_recorded_actions_to_steps(self) -> list[dict]:
        if not self.recorded_actions:
            return []

        sorted_actions = sorted(self.recorded_actions, key=lambda item: float(item.get("start", 0.0)))
        steps: list[dict] = []

        for index, action in enumerate(sorted_actions):
            action_type = str(action.get("type", "key"))
            value = str(action.get("value", "")).lower()
            hold = float(action.get("hold", 0.07 if action_type == "key" else 0.0))
            current_start = float(action.get("start", 0.0))

            if action_type == "click":
                hold = 0.0

            if index < len(sorted_actions) - 1:
                next_start = float(sorted_actions[index + 1].get("start", current_start + 0.16))
            else:
                next_start = current_start + (0.18 if action_type == "click" else hold + 0.18)

            gap = max(0.01, next_start - current_start - (hold if action_type == "key" else 0.0))
            step = {
                "type": action_type,
                "value": value,
                "hold": round(max(0.0, hold), 3),
                "gap": round(gap, 3),
            }
            steps.append(step)

        return steps

    def stop_recording_combo(self, show_popup: bool = True) -> None:
        if not self.recording_active:
            if show_popup:
                messagebox.showwarning("Ghi combo", "Chua bat ghi")
            return

        self.recording_active = False
        self.unhook_recording_listeners()

        now_time = time.time()
        for action_index, down_time in self.record_keydown_map.values():
            hold = max(0.02, now_time - down_time)
            if 0 <= action_index < len(self.recorded_actions):
                self.recorded_actions[action_index]["hold"] = round(hold, 3)
        self.record_keydown_map = {}

        steps = self.convert_recorded_actions_to_steps()
        if not steps:
            self.recording_status_var.set("KHONG GHI")
            self.set_status("Khong co du lieu ghi")
            self.log("Dung ghi: khong co du lieu")
            if show_popup:
                messagebox.showwarning("Ghi combo", "Khong ghi duoc thao tac nao")
            return

        with self.state_lock:
            self.combo_steps = deep_copy_steps(steps)

        self.refresh_steps_tree(select_index=0)
        self.recording_status_var.set("KHONG GHI")
        self.set_status(f"Da nap {len(steps)} buoc tu ban ghi")
        self.log(f"Dung ghi: da nap {len(steps)} buoc")
        if show_popup:
            messagebox.showinfo("Ghi combo", f"Da nap {len(steps)} buoc vao danh sach combo")

    def enqueue_record_toggle_request(self, source: str) -> None:
        now_time = time.time()
        if now_time - self.record_toggle_last_trigger < self.record_toggle_cooldown_seconds:
            return

        self.record_toggle_last_trigger = now_time
        self.pending_record_toggle_requests.put(1)
        self.log(f"Nhan toggle ghi ({source})")

    def on_record_toggle_hotkey(self) -> None:
        self.enqueue_record_toggle_request("hotkey")

    def process_async_record_toggle_poll(self) -> None:
        if self.record_toggle_vk is None:
            return

        key_state = user32.GetAsyncKeyState(self.record_toggle_vk)
        is_down = bool(key_state & 0x8000)
        if is_down and not self.record_toggle_key_down:
            self.enqueue_record_toggle_request("poll")
        self.record_toggle_key_down = is_down

    def process_pending_record_toggle_requests(self) -> None:
        handled = False
        try:
            while True:
                _ = self.pending_record_toggle_requests.get_nowait()
                handled = True
                if self.recording_active:
                    self.stop_recording_combo(show_popup=False)
                    self.log("Toggle ghi bang phim: DUNG")
                else:
                    self.start_recording_combo(show_popup=False)
                    self.log("Toggle ghi bang phim: BAT")
        except Empty:
            pass

        if handled and not self.recording_active:
            self.set_status("Da dung ghi bang phim -> combo da nap vao danh sach")

    def refresh_combo_set_combobox(self, select_name: str | None = None) -> None:
        names = list(self.combo_sets.keys())
        if not names:
            self.combo_sets[DEFAULT_COMBO_SET_NAME] = {
                "autoclick_interval": self.autoclick_interval,
                "combo_loop_delay": self.combo_loop_delay,
                "steps": deep_copy_steps(self.combo_steps),
            }
            names = [DEFAULT_COMBO_SET_NAME]

        self.combo_set_combo["values"] = names

        if select_name and select_name in self.combo_sets:
            self.combo_set_var.set(select_name)
        elif self.combo_set_var.get() not in self.combo_sets:
            self.combo_set_var.set(names[0])

    def get_current_combo_payload(self) -> dict:
        with self.state_lock:
            return {
                "autoclick_interval": float(self.autoclick_interval),
                "combo_loop_delay": float(self.combo_loop_delay),
                "steps": deep_copy_steps(self.combo_steps),
            }

    def apply_combo_payload_to_ui(self, payload: dict) -> None:
        self.autoclick_var.set(str(payload.get("autoclick_interval", self.autoclick_interval)))
        self.combo_loop_var.set(str(payload.get("combo_loop_delay", self.combo_loop_delay)))

        steps = payload.get("steps", [])
        if not isinstance(steps, list) or not steps:
            steps = deep_copy_steps(DEFAULT_STEPS)

        with self.state_lock:
            self.combo_steps = deep_copy_steps(steps)

        self.refresh_steps_tree(select_index=0)
        self.apply_settings_from_ui(show_message=False)

    def save_current_to_selected_combo_set(self, show_message: bool = True) -> bool:
        if not self.apply_settings_from_ui(show_message=False):
            return False

        name = self.combo_set_var.get().strip()
        if not name:
            messagebox.showerror("Bo combo", "Ten bo combo khong duoc rong")
            return False

        self.combo_sets[name] = self.get_current_combo_payload()
        self.refresh_combo_set_combobox(select_name=name)
        self.log(f"Da luu bo combo: {name}")
        self.set_status(f"Da luu bo combo: {name}")

        if show_message:
            messagebox.showinfo("Bo combo", f"Da luu bo combo: {name}")
        return True

    def load_selected_combo_set(self) -> None:
        name = self.combo_set_var.get().strip()
        if not name or name not in self.combo_sets:
            messagebox.showerror("Bo combo", "Khong tim thay bo combo da chon")
            return

        payload = self.combo_sets[name]
        self.apply_combo_payload_to_ui(payload)
        self.log(f"Da tai bo combo: {name}")
        self.set_status(f"Dang dung bo combo: {name}")

    def create_combo_set(self) -> None:
        name = simpledialog.askstring("Tao bo combo", "Nhap ten bo combo moi:")
        if name is None:
            return

        name = name.strip()
        if not name:
            messagebox.showerror("Bo combo", "Ten bo combo khong duoc rong")
            return
        if name in self.combo_sets:
            messagebox.showerror("Bo combo", "Ten bo combo da ton tai")
            return

        if not self.apply_settings_from_ui(show_message=False):
            return

        self.combo_sets[name] = self.get_current_combo_payload()
        self.refresh_combo_set_combobox(select_name=name)
        self.log(f"Da tao bo combo moi: {name}")
        self.set_status(f"Da tao bo combo: {name}")

    def delete_combo_set(self) -> None:
        name = self.combo_set_var.get().strip()
        if not name or name not in self.combo_sets:
            return

        if len(self.combo_sets) == 1:
            messagebox.showwarning("Bo combo", "Phai giu lai it nhat 1 bo combo")
            return

        ok = messagebox.askyesno("Xac nhan", f"Ban co chac muon xoa bo combo '{name}'?")
        if not ok:
            return

        del self.combo_sets[name]
        next_name = next(iter(self.combo_sets))
        self.refresh_combo_set_combobox(select_name=next_name)
        self.load_selected_combo_set()
        self.log(f"Da xoa bo combo: {name}")

    def adjust_step_field(self, field_name: str, delta: float) -> None:
        target_var = self.step_hold_var if field_name == "hold" else self.step_gap_var
        label = "Hold" if field_name == "hold" else "Gap"

        try:
            current = self.parse_positive_float(target_var.get(), label)
        except ValueError:
            current = 0.0

        new_value = max(MIN_DELAY, current + delta)
        target_var.set(f"{new_value:.3f}")

    def scale_all_delays(self, ratio: float) -> None:
        if ratio <= 0:
            return

        if not self.apply_settings_from_ui(show_message=False):
            return

        self.apply_delay_ratio_runtime(ratio)
        self.set_status("Da chinh nhanh delay toan bo")
        self.log(f"Scale delay x{ratio:.2f}")

    def apply_delay_ratio_runtime(self, ratio: float) -> None:
        if ratio <= 0:
            return

        selected_index = self.get_selected_index()
        with self.state_lock:
            self.autoclick_interval = max(MIN_DELAY, self.autoclick_interval * ratio)
            self.combo_loop_delay = max(MIN_DELAY, self.combo_loop_delay * ratio)
            for step in self.combo_steps:
                step["hold"] = max(MIN_DELAY, float(step.get("hold", 0.0)) * ratio)
                step["gap"] = max(MIN_DELAY, float(step.get("gap", 0.0)) * ratio)

            autoclick = self.autoclick_interval
            loop_delay = self.combo_loop_delay

        self.autoclick_var.set(f"{autoclick:.3f}")
        self.combo_loop_var.set(f"{loop_delay:.3f}")
        self.refresh_steps_tree(select_index=selected_index)

    def process_pending_delay_ratios(self) -> None:
        handled = False
        try:
            while True:
                ratio = self.pending_delay_ratios.get_nowait()
                self.apply_delay_ratio_runtime(ratio)
                handled = True
        except Empty:
            pass

        if handled:
            self.set_status("Da chinh delay bang phim nong")

    def hotkey_delay_up(self) -> None:
        ratio = 1.0 + self.delay_step_value
        self.pending_delay_ratios.put(ratio)
        self.log(f"Hotkey tang delay x{ratio:.2f}")

    def hotkey_delay_down(self) -> None:
        ratio = max(0.05, 1.0 - self.delay_step_value)
        self.pending_delay_ratios.put(ratio)
        self.log(f"Hotkey giam delay x{ratio:.2f}")

    def on_step_type_changed(self, *_args: object) -> None:
        self.sync_step_input_mode()

    def sync_step_input_mode(self) -> None:
        step_type = self.step_type_var.get().strip().lower()

        if step_type == "click":
            self.step_value_entry.configure(state="disabled")
            self.step_click_combo.configure(state="readonly")
            if self.step_click_button_var.get().strip().lower() not in {"left", "right", "middle"}:
                self.step_click_button_var.set("left")
        else:
            self.step_value_entry.configure(state="normal")
            self.step_click_combo.configure(state="disabled")

    def set_click_type(self, click_button: str) -> None:
        button = click_button.strip().lower()
        if button not in {"left", "right", "middle"}:
            button = "left"

        self.step_type_var.set("click")
        self.step_click_button_var.set(button)
        self.sync_step_input_mode()

    def normalize_step(
        self,
        step_type: str,
        key_value: str,
        click_button: str,
        hold_text: str,
        gap_text: str,
    ) -> dict:
        step_type = step_type.strip().lower()
        if step_type not in {"key", "click"}:
            raise ValueError("Kieu phai la key hoac click")

        key_value = key_value.strip().lower()
        click_button = click_button.strip().lower()

        hold = self.parse_positive_float(hold_text, "Hold")
        gap = self.parse_positive_float(gap_text, "Gap")

        if step_type == "click":
            if click_button not in {"left", "right", "middle"}:
                raise ValueError("Nut chuot phai la left/right/middle")
            value = click_button
        else:
            if not key_value:
                raise ValueError("Phim khong duoc de trong")
            value = key_value

        return {
            "type": step_type,
            "value": value,
            "hold": hold,
            "gap": gap,
        }

    def capture_cursor_position(self) -> None:
        x, y = pydirectinput.position()
        self.fixed_x_var.set(str(int(x)))
        self.fixed_y_var.set(str(int(y)))
        self.click_position_mode_var.set("fixed")
        self.set_status(f"Da lay vi tri chuot: {int(x)}, {int(y)}")

    def export_macro(self) -> None:
        if not self.apply_settings_from_ui(show_message=False):
            return
        path = filedialog.asksaveasfilename(
            title="Xuat macro",
            defaultextension=".json",
            filetypes=[("WAHU Macro JSON", "*.json"), ("JSON", "*.json")],
        )
        if not path:
            return
        try:
            document = export_document(self.build_config_document())
            atomic_write_json(path, document)
        except (OSError, ValueError) as error:
            messagebox.showerror("Xuat macro", f"Khong the xuat macro: {error}")
            return
        self.set_status(f"Da xuat macro: {os.path.basename(path)}")
        self.log(f"Da xuat macro: {path}")

    def import_macro(self) -> None:
        path = filedialog.askopenfilename(
            title="Nhap macro",
            filetypes=[("WAHU Macro JSON", "*.json"), ("JSON", "*.json"), ("Tat ca", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as file:
                document = migrate_document(json.load(file))
            self.apply_config(document)
            self.apply_settings_from_ui(show_message=False)
            self.apply_hotkeys(show_message=False)
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as error:
            messagebox.showerror("Nhap macro", f"Khong the nhap macro: {error}")
            return
        self.set_status(f"Da nhap macro: {os.path.basename(path)}")
        self.log(f"Da nhap macro: {path}")

    def pick_game_folder(self) -> None:
        folder = filedialog.askdirectory(title="Chon thu muc game")
        if folder:
            self.target_var.set(folder)

    def get_selected_index(self) -> int | None:
        selected = self.tree.selection()
        if not selected:
            return None
        return int(selected[0])

    def add_step(self) -> None:
        try:
            step = self.normalize_step(
                self.step_type_var.get(),
                self.step_value_var.get(),
                self.step_click_button_var.get(),
                self.step_hold_var.get(),
                self.step_gap_var.get(),
            )
        except ValueError as error:
            messagebox.showerror("Loi buoc", str(error))
            return

        with self.state_lock:
            self.combo_steps.append(step)

        self.refresh_steps_tree(select_index=len(self.combo_steps) - 1)
        self.log(f"Da them buoc: {step['type']} {step['value']}")

    def update_step(self) -> None:
        index = self.get_selected_index()
        if index is None:
            messagebox.showwarning("Chua chon buoc", "Hay chon buoc can cap nhat")
            return

        try:
            step = self.normalize_step(
                self.step_type_var.get(),
                self.step_value_var.get(),
                self.step_click_button_var.get(),
                self.step_hold_var.get(),
                self.step_gap_var.get(),
            )
        except ValueError as error:
            messagebox.showerror("Loi buoc", str(error))
            return

        with self.state_lock:
            self.combo_steps[index] = step

        self.refresh_steps_tree(select_index=index)
        self.log(f"Da cap nhat buoc #{index + 1}")

    def remove_step(self) -> None:
        index = self.get_selected_index()
        if index is None:
            return

        with self.state_lock:
            if 0 <= index < len(self.combo_steps):
                self.combo_steps.pop(index)

        next_index = max(0, index - 1)
        self.refresh_steps_tree(select_index=next_index)
        self.log(f"Da xoa buoc #{index + 1}")

    def move_step_up(self) -> None:
        index = self.get_selected_index()
        if index is None or index <= 0:
            return

        with self.state_lock:
            self.combo_steps[index - 1], self.combo_steps[index] = self.combo_steps[index], self.combo_steps[index - 1]

        self.refresh_steps_tree(select_index=index - 1)

    def move_step_down(self) -> None:
        index = self.get_selected_index()
        if index is None:
            return

        with self.state_lock:
            if index >= len(self.combo_steps) - 1:
                return
            self.combo_steps[index + 1], self.combo_steps[index] = self.combo_steps[index], self.combo_steps[index + 1]

        self.refresh_steps_tree(select_index=index + 1)

    def duplicate_step(self) -> None:
        index = self.get_selected_index()
        if index is None:
            return

        with self.state_lock:
            if not (0 <= index < len(self.combo_steps)):
                return
            copy_step = dict(self.combo_steps[index])
            self.combo_steps.insert(index + 1, copy_step)

        self.refresh_steps_tree(select_index=index + 1)
        self.log(f"Da nhan doi buoc #{index + 1}")

    def clear_step_form(self) -> None:
        self.step_type_var.set("key")
        self.step_value_var.set("1")
        self.step_click_button_var.set("left")
        self.step_hold_var.set("0.04")
        self.step_gap_var.set("0.05")
        self.sync_step_input_mode()

    def on_tree_select(self, _event: object) -> None:
        index = self.get_selected_index()
        if index is None:
            return

        with self.state_lock:
            if not (0 <= index < len(self.combo_steps)):
                return
            step = dict(self.combo_steps[index])

        self.step_type_var.set(step["type"])

        value = str(step["value"]).lower()
        if step["type"] == "click":
            self.step_click_button_var.set(value if value in {"left", "right", "middle"} else "left")
        else:
            self.step_value_var.set(value)

        self.step_hold_var.set(str(step["hold"]))
        self.step_gap_var.set(str(step["gap"]))
        self.sync_step_input_mode()

    def refresh_steps_tree(self, select_index: int | None = None) -> None:
        self.tree.delete(*self.tree.get_children())

        with self.state_lock:
            snapshot = deep_copy_steps(self.combo_steps)

        for index, step in enumerate(snapshot):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    index + 1,
                    step["type"],
                    step["value"],
                    f"{step['hold']:.3f}",
                    f"{step['gap']:.3f}",
                ),
            )

        if snapshot and select_index is not None:
            select_index = max(0, min(select_index, len(snapshot) - 1))
            item_id = str(select_index)
            self.tree.selection_set(item_id)
            self.tree.focus(item_id)

    def apply_settings_from_ui(self, show_message: bool = True) -> bool:
        target_path = self.target_var.get().strip()
        if not target_path:
            messagebox.showerror("Cai dat", "Thu muc game khong duoc de trong")
            return False

        try:
            autoclick_interval = self.parse_positive_float(self.autoclick_var.get(), "Delay auto click")
            combo_loop_delay = self.parse_positive_float(self.combo_loop_var.get(), "Delay lap combo")
            speed_multiplier = clamp_speed(self.speed_var.get())
            repeat_mode, repeat_count = normalize_repeat(self.repeat_mode_var.get(), self.repeat_count_var.get())
            position_mode, fixed_x, fixed_y = normalize_position(
                self.click_position_mode_var.get(), self.fixed_x_var.get(), self.fixed_y_var.get()
            )
        except ValueError as error:
            messagebox.showerror("Cai dat", str(error))
            return False

        with self.state_lock:
            self.target_game_root = os.path.normpath(target_path)
            self.autoclick_interval = autoclick_interval
            self.combo_loop_delay = combo_loop_delay
            self.speed_multiplier = speed_multiplier
            self.repeat_mode = repeat_mode
            self.repeat_count = repeat_count
            self.click_position_mode = position_mode
            self.fixed_x = fixed_x
            self.fixed_y = fixed_y
            self.strict_game_check = bool(self.strict_game_check_var.get())

        self.set_status("Da ap dung cai dat")
        self.log("Da ap dung cai dat")

        if show_message:
            messagebox.showinfo("Cai dat", "Da ap dung cai dat")
        return True

    def build_hotkey_map(self) -> dict[str, str]:
        return {
            "combo": self.hotkey_combo_var.get().strip().lower(),
            "click": self.hotkey_click_var.get().strip().lower(),
            "stop": self.hotkey_stop_var.get().strip().lower(),
            "exit": self.hotkey_exit_var.get().strip().lower(),
            "delay_up": self.hotkey_delay_up_var.get().strip().lower(),
            "delay_down": self.hotkey_delay_down_var.get().strip().lower(),
            "record_toggle": self.hotkey_record_toggle_var.get().strip().lower(),
        }

    def unregister_hotkeys(self) -> None:
        for handler in self.hotkey_handlers:
            try:
                keyboard.remove_hotkey(handler)
            except Exception:
                pass
        self.hotkey_handlers.clear()

    def apply_hotkeys(self, show_message: bool = True) -> bool:
        mapping = self.build_hotkey_map()

        if any(not key for key in mapping.values()):
            messagebox.showerror("Phim nong", "Tat ca phim nong deu bat buoc")
            return False

        try:
            delay_step = self.parse_positive_float(self.delay_step_var.get(), "Buoc tang/giam")
        except ValueError as error:
            messagebox.showerror("Phim nong", str(error))
            return False

        if delay_step == 0:
            messagebox.showerror("Phim nong", "Buoc tang/giam phai > 0")
            return False

        unique = set(mapping.values())
        if len(unique) != len(mapping):
            messagebox.showerror("Phim nong", "Phim nong phai khac nhau")
            return False

        record_toggle_vk = resolve_virtual_key_code(mapping["record_toggle"])

        self.unregister_hotkeys()

        try:
            self.hotkey_handlers.append(keyboard.add_hotkey(mapping["combo"], self.toggle_combo))
            self.hotkey_handlers.append(keyboard.add_hotkey(mapping["click"], self.toggle_click))
            self.hotkey_handlers.append(keyboard.add_hotkey(mapping["stop"], self.emergency_stop))
            self.hotkey_handlers.append(keyboard.add_hotkey(mapping["exit"], self.request_exit))
            self.hotkey_handlers.append(keyboard.add_hotkey(mapping["delay_up"], self.hotkey_delay_up))
            self.hotkey_handlers.append(keyboard.add_hotkey(mapping["delay_down"], self.hotkey_delay_down))
            self.hotkey_handlers.append(keyboard.add_hotkey(mapping["record_toggle"], self.on_record_toggle_hotkey))
        except Exception as error:
            self.unregister_hotkeys()
            messagebox.showerror("Phim nong", f"Khong gan duoc phim nong: {error}")
            return False

        self.delay_step_value = delay_step
        self.record_toggle_vk = record_toggle_vk
        self.record_toggle_key_down = False
        self.record_toggle_last_trigger = 0.0

        text = (
            f"Phim nong: combo={mapping['combo']}, click={mapping['click']}, stop={mapping['stop']}, "
            f"exit={mapping['exit']}, delay+={mapping['delay_up']}, delay-={mapping['delay_down']}, "
            f"ghi-toggle={mapping['record_toggle']}"
        )
        if self.record_toggle_vk is not None:
            text += " (co poll trong game)"
        self.set_status(text)
        self.log(text)

        if show_message:
            messagebox.showinfo("Phim nong", "Da ap dung phim nong")
        return True

    def get_runtime_snapshot(self) -> dict:
        with self.state_lock:
            return {
                "target_game_root": self.target_game_root,
                "autoclick_interval": self.autoclick_interval,
                "combo_loop_delay": self.combo_loop_delay,
                "steps": deep_copy_steps(self.combo_steps),
                "strict_game_check": self.strict_game_check,
                "speed_multiplier": self.speed_multiplier,
                "repeat_mode": self.repeat_mode,
                "repeat_count": self.repeat_count,
                "click_position_mode": self.click_position_mode,
                "fixed_x": self.fixed_x,
                "fixed_y": self.fixed_y,
            }

    def is_target_game_active(self, target_root: str, strict_check: bool = True) -> bool:
        if not strict_check:
            return True

        process_path = get_foreground_process_path()
        if not process_path:
            return False

        current = normalize_windows_path(process_path)
        target = normalize_windows_path(target_root)

        if target and current.startswith(target):
            return True

        current_lower = current.lower()
        process_name = os.path.basename(current_lower)
        window_title = get_foreground_window_title().strip().lower()

        known_names = {
            "client-win64-shipping.exe",
            "wuthering waves.exe",
            "wutheringwaves.exe",
        }

        if process_name in known_names:
            return True
        if "wuthering waves" in current_lower:
            return True
        if "wuthering waves" in window_title:
            return True

        return False

    def combo_wait(self, seconds: float) -> bool:
        if seconds <= 0:
            return self.combo_running.is_set() and not self.stop_all.is_set()
        interrupted = self.combo_wake.wait(seconds)
        if interrupted:
            self.combo_wake.clear()
        return self.combo_running.is_set() and not self.stop_all.is_set()

    def click_wait(self, seconds: float) -> bool:
        if seconds <= 0:
            return self.click_running.is_set() and not self.stop_all.is_set()
        interrupted = self.click_wake.wait(seconds)
        if interrupted:
            self.click_wake.clear()
        return self.click_running.is_set() and not self.stop_all.is_set()

    def perform_combo_once(self, steps: list[dict], speed_multiplier: float) -> bool:
        speed = max(0.1, speed_multiplier)
        for step in steps:
            if self.stop_all.is_set() or not self.combo_running.is_set():
                return False

            step_type = step.get("type", "key")
            value = str(step.get("value", "1"))
            hold = float(step.get("hold", 0.04)) / speed
            gap = float(step.get("gap", 0.05)) / speed

            if step_type == "key":
                pydirectinput.keyDown(value)
                try:
                    if not self.combo_wait(hold):
                        return False
                finally:
                    pydirectinput.keyUp(value)
                if not self.combo_wait(gap):
                    return False
            elif step_type == "click":
                pydirectinput.click(button=value)
                if not self.combo_wait(gap):
                    return False
        return True

    def combo_worker(self) -> None:
        completed_runs = 0
        while not self.stop_all.is_set():
            snapshot = self.get_runtime_snapshot()
            if not self.combo_running.is_set():
                completed_runs = 0
                self.combo_wake.wait(0.25)
                self.combo_wake.clear()
                continue

            if not snapshot["steps"] or not self.is_target_game_active(
                snapshot["target_game_root"], snapshot["strict_game_check"]
            ):
                self.combo_wake.wait(0.25)
                self.combo_wake.clear()
                continue

            if self.perform_combo_once(snapshot["steps"], snapshot["speed_multiplier"]):
                completed_runs += 1
                if snapshot["repeat_mode"] == "count" and completed_runs >= snapshot["repeat_count"]:
                    self.combo_running.clear()
                    self.combo_wake.set()
                    self.log(f"Auto Combo: da hoan tat {completed_runs} lan")
                    completed_runs = 0
                    continue
                self.combo_wait(snapshot["combo_loop_delay"] / max(0.1, snapshot["speed_multiplier"]))

    def click_worker(self) -> None:
        click_count = 0
        while not self.stop_all.is_set():
            snapshot = self.get_runtime_snapshot()
            if not self.click_running.is_set():
                click_count = 0
                self.click_wake.wait(0.25)
                self.click_wake.clear()
                continue

            if not self.is_target_game_active(snapshot["target_game_root"], snapshot["strict_game_check"]):
                self.click_wake.wait(0.25)
                self.click_wake.clear()
                continue

            if snapshot["click_position_mode"] == "fixed":
                pydirectinput.click(x=snapshot["fixed_x"], y=snapshot["fixed_y"], button="left")
            else:
                pydirectinput.click(button="left")
            click_count += 1

            if snapshot["repeat_mode"] == "count" and click_count >= snapshot["repeat_count"]:
                self.click_running.clear()
                self.click_wake.set()
                self.log(f"Auto Click: da hoan tat {click_count} click")
                click_count = 0
                continue

            interval = snapshot["autoclick_interval"] / max(0.1, snapshot["speed_multiplier"])
            self.click_wait(interval)

    def toggle_combo(self) -> None:
        if self.combo_running.is_set():
            self.combo_running.clear()
            self.combo_wake.set()
            self.log("Auto Combo: TAT")
        else:
            self.combo_wake.clear()
            self.combo_running.set()
            self.combo_wake.set()
            self.log("Auto Combo: BAT")

    def toggle_click(self) -> None:
        if self.click_running.is_set():
            self.click_running.clear()
            self.click_wake.set()
            self.log("Auto Click: TAT")
        else:
            self.click_wake.clear()
            self.click_running.set()
            self.click_wake.set()
            self.log("Auto Click: BAT")

    def emergency_stop(self) -> None:
        self.combo_running.clear()
        self.click_running.clear()
        self.combo_wake.set()
        self.click_wake.set()
        self.log("Dung khan cap: da tat tat ca macro")

    def request_exit(self) -> None:
        self.log("Da yeu cau thoat bang phim nong")
        self.stop_all.set()
        self.combo_wake.set()
        self.click_wake.set()

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def log(self, text: str) -> None:
        timestamp = time.strftime("%H:%M:%S")
        self.log_queue.put(f"[{timestamp}] {text}")

    def process_log_queue(self) -> None:
        try:
            while True:
                text = self.log_queue.get_nowait()
                self.log_text.configure(state="normal")
                self.log_text.insert("end", text + "\n")
                self.log_text.see("end")
                self.log_text.configure(state="disabled")
        except Empty:
            pass

        if not self.stop_all.is_set():
            self.root.after(120, self.process_log_queue)

    def refresh_runtime_status(self) -> None:
        self.process_pending_delay_ratios()
        self.process_async_record_toggle_poll()
        self.process_pending_record_toggle_requests()

        self.combo_status_var.set("BAT" if self.combo_running.is_set() else "TAT")
        self.click_status_var.set("BAT" if self.click_running.is_set() else "TAT")

        snapshot = self.get_runtime_snapshot()
        game_active = self.is_target_game_active(snapshot["target_game_root"], snapshot["strict_game_check"])
        self.game_status_var.set("CO" if game_active else "KHONG")

        fg_path = get_foreground_process_path()
        fg_title = get_foreground_window_title()
        fg_name = os.path.basename(fg_path) if fg_path else "(khong ro)"
        if fg_title:
            info_text = f"{fg_name} | {fg_title[:56]}"
        else:
            info_text = fg_name
        self.foreground_info_var.set(info_text)

        if self.stop_all.is_set():
            self.on_close()
            return

        self.root.after(250, self.refresh_runtime_status)

    def build_config_document(self) -> dict:
        active_combo_set = self.combo_set_var.get().strip()
        if active_combo_set not in self.combo_sets:
            active_combo_set = next(iter(self.combo_sets))
            self.combo_set_var.set(active_combo_set)

        combo_sets_payload = {
            name: {
                "autoclick_interval": float(payload.get("autoclick_interval", self.autoclick_interval)),
                "combo_loop_delay": float(payload.get("combo_loop_delay", self.combo_loop_delay)),
                "steps": deep_copy_steps(payload.get("steps", DEFAULT_STEPS)),
            }
            for name, payload in self.combo_sets.items()
        }
        return {
            "target_game_root": self.target_game_root,
            "autoclick_interval": self.autoclick_interval,
            "combo_loop_delay": self.combo_loop_delay,
            "speed_multiplier": self.speed_multiplier,
            "repeat_mode": self.repeat_mode,
            "repeat_count": self.repeat_count,
            "click_position_mode": self.click_position_mode,
            "fixed_x": self.fixed_x,
            "fixed_y": self.fixed_y,
            "strict_game_check": self.strict_game_check,
            "hotkeys": self.build_hotkey_map(),
            "steps": deep_copy_steps(self.combo_steps),
            "delay_step": self.delay_step_value,
            "active_combo_set": active_combo_set,
            "combo_sets": combo_sets_payload,
        }

    def save_config(self) -> None:
        if not self.apply_settings_from_ui(show_message=False):
            return
        self.save_current_to_selected_combo_set(show_message=False)
        try:
            atomic_write_json(CONFIG_FILE, export_document(self.build_config_document()))
        except (OSError, ValueError) as error:
            messagebox.showerror("Luu", f"Khong the luu cau hinh: {error}")
            return

        self.log(f"Da luu cau hinh atomic: {CONFIG_FILE}")
        self.set_status("Da luu cau hinh")
        messagebox.showinfo("Luu", "Da luu cau hinh")

    def load_config(self, silent: bool) -> None:
        if not os.path.exists(CONFIG_FILE):
            self.apply_config(DEFAULT_CONFIG)
            if not silent:
                messagebox.showinfo("Tai", "Khong tim thay file cau hinh. Da tai mac dinh.")
            return

        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as file:
                loaded = migrate_document(json.load(file))
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as error:
            messagebox.showerror("Tai", f"Khong the tai cau hinh: {error}")
            return

        self.apply_config(loaded)
        self.apply_hotkeys(show_message=False)

        self.log(f"Da tai cau hinh: {CONFIG_FILE}")
        self.set_status("Da tai cau hinh")
        if not silent:
            messagebox.showinfo("Tai", "Da tai cau hinh")

    def apply_config(self, config: dict) -> None:
        target_game_root = str(config.get("target_game_root", DEFAULT_CONFIG["target_game_root"]))
        autoclick_interval = config.get("autoclick_interval", DEFAULT_CONFIG["autoclick_interval"])
        combo_loop_delay = config.get("combo_loop_delay", DEFAULT_CONFIG["combo_loop_delay"])
        speed_multiplier = clamp_speed(config.get("speed_multiplier", DEFAULT_CONFIG["speed_multiplier"]))
        repeat_mode, repeat_count = normalize_repeat(
            config.get("repeat_mode", DEFAULT_CONFIG["repeat_mode"]),
            config.get("repeat_count", DEFAULT_CONFIG["repeat_count"]),
        )
        click_position_mode, fixed_x, fixed_y = normalize_position(
            config.get("click_position_mode", DEFAULT_CONFIG["click_position_mode"]),
            config.get("fixed_x", DEFAULT_CONFIG["fixed_x"]),
            config.get("fixed_y", DEFAULT_CONFIG["fixed_y"]),
        )
        strict_game_check = bool(config.get("strict_game_check", True))

        steps = config.get("steps", DEFAULT_STEPS)
        if not isinstance(steps, list) or not steps:
            steps = deep_copy_steps(DEFAULT_STEPS)

        hotkeys = config.get("hotkeys", DEFAULT_CONFIG["hotkeys"])
        delay_step = config.get("delay_step", DELAY_STEP_DEFAULT)

        raw_combo_sets = config.get("combo_sets", {})
        parsed_combo_sets: dict[str, dict] = {}

        if isinstance(raw_combo_sets, dict):
            for name, payload in raw_combo_sets.items():
                if not isinstance(payload, dict):
                    continue

                payload_steps = payload.get("steps", DEFAULT_STEPS)
                if not isinstance(payload_steps, list) or not payload_steps:
                    payload_steps = deep_copy_steps(DEFAULT_STEPS)

                parsed_combo_sets[str(name)] = {
                    "autoclick_interval": float(payload.get("autoclick_interval", autoclick_interval)),
                    "combo_loop_delay": float(payload.get("combo_loop_delay", combo_loop_delay)),
                    "steps": deep_copy_steps(payload_steps),
                }

        if not parsed_combo_sets:
            parsed_combo_sets = {
                DEFAULT_COMBO_SET_NAME: {
                    "autoclick_interval": float(autoclick_interval),
                    "combo_loop_delay": float(combo_loop_delay),
                    "steps": deep_copy_steps(steps),
                }
            }

        active_combo_set = str(config.get("active_combo_set", DEFAULT_COMBO_SET_NAME)).strip()
        if active_combo_set not in parsed_combo_sets:
            active_combo_set = next(iter(parsed_combo_sets))

        self.target_var.set(target_game_root)
        self.speed_var.set(str(speed_multiplier))
        self.repeat_mode_var.set(repeat_mode)
        self.repeat_count_var.set(str(repeat_count))
        self.click_position_mode_var.set(click_position_mode)
        self.fixed_x_var.set(str(fixed_x))
        self.fixed_y_var.set(str(fixed_y))
        self.speed_multiplier = speed_multiplier
        self.repeat_mode = repeat_mode
        self.repeat_count = repeat_count
        self.click_position_mode = click_position_mode
        self.fixed_x = fixed_x
        self.fixed_y = fixed_y
        self.strict_game_check_var.set(strict_game_check)
        self.strict_game_check = strict_game_check

        try:
            delay_step_number = self.parse_positive_float(str(delay_step), "Buoc tang/giam")
        except ValueError:
            delay_step_number = DELAY_STEP_DEFAULT

        if delay_step_number == 0:
            delay_step_number = DELAY_STEP_DEFAULT

        self.delay_step_value = delay_step_number
        self.delay_step_var.set(str(delay_step_number))

        self.hotkey_combo_var.set(str(hotkeys.get("combo", "f6")))
        self.hotkey_click_var.set(str(hotkeys.get("click", "f7")))
        self.hotkey_stop_var.set(str(hotkeys.get("stop", "f8")))
        self.hotkey_exit_var.set(str(hotkeys.get("exit", "f10")))
        self.hotkey_delay_up_var.set(str(hotkeys.get("delay_up", "f11")))
        self.hotkey_delay_down_var.set(str(hotkeys.get("delay_down", "f9")))
        self.hotkey_record_toggle_var.set(str(hotkeys.get("record_toggle", "right")))

        self.combo_sets = parsed_combo_sets
        self.refresh_combo_set_combobox(select_name=active_combo_set)
        self.combo_set_var.set(active_combo_set)
        self.apply_combo_payload_to_ui(self.combo_sets[active_combo_set])

    def on_close(self) -> None:
        if self.stop_all.is_set() and not self.root.winfo_exists():
            return

        self.stop_all.set()
        self.combo_running.clear()
        self.click_running.clear()
        self.combo_wake.set()
        self.click_wake.set()

        self.recording_active = False
        self.unhook_recording_listeners()

        self.unregister_hotkeys()
        try:
            keyboard.unhook_all()
        except Exception:
            pass

        if self.root.winfo_exists():
            self.root.destroy()


def main() -> None:
    root = tk.Tk()
    AutoComboApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
