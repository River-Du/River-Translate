# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""Tk 窗口的字体、布局工具和设置、历史对话框。"""

import copy
import os
import tkinter as tk
import webbrowser
from datetime import datetime
from threading import Event, Thread
from tkinter import font, ttk

from src import updates
from src.config import (
    AI_ENGINE_CODES,
    APP_ICON_PATH,
    BUILTIN_ENGINE_CODES,
    CONFIG_INT_FIELDS,
    DEFAULT_CONFIG,
    ENGINE_API_MODES,
    USER_DATA_DIR,
    coerce_engine_api_mode,
    parse_config_int,
    snapshot_translation_config,
)
from src.translator import DEFAULT_ENGINE_NAMES, create_translator


FONT = ("Microsoft YaHei UI", 11)
FONT_BOLD = ("Microsoft YaHei UI", 11, "bold")
FONT_BTN = ("Microsoft YaHei UI", 13, "bold")

MAIN_WINDOW_WIDTH = 600
MAIN_WINDOW_HEIGHT = 640
SETTINGS_WINDOW_WIDTH = MAIN_WINDOW_WIDTH
SETTINGS_WINDOW_HEIGHT = 500
HISTORY_WINDOW_WIDTH = MAIN_WINDOW_WIDTH
HISTORY_WINDOW_HEIGHT = 440


def apply_window_icon(window):
    if not APP_ICON_PATH.exists():
        return
    try:
        window.iconbitmap(str(APP_ICON_PATH))
    except tk.TclError:
        pass


def _create_dialog(parent, title, topmost):
    window = tk.Toplevel(parent)
    window.withdraw()
    window.title(title)
    window.transient(parent)
    window.attributes("-topmost", topmost)
    apply_window_icon(window)
    return window


def center_on_parent(window, parent, width, height):
    window.update_idletasks()
    min_width, min_height = window.minsize()
    width, height = max(width, min_width), max(height, min_height)
    x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    window.geometry(f"{width}x{height}+{x}+{y}")


def open_help(parent, content, version, schedule, close_app, *, topmost=False):
    window = _create_dialog(parent, "帮助", topmost)
    main = ttk.Frame(window, padding=14)
    main.pack(fill=tk.BOTH, expand=True)
    footer = _UpdateFooter(main, version, schedule, close_app)
    footer.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
    text = tk.Text(main, wrap=tk.WORD, font=FONT, relief=tk.SOLID, borderwidth=1, padx=8, pady=8)
    scrollbar = ttk.Scrollbar(main, command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    text.pack(fill=tk.BOTH, expand=True)
    text.insert("1.0", content)
    text.configure(state=tk.DISABLED)
    center_on_parent(window, parent, 560, 520)
    window.deiconify()
    return window


class _UpdateFooter(ttk.Frame):
    def __init__(self, parent, version, schedule, close_app):
        super().__init__(parent)
        self.version = version
        self.schedule = schedule
        self.close_app = close_app
        self.cancelled = None
        self.status = ttk.Label(self)
        self.action = ttk.Button(self, text="检查更新", command=self._check)
        self.secondary = ttk.Button(self, text="发布页", command=self._cancel_or_open_release)
        self.action.pack(side=tk.RIGHT)
        self.status.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(1, e.width)))
        self.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event):
        if self.cancelled is not None:
            self.cancelled.set()

    def _run(self, task, done, *, daemon):
        self.action.configure(state=tk.DISABLED)

        def worker():
            try:
                result = task()
            except Exception as error:
                self.schedule(done, None, str(error))
            else:
                self.schedule(done, result)

        Thread(target=worker, daemon=daemon).start()

    def _check(self):
        self.status.configure(text="正在检查…")
        self._run(lambda: updates.latest_update(self.version), self._checked, daemon=True)

    def _checked(self, release, error=None):
        if not self.winfo_exists():
            return
        self.action.configure(state=tk.NORMAL)
        if not release:
            message = f"当前版本 {self.version}，暂无更新。" if error is None else "检查失败，请稍后重试。"
            self.status.configure(text=message)
            return
        tag = release["tag_name"]
        self.release_url = f"{updates.RELEASES_URL}/tag/{tag}"
        self.install = updates.onedir_install()
        self.package = updates.select_package(release) if self.install else None
        self.status.configure(text=f"发现新版本 {tag}")
        if self.package:
            self.action.configure(text="下载并重启", command=self._download)
            self.secondary.pack(side=tk.RIGHT, before=self.status, padx=(0, 4))
        else:
            if self.install:
                self.status.configure(text=f"{tag} 暂无可校验的目录版")
            self.action.configure(text="打开下载页", command=self._cancel_or_open_release)

    def _cancel_or_open_release(self):
        if self.cancelled is not None:
            self.cancelled.set()
            self.secondary.configure(state=tk.DISABLED)
            self.status.configure(text="正在取消…")
            return
        try:
            if webbrowser.open(self.release_url):
                return
        except (OSError, webbrowser.Error):
            pass
        self.status.configure(text="无法打开浏览器，请稍后重试。")

    def _download(self):
        self.cancelled = stop = Event()
        self.secondary.configure(text="取消更新")
        self.status.configure(text="正在连接下载服务器…")
        self.winfo_toplevel().grab_set()

        def progress(message):
            if not stop.is_set():
                self.status.configure(text=message)

        def download():
            confirm = updates.start_update(self.package, self.install, stop, lambda msg: self.schedule(progress, msg))
            if stop.is_set():
                confirm(False)
                return None
            return confirm

        self._run(download, self._finish, daemon=False)

    def _finish(self, confirm, error=None):
        cancelled = self.cancelled.is_set()
        self.cancelled = None
        if confirm is not None:
            try:
                confirm(not cancelled)
            except OSError as exc:
                error = str(exc)
            else:
                if not cancelled:
                    self.close_app()
                    return
        if self.winfo_exists():
            self.winfo_toplevel().grab_release()
            self.status.configure(text="已取消更新。" if cancelled else f"更新失败：{error}")
            self.secondary.configure(text="发布页", state=tk.NORMAL)
            self.action.configure(text="重新下载", state=tk.NORMAL)


