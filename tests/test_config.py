"""验证旧配置补齐、非法值修正、Provider 重名处理，以及多窗口和多进程保存时的字段合并。"""

import json
import multiprocessing
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.config import DEFAULT_CONFIG, ConfigManager, engine_names, parse_config_int


def save_peer_model(path, ready):
    manager = ConfigManager(path)
    config = manager.load()
    config["engines"]["ai2"]["model"] = "new-model"
    ready.wait(timeout=10)
    if not manager.save(config):
        raise RuntimeError("Peer could not save its model")


class ConfigSaveTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "user_data" / "config.json"
        self.first = ConfigManager(self.path)
        self.second = ConfigManager(self.path)

    def test_stored_max_chars_above_the_ceiling_is_capped(self):
        config = self.first.load()
        for fields in config["engines"].values():
            fields["max_chars"] = 100000
        config["engines"]["ai2"]["max_chars"] = 150000
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(config), encoding="utf-8")
        self.assertTrue(self.first.save(self.first.load()))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual({fields["max_chars"] for fields in saved["engines"].values()}, {99999})
        self.assertEqual(parse_config_int("max_chars", "99999"), 99999)
        with self.assertRaises(ValueError):
            parse_config_int("max_chars", "100000")

    def test_unchanged_window_preserves_settings_saved_by_another_window(self):
        old = self.first.load()
        new = self.second.load()
        new["engines"]["ai2"]["model"] = "new-model"
        self.assertTrue(self.second.save(new))

        self.assertTrue(self.first.save(old))
        saved = ConfigManager(self.path).load()
        self.assertEqual(saved["engines"]["ai2"]["model"], "new-model")

    def test_provider_names_remain_unique_after_independent_edits(self):
        local, peer = self.first.load(), self.second.load()
        local["engines"]["ai1"]["name"] = "自定义AI2"
        peer["engines"]["ai2"]["name"] = "自定义AI2 2"
        self.assertTrue(self.second.save(peer))
        self.assertTrue(self.first.save(local))
        saved = engine_names(ConfigManager(self.path).load())
        self.assertEqual(saved["ai1"], "自定义AI2")
        self.assertEqual(saved["ai2"], "自定义AI2 2")

        local, peer = self.first.load(), self.second.load()
        local["engines"]["ai1"]["name"] = peer["engines"]["ai2"]["name"] = "校对"
        self.assertTrue(self.first.save(local))
        before = self.path.read_bytes()
        self.assertFalse(self.second.save(peer))
        self.assertEqual(self.path.read_bytes(), before)

    def test_existing_duplicate_names_are_repaired_before_merging_unrelated_edits(self):
        config = self.first.load()
        config["engines"]["ai1"]["name"] = config["engines"]["ai2"]["name"] = "校对"
        self.path.parent.mkdir()
        self.path.write_text(json.dumps(config), encoding="utf-8")
        self.assertTrue(self.first.save_fields({"auto_copy": True}))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["engines"]["ai1"]["name"], "校对")
        self.assertEqual(saved["engines"]["ai2"]["name"], DEFAULT_CONFIG["engines"]["ai2"]["name"])
        self.assertTrue(saved["auto_copy"])

    def test_malformed_engine_fields_are_normalized_before_reaching_the_ui(self):
        defaults = self.first.load()
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps({"current_engine": [], "engines": {
            "baidu": 12, "google": {"max_chars": False, "api_key": [], "obsolete": 42},
            "ai1": {"model": "custom"},
        }}), encoding="utf-8")
        loaded = self.first.load()
        self.assertEqual(loaded["current_engine"], defaults["current_engine"])
        for engine in ("baidu", "google"):
            self.assertEqual(loaded["engines"][engine], defaults["engines"][engine])
        self.assertEqual(loaded["engines"]["ai1"]["model"], "custom")

    def test_hand_edited_engine_fields_follow_the_form_defaults_and_whitespace_rules(self):
        self.path.parent.mkdir()
        self.path.write_text(json.dumps({"engines": {
            "deepl": {"current_api": " pro ", "api_key_pro": " test-key\n"},
            "ai1": {"model": "  ", "domain": "  保留  型号和单位  "},
        }}), encoding="utf-8")
        config = self.first.load()
        engines = config["engines"]
        self.assertEqual(engines["deepl"]["current_api"], "pro")
        self.assertEqual(engines["deepl"]["api_key_pro"], "test-key")
        self.assertEqual(engines["ai1"]["model"], DEFAULT_CONFIG["engines"]["ai1"]["model"])
        self.assertEqual(engines["ai1"]["domain"], "保留  型号和单位")
        self.assertTrue(self.first.save(config))
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), config)

    def test_startup_save_adds_auto_translate_delay_to_older_config(self):
        config = self.first.load()
        del config["auto_translate_delay_ms"]
        config["auto_copy"] = True
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(config), encoding="utf-8")

        loaded = self.first.load()
        self.assertEqual(loaded["auto_translate_delay_ms"], 1000)
        self.assertTrue(self.first.save(loaded))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved, {**config, "auto_translate_delay_ms": 1000})

    def test_startup_save_repairs_nested_fields_and_numeric_types(self):
        original = self.first.load()
        del original["engines"]["ai2"]["domain"]
        original["engines"]["google"]["obsolete"] = "old"
        original["engines"]["ai2"]["model"] = "my-model"
        original["always_on_top"] = 1
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(original), encoding="utf-8")

        self.assertTrue(self.first.save(self.first.load()))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved["engines"]["ai2"]["domain"], "")
        self.assertEqual(saved["engines"]["ai2"]["model"], "my-model")
        self.assertNotIn("obsolete", saved["engines"]["google"])
        self.assertIs(saved["always_on_top"], True)

        saved["always_on_top"] = 1
        self.path.write_text(json.dumps(saved), encoding="utf-8")
        self.assertTrue(self.first.save(self.first.load()))
        self.assertIs(json.loads(self.path.read_text(encoding="utf-8"))["always_on_top"], True)

    def test_processes_can_edit_different_fields_of_the_same_engine(self):
        local = self.first.load()
        local["engines"]["ai2"]["domain"] = "physics"
        context = multiprocessing.get_context("spawn")
        ready = context.Barrier(2)
        peer = context.Process(target=save_peer_model, args=(self.path, ready))
        peer.start()
        try:
            ready.wait(timeout=10)
            self.assertTrue(self.first.save(local))
        finally:
            peer.join(timeout=15)
            if peer.is_alive():
                peer.terminate()
                peer.join()
        self.assertEqual(peer.exitcode, 0)

        local["auto_copy"] = True
        self.assertTrue(self.first.save(local))
        saved = ConfigManager(self.path).load()
        self.assertEqual(saved["engines"]["ai2"]["model"], "new-model")
        self.assertEqual(saved["engines"]["ai2"]["domain"], "physics")
        self.assertTrue(saved["auto_copy"])

    def test_failed_merge_preserves_original_and_can_be_retried(self):
        local = self.first.load()
        self.assertTrue(self.first.save(local))
        original = self.path.read_bytes()
        damaged = original.rstrip()[:-1]
        self.path.write_bytes(damaged)
        local["auto_copy"] = True

        self.assertFalse(self.first.save(local))
        self.assertEqual(self.path.read_bytes(), damaged)
        self.path.write_bytes(original)
        self.assertTrue(self.first.save(local))
        self.assertTrue(ConfigManager(self.path).load()["auto_copy"])

    def test_unchanged_settings_still_report_an_unreadable_file(self):
        original = self.first.load()
        self.assertTrue(self.first.save(original))
        self.path.write_bytes(b"[")
        self.assertFalse(self.first.save_fields({"engines": original["engines"]}))
        self.assertEqual(self.path.read_bytes(), b"[")

    def test_failed_atomic_replace_keeps_the_file_and_reports_the_write_error(self):
        self.assertTrue(self.first.save_fields({"auto_copy": True}))
        before = self.path.read_bytes()
        with patch("src.config.os.replace", side_effect=PermissionError("file in use")):
            self.assertFalse(self.first.save_fields({"auto_copy": False}))
            with self.assertRaises(PermissionError):
                self.first.save_fields({"auto_copy": False}, raise_on_error=True)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])
        self.assertTrue(self.first.save_fields({"auto_copy": False}))
        self.assertFalse(self.second.load()["auto_copy"])

    def test_saving_equal_values_of_the_wrong_type_uses_the_configured_defaults(self):
        self.assertTrue(self.first.save_fields({"auto_copy": True, "request_timeout_seconds": 45}))
        self.assertTrue(self.first.save_fields({"auto_copy": 1, "request_timeout_seconds": 45.0}))
        saved = self.second.load()
        self.assertIs(saved["auto_copy"], False)
        self.assertEqual(saved["request_timeout_seconds"], 30)

    def test_excessively_nested_config_falls_back_and_preserves_file(self):
        original = self.first.load()
        self.path.parent.mkdir(exist_ok=True)
        data = b'{"old":' + b"[" * 10000 + b"0" + b"]" * 10000 + b"}"
        self.path.write_bytes(data)
        self.assertEqual(self.first.load(), original)
        self.assertFalse(self.first.save(original))
        self.assertEqual(self.path.read_bytes(), data)
