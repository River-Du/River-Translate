import tkinter as tk
from threading import Event
from unittest.mock import patch

from src.config import DEFAULT_CONFIG, ConfigManager, _json_lock
from src.views import SettingsDialog
from tests.app_case import TranslatorAppTestCase


class SettingsPersistenceTests(TranslatorAppTestCase):
    def open_settings(self, timeout=30, tab="general"):
        with patch.object(tk.Toplevel, "deiconify"), patch.object(tk.Toplevel, "grab_set"):
            dialog = SettingsDialog(
                self.app.root, self.app.config, self.app._save_config_fields,
                self.app._on_settings_saved, tab,
            )
        entry = dialog.general_entries["request_timeout_seconds"]
        entry.delete(0, tk.END)
        entry.insert(0, str(timeout))
        return dialog

    @patch("src.views.Thread")
    @patch("src.views.create_translator")
    def test_editing_model_clears_completed_connection_test(self, create_translator, thread):
        dialog = self.open_settings(tab="ai1")
        create_translator.return_value.translate.return_value = "你好"
        dialog.test_btn.invoke()
        thread.call_args.kwargs["target"]()
        self.app.root.update()
        self.assertEqual(dialog.settings_status.cget("text"), "连接成功: 你好")

        dialog.entries[("ai1", "model")].insert(tk.END, "-new")
        self.assertEqual(dialog.settings_status.cget("text"), "")
        self.assertTrue(dialog.test_btn.instate(["!disabled"]))
        thread.assert_called_once()

    def test_save_keeps_current_tab_and_later_edits_private(self):
        dialog = self.open_settings(tab="ai2")
        model = dialog.entries[("ai2", "model")]
        for value in ("first", "second"):
            model.delete(0, tk.END)
            model.insert(0, value)
            dialog._save()
            self.wait_for(lambda: not dialog._saving)
            self.assertTrue(dialog.dialog.winfo_exists())
            self.assertEqual(dialog.active_tab.get(), "ai2")
            self.assertEqual(dialog.form.winfo_manager(), "pack")
            self.assertEqual(self.app.config["engines"]["ai2"]["model"], value)

        model.insert(tk.END, "-unsaved")
        with patch("src.views.Thread"):
            dialog.test_btn.invoke()
        dialog.dialog.tk.call(dialog.dialog.protocol("WM_DELETE_WINDOW"))
        self.assertEqual(self.app.config["engines"]["ai2"]["model"], "second")
        saved = ConfigManager(self.app.config_mgr.path).load()
        self.assertEqual(saved["engines"]["ai2"]["model"], "second")

    @patch("src.views.Thread")
    @patch("src.views.create_translator")
    def test_changed_api_discards_late_results_during_retry(self, create_translator, thread):
        dialog = self.open_settings(tab="google")
        dialog.test_btn.invoke()
        old_worker = thread.call_args.kwargs["target"]
        dialog.api_types["google"].set("free")
        self.assertTrue(dialog.test_btn.instate(["disabled"]))
        dialog.api_types["google"].set("cloud")
        self.assertTrue(dialog.test_btn.instate(["!disabled"]))
        dialog.test_btn.invoke()
        new_worker = thread.call_args.kwargs["target"]

        translate = create_translator.return_value.translate
        translate.side_effect = OSError("旧请求失败")
        old_worker()
        self.app.root.update()
        self.assertTrue(dialog.test_btn.instate(["disabled"]))
        self.assertEqual(dialog.settings_status.cget("text"), "测试中...")
        translate.side_effect = None
        translate.return_value = "新结果"
        new_worker()
        self.app.root.update()
        self.assertEqual(dialog.settings_status.cget("text"), "连接成功: 新结果")

    def test_saved_auto_translate_delay_is_used_on_next_input(self):
        self.app._on_history_select({"source_text": "hello", "target_text": "你好"})
        self.app.auto_translate_var.set(True)
        dialog = self.open_settings(30)
        entry = dialog.general_entries["auto_translate_delay_ms"]
        entry.delete(0, tk.END)
        entry.insert(0, "350")
        limit = dialog.max_entries["google"]
        limit.delete(0, tk.END)
        limit.insert(0, "800")
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        dialog._close()
        self.assertEqual(ConfigManager(self.app.config_mgr.path).load()["auto_translate_delay_ms"], 350)
        self.assertIsNone(self.app._auto_translate_job)
        self.workers.assert_not_called()
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "你好")
        self.assertEqual(self.app.char_label.cget("text"), "5/800")

        self.app.input_text.insert(tk.END, "!")
        with patch.object(self.app.root, "after", wraps=self.app.root.after) as after:
            self.app._on_input_change()
            after.assert_called_once_with(350, self.app._run_auto_translate)

    def test_clipboard_skips_text_copied_while_settings_are_open(self):
        app = self.app
        app.clipboard_translate_var.set(True)
        with patch.object(app, "_get_clipboard_sequence", return_value=1) as sequence, \
             patch.object(app.root, "clipboard_get", return_value="next copy") as read, \
             patch.object(app.root, "after"):
            app._reset_clipboard_baseline()
            app.settings_btn.invoke()
            window = app._settings_window
            sequence.return_value = 2
            app._poll_clipboard()
            read.assert_not_called()

            sequence.return_value = 3  # 关闭前又复制了一次，还没轮询到。
            window.tk.call(window.protocol("WM_DELETE_WINDOW"))
            app._poll_clipboard()
            read.assert_not_called()
            sequence.return_value = 4
            app._poll_clipboard()
            read.assert_called_once_with()
            self.assertEqual(app._active_request.text, "next copy")

    def test_clipboard_timer_only_runs_while_enabled_and_outside_settings(self):
        app = self.app

        def timers():
            return set(app.root.tk.splitlist(app.root.tk.call("after", "info")))

        with patch.object(app, "_get_clipboard_sequence", return_value=1):
            app.clipboard_translate_var.set(True)
            app._on_clipboard_translate_toggle()
            timer = app._clipboard_job
            self.assertIn(timer, timers())
            app.settings_btn.invoke()
            self.assertNotIn(timer, timers())
            self.assertIsNone(app._clipboard_job)
            window = app._settings_window
            window.tk.call(window.protocol("WM_DELETE_WINDOW"))
            timer = app._clipboard_job
            self.assertIn(timer, timers())
            app.clipboard_translate_var.set(False)
            app._on_clipboard_translate_toggle()
            self.assertNotIn(timer, timers())
            self.assertIsNone(app._clipboard_job)

    def test_interleaved_saves_keep_settings_and_preferences(self):
        path = self.app.config_mgr.path
        dialog = self.open_settings(45)
        with _json_lock(path):
            dialog._save()
            self.app.auto_copy_var.set(True)
            preferences = self.app._save_config()
            tick = Event()
            self.app.root.after(0, tick.set)
            self.wait_for(tick.is_set)
            self.assertTrue(dialog._saving)
            self.assertFalse(preferences.done())
        self.wait_for(lambda: not dialog._saving)
        self.assertTrue(preferences.result(timeout=5))
        saved = ConfigManager(path).load()
        self.assertEqual(saved["request_timeout_seconds"], 45)
        self.assertTrue(saved["auto_copy"])
        self.assertTrue(self.app.auto_copy_var.get())

    def test_successful_save_shows_effective_ai_settings(self):
        dialog = self.open_settings(tab="ai1")
        model = dialog.entries[("ai1", "model")]
        model.delete(0, tk.END)
        self.assertTrue(dialog._collect_engine_values("ai1"))
        self.assertEqual(model.get(), "")
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        saved = ConfigManager(self.app.config_mgr.path).load()["engines"]["ai1"]
        self.assertEqual(saved["model"], DEFAULT_CONFIG["engines"]["ai1"]["model"])
        self.assertEqual(model.get(), saved["model"])
        self.assertEqual(dialog.entries[("ai2", "model")].get(), "")

    def test_editing_a_general_setting_clears_old_save_status(self):
        dialog = self.open_settings()
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        self.assertEqual(dialog.settings_status.cget("text"), "保存成功")
        dialog.general_entries["auto_translate_delay_ms"].delete(0, tk.END)
        self.assertEqual(dialog.settings_status.cget("text"), "")

    def test_failed_save_restores_form_for_retry(self):
        self.assertTrue(self.app._save_config().result(timeout=5))
        path = self.app.config_mgr.path
        original = path.read_bytes()
        path.write_bytes(b"[")
        dialog = self.open_settings(45)
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        self.assertIn("配置保存失败", dialog.settings_status.cget("text"))
        self.assertEqual(dialog.form.winfo_manager(), "pack")
        self.assertEqual(path.read_bytes(), b"[")
        path.write_bytes(original)
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        self.assertEqual(dialog.settings_status.cget("text"), "保存成功")
        self.assertEqual(ConfigManager(path).load()["request_timeout_seconds"], 45)

    def test_close_preserves_settings_already_in_the_queue(self):
        path = self.app.config_mgr.path
        dialog = self.open_settings(45)
        with _json_lock(path):
            dialog._save()
            self.app._on_close()
        self.app._config_tasks.close(wait=True)
        self.assertEqual(ConfigManager(path).load()["request_timeout_seconds"], 45)
