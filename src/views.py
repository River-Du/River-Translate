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
from functools import partial
from threading import Event
from tkinter import font, ttk

from src import updates
from src.widgets import (
    DIALOG_PADDING, ERROR_COLOR, FONT, FONT_BOLD, StatusLabel, add_footer_button, add_scrollable_field,
    create_dialog, show_dialog,
)


def _help_sections(app_name, version, author, release_date):
    """每节可使用自动编号的条目，也可使用保留换行的正文。"""
    return {
        "翻译功能": (
            "输入或粘贴原文，按 Enter 或点「翻译」。点「复制」可复制整段译文。",
            "在原文框按 Shift+Enter 或 Ctrl+Enter 换行。原文被替换后，可按 Ctrl+Z 找回上一段。",
            "翻译时点「终止」或按 Esc 可停止等待。空闲时按 Esc 会清空原文和译文。",
            "把主窗口调到合适的大小后，在「设置 → 通用」点「保存当前大小」，下次启动就会沿用。点「恢复默认大小」可立即还原。",
        ),
        "语言与引擎": (
            "「⇄」左侧选原文语言，不确定时选「自动检测」。右侧选想译成的语言。",
            "右侧选「自动中英」后，中文为主的原文译成英语，其余译成中文。",
            "点「⇄」交换语言，已有译文会移入原文框。",
            "在顶部切换引擎。谷歌免费接口无需密钥。其他服务请点右上角齿轮配置并保存。",
            "在设置的「AI 1」或「AI 2」页，可用「翻译要求」指定领域、风格或其他要求，例如「机械工程手册，用短句，保留型号和单位」。",
        ),
        "自动翻译": (
            "勾选「自动翻译」，停止输入后就会开始翻译。默认等待 1 秒，可在「设置 → 通用」调整。",
            "在 Windows 上勾选「复制即译」，在任意窗口选中文字，从右键菜单选「复制」或按 Ctrl+C，文字就会自动填入原文框并翻译。推荐试用！",
            "勾选「译后复制」，翻译成功后译文会自动放入剪贴板。若同时开启「复制即译」，翻译期间新复制的原文会优先保留并翻译。",
        ),
        "历史记录": (
            "点「历史」，双击记录就能找回当时的原文和译文。也可选中记录后点「回填」或按 Enter。",
            "右键点击记录可复制完整的原文或译文。主窗口会保留当前内容，这次复制也不会触发「复制即译」。",
            "要删除单条记录，选中后点「删除」或按 Delete。点「清空历史」会删除全部记录。",
            "想暂停记录时，在「设置 → 通用」把「历史记录上限」设为 0，以前的翻译仍可查看。",
        ),
        "注意事项": (
            "部分网络访问谷歌翻译可能需要代理。连接超时时，请检查网络和代理设置。恢复连接后，在原文框按 Enter 即可重试。",
            "使用在线引擎时，原文会发送给所选服务。复制密码或密钥前，请先关闭「复制即译」。",
            "原文框右上角显示当前字数。达到上限的 85% 时显示橙色，达到上限时显示红色。超出上限后请分段翻译。用 AI 翻译长文后，可对照原文末段检查是否译完。",
        ),
        "关于软件": (
            f"软件名称：{app_name}\n"
            f"作者：{author}\n"
            f"版本号：{version}\n"
            f"发布日期：{release_date}\n"
            "---\n"
            "点下方「主页」，在 GitHub 查看更详细的使用说明。"
        ),
    }


def open_help(parent, app_name, version, tasks, close_app, *, author, release_date, topmost=False):
    window = create_dialog(parent, f"帮助 · {app_name} {version}", topmost)
    main = ttk.Frame(window, padding=DIALOG_PADDING)
    main.pack(fill=tk.BOTH, expand=True)
    footer = _UpdateFooter(main, version, tasks, close_app)
    footer.grid(row=1, column=0, sticky=tk.EW, pady=(8, 0))
    text = add_scrollable_field(main, 0, tk.Text, width=1, height=5, wrap=tk.CHAR, font=FONT,
                                borderwidth=0, highlightthickness=0, padx="5p", pady="4p")
    text.tag_configure("heading", font=FONT_BOLD, spacing1="4p", spacing3="2p")
    indent = font.Font(root=window, name=FONT, exists=True).measure("9.  ")
    text.tag_configure("item", tabs=(indent,), lmargin2=indent, spacing3="2p")
    for heading, body in _help_sections(app_name, version, author, release_date).items():
        text.insert(tk.END, heading + "\n", "heading")
        if isinstance(body, str):
            text.insert(tk.END, body + "\n", ())
        else:
            for number, item in enumerate(body, 1):
                text.insert(tk.END, f"{number}.\t{item}\n", "item")
    text.mark_set(tk.INSERT, "1.0")
    text.configure(state=tk.DISABLED)
    show_dialog(window, parent, 520)
    text.focus_set()
    return window


