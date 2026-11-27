import tkinter as tk
from threading import Event
from unittest.mock import patch

from src.config import _json_lock
from src.views import HistoryDialog
from tests.app_case import TranslatorAppTestCase


class HistoryWindowTests(TranslatorAppTestCase):
    def open_history(self):
        with patch.object(tk.Toplevel, "deiconify"), patch.object(tk.Toplevel, "grab_set"):
            return HistoryDialog(
                self.app.root, self.app.history_mgr, self.app._history_tasks,
                self.app._on_history_select,
            )

    def test_locked_history_keeps_ui_responsive_and_operations_in_order(self):
        store = self.app.history_mgr
        with _json_lock(store.path):
            self.finish_translation(self.start_translation("first"), "result")
            dialog = self.open_history()
            tick = Event()
            self.app.root.after(0, tick.set)
            self.wait_for(tick.is_set)
            self.assertTrue(dialog.clear_history_btn.instate(["disabled"]))
            self.assertIsNone(self.app._active_request)
            self.assertFalse(self.app._history_save.done())
        self.wait_for(lambda: not dialog._busy)
        self.assertEqual([row["source_text"] for row in dialog.history], ["first"])

        with _json_lock(store.path):
            dialog.clear_history_btn.invoke()
            self.assertTrue(dialog._busy)
            self.finish_translation(self.start_translation("second"), "result")
        self.wait_for(lambda: self.app._history_save is None)
        self.assertEqual(dialog.history, [])
        self.assertEqual([row["source_text"] for row in store.get_all()], ["second"])

    def test_late_save_failure_does_not_label_a_restored_result(self):
        self.app.history_mgr.path.write_bytes(b"[")
        self.finish_translation(self.start_translation("original"), "identical text")
        self.app._on_history_select({"source_text": "restored", "target_text": "identical text"})
        dialog = self.open_history()
        self.wait_for(lambda: not dialog._busy)
        self.assertIn("无法读取", dialog.status_label.cget("text"))
        self.assertEqual(self.app.history_warning.winfo_manager(), "")
        self.assertTrue(dialog.clear_history_btn.instate(["disabled"]))

    def test_closing_window_drains_accepted_writes(self):
        store = self.app.history_mgr
        with _json_lock(store.path):
            self.finish_translation(self.start_translation("last"), "kept")
            pending = self.app._history_save
            self.app._on_close()
            self.assertFalse(pending.done())
        self.assertTrue(pending.result(timeout=5))
        self.assertEqual(store.get_all()[0]["target_text"], "kept")