# ============================================================
#  设置弹窗
# ============================================================
class SettingsDialog:
    TABS = ("general", *DEFAULT_CONFIG["engines"])
    GENERAL_FIELDS = {
        "request_timeout_seconds": ("请求超时时间", "s"),
        "auto_translate_delay_ms": ("自动翻译等待", "ms"),
        "clipboard_poll_ms": ("剪贴检测间隔", "ms"),
        "history_max_items": ("历史记录上限", "条"),
    }
    TAB_LABELS = {
        "general": "通用",
        "deepl": "DeepL",
        "baidu": "百度",
        "google": "谷歌",
        "ai1": "AI 1",
        "ai2": "AI 2",
    }

    def __init__(self, parent, config, save_fields, callback, initial_tab="google", topmost=False):
        self.config = {key: copy.deepcopy(config[key]) for key in (*CONFIG_INT_FIELDS, "engines")}
        self._save_fields = save_fields
        self.callback = callback
        self.general_entries = {}
        self.entries = {}
        self.api_types = {}
        self.max_entries = {}
        self._closed = False
        self._saving = False
        self._tested_config = None

        self.dialog = _create_dialog(parent, "设置", topmost)
        self.dialog.protocol("WM_DELETE_WINDOW", self._close)
        self.active_tab = tk.StringVar(
            self.dialog,
            value=initial_tab if initial_tab in self.TABS else DEFAULT_CONFIG["current_engine"],
        )

        self._build_ui()
        center_on_parent(self.dialog, parent, SETTINGS_WINDOW_WIDTH, SETTINGS_WINDOW_HEIGHT)
        self.dialog.deiconify()
        self.dialog.grab_set()

    def _close(self):
        if self._closed or self._saving:
            return
        self._closed = True
        self._tested_config = None
        try:
            self.dialog.destroy()
        except tk.TclError:
            pass

    # ---------- UI ----------

    def _build_ui(self):
        self.saving_notice = ttk.Label(self.dialog, text="正在保存配置…", anchor=tk.CENTER)
        main = self.form = ttk.Frame(self.dialog, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        # 引擎切换按钮
        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=(0, 4))

        for code in self.TABS:
            ttk.Radiobutton(btn_frame, text=self.TAB_LABELS[code],
                            variable=self.active_tab, value=code,
                            command=self._switch_tab).pack(side=tk.LEFT, padx=6)

        # 分隔：选项卡 ↔ 设置内容
        ttk.Separator(main, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(4, 5))

        footer = ttk.Frame(main)
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        self.settings_status = ttk.Label(footer, text="", foreground="gray", font=FONT)
        self.settings_status.pack(anchor=tk.W, pady=(12, 4))

        bottom = ttk.Frame(footer)
        bottom.pack(fill=tk.X)

        self.test_btn = ttk.Button(bottom, text="测试连接", command=self._test_connection)
        self.test_btn.pack(side=tk.LEFT)

        ttk.Button(bottom, text="保存", command=self._save).pack(side=tk.RIGHT, padx=2)
        ttk.Button(bottom, text="配置文件", command=self._open_config_folder).pack(side=tk.RIGHT, padx=2)

        # 内容区：提前创建所有 tab frame，用 pack_forget 隐藏
        self.content_area = ttk.Frame(main)
        self.content_area.pack(fill=tk.BOTH, expand=True)

        self.tab_frames = {code: self._make_tab_frame(code) for code in self.TABS}
        on_edit = self.dialog.register(self._on_field_edit)
        for entry in (*self.entries.values(), *self.max_entries.values(), *self.general_entries.values()):
            entry.configure(validate="key", validatecommand=on_edit)
        for code, mode in self.api_types.items():
            mode.trace_add("write", lambda *_, code=code: self._on_api_mode_change(code))
        self._switch_tab()

    def _make_tab_frame(self, code):
        f = ttk.Frame(self.content_area)

        if code == "general":
            self._make_general_tab(f)
            return f

        cfg = self.config["engines"][code]
        if code in ENGINE_API_MODES:
            mode = coerce_engine_api_mode(code, cfg.get("current_api"))
            self.api_types[code] = tk.StringVar(value=mode)

        if code == "deepl":
            self._make_radio(f, "Free API (api-free.deepl.com)", self.api_types[code], "free")
            self.entries[(code, "api_key_free")] = self._make_stacked_entry(
                f, "Free API Key:", cfg["api_key_free"], show="*"
            )
            ttk.Separator(f, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)
            self._make_radio(f, "Pro API (api.deepl.com)", self.api_types[code], "pro")
            self.entries[(code, "api_key_pro")] = self._make_stacked_entry(
                f, "Pro API Key:", cfg["api_key_pro"], show="*"
            )

        elif code == "baidu":
            self.entries[(code, "app_id")] = self._make_stacked_entry(
                f, "AppID:", cfg["app_id"]
            )
            self.entries[(code, "secret_key")] = self._make_stacked_entry(
                f, "SecretKey:", cfg["secret_key"], show="*"
            )

        elif code == "google":
            self._make_radio(f, "免费接口", self.api_types[code], "free")
            ttk.Separator(f, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)
            self._make_radio(f, "Cloud Translation API", self.api_types[code], "cloud")
            self.entries[(code, "api_key")] = self._make_stacked_entry(
                f, "API Key:", cfg["api_key"], show="*"
            )

        elif code in AI_ENGINE_CODES:
            self._make_ai_tab(f, code, cfg)

        ttk.Separator(f, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(8, 6))
        self.max_entries[code] = self._make_row(f, "最大字数:", cfg["max_chars"])

        return f

    def _make_general_tab(self, parent):
        parent.columnconfigure(1, weight=1)
        for row, (field, (label, unit)) in enumerate(self.GENERAL_FIELDS.items()):
            ttk.Label(parent, text=f"{label}:").grid(row=row, column=0, sticky=tk.W)
            entry = ttk.Entry(parent, font=FONT)
            entry.insert(0, str(self.config[field]))
            entry.grid(row=row, column=1, sticky=tk.EW, padx=6, pady=2)
            ttk.Label(parent, text=unit).grid(row=row, column=2, sticky=tk.W)
            self.general_entries[field] = entry

    def _make_ai_tab(self, parent, code, cfg):
        for field, label in (("name", "Provider:"), ("api_key", "API Key:"),
                             ("base_url", "Base URL:"), ("model", "Model:")):
            self.entries[(code, field)] = self._make_row(
                parent, label, cfg[field], show="*" if field == "api_key" else None
            )
        ttk.Separator(parent, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)
        self.entries[(code, "domain")] = self._make_row(parent, "翻译要求:", cfg["domain"])

    def _make_radio(self, parent, text, variable, value):
        ttk.Radiobutton(parent, text=text, variable=variable, value=value).pack(anchor=tk.W, pady=(4, 2))

    def _make_stacked_entry(self, parent, label, default="", show=None):
        ttk.Label(parent, text=label).pack(anchor=tk.W)
        entry = ttk.Entry(parent, font=FONT, show=show)
        entry.insert(0, str(default))
        entry.pack(fill=tk.X, pady=(2, 10))
        return entry

    def _make_row(self, parent, label, default="", show=None):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text=label, width=10).pack(side=tk.LEFT)
        entry = ttk.Entry(row, font=FONT, show=show)
        entry.insert(0, str(default))
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        return entry

    def _switch_tab(self):
        self._tested_config = None
        for frame in self.tab_frames.values():
            frame.pack_forget()
        self.tab_frames[self.active_tab.get()].pack(fill=tk.BOTH, expand=True)
        self.settings_status.configure(text="")
        state = tk.DISABLED if self.active_tab.get() == "general" else tk.NORMAL
        self.test_btn.configure(state=state)
        self.dialog.update_idletasks()
        self.dialog.minsize(self.dialog.winfo_reqwidth(), self.dialog.winfo_reqheight())

    # ---------- 读取/写入 ----------

    def _open_config_folder(self):
        try:
            USER_DATA_DIR.mkdir(exist_ok=True)
            os.startfile(USER_DATA_DIR)
        except OSError as error:
            self._on_field_edit()
            self.settings_status.configure(text=f"无法打开配置目录: {error}", foreground="red")

    def _collect_values(self):
        """将所有 tab 的当前值写入 self.config"""
        if not self._collect_general_values():
            return False

        return all(self._collect_engine_values(code) for code in self.config["engines"])

    def _collect_general_values(self):
        for field, (label, _) in self.GENERAL_FIELDS.items():
            value = self._read_config_int(self.general_entries[field], field, label)
            if value is None:
                return False
            self.config[field] = value
        self.settings_status.configure(text="", foreground="gray")
        return True

    def _collect_engine_values(self, code):
        fields = self.config["engines"][code]
        defaults = DEFAULT_CONFIG["engines"][code]
        for field in fields:
            entry = self.entries.get((code, field))
            if entry is not None:
                fields[field] = entry.get().strip() or defaults[field]

        if code in self.api_types:
            fields["current_api"] = coerce_engine_api_mode(code, self.api_types[code].get())

        max_chars = self._read_config_int(self.max_entries[code], "max_chars", "最大字数", code)
        if max_chars is None:
            return False
        fields["max_chars"] = max_chars

        return True

    def _save(self):
        if self._saving or not self._collect_values():
            return
        if not self._validate_engine_names():
            return
        self._saving = True
        self._tested_config = None
        self.form.pack_forget()
        self.saving_notice.pack(fill=tk.BOTH, expand=True)
        self.dialog.focus_set()
        self._save_fields(self.config, on_done=self._on_saved)

    def _on_saved(self, future):
        self._saving = False
        self.saving_notice.pack_forget()
        self.form.pack(fill=tk.BOTH, expand=True)
        self._switch_tab()
        if future.result():
            for (code, field), entry in self.entries.items():
                saved = self.config["engines"][code][field]
                if entry.get() != saved:
                    entry.delete(0, tk.END)
                    entry.insert(0, saved)
            self.callback(copy.deepcopy(self.config))
            self.settings_status.configure(text="保存成功", foreground="green")
            return
        self.settings_status.configure(
            text="配置保存失败，请检查 config.json 格式及 user_data 目录读写权限。",
            foreground="red",
        )

    def _validate_engine_names(self):
        used = {DEFAULT_ENGINE_NAMES[code] for code in BUILTIN_ENGINE_CODES}
        for code in AI_ENGINE_CODES:
            name = self.config["engines"][code]["name"]
            if name in used:
                entry = self.entries[(code, "name")]
                self._show_input_error(entry, f"其他引擎已使用此 Provider: {name}", code)
                return False
            used.add(name)
        return True

    def _read_config_int(self, entry, field, label, tab="general"):
        try:
            return parse_config_int(field, entry.get())
        except ValueError as error:
            return self._show_input_error(entry, f"{label}请输入{error}", tab)

    def _show_input_error(self, entry, message, tab):
        self._on_field_edit()
        if self.active_tab.get() != tab:
            self.active_tab.set(tab)
            self._switch_tab()
        self.settings_status.configure(text=message, foreground="red")
        entry.focus_set()
        entry.selection_range(0, tk.END)
        return None

    # ---------- 测试连接 ----------

    def _on_api_mode_change(self, code):
        if self._tested_config is not None:
            tested = self._tested_config["engines"].get(code)
            if tested is None or self.api_types[code].get() == tested["current_api"]:
                return
        self._on_field_edit()

    def _on_field_edit(self):
        self.settings_status.configure(text="")
        if self._tested_config is not None:
            self._tested_config = None
            self.test_btn.configure(state=tk.NORMAL)
        return True  # ttk.Entry 的编辑校验需要返回 True 才会接受输入。

    def _test_connection(self):
        code = self.active_tab.get()
        if code == "general":
            return
        timeout = self._read_config_int(
            self.general_entries["request_timeout_seconds"],
            "request_timeout_seconds",
            self.GENERAL_FIELDS["request_timeout_seconds"][0],
        )
        if timeout is None:
            return
        self.config["request_timeout_seconds"] = timeout
        if not self._collect_engine_values(code):
            return
        self._tested_config = config_snapshot = snapshot_translation_config(self.config, code)
        self.settings_status.configure(text="测试中...", foreground="gray")
        self.test_btn.configure(state=tk.DISABLED)

        def worker():
            try:
                tr = create_translator(code, config_snapshot)
                result = tr.translate("hello", "auto", "zh")
            except Exception as e:
                message, color = f"连接失败: {e}", "red"
            else:
                short = result[:30] + "..." if len(result) > 30 else result
                message, color = f"连接成功: {short}", "green"
            self._schedule_test_result(config_snapshot, message, color)

        Thread(target=worker, daemon=True).start()

    def _schedule_test_result(self, config_snapshot, message, color):
        if self._closed:
            return
        try:
            self.dialog.after(0, self._show_test_result, config_snapshot, message, color)
        except (tk.TclError, RuntimeError):
            pass

    def _show_test_result(self, config_snapshot, message, color):
        if config_snapshot is not self._tested_config or not self.dialog.winfo_exists():
            return
        self.settings_status.configure(text=message, foreground=color)
        self.test_btn.configure(state=tk.NORMAL)