class _UpdateFooter(ttk.Frame):
    def __init__(self, parent, version, tasks, close_app):
        super().__init__(parent)
        self.version = version
        self.tasks = tasks
        self.close_app = close_app
        self.cancelled = None
        self.columnconfigure(0, weight=1)
        self.status = StatusLabel(self)
        self.status.grid(row=0, column=0, sticky=tk.EW, padx=(0, 4))
        self.secondary = add_footer_button(self, 1, "主页", self._cancel_or_open_home)
        self.action = add_footer_button(self, 2, "检查更新", self._check, min_chars=10)
        self.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event):
        if self.cancelled is not None:
            self.cancelled.set()

    def _check(self):
        self.status.set("正在检查…")
        self.action.configure(state=tk.DISABLED)
        self.tasks.submit(updates.latest_update, self.version, on_done=self._checked)

    def _checked(self, future):
        if not self.winfo_exists():
            return
        self.action.configure(state=tk.NORMAL)
        try:
            release = future.result()
        except Exception:
            self.status.set("检查失败，可重试或打开项目主页。", ERROR_COLOR)
            return
        if release is None:
            self.status.set(f"当前版本 {self.version}，暂无更新。")
            return
        tag = release["tag_name"]
        install = updates.onedir_install()
        package = updates.select_package(release) if install else None
        if package:
            self.action.configure(text="下载并重启", command=lambda: self._download(package, install))
        else:
            release_url = f"{updates.RELEASES_URL}/tag/{tag}"
            self.action.configure(text="打开下载页", command=lambda: self._open_url(release_url))
        self.status.set(f"{tag} 暂无可校验的目录版" if install and not package else f"发现新版本 {tag}")

    def _cancel_or_open_home(self):
        if self.cancelled is not None:
            self.cancelled.set()
            self.secondary.configure(state=tk.DISABLED)
            self.status.set("正在取消…")
            return
        self._open_url(updates.PROJECT_URL)

    def _open_url(self, url):
        try:
            if webbrowser.open(url):
                return
        except (OSError, webbrowser.Error):
            pass
        self.status.set("无法打开浏览器，请稍后重试。", ERROR_COLOR)

    def _download(self, package, install):
        self.cancelled = stop = Event()
        self.secondary.configure(text="取消更新")
        self.status.set("正在连接下载服务器…")
        self.winfo_toplevel().grab_set()

        progress = deque(maxlen=1)
        self.action.configure(state=tk.DISABLED)

        def show_progress():
            if progress and not stop.is_set():
                self.status.set(progress.pop())

        self.tasks.submit(updates.start_update, package, install, stop, progress.append,
                          on_done=self._finish, on_poll=show_progress, daemon=False)

    def _finish(self, future):
        cancelled = self.cancelled.is_set()
        self.cancelled = None
        retry = {"text": "重新下载"}
        try:
            confirm = future.result()
            confirm(not cancelled)
        except Exception as error:
            message = f"更新失败：{error}"
            if not cancelled and isinstance(error, updates.PackageMismatch):
                retry = {"text": "检查更新", "command": self._check}
        else:
            if not cancelled:
                self.close_app()
                return
        if self.winfo_exists():
            self.winfo_toplevel().grab_release()
            if cancelled:
                self.status.set("已取消更新。")
            else:
                self.status.set(message, ERROR_COLOR)
            self.secondary.configure(text="主页", state=tk.NORMAL)
            self.action.configure(state=tk.NORMAL, **retry)


