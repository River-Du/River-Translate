"""验证历史记录的选中和删除、列宽和滚动条布局，以及拖动表头时能否避免误回填。

检查历史文件被锁定或损坏时的按钮和提示，以及关闭主窗口后已提交的历史写入。
"""

import json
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

    def show_history(self):
        self.app.root.attributes("-alpha", 0)
        self.app.root.deiconify()
        self.app.root.update()
        dialog = self.open_history()
        dialog.dialog.attributes("-alpha", 0)
        dialog.dialog.deiconify()
        self.wait_for(lambda: dialog.tree.winfo_viewable() and not dialog._busy)
        return dialog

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
        tree = dialog.tree
        self.assertEqual(tree.selection(), (tree.focus(),))
        self.assertEqual(tree.set(tree.focus(), "source"), "one")
        dialog.delete_btn.invoke()
        self.wait_for(lambda: not dialog._busy)
        self.assertEqual(tree.set(tree.focus(), "source"), "three")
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

    def test_enter_restores_the_row_without_running_bindings_on_the_closed_table(self):
        translation = "  已有译文\n"
        self.app.history_mgr.path.write_text(json.dumps([{"target_text": translation}]), encoding="utf-8")
        dialog = self.show_history()
        tree = dialog.tree
        errors = []
        root = self.app.root
        root.tk.call("interp", "bgerror", "", root.register(lambda message, options: errors.append(message)))
        row, = tree.get_children()
        self.assertEqual(tree.set(row, "source"), "—")
        tree.selection_set(row)
        tree.focus_force()
        tree.event_generate("<Return>")
        root.update()
        self.assertFalse(dialog.dialog.winfo_exists())
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "")
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), translation)
        self.assertEqual(errors, [])

    def test_two_quick_clicks_across_a_row_boundary_only_select_the_second_row(self):
        for source in ("older", "newer"):
            self.assertTrue(self.app.history_mgr.add({"source_text": source}))
        self.app.input_text.insert("1.0", "draft")
        dialog = self.show_history()
        tree = dialog.tree
        first, second = tree.get_children()
        x, y, _, height = tree.bbox(first, "source")
        boundary = next(i for i in range(y, y + height + 2) if tree.identify_row(i) == second)

        def click(row_y, time):
            tree.event_generate("<ButtonPress-1>", x=x + 5, y=row_y, time=time)
            if tree.winfo_exists():
                tree.event_generate("<ButtonRelease-1>", x=x + 5, y=row_y, time=time + 10)
            self.app.root.update()

        click(boundary - 1, 1000)
        click(boundary, 1100)
        self.assertTrue(dialog.dialog.winfo_exists())
        self.assertEqual(tree.selection(), (second,))
        self.assertEqual(tree.focus(), second)
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "draft")
        click(boundary, 3000)
        click(boundary, 3100)
        self.assertFalse(dialog.dialog.winfo_exists())
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "older")

    def test_footer_clips_long_messages_without_moving_the_table_or_buttons(self):
        self.assertTrue(self.app.history_mgr.add({"source_text": "saved"}))
        dialog = self.show_history()
        window = dialog.dialog
        self.assertEqual(window.minsize()[0], self.app.root.minsize()[0])
        window.geometry("{}x{}".format(*window.minsize()))
        window.update()
        status = dialog.status_label
        buttons = (dialog.clear_history_btn, dialog.delete_btn, dialog.restore_btn)
        positions = [button.winfo_x() for button in buttons]
        count_height = status.winfo_height()
        tree_height = dialog.tree.winfo_height()

        status.set("共 200/200 条")
        window.update()
        self.assertEqual(status.winfo_height(), count_height)
        status.set("删除失败，请检查历史文件和目录权限", "red")
        window.update()
        self.assertEqual(status.winfo_height(), count_height)
        self.assertEqual(dialog.tree.winfo_height(), tree_height)
        self.assertEqual(len({button.winfo_width() for button in buttons}), 1)
        _, y, _, height = dialog.tree.bbox(dialog.tree.get_children()[0])
        self.assertLessEqual(y + height, dialog.tree.winfo_height())
        self.assertEqual([button.winfo_x() for button in buttons], positions)
        controls = (status, *buttons)
        for left, right in zip(controls, controls[1:]):
            self.assertLess(left.winfo_x() + left.winfo_width(), right.winfo_x())
        self.assertEqual(positions[-1] + buttons[-1].winfo_width(), status.master.winfo_width())
        self.assertLessEqual(abs((2 * status.winfo_y() + count_height)
                                 - (2 * buttons[0].winfo_y() + buttons[0].winfo_height())), 1)

    def test_resizing_history_columns_preserves_selection_without_restoring(self):
        self.assertTrue(self.app.history_mgr.add({"source_text": "saved"}))
        dialog = self.show_history()
        tree = dialog.tree
        item, = tree.get_children()
        tree.selection_set(item)
        start = tree.column("source", "width")
        total = start + tree.column("time", "width")
        minimum = tree.column("source", "minwidth")
        maximum = total - tree.column("time", "minwidth")
        x, row_y, _, _ = tree.bbox(item, "time")
        y = row_y // 2
        tree.event_generate("<ButtonPress-1>", x=x, y=y)
        for requested, expected in ((total + 20, maximum), (total + 40, maximum),
                                    (maximum - 5, maximum - 5), (0, minimum), (-10, minimum)):
            tree.event_generate("<B1-Motion>", x=x + requested - start, y=y)
            # 在处理空闲重绘前检查，捕捉先越界、再回弹造成的闪烁。
            self.assertEqual((tree.column("source", "width"), tree.column("time", "width")),
                             (expected, total - expected))
            self.app.root.update()
            self.assertEqual(tree.xview(), (0.0, 1.0))
        tree.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.app.root.update()
        self.assertEqual(tree.column("source", "width"), start)
        self.assertEqual(tree.selection(), (item,))
        for timestamp in (1000, 1100):
            tree.event_generate("<ButtonPress-1>", x=20, y=y, time=timestamp)
            tree.event_generate("<ButtonRelease-1>", x=20, y=y, time=timestamp + 10)
        self.assertTrue(dialog.dialog.winfo_exists())
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "")

    def test_resizing_history_window_keeps_the_time_column_anchored_to_the_right(self):
        self.assertTrue(self.app.history_mgr.add({"source_text": "saved"}))
        dialog = self.show_history()
        window = dialog.dialog
        tree = dialog.tree
        item, = tree.get_children()
        scrollbar, = [w for w in tree.master.winfo_children() if w.winfo_class() == "TScrollbar"]
        initial = window.winfo_width()
        smallest = window.minsize()[0]
        source_min = tree.column("source", "minwidth")
        source_width = tree.column("source", "width")

        # 默认列宽、手动拖到原文最窄，以及把时间列调回原宽。
        for target in (source_width, source_min, source_width):
            delta = target - tree.column("source", "width")
            if delta:
                x, row_y, _, _ = tree.bbox(item, "time")
                tree.event_generate("<ButtonPress-1>", x=x, y=row_y // 2)
                tree.event_generate("<B1-Motion>", x=x + delta, y=row_y // 2)
                tree.event_generate("<ButtonRelease-1>", x=x + delta, y=row_y // 2)
                self.app.root.update()
                self.assertEqual(tree.column("source", "width"), target)
            preferred = tree.column("time", "width")
            x, _, width, _ = tree.bbox(item, "time")
            right_gap = initial - x - width
            for size in (initial + 180, smallest, smallest + 25, initial):
                window.geometry(f"{size}x320")
                self.app.root.update()
                x, _, width, _ = tree.bbox(item, "time")
                self.assertEqual(window.winfo_width(), size)
                self.assertEqual(width, preferred - max(0, initial - size - (target - source_min)))
                self.assertEqual(size - x - width, right_gap)
                self.assertTrue(scrollbar.winfo_ismapped())
                self.assertEqual(tree.xview(), (0.0, 1.0))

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
        self.assertEqual(self.app.editor.notice.winfo_manager(), "")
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
