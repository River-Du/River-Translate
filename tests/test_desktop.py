"""模拟剪贴板序号和读取失败，验证忙碌文本会重试、图片和程序自己的复制会跳过。"""

import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from src.desktop import ClipboardMonitor


class ClipboardMonitorTests(unittest.TestCase):
    def test_first_copy_is_delivered_when_the_initial_sequence_is_unavailable(self):
        root, on_text = Mock(), Mock()
        monitor = ClipboardMonitor(root, on_text)
        with patch.object(monitor, "supported", True), \
             patch.object(monitor, "_current_sequence", side_effect=[None, None, 1, 1]), \
             patch.object(monitor, "_read_text", return_value="first copy") as read:
            monitor.configure(500)
            tick = root.after.call_args.args[1]
            tick()
            read.assert_not_called()
            tick()
            tick()
        read.assert_called_once_with()
        on_text.assert_called_once_with("first copy")

    def test_retries_busy_text_and_skips_nontext_and_own_copies(self):
        root, on_text = Mock(), Mock()
        monitor = ClipboardMonitor(root, on_text)
        reads = [tk.TclError("busy"), "new text", None]
        with patch.object(monitor, "supported", True), \
             patch.object(monitor, "_current_sequence", return_value=10) as sequence, \
             patch.object(monitor, "_read_text", side_effect=reads) as read:
            monitor.configure(500)
            tick = root.after.call_args.args[1]
            tick()
            read.assert_not_called()
            sequence.return_value = 11
            tick()
            on_text.assert_not_called()
            tick()
            on_text.assert_called_once_with("new text")
            sequence.return_value = 12  # 图片。
            tick()
            tick()
            sequence.return_value = 13  # 程序自己的复制。
            monitor.mark_current()
            tick()
            self.assertEqual(read.call_count, 3)
            on_text.assert_called_once()
            monitor.configure()
            root.after_cancel.assert_called_once_with(root.after.return_value)