class HistoryDialog:
    COPY_FIELDS = {"复制原文": "source_text", "复制译文": "target_text"}

    def __init__(self, parent, history_mgr, tasks, callback, *, copy_text, topmost=False):
        self.history = []
        self._busy = True
        self.history_mgr = history_mgr
        self._tasks = tasks
        self.callback = callback
        self._copy_text = copy_text

        self.dialog = create_dialog(parent, "翻译历史", topmost)
        self._build_ui()
        show_dialog(self.dialog, parent, 440, modal=True)
        self._tasks.submit(self.history_mgr.get_all, raise_on_error=True, on_done=self._loaded)

    def _build_ui(self):
        main = ttk.Frame(self.dialog, padding=DIALOG_PADDING)
        main.pack(fill=tk.BOTH, expand=True)

        footer = ttk.Frame(main)
        footer.grid(row=1, column=0, sticky=tk.EW, pady=(8, 0))
        footer.columnconfigure(0, weight=1)

        self.status_label = StatusLabel(footer)
        self.status_label.set("正在读取历史…")
        self.status_label.grid(row=0, column=0, sticky=tk.EW, padx=(0, 4))
        self.clear_history_btn = add_footer_button(footer, 1, "清空历史", self._clear)
        self.delete_btn = add_footer_button(footer, 2, "删除", self._delete_selected)
        self.restore_btn = add_footer_button(footer, 3, "回填", self._on_select)

        table_font = font.Font(root=self.dialog, name=FONT, exists=True)
        style = ttk.Style(self.dialog)
        # 表格与滚动条共用外框，表格自身只绘制内容区和表头。
        style.layout("History.Treeview", [("Treeview.treearea", {})])
        style.configure("History.Treeview", font=FONT, rowheight=table_font.metrics("linespace") + 6)
        style.configure("History.Treeview.Heading", font=FONT_BOLD)

        self.tree = add_scrollable_field(main, 0, ttk.Treeview, columns=("source", "time"), show="headings",
                                         height=4, selectmode="browse", style="History.Treeview")
        self.tree.heading("source", text="原文", anchor=tk.W)
        self.tree.heading("time", text="时间", anchor=tk.W)
        time_width = table_font.measure("00-00 00:00") + max(8, self.tree.winfo_pixels("6p"))
        self.tree.column("source", minwidth=80)
        self.tree.column("time", width=time_width, minwidth=time_width, stretch=False, anchor=tk.W)

        self.menu = tk.Menu(self.tree, tearoff=False)
        for label, field in self.COPY_FIELDS.items():
            self.menu.add_command(label=label, command=partial(self._copy_selected, field))
        self.menu.add_separator()
        self.menu.add_command(label="删除", command=self._delete_selected)
        self.menu.add_command(label="回填", command=self._on_select)
        self.tree.bind("<<ContextMenu>>", self._show_menu)
        self.dialog.bind("<ButtonPress-1>", self._allow_time_resize)
        self.tree.bind("<ButtonRelease-1>", lambda _: self.tree.column("time", stretch=False))
        self.tree.bind("<Double-Button-1>", self._on_double_click)
        self.tree.bind("<Return>", self._on_select)
        self.tree.bind("<Delete>", self._delete_selected)
        self.tree.bind("<<TreeviewSelect>>", self._refresh_buttons)
        self._refresh_buttons()

    def _allow_time_resize(self, event):
        if event.widget is self.tree and self.tree.identify_region(event.x, event.y) == "separator":
            self.tree.column("time", stretch=True)

    def _row_at(self, event):
        if not self._busy and self.tree.identify_region(event.x, event.y) == "cell":
            return self.tree.identify_row(event.y)

    def _show_menu(self, event):
        row = self._row_at(event)
        if not row:
            return
        self.tree.focus_set()
        self.tree.focus(row)
        self.tree.selection_set(row)
        entry = self.history[self.tree.index(row)]
        for label, field in self.COPY_FIELDS.items():
            self.menu.entryconfigure(label, state=tk.NORMAL if entry[field].strip() else tk.DISABLED)
        self.menu.tk_popup(event.x_root, event.y_root)

    def _copy_selected(self, field):
        row = self._selected_row()
        if not row:
            return
        if self._copy_text(self.history[self.tree.index(row)][field]):
            self._show_count(" · 已复制")
        else:
            self.status_label.set("复制失败，请重试。", ERROR_COLOR)

    def _on_double_click(self, event):
        row = self._row_at(event)
        if not row:
            return
        if row in self.tree.selection():
            return self._on_select()
        # 两次点击落在相邻行时，只选中第二行。
        self.tree.focus(row)
        self.tree.selection_set(row)
        return "break"

    def _loaded(self, future, error_message="无法读取 history.json", select=None):
        if not self.dialog.winfo_exists():
            return
        self._busy = False
        try:
            entries = future.result()
        except (OSError, ValueError):
            self.status_label.set(error_message, ERROR_COLOR)
            self._refresh_buttons()
            return
        self._show_entries(entries, select)

    def _show_entries(self, entries, select=None):
        self.history = entries
        self.tree.delete(*self.tree.get_children())
        for entry in entries:
            preview = self._preview(entry["source_text"]) or "—"
            timestamp = self._format_time(entry["time"])
            row = self.tree.insert("", "end", values=(preview, timestamp))
            if entry == select:
                self.tree.selection_set(row)
                self.tree.focus(row)
                self.tree.see(row)
                select = None
        self._show_count()
        self._refresh_buttons()

    def _show_count(self, suffix=""):
        count, limit = len(self.history), self.history_mgr.max_items
        status = f"共 {count}/{limit} 条" if limit else f"共 {count} 条（已暂停记录）"
        self.status_label.set(status + suffix)

    @staticmethod
    def _preview(text):
        limit = 120
        end = limit + 1
        while True:
            preview = " ".join(text[:end].split())
            if len(preview) > limit:
                return preview[:limit - 3] + "..."
            if end >= len(text):
                return preview
            end *= 2  # 缩进和连续空白会折叠，摘要尚未填满时再多读一段。

    @staticmethod
    def _format_time(value):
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
        return "break"  # 回填已处理按键，阻止 Treeview 再访问已关闭的控件。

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
            self.status_label.set("清空失败，请检查数据目录写入权限", ERROR_COLOR)
            self._refresh_buttons()
            return
        self._show_entries([])

    def _set_busy(self, message):
        self._busy = True
        self.status_label.set(message)
        self._refresh_buttons()

    def _refresh_buttons(self, event=None):
        has_history = not self._busy and bool(self.history)
        has_selection = not self._busy and bool(self.tree.selection())
        self.clear_history_btn.configure(state=tk.NORMAL if has_history else tk.DISABLED)
        for button in (self.restore_btn, self.delete_btn):
            button.configure(state=tk.NORMAL if has_selection else tk.DISABLED)
