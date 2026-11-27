import tkinter as tk
from threading import Event
from unittest.mock import patch

from src.config import ConfigManager, _json_lock
from src.views import SettingsDialog
from tests.app_case import TranslatorAppTestCase


class SettingsPersistenceTests(TranslatorAppTestCase):
    def open_settings(self, timeout):
        with patch.object(tk.Toplevel, "deiconify"), patch.object(tk.Toplevel, "grab_set"):
            dialog = SettingsDialog(
                self.app.root, self.app.config, self.app._save_config_fields,
                self.app._on_settings_saved, "general",
            )
        entry = dialog.general_entries["request_timeout_seconds"]
        entry.delete(0, tk.END)
        entry.insert(0, str(timeout))
        return dialog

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
        self.wait_for(lambda: dialog._closed)
        self.assertTrue(preferences.result(timeout=5))
        saved = ConfigManager(path).load()
        self.assertEqual(saved["request_timeout_seconds"], 45)
        self.assertTrue(saved["auto_copy"])
        self.assertTrue(self.app.auto_copy_var.get())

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
        self.wait_for(lambda: dialog._closed)
        self.assertEqual(ConfigManager(path).load()["request_timeout_seconds"], 45)

    def test_close_preserves_settings_already_in_the_queue(self):
        path = self.app.config_mgr.path
        dialog = self.open_settings(45)
        with _json_lock(path):
            dialog._save()
            self.app._on_close()
        self.app._config_tasks.close(wait=True)
        self.assertEqual(ConfigManager(path).load()["request_timeout_seconds"], 45)
