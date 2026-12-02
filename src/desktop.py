# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""接入桌面系统的进程外观、文件管理器和剪贴板。

在创建主窗口前配置 Windows DPI 感知和任务栏标识。ClipboardMonitor 按剪贴板序号识别新文本，
交给主窗口决定是否翻译。设置窗口通过 open_directory 打开数据目录。
"""

import ctypes
import os
import subprocess
import sys
import tkinter as tk


def configure_windows_process():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("River.Translate.App")
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def open_directory(path):
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


class ClipboardMonitor:
    """按 Windows 剪贴板序号读取新文本，跳过程序自己的复制操作。"""

    supported = sys.platform == "win32"

    def __init__(self, root, on_text):
        self.root = root
        self.on_text = on_text
        self._timer = None
        self._interval = None
        self._sequence = None

    def configure(self, interval=None):
        if self._timer is not None:
            self.root.after_cancel(self._timer)
            self._timer = None
        self._interval = interval if self.supported else None
        if self._interval:
            self.mark_current()
            self._timer = self.root.after(self._interval, self._poll)

    def mark_current(self):
        if self._interval:
            self._sequence = self._current_sequence()

    def copy(self, text):
        """写入文本并记下这次复制，避免再次触发翻译。"""
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            return False
        self.mark_current()
        return True

    def pending_sequence(self):
        """返回监听期间尚未处理的剪贴板序号。"""
        if self._interval:
            sequence = self._current_sequence()
            if sequence != self._sequence:
                return sequence

    @staticmethod
    def _current_sequence():
        return ctypes.windll.user32.GetClipboardSequenceNumber() or None

    def _read_text(self):
        if ctypes.windll.user32.IsClipboardFormatAvailable(13):  # CF_UNICODETEXT
            return self.root.clipboard_get()
        return None

    def _poll(self):
        self._timer = self.root.after(self._interval, self._poll)
        sequence = self.pending_sequence()
        if sequence is None:
            return
        try:
            text = self._read_text()
        except tk.TclError:
            return  # 文本暂被占用，下次轮询重试同一序号。
        if sequence != self._current_sequence():
            return  # 读取期间剪贴板已变化，下次轮询交付最新内容。
        self._sequence = sequence
        if text is not None:
            self.on_text(text)
