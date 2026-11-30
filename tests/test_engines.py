"""验证自动中英方向、引擎配置与工厂的对应关系，以及重命名和历史回填后下拉框的选中项。"""

import json
import tkinter as tk
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.config import DEFAULT_CONFIG, ENGINE_API_MODES, ConfigManager, engine_names
from src.settings import SettingsDialog
from src.translator import ENGINES, create_translator, resolve_target_language
from tests.app_case import TranslatorAppTestCase


class TargetLanguageTests(unittest.TestCase):
    def test_auto_requires_a_strict_weighted_han_majority(self):
        for text, expected in (
            ("A接口 2026！🙂", "en"), ("𠀀字é", "en"), ("汉é", "en"), ("字ab", "en"),
            ("更新 Redis", "en"), ("更新 Python", "zh"), ("字abcd", "zh"),
            ("東京へいこう", "en"), ("Привет 한국어", "zh"), ("123 !🙂", "zh"),
            ("Hello, world!", "zh"), ("", "zh"),
        ):
            with self.subTest(text=text):
                self.assertEqual(resolve_target_language("auto", text), expected)

    def test_explicit_target_takes_precedence(self):
        self.assertEqual(resolve_target_language("ja", "全是汉字"), "ja")


class EngineDefinitionTests(unittest.TestCase):
    def test_settings_and_factories_cover_the_configured_engines(self):
        engines = DEFAULT_CONFIG["engines"]
        self.assertCountEqual(ENGINES, engines)
        self.assertEqual(tuple(engine_names(DEFAULT_CONFIG)), tuple(engines))
        self.assertEqual(SettingsDialog.TABS, ("general", *engines))
        self.assertCountEqual(SettingsDialog.TAB_LABELS, SettingsDialog.TABS)
        mode_engines = {code for code, fields in engines.items() if "current_api" in fields}
        self.assertEqual(set(ENGINE_API_MODES), mode_engines)
        for code, options in SettingsDialog.API_OPTIONS.items():
            self.assertEqual(tuple(options), ENGINE_API_MODES[code])
            self.assertIn(engines[code]["current_api"], options)
            for _, key_field in options.values():
                if key_field:
                    self.assertIn(key_field, engines[code])

    def test_loading_config_and_creating_clients_agree_on_api_mode(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            for code, alternative in (("google", "cloud"), ("deepl", "pro")):
                cases = ((alternative, alternative), (f" {alternative} ", alternative),
                         ("free", "free"), ([], "free"), ("old", "free"))
                for raw, expected in cases:
                    with self.subTest(engine=code, raw=raw):
                        config = {"engines": {code: {"current_api": raw}}}
                        path.write_text(json.dumps(config), encoding="utf-8")
                        loaded = ConfigManager(path).load()
                        self.assertEqual(loaded["engines"][code]["current_api"], expected)
                        self.assertEqual(create_translator(code, config).current_api, expected)


class EngineSelectionTests(TranslatorAppTestCase):
    def test_reselecting_current_options_preserves_result_and_auto_translate_timer(self):
        app = self.app
        app.auto_translate_var.set(True)
        app.config["auto_translate_delay_ms"] = 60000
        app._on_history_select({"engine": "ai2", "source_lang": "en", "target_lang": "zh",
                                "source_text": "saved", "target_text": "译文"})
        for combo in (app.engine_combo, app.src_combo, app.tgt_combo):
            combo.event_generate("<<ComboboxSelected>>")
        self.assertIsNone(app._auto_translate_job)
        self.assertEqual(app.output_text.get("1.0", "end-1c"), "译文")

        app.src_combo.current(0)
        app.src_combo.event_generate("<<ComboboxSelected>>")
        pending = app._auto_translate_job
        self.assertIsNotNone(pending)
        app.src_combo.event_generate("<<ComboboxSelected>>")
        self.assertEqual(app._auto_translate_job, pending)

    def test_selecting_an_option_clears_the_text_highlight(self):
        for combo in (self.app.engine_combo, self.app.src_combo, self.app.tgt_combo):
            with self.subTest(combo=combo):
                combo.current(1)
                combo.selection_range(0, tk.END)
                combo.event_generate("<<ComboboxSelected>>")
                self.assertFalse(combo.selection_present())

    def test_selected_engine_survives_renaming_and_history_restore(self):
        with ExitStack() as ui:
            ui.enter_context(patch.object(tk.Toplevel, "deiconify"))
            ui.enter_context(patch.object(tk.Toplevel, "grab_set"))
            combo = self.app.engine_combo
            combo.current(tuple(DEFAULT_CONFIG["engines"]).index("ai2"))
            combo.event_generate("<<ComboboxSelected>>")
            self.assertEqual(self.app.config["current_engine"], "ai2")
            dialog = SettingsDialog(
                self.app.root, self.app.config, self.app._network, self.app._save_config_fields,
                self.app._on_settings_saved, "ai2",
            )
            name = dialog.entries[("ai2", "name")]
            name.delete(0, tk.END)
            name.insert(0, "校对引擎")
            for code, mode in (("google", "cloud"), ("deepl", "pro")):
                dialog.active_tab.set(code)
                dialog._switch_tab()
                next(w for w in dialog.tab_frames[code].winfo_children()
                     if w.winfo_class() == "TRadiobutton" and w.cget("value") == mode).invoke()
            dialog._save()
            self.wait_for(lambda: not dialog._saving)
            dialog._close()
            saved = ConfigManager(self.app.config_mgr.path).load()
            self.assertEqual((saved["current_engine"], self.app.engine_combo.get()), ("ai2", "校对引擎"))
            self.assertEqual(saved["engines"]["google"]["current_api"], "cloud")
            self.assertEqual(saved["engines"]["deepl"]["current_api"], "pro")

            combo.current(tuple(DEFAULT_CONFIG["engines"]).index("google"))
            combo.event_generate("<<ComboboxSelected>>")
            self.app._on_history_select({"engine": "ai2", "source_text": "saved"})
            self.assertEqual(self.app.engine_combo.get(), "校对引擎")
            self.assertEqual(self.start_translation("updated").engine, "ai2")