# ============================================================
#  历史弹窗
# ============================================================
class HistoryDialog:
    def __init__(self, parent, history_mgr, tasks, callback, topmost=False):
        self.history = []
        self._busy = True
        self.history_mgr = history_mgr
        self._tasks = tasks
        self.callback = callback

        self.dialog = _create_dialog(parent, "翻译历史", topmost)
        self._build_ui()
        self.dialog.update_idletasks()
        required = self.dialog.winfo_reqwidth()
        self.dialog.minsize(max(400, required), 280)
        # 先给滚动条、时间列和按钮留足空间，再把初始窗口的余量分给原文。
        extra = max(0, HISTORY_WINDOW_WIDTH - required)
        self.tree.column("source", width=self.tree.column("source", "minwidth") + extra)
        center_on_parent(self.dialog, parent, HISTORY_WINDOW_WIDTH, HISTORY_WINDOW_HEIGHT)
        self.dialog.deiconify()
        self.dialog.grab_set()
        self._tasks.submit(self.history_mgr.get_all, raise_on_error=True, on_done=self._loaded)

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
        self.tree.column("time", width=time_width, minwidth=time_width, anchor=tk.CENTER)

        sb = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(fill=tk.BOTH, expand=True)

        self.tree.bind("<Double-Button-1>", self._on_double_click)
        self.tree.bind("<Return>", self._on_select)
        self.tree.bind("<Delete>", self._delete_selected)
        self.tree.bind("<<TreeviewSelect>>", self._refresh_buttons)
        self._refresh_buttons()

    def _loaded(self, future, error_message="无法读取 history.json"):
        if not self.dialog.winfo_exists():
            return
        self._busy = False
        try:
            entries = future.result()
        except (OSError, ValueError):
            self.status_label.configure(text=error_message, foreground="red")
            self._refresh_buttons()
            return
        self._show_entries(entries)

    def _show_entries(self, entries):
        self.history = entries
        self.tree.delete(*self.tree.get_children())
        for entry in entries:
            preview = self._preview(entry["source_text"])
            timestamp = self._format_time(entry["time"])
            self.tree.insert("", "end", values=(preview, timestamp))
        limit = self.history_mgr.max_items
        status = f"共 {len(entries)}/{limit} 条" if limit else f"共 {len(entries)} 条（已暂停记录）"
        self.status_label.configure(text=status, foreground="gray")
        self._refresh_buttons()

    def _on_double_click(self, event):
        if self.tree.identify_region(event.x, event.y) == "cell":
            self._on_select()
            return "break"

    def _preview(self, text, limit=120):
        text = " ".join(str(text).split())
        if len(text) <= limit:
            return text
        return text[:limit - 3] + "..."

    def _format_time(self, value):
        if not value:
            return ""
        try:
            return datetime.fromisoformat(value).strftime("%m-%d %H:%M")
        except (TypeError, ValueError):
            return str(value)

    def _selected_entry(self):
        selection = self.tree.selection()
        if not self._busy and selection:
            return self.history[self.tree.index(selection[0])]

    def _on_select(self, event=None):
        entry = self._selected_entry()
        if entry is not None:
            self.callback(entry)
            self.dialog.destroy()

    def _delete_selected(self, event=None):
        entry = self._selected_entry()
        if entry is None:
            return
        self._set_busy("正在删除记录…")
        self._tasks.submit(
            self.history_mgr.delete, entry,
            on_done=lambda future: self._loaded(future, "删除失败，请检查历史文件和目录权限"),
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
