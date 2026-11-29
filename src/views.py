# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""显示翻译历史和帮助窗口，处理这两个窗口内的用户操作。

HistoryDialog 通过历史任务队列加载或删除记录，将选中的记录交回主窗口回填。
帮助页底部提交版本检查和下载任务，显示进度、处理取消，并在安装交接成功后通知主窗口退出。
"""

import tkinter as tk
import webbrowser
from collections import deque
from datetime import datetime
from threading import Event
from tkinter import font, ttk

from src import updates
from src.widgets import FONT, FONT_BOLD, WINDOW_WIDTH, create_dialog, show_dialog, wrapping_label


_HELP_SECTIONS = (
    ("翻译与换行",
     "在原文框输入或粘贴文本，按 Enter 翻译。\n"
     "按 Ctrl + Enter 或 Shift + Enter 换行。\n"
     "翻译中按 Esc 停止等待，空闲时按 Esc 清空原文和译文。"),
    ("切换语言和引擎",
     "原文右侧依次是源语言和目标语言。「自动中英」将以中文为主的文本译成英语，其余译成中文。\n"
     "点 ⇄ 交换语言。有译文时，译文会移入原文框。\n"
     "谷歌免费接口可直接使用。点右上角的齿轮配置其他引擎，完成后点「保存」。"),
    ("自动翻译与复制",
     "「自动翻译」在停止输入后开始，默认等待 1 秒，可在「设置 → 通用」调整。\n"
     "「复制即译」翻译新复制的文本，打开设置时暂停。\n"
     "「译后复制」把译文放入剪贴板。与「复制即译」同时开启时，刚复制的新原文优先。"),
    ("历史与备份",
     "点「历史」，双击记录或选中后按 Enter 回填。按 Delete 删除选中记录。\n"
     "将「历史记录上限」设为 0 可暂停记录并保留已有历史。\n"
     "点「设置 → 配置文件」，复制整个 user_data 文件夹即可备份设置和历史。"),
    ("检查更新",
     "点下方「检查更新」。发现新版后，可按提示下载并重启，或打开下载页手动升级。"),
)


def open_help(parent, app_name, version, tasks, close_app, *, topmost=False):
    window = create_dialog(parent, f"帮助 · {app_name} {version}", topmost)
    main = ttk.Frame(window, padding=14)
    main.pack(fill=tk.BOTH, expand=True)
    footer = _UpdateFooter(main, version, tasks, close_app)
    footer.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
    text = tk.Text(main, wrap=tk.WORD, font=FONT, relief=tk.SOLID, borderwidth=1, padx=8, pady=8)
    scrollbar = ttk.Scrollbar(main, command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    text.pack(fill=tk.BOTH, expand=True)
    text.tag_configure("heading", font=FONT_BOLD, spacing1=8, spacing3=2)
    for heading, body in _HELP_SECTIONS:
        text.insert(tk.END, heading + "\n", "heading")
        text.insert(tk.END, body + "\n", ())
    text.mark_set(tk.INSERT, "1.0")
    text.configure(state=tk.DISABLED)
    show_dialog(window, parent, 560, 520)
    text.focus_set()
    return window


class _UpdateFooter(ttk.Frame):
    def __init__(self, parent, version, tasks, close_app):
        super().__init__(parent)
        self.version = version
        self.tasks = tasks
        self.close_app = close_app
        self.cancelled = None
        self.status = wrapping_label(self)
        self.action = ttk.Button(self, text="检查更新", width=0, command=self._check)
        self.secondary = ttk.Button(self, text="主页", width=0, command=self._cancel_or_open_home)
        self.action.pack(side=tk.RIGHT)
        self.secondary.pack(side=tk.RIGHT, padx=(0, 4))
        self.status.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event):
        if self.cancelled is not None:
            self.cancelled.set()

    def _check(self):
        self.status.configure(text="正在检查…")
        self.action.configure(state=tk.DISABLED)
        self.tasks.submit(updates.latest_update, self.version, on_done=self._checked)

    def _checked(self, future):
        if not self.winfo_exists():
            return
        self.action.configure(state=tk.NORMAL)
        try:
            release = future.result()
        except Exception:
            self.status.configure(text="检查失败，可重试或打开项目主页。")
            return
        if release is None:
            self.status.configure(text=f"当前版本 {self.version}，暂无更新。")
            return
        tag = release["tag_name"]
        install = updates.onedir_install()
        package = updates.select_package(release) if install else None
        if package:
            self.action.configure(text="下载并重启", command=lambda: self._download(package, install))
        else:
            self.secondary.pack_forget()
            release_url = f"{updates.RELEASES_URL}/tag/{tag}"
            self.action.configure(text="打开下载页", command=lambda: self._open_url(release_url))
        self.status.configure(text=f"{tag} 暂无可校验的目录版" if install and not package else f"发现新版本 {tag}")

    def _cancel_or_open_home(self):
        if self.cancelled is not None:
            self.cancelled.set()
            self.secondary.configure(state=tk.DISABLED)
            self.status.configure(text="正在取消…")
            return
        self._open_url(updates.PROJECT_URL)

    def _open_url(self, url):
        try:
            if webbrowser.open(url):
                return
        except (OSError, webbrowser.Error):
            pass
        self.status.configure(text="无法打开浏览器，请稍后重试。")

    def _download(self, package, install):
        self.cancelled = stop = Event()
        self.secondary.configure(text="取消更新")
        self.status.configure(text="正在连接下载服务器…")
        self.winfo_toplevel().grab_set()

        progress = deque(maxlen=1)
        self.action.configure(state=tk.DISABLED)

        def show_progress():
            if progress and not stop.is_set():
                self.status.configure(text=progress.pop())

        self.tasks.submit(updates.start_update, package, install, stop, progress.append,
                          on_done=self._finish, on_poll=show_progress, daemon=False)

    def _finish(self, future):
        cancelled = self.cancelled.is_set()
        self.cancelled = None
        try:
            confirm = future.result()
            confirm(not cancelled)
        except Exception as error:
            message = f"更新失败：{error}"
        else:
            if not cancelled:
                self.close_app()
                return
        if self.winfo_exists():
            self.winfo_toplevel().grab_release()
            self.status.configure(text="已取消更新。" if cancelled else message)
            self.secondary.configure(text="主页", state=tk.NORMAL)
            self.action.configure(text="重新下载", state=tk.NORMAL)


class HistoryDialog:
    def __init__(self, parent, history_mgr, tasks, callback, topmost=False):
        self.history = []
        self._busy = True
        self._divider_offset = None
        self.history_mgr = history_mgr
        self._tasks = tasks
        self.callback = callback

        self.dialog = create_dialog(parent, "翻译历史", topmost)
        self._build_ui()
        self.dialog.update_idletasks()
        self._update_minimum_size()
        show_dialog(self.dialog, parent, WINDOW_WIDTH, 440, modal=True)
        self._tasks.submit(self.history_mgr.get_all, raise_on_error=True, on_done=self._loaded)

    def _update_minimum_size(self):
        source = self.tree.column("source")
        shrinkable = source["width"] - source["minwidth"]
        width = self.dialog.winfo_width() - shrinkable
        self.dialog.minsize(max(400, self.dialog.winfo_reqwidth(), width), 280)

    def _build_ui(self):
        main = ttk.Frame(self.dialog, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # 底部栏先锚定，窗口缩小时优先保留状态和操作按钮。
        bf = ttk.Frame(main)
        bf.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))

        self.status_label = ttk.Label(bf, text="正在读取历史…", foreground="gray")
        self.status_label.pack(anchor=tk.W, pady=(0, 4))
        self.restore_btn = ttk.Button(bf, text="回填", width=6, command=self._on_select)
        self.restore_btn.pack(side=tk.RIGHT)
        self.delete_btn = ttk.Button(bf, text="删除", width=6, command=self._delete_selected)
        self.delete_btn.pack(side=tk.RIGHT, padx=4)
        self.clear_history_btn = ttk.Button(bf, text="清空历史", command=self._clear)
        self.clear_history_btn.pack(side=tk.LEFT)

        # Treeview 样式：增高行 + 字体
        table_font = font.Font(root=self.dialog, font=FONT)
        style = ttk.Style(self.dialog)
        style.configure("History.Treeview", font=FONT, rowheight=table_font.metrics("linespace") + 6)
        style.configure("History.Treeview.Heading", font=FONT_BOLD)

        lf = ttk.Frame(main)
        lf.pack(fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(lf, columns=("source", "time"), show="headings",
                                 selectmode="browse", style="History.Treeview")
        self.tree.heading("source", text="原文", anchor=tk.W)
        self.tree.heading("time", text="时间")
        time_width = table_font.measure("00-00 00:00") + 16
        self.tree.column("source", width=80, minwidth=80)
        self.tree.column("time", width=time_width, minwidth=time_width, stretch=False, anchor=tk.CENTER)

        sb = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)

        self.tree.bind("<ButtonPress-1>", self._on_tree_press)
        self.tree.bind("<Double-Button-1>", lambda event: self._on_tree_press(event, double=True))
        self.tree.bind("<B1-Motion>", self._resize_columns)
        self.tree.bind("<ButtonRelease-1>", self._resize_columns)
        self.tree.bind("<Return>", self._on_select)
        self.tree.bind("<Delete>", self._delete_selected)
        self.tree.bind("<<TreeviewSelect>>", self._refresh_buttons)
        self._refresh_buttons()

    def _on_tree_press(self, event, *, double=False):
        region = self.tree.identify_region(event.x, event.y)
        self._divider_offset = None
        if region == "separator":
            self.tree.focus_set()
            if self.tree.identify_column(event.x) == "#1":
                self._divider_offset = self.tree.column("source", "width") - event.x
            return "break"
        if double and region == "cell":
            self._on_select()
            return "break"

    def _resize_columns(self, event):
        if self._divider_offset is None:
            return
        source, timestamp = self.tree.column("source"), self.tree.column("time")
        total = source["width"] + timestamp["width"]
        width = max(source["minwidth"], min(event.x + self._divider_offset, total - timestamp["minwidth"]))
        # 在 Tk 绘制前分配两列宽度，抵达边界后的鼠标移动无需重绘。
        if width != source["width"]:
            self.tree.column("source", width=width)
            self.tree.column("time", width=total - width)
        if event.type == tk.EventType.Motion:
            return "break"
        self._divider_offset = None  # 松开后由 Tk 恢复指针。
        self._update_minimum_size()

    def _loaded(self, future, error_message="无法读取 history.json", select=None):
        if not self.dialog.winfo_exists():
            return
        self._busy = False
        try:
            entries = future.result()
        except (OSError, ValueError):
            self.status_label.configure(text=error_message, foreground="red")
            self._refresh_buttons()
            return
        self._show_entries(entries, select)

    def _show_entries(self, entries, select=None):
        self.history = entries
        self.tree.delete(*self.tree.get_children())
        for entry in entries:
            preview = self._preview(entry["source_text"])
            timestamp = self._format_time(entry["time"])
            row = self.tree.insert("", "end", values=(preview, timestamp))
            if entry == select:
                self.tree.selection_set(row)
                self.tree.focus(row)
                self.tree.see(row)
                select = None
        limit = self.history_mgr.max_items
        status = f"共 {len(entries)}/{limit} 条" if limit else f"共 {len(entries)} 条（已暂停记录）"
        self.status_label.configure(text=status, foreground="gray")
        self._refresh_buttons()

    def _preview(self, text, limit=120):
        text = " ".join(text.split())
        if len(text) <= limit:
            return text
        return text[:limit - 3] + "..."

    def _format_time(self, value):
        try:
            return datetime.fromisoformat(value).strftime("%m-%d %H:%M")
        except ValueError:
            return value

    def _selected_row(self):
        selection = self.tree.selection()
        if not self._busy and selection:
            return selection[0]

    def _on_select(self, event=None):
        row = self._selected_row()
        if row:
            self.callback(self.history[self.tree.index(row)])
            self.dialog.destroy()

    def _delete_selected(self, event=None):
        row = self._selected_row()
        if not row:
            return
        entry = self.history[self.tree.index(row)]
        adjacent = self.tree.next(row) or self.tree.prev(row)
        select = self.history[self.tree.index(adjacent)] if adjacent else None
        self._set_busy("正在删除记录…")
        self._tasks.submit(
            self.history_mgr.delete, entry,
            on_done=lambda future: self._loaded(future, "删除失败，请检查历史文件和目录权限", select),
        )

    def _clear(self):
        if self._busy or not self.history:
            return
        self._set_busy("正在清空历史…")
        self._tasks.submit(self.history_mgr.clear, on_done=self._cleared)

    def _cleared(self, future):
        if not self.dialog.winfo_exists():
            return
        self._busy = False
        if not future.result():
            self.status_label.configure(text="清空失败，请检查数据目录写入权限", foreground="red")
            self._refresh_buttons()
            return
        self._show_entries([])

    def _set_busy(self, message):
        self._busy = True
        self.status_label.configure(text=message, foreground="gray")
        self._refresh_buttons()

    def _refresh_buttons(self, event=None):
        has_history = not self._busy and bool(self.history)
        has_selection = not self._busy and bool(self.tree.selection())
        self.clear_history_btn.configure(state=tk.NORMAL if has_history else tk.DISABLED)
        for button in (self.restore_btn, self.delete_btn):
            button.configure(state=tk.NORMAL if has_selection else tk.DISABLED)
