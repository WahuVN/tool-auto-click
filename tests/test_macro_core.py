import json
import tempfile
import unittest
from pathlib import Path

from macro_core import (
    SCHEMA_NAME,
    SCHEMA_VERSION,
    atomic_write_json,
    export_document,
    migrate_document,
    normalize_position,
    normalize_repeat,
)


class MacroCoreTests(unittest.TestCase):
    def make_legacy(self):
        return {
            "target_game_root": r"C:\\Game",
            "autoclick_interval": 0.08,
            "combo_loop_delay": 0.03,
            "steps": [{"type": "key", "value": "A", "hold": 0.1, "gap": 0.2}],
        }

    def test_legacy_document_migrates_to_current_schema(self):
        migrated = migrate_document(self.make_legacy())
        self.assertEqual(migrated["schema"], SCHEMA_NAME)
        self.assertEqual(migrated["schema_version"], SCHEMA_VERSION)
        self.assertEqual(migrated["speed_multiplier"], 1.0)
        self.assertEqual(migrated["repeat_mode"], "until_stopped")
        self.assertEqual(migrated["click_position_mode"], "cursor")
        self.assertEqual(migrated["steps"][0]["value"], "a")

    def test_future_schema_is_rejected(self):
        raw = self.make_legacy()
        raw.update({"schema": SCHEMA_NAME, "schema_version": SCHEMA_VERSION + 1})
        with self.assertRaises(ValueError):
            migrate_document(raw)

    def test_export_validates_runtime_controls(self):
        raw = self.make_legacy()
        raw.update(
            {
                "speed_multiplier": "2.0",
                "repeat_mode": "count",
                "repeat_count": "7",
                "click_position_mode": "fixed",
                "fixed_x": "120",
                "fixed_y": "340",
            }
        )
        exported = export_document(raw)
        self.assertEqual(exported["speed_multiplier"], 2.0)
        self.assertEqual((exported["repeat_mode"], exported["repeat_count"]), ("count", 7))
        self.assertEqual((exported["fixed_x"], exported["fixed_y"]), (120, 340))

    def test_runtime_validation_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            normalize_repeat("forever", 1)
        with self.assertRaises(ValueError):
            normalize_repeat("count", 0)
        with self.assertRaises(ValueError):
            normalize_position("screen", 1, 2)

    def test_atomic_write_json_replaces_complete_document(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "macro.json"
            atomic_write_json(target, {"value": 1})
            atomic_write_json(target, {"value": 2, "ok": True})
            with target.open("r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle), {"value": 2, "ok": True})
            self.assertEqual(list(target.parent.glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
