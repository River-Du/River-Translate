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

    def test_delete_selected_refreshes_from_disk_without_restoring_text(self):
        store = self.app.history_mgr
        for source in ("one", "two"):
            self.assertTrue(store.add({"source_text": source}))
        dialog = self.open_history()
        self.wait_for(lambda: not dialog._busy)
        self.assertTrue(dialog.delete_btn.instate(["disabled"]))
        dialog.tree.selection_set(dialog.tree.get_children()[0])
        self.wait_for(lambda: dialog.delete_btn.instate(["!disabled"]))
        self.assertTrue(store.add({"source_text": "three"}))
        with _json_lock(store.path):
            dialog.delete_btn.invoke()
            self.assertTrue(dialog.delete_btn.instate(["disabled"]))
            self.assertTrue(dialog.clear_history_btn.instate(["disabled"]))
        self.wait_for(lambda: not dialog._busy)
        self.assertEqual(dialog.history, store.get_all())
        self.assertEqual([row["source_text"] for row in dialog.history], ["three", "one"])
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "")

    def test_failed_deletion_keeps_the_selection_and_file_for_retry(self):
        store = self.app.history_mgr
        self.assertTrue(store.add({"source_text": "original"}))
        dialog = self.open_history()
        self.wait_for(lambda: not dialog._busy)
        dialog.tree.selection_set(dialog.tree.get_children()[0])
        self.wait_for(lambda: dialog.delete_btn.instate(["!disabled"]))
        original = store.path.read_bytes()
        store.path.write_bytes(b"[")
        dialog.delete_btn.invoke()
        self.wait_for(lambda: not dialog._busy)
        self.assertIn("删除失败", dialog.status_label.cget("text"))
        self.assertEqual(store.path.read_bytes(), b"[")
        self.assertTrue(dialog.delete_btn.instate(["!disabled"]))
        store.path.write_bytes(original)
        dialog.delete_btn.invoke()
        self.wait_for(lambda: not dialog._busy)
        self.assertEqual(store.get_all(), [])
        self.assertTrue(dialog.delete_btn.instate(["disabled"]))

    def test_resizing_history_columns_preserves_selection_without_restoring(self):
        self.app.root.attributes("-alpha", 0)
        self.app.root.deiconify()
        self.assertTrue(self.app.history_mgr.add({"source_text": "saved"}))
        dialog = self.open_history()
        dialog.dialog.attributes("-alpha", 0)
        dialog.dialog.deiconify()
        self.wait_for(lambda: not dialog._busy)
        tree = dialog.tree
        item, = tree.get_children()
        tree.selection_set(item)
        y = tree.bbox(item)[1] // 2
        width = tree.column("source", "width")
        x = next(x for x in range(tree.winfo_width()) if tree.identify_region(x, y) == "separator")
        tree.event_generate("<ButtonPress-1>", x=x, y=y)
        for delta in (-1, -2, -20, -5):
            tree.event_generate("<B1-Motion>", x=x + delta, y=y)
            self.app.root.update()
            self.assertEqual(tree.column("source", "width"), width + delta)
        tree.event_generate("<ButtonRelease-1>", x=x - 30, y=y)
        self.app.root.update()
        self.assertEqual(tree.column("source", "width"), width - 30)
        boundary = tree.bbox(item, "time")[0]
        tree.event_generate("<ButtonPress-1>", x=boundary, y=y)
        for pos, limited in ((tree.winfo_width() + 100, "time"), (-100, "source"),
                             (tree.winfo_width() + 100, "time")):
            tree.event_generate("<B1-Motion>", x=pos, y=y)
            self.app.root.update()
            self.assertEqual(tree.column(limited, "width"), tree.column(limited, "minwidth"))
            left, _, time_width, _ = tree.bbox(item, "time")
            self.assertLessEqual(left + time_width, tree.winfo_width())
        before_release = tree.bbox(item, "time")
        tree.event_generate("<ButtonRelease-1>", x=pos, y=y)
        self.app.root.update()
        self.assertEqual(tree.bbox(item, "time"), before_release)
        self.assertEqual(tree.selection(), (item,))
        for timestamp in (1000, 1100):
            tree.event_generate("<ButtonPress-1>", x=20, y=y, time=timestamp)
            tree.event_generate("<ButtonRelease-1>", x=20, y=y, time=timestamp + 10)
        self.assertTrue(dialog.dialog.winfo_exists())
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "")

    def test_resizing_history_window_keeps_columns_and_scrollbar_visible(self):
        self.app.root.attributes("-alpha", 0)
        self.app.root.deiconify()
        dialog = self.open_history()
        dialog.dialog.attributes("-alpha", 0)
        dialog.dialog.deiconify()
        tree = dialog.tree
        scrollbar, = [w for w in tree.master.winfo_children() if w != tree]
        for width in (600, 400, 850, 400):
            dialog.dialog.geometry(f"{width}x320")
            self.app.root.update()
            self.assertTrue(scrollbar.winfo_ismapped())
            self.assertEqual(tree.xview(), (0.0, 1.0))
            right = tree.winfo_width() - 2
            self.assertEqual(tree.identify_region(right, 8), "separator")
            widths = [tree.column(col, "width") for col in ("source", "time")]
            for event, x in (("<ButtonPress-1>", right), ("<B1-Motion>", right + 60),
                             ("<ButtonRelease-1>", right + 60)):
                tree.event_generate(event, x=x, y=8)
                self.app.root.update()
                self.assertEqual([tree.column(col, "width") for col in ("source", "time")], widths)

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

    def test_paused_history_displays_result_without_queueing_a_write(self):
        self.app.history_mgr.max_items = 0
        with patch.object(self.app._history_tasks, "submit") as submit:
            self.finish_translation(self.start_translation("original"), "translation")
            submit.assert_not_called()
        self.assertIsNone(self.app._active_request)
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "translation")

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
