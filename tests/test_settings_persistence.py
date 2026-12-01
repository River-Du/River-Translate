"""验证设置草稿、连接测试结果和实际写入磁盘的配置。

覆盖跨页保存、写盘期间继续编辑、失败重试，以及打开设置时取消自动翻译等待和暂停剪贴板监听。
"""

import gc
import tkinter as tk
import weakref
from functools import partial
from threading import Event
from unittest.mock import patch

from src.config import DEFAULT_CONFIG, ConfigManager, _json_lock
from src.settings import SettingsDialog
from tests.app_case import TranslatorAppTestCase


class SettingsPersistenceTests(TranslatorAppTestCase):
    def open_settings(self, timeout=30, tab="general"):
        with patch.object(tk.Toplevel, "deiconify"), patch.object(tk.Toplevel, "grab_set"):
            dialog = SettingsDialog(
                self.app.root, self.app.config, self.app._network,
                partial(self.app._save_config_fields, raise_on_error=True), self.app._on_settings_saved, tab,
            )
        entry = dialog.entries["general", "request_timeout_seconds"]
        entry.delete(0, tk.END)
        entry.insert(0, str(timeout))
        return dialog

    def test_closed_dialog_can_be_collected_while_the_main_window_is_open(self):
        dialog = self.open_settings()
        closed = weakref.ref(dialog)
        dialog._close()
        del dialog
        gc.collect()
        self.assertIsNone(closed())

    @patch("src.translator.OpenAITranslator.translate", return_value="你好")
    def test_editing_model_clears_completed_connection_test(self, translate):
        dialog = self.open_settings(tab="ai1")
        dialog.test_btn.invoke()
        self.run_job()
        self.app.root.update()
        self.assertEqual(dialog.settings_status.get(), "AI 1 连接成功: 你好")

        dialog.entries[("ai1", "model")].insert(tk.END, "-new")
        self.assertEqual(dialog.settings_status.get(), "设置尚未保存")
        self.assertTrue(dialog.test_btn.instate(["!disabled"]))
        translate.assert_called_once_with("hello", "auto", "zh")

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
            self.assertTrue(dialog.save_btn.instate(["!disabled"]))
            self.assertEqual(self.app.config["engines"]["ai2"]["model"], value)

        model.insert(tk.END, "-unsaved")
        dialog.test_btn.invoke()
        dialog.dialog.tk.call(dialog.dialog.protocol("WM_DELETE_WINDOW"))
        self.assertEqual(self.app.config["engines"]["ai2"]["model"], "second")
        saved = ConfigManager(self.app.config_mgr.path).load()
        self.assertEqual(saved["engines"]["ai2"]["model"], "second")

    @patch("src.translator.GoogleTranslator.translate")
    def test_changed_api_discards_late_results_during_retry(self, translate):
        dialog = self.open_settings(tab="google")
        key = dialog.entries["google", "api_key"]
        self.assertTrue(key.instate(["disabled"]))
        dialog.test_btn.invoke()
        old_worker = self.workers.call_args
        free, cloud = [w for w in dialog.tab_frames["google"].winfo_children()
                       if w.winfo_class() == "TRadiobutton"]
        free.invoke()
        self.assertTrue(dialog.test_btn.instate(["disabled"]))
        cloud.invoke()
        self.assertTrue(key.instate(["!disabled"]))
        key.insert(0, "sample-cloud-key")
        self.assertTrue(dialog.test_btn.instate(["!disabled"]))
        dialog.test_btn.invoke()
        new_worker = self.workers.call_args

        translate.side_effect = OSError("旧请求失败")
        self.run_job(old_worker)
        self.app.root.update()
        self.assertTrue(dialog.test_btn.instate(["disabled"]))
        self.assertEqual(dialog.settings_status.get(), "正在测试 Google Cloud…")
        translate.side_effect = None
        translate.return_value = "新结果"
        self.run_job(new_worker)
        self.app.root.update()
        self.assertEqual(dialog.settings_status.get(), "Google Cloud 连接成功（设置尚未保存）: 新结果")

    @patch("src.translator.GoogleTranslator.translate", return_value="你好")
    def test_reselecting_the_current_tab_preserves_pending_and_completed_feedback(self, translate):
        dialog = self.open_settings(tab="google")
        nav = dialog.content_area.master.winfo_children()[0]
        tab = next(w for w in nav.winfo_children() if w.cget("value") == "google")
        dialog.test_btn.invoke()
        tab.invoke()
        self.assertTrue(dialog.test_btn.instate(["disabled"]))
        dialog.test_btn.invoke()
        self.assertEqual(self.workers.call_count, 1)
        self.run_job()
        self.app.root.update()
        tab.invoke()
        self.assertEqual(dialog.settings_status.get(), "谷歌免费接口 连接成功: 你好")

    def test_switching_deepl_modes_preserves_both_keys_and_tests_the_selected_one(self):
        dialog = self.open_settings(tab="deepl")
        free, pro = [w for w in dialog.tab_frames["deepl"].winfo_children() if w.winfo_class() == "TRadiobutton"]
        free_key, pro_key = (dialog.entries["deepl", key] for key in ("api_key_free", "api_key_pro"))
        self.assertTrue(pro_key.instate(["disabled"]))
        free_key.insert(0, " sample-free ")
        pro.invoke()
        self.assertTrue(free_key.instate(["disabled"]))
        self.assertTrue(pro_key.instate(["!disabled"]))
        pro_key.insert(0, "sample-pro")
        dialog.test_btn.invoke()
        self.assertEqual(self.workers.call_args.args[0].__self__.api_key, "sample-pro")
        dialog.save_btn.invoke()
        self.wait_for(lambda: not dialog._saving)
        saved = ConfigManager(self.app.config_mgr.path).load()["engines"]["deepl"]
        self.assertEqual((saved["current_api"], saved["api_key_free"], saved["api_key_pro"]),
                         ("pro", "sample-free", "sample-pro"))
        free.invoke()
        self.assertEqual(free_key.get(), "sample-free")
        self.assertTrue(pro_key.instate(["disabled"]))
        pro.invoke()
        self.assertEqual(dialog.settings_status.get(), "")

    def test_connection_uses_active_tab_but_save_validates_other_tabs(self):
        dialog = self.open_settings(timeout=45, tab="google")
        limit = dialog.entries["ai2", "max_chars"]
        limit.delete(0, tk.END)
        limit.insert(0, "0")
        dialog.test_btn.invoke()
        client = self.workers.call_args.args[0].__self__
        self.assertEqual(client.timeout, 45)
        dialog.save_btn.invoke()
        self.assertEqual(dialog.active_tab.get(), "ai2")
        self.assertIn("最大字数", dialog.settings_status.get())
        self.assertEqual(self.app.config["request_timeout_seconds"], 30)
        dialog.test_btn.invoke()
        self.assertEqual(self.workers.call_count, 2)
        self.assertIn("正在测试 AI 2", dialog.settings_status.get())

    def test_saved_auto_translate_delay_is_used_on_next_input(self):
        self.app._on_history_select({"source_text": "hello", "target_text": "你好"})
        self.app.auto_translate_var.set(True)
        dialog = self.open_settings(30)
        entry = dialog.entries["general", "auto_translate_delay_ms"]
        entry.delete(0, tk.END)
        entry.insert(0, "350")
        limit = dialog.entries["google", "max_chars"]
        limit.delete(0, tk.END)
        limit.insert(0, "800")
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        dialog._close()
        self.assertEqual(ConfigManager(self.app.config_mgr.path).load()["auto_translate_delay_ms"], 350)
        self.assertIsNone(self.app._auto_translate_job)
        self.workers.assert_not_called()
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "你好")
        self.assertEqual(self.app.char_label.cget("text"), "5")
        self.assertEqual(self.app.config["engines"]["google"]["max_chars"], 800)

        self.app.input_text.insert(tk.END, "!")
        with patch.object(self.app.root, "after", wraps=self.app.root.after) as after:
            self.app._on_input_change()
            after.assert_called_once_with(350, self.app._run_auto_translate)

    @patch("src.translator.OpenAITranslator.translate")
    def test_repeated_connections_at_minimum_size_keep_the_form_and_buttons_still(self, translate):
        detail = "服务端返回了较长的说明。" * 10 + "\r\n请核对地址。"
        success = "测试连接返回了完整译文。" * 4
        translate.side_effect = [OSError(detail), success, OSError(detail)]
        self.app.root.attributes("-alpha", 0)
        self.app.root.deiconify()
        dialog = self.open_settings(tab="ai1")
        window = dialog.dialog
        window.attributes("-alpha", 0)
        window.deiconify()
        minimum = window.minsize()
        self.assertEqual(minimum[0], self.app.root.minsize()[0])
        window.geometry("%dx%d" % minimum)
        frame = dialog.tab_frames["ai1"]
        status = dialog.settings_status

        def layout():
            window.update()
            return [w.winfo_geometry() for w in (window, frame, status, dialog.test_btn, dialog.save_btn)]

        original = layout()
        self.assertGreaterEqual(frame.winfo_height(), frame.winfo_reqheight())
        self.assertLessEqual(frame.winfo_rooty() + frame.winfo_height(), status.winfo_rooty())
        self.assertLessEqual(status.winfo_rooty() + status.winfo_height(), dialog.save_btn.winfo_rooty())
        failure = "AI 1 连接失败: " + detail.replace("\r\n", " ")
        for expected in (failure, "AI 1 连接成功: " + success, failure):
            dialog.test_btn.invoke()
            self.assertEqual(layout(), original)
            self.run_job()
            self.wait_for(lambda: dialog.test_btn.instate(["!disabled"]))
            self.assertEqual(window.minsize(), minimum)
            self.assertEqual(layout(), original)
            self.assertEqual(status.get(), expected)

    def test_opening_settings_discards_pending_auto_translation(self):
        app = self.app
        app.config["auto_translate_delay_ms"] = 0
        app.auto_translate_var.set(True)
        app.input_text.insert("1.0", "pending")
        app._on_input_change()
        self.assertIsNotNone(app._auto_translate_job)
        app.settings_btn.invoke()
        app.root.update()
        window = app._settings_window
        window.tk.call(window.protocol("WM_DELETE_WINDOW"))
        app.root.update()
        self.workers.assert_not_called()
        app.input_text.insert(tk.END, " again")
        app.root.update()
        self.assertEqual(app._active_request.text, "pending again")

    def test_clipboard_pauses_in_settings_and_resumes_from_current_copy(self):
        app = self.app
        monitor = app._clipboard
        with patch.object(monitor, "supported", True), \
             patch.object(monitor, "_current_sequence", return_value=1) as sequence, \
             patch.object(monitor, "_read_text", return_value="next copy") as read:
            app.clipboard_translate_var.set(True)
            app._on_clipboard_translate_toggle()
            timer = monitor._timer
            app.settings_btn.invoke()
            self.assertIsNone(monitor._timer)
            self.assertNotIn(timer, app.root.tk.splitlist(app.root.tk.call("after", "info")))
            sequence.return_value = 2
            window = app._settings_window
            window.tk.call(window.protocol("WM_DELETE_WINDOW"))
            self.assertIsNotNone(monitor._timer)

            def tick():
                app.root.after_cancel(monitor._timer)
                monitor._poll()

            tick()
            read.assert_not_called()
            sequence.return_value = 3
            tick()
            read.assert_called_once_with()
            self.assertEqual(app._active_request.text, "next copy")
            app.clipboard_translate_var.set(False)
            app._on_clipboard_translate_toggle()
            self.assertIsNone(monitor._timer)

    def test_save_keeps_new_edits_while_writing_an_earlier_draft(self):
        dialog = self.open_settings(tab="ai2")
        model = dialog.entries[("ai2", "model")]
        model.insert(0, "saved-model")
        default_model = dialog.entries["ai1", "model"]
        default_model.delete(0, tk.END)
        path = self.app.config_mgr.path
        with _json_lock(path):
            dialog.save_btn.invoke()
            self.assertTrue(dialog.save_btn.instate(["disabled"]))
            self.assertEqual(dialog.content_area.winfo_manager(), "pack")
            model.insert(tk.END, "-next")
        self.wait_for(lambda: not dialog._saving)
        self.assertIn("未保存", dialog.settings_status.get())
        self.assertEqual(self.app.config["engines"]["ai2"]["model"], "saved-model")
        self.assertEqual(ConfigManager(path).load()["engines"]["ai2"]["model"], "saved-model")
        self.assertEqual(model.get(), "saved-model-next")
        self.assertEqual(default_model.get(), DEFAULT_CONFIG["engines"]["ai1"]["model"])
        dialog.save_btn.invoke()
        self.wait_for(lambda: not dialog._saving)
        self.assertEqual(dialog.settings_status.get(), "保存成功")
        self.assertEqual(ConfigManager(path).load()["engines"]["ai2"]["model"], "saved-model-next")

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
        self.assertEqual(dialog._collect_engine_values("ai1")["model"], DEFAULT_CONFIG["engines"]["ai1"]["model"])
        self.assertEqual(model.get(), "")
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        saved = ConfigManager(self.app.config_mgr.path).load()["engines"]["ai1"]
        self.assertEqual(saved["model"], DEFAULT_CONFIG["engines"]["ai1"]["model"])
        self.assertEqual(model.get(), saved["model"])
        self.assertEqual(dialog.entries[("ai2", "model")].get(), "")

    def test_concurrent_provider_conflict_preserves_the_file_and_can_be_retried(self):
        dialog = self.open_settings(timeout=45, tab="ai1")
        peer = ConfigManager(self.app.config_mgr.path)
        config = peer.load()
        config["engines"]["ai2"]["name"] = "技术翻译"
        self.assertTrue(peer.save(config))
        before = peer.path.read_bytes()
        entry = dialog.entries["ai1", "name"]
        entry.delete(0, tk.END)
        entry.insert(0, "技术翻译")
        dialog.save_btn.invoke()
        self.wait_for(lambda: not dialog._saving)
        self.assertIn("技术翻译", dialog.settings_status.get())
        self.assertEqual(peer.path.read_bytes(), before)
        self.assertEqual(self.app.config["request_timeout_seconds"], 30)
        self.assertEqual(entry.get(), "技术翻译")

        entry.insert(tk.END, " 2")
        dialog.save_btn.invoke()
        self.wait_for(lambda: not dialog._saving)
        self.assertEqual(dialog.settings_status.get(), "保存成功")
        saved = peer.load()
        self.assertEqual(saved["engines"]["ai1"]["name"], "技术翻译 2")
        self.assertEqual(saved["engines"]["ai2"]["name"], "技术翻译")
        self.assertEqual(saved["request_timeout_seconds"], 45)

    def test_unsaved_hint_survives_tab_switches_and_clears_after_reverting(self):
        dialog = self.open_settings()
        self.assertFalse(dialog.test_btn.winfo_manager())
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        self.assertEqual(dialog.settings_status.get(), "保存成功")
        entry = dialog.entries["general", "auto_translate_delay_ms"]
        original = entry.get()
        entry.delete(0, tk.END)
        self.assertIn("尚未保存", dialog.settings_status.get())
        dialog.active_tab.set("baidu")
        dialog._switch_tab()
        self.assertTrue(dialog.test_btn.winfo_manager())
        self.assertIn("尚未保存", dialog.settings_status.get())
        dialog.active_tab.set("general")
        dialog._switch_tab()
        entry.insert(0, original)
        self.assertEqual(dialog.settings_status.get(), "")

    def test_failed_save_restores_form_for_retry(self):
        self.assertTrue(self.app._save_config().result(timeout=5))
        path = self.app.config_mgr.path
        original = path.read_bytes()
        path.write_bytes(b"[")
        dialog = self.open_settings(45)
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        self.assertIn("配置保存失败", dialog.settings_status.get())
        self.assertTrue(dialog.save_btn.instate(["!disabled"]))
        self.assertEqual(path.read_bytes(), b"[")
        path.write_bytes(original)
        dialog._save()
        self.wait_for(lambda: not dialog._saving)
        self.assertEqual(dialog.settings_status.get(), "保存成功")
        self.assertEqual(ConfigManager(path).load()["request_timeout_seconds"], 45)

    def test_close_preserves_settings_already_in_the_queue(self):
        path = self.app.config_mgr.path
        dialog = self.open_settings(45)
        with _json_lock(path):
            dialog._save()
            self.app._on_close()
        self.app._config_tasks.close(wait=True)
        self.assertEqual(ConfigManager(path).load()["request_timeout_seconds"], 45)
