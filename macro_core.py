from __future__ import annotations

import json
import os
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any

SCHEMA_NAME = "wahu.windows-auto-clicker"
SCHEMA_VERSION = 2
SUPPORTED_STEP_TYPES = {"key", "click"}
SUPPORTED_BUTTONS = {"left", "middle", "right"}
REPEAT_MODES = {"until_stopped", "count"}
POSITION_MODES = {"cursor", "fixed"}


def clamp_speed(value: Any) -> float:
    try:
        speed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Toc do phai la so") from exc
    if not 0.1 <= speed <= 10.0:
        raise ValueError("Toc do phai nam trong 0.1x..10x")
    return speed


def normalize_repeat(mode: Any, count: Any) -> tuple[str, int]:
    repeat_mode = str(mode or "until_stopped").strip().lower()
    if repeat_mode not in REPEAT_MODES:
        raise ValueError("Che do lap khong hop le")
    try:
        repeat_count = int(count)
    except (TypeError, ValueError) as exc:
        raise ValueError("So lan lap phai la so nguyen") from exc
    if repeat_count < 1:
        raise ValueError("So lan lap phai >= 1")
    return repeat_mode, repeat_count


def normalize_position(mode: Any, x: Any, y: Any) -> tuple[str, int, int]:
    position_mode = str(mode or "cursor").strip().lower()
    if position_mode not in POSITION_MODES:
        raise ValueError("Che do vi tri khong hop le")
    try:
        px = int(x)
        py = int(y)
    except (TypeError, ValueError) as exc:
        raise ValueError("Toa do X/Y phai la so nguyen") from exc
    return position_mode, px, py


def normalize_step(step: dict[str, Any]) -> dict[str, Any]:
    step_type = str(step.get("type", "key")).strip().lower()
    if step_type not in SUPPORTED_STEP_TYPES:
        raise ValueError(f"Kieu buoc khong ho tro: {step_type}")

    value = str(step.get("value", "1")).strip().lower()
    try:
        hold = max(0.0, float(step.get("hold", 0.04)))
        gap = max(0.0, float(step.get("gap", 0.05)))
    except (TypeError, ValueError) as exc:
        raise ValueError("Hold/gap phai la so") from exc

    if step_type == "click":
        if value not in SUPPORTED_BUTTONS:
            raise ValueError(f"Nut chuot khong ho tro: {value}")
        hold = 0.0
    elif not value:
        raise ValueError("Phim khong duoc rong")

    return {"type": step_type, "value": value, "hold": hold, "gap": gap}


def normalize_steps(steps: Any) -> list[dict[str, Any]]:
    if not isinstance(steps, list):
        raise ValueError("steps phai la danh sach")
    return [normalize_step(step) for step in steps if isinstance(step, dict)]


def export_document(config: dict[str, Any]) -> dict[str, Any]:
    payload = deepcopy(config)
    payload["schema"] = SCHEMA_NAME
    payload["schema_version"] = SCHEMA_VERSION
    payload["speed_multiplier"] = clamp_speed(payload.get("speed_multiplier", 1.0))
    repeat_mode, repeat_count = normalize_repeat(
        payload.get("repeat_mode", "until_stopped"), payload.get("repeat_count", 1)
    )
    payload["repeat_mode"] = repeat_mode
    payload["repeat_count"] = repeat_count
    position_mode, fixed_x, fixed_y = normalize_position(
        payload.get("click_position_mode", "cursor"),
        payload.get("fixed_x", 0),
        payload.get("fixed_y", 0),
    )
    payload["click_position_mode"] = position_mode
    payload["fixed_x"] = fixed_x
    payload["fixed_y"] = fixed_y
    payload["steps"] = normalize_steps(payload.get("steps", []))
    return payload


def migrate_document(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("File macro phai la JSON object")

    schema = raw.get("schema")
    version = raw.get("schema_version")
    if schema not in (None, SCHEMA_NAME):
        raise ValueError(f"Schema khong duoc ho tro: {schema}")

    if version is None:
        version_number = 1
    else:
        try:
            version_number = int(version)
        except (TypeError, ValueError) as exc:
            raise ValueError("schema_version khong hop le") from exc

    if version_number > SCHEMA_VERSION:
        raise ValueError(
            f"File duoc tao boi schema moi hon (v{version_number}); ban nay chi ho tro toi v{SCHEMA_VERSION}"
        )
    if version_number < 1:
        raise ValueError("schema_version khong hop le")

    migrated = deepcopy(raw)
    if version_number == 1:
        migrated.setdefault("speed_multiplier", 1.0)
        migrated.setdefault("repeat_mode", "until_stopped")
        migrated.setdefault("repeat_count", 1)
        migrated.setdefault("click_position_mode", "cursor")
        migrated.setdefault("fixed_x", 0)
        migrated.setdefault("fixed_y", 0)

    return export_document(migrated)


def atomic_write_json(path: str | os.PathLike[str], data: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    fd, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent), text=True
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def read_json_document(path: str | os.PathLike[str]) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        return migrate_document(json.load(handle))
