# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""Tk 窗口的字体、布局工具和设置、历史对话框。"""

import copy
import tkinter as tk
from datetime import datetime
from threading import Thread
from tkinter import ttk

from src.config import (
    AI_ENGINE_CODES,
    APP_ICON_PATH,
    BUILTIN_ENGINE_CODES,
    CONFIG_INT_FIELDS,
    DEFAULT_CONFIG,
    DEFAULT_MAX_CHARS,
    ENGINE_API_MODES,
    coerce_engine_api_mode,
    config_int_requirement,
    parse_config_int,
)
from src.translator import ENGINE_NAMES, create_translator


FONT = ("Microsoft YaHei UI", 11)
FONT_BOLD = ("Microsoft YaHei UI", 11, "bold")
FONT_BTN = ("Microsoft YaHei UI", 13, "bold")

MAIN_WINDOW_WIDTH = 600
MAIN_WINDOW_HEIGHT = 640
MAIN_WINDOW_MIN_WIDTH = 536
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


def center_on_parent(window, parent, width, height):
    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    window.geometry(f"{width}x{height}+{x}+{y}")


# ============================================================
#  设置弹窗
# ============================================================
class SettingsDialog:
    TABS = ("general", *DEFAULT_CONFIG["engines"])
    GENERAL_FIELDS = {
        "request_timeout_seconds": ("请求超时时间", "秒"),
        "auto_translate_delay_ms": ("自动翻译等待", "毫秒"),
        "clipboard_poll_ms": ("剪贴检测间隔", "毫秒"),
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
        self.initial_tab = (
            initial_tab if initial_tab in self.TABS else DEFAULT_CONFIG["current_engine"]
        )
        self.general_entries = {}
        self.entries = {}
        self.api_types = {}
        self.max_entries = {}
        self._closed = False
        self._saving = False
        self._test_id = 0

        self.dialog = tk.Toplevel(parent)
        self.dialog.withdraw()
        apply_window_icon(self.dialog)
        self.dialog.title("设置")
        self.dialog.resizable(True, True)
        self.dialog.minsize(SETTINGS_WINDOW_WIDTH, SETTINGS_WINDOW_HEIGHT)
        self.dialog.transient(parent)
        if topmost:
            self.dialog.attributes("-topmost", True)
        self.dialog.protocol("WM_DELETE_WINDOW", self._close)

        self._build_ui()
        center_on_parent(self.dialog, parent, SETTINGS_WINDOW_WIDTH, SETTINGS_WINDOW_HEIGHT)
        self.dialog.deiconify()
        self.dialog.grab_set()

    def _close(self):
        if self._closed or self._saving:
            return
        self._closed = True
        self._test_id += 1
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

        self.active_tab = tk.StringVar(value=self.initial_tab)
        for code in self.TABS:
            ttk.Radiobutton(btn_frame, text=self.TAB_LABELS[code],
                            variable=self.active_tab, value=code,
                            command=self._switch_tab).pack(side=tk.LEFT, padx=6)

        # 分隔：选项卡 ↔ 设置内容
        ttk.Separator(main, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(4, 0))
        tk.Frame(main, height=2, bg="#555555").pack(fill=tk.X, pady=(1, 0))
        ttk.Separator(main, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(1, 5))

        footer = ttk.Frame(main)
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        self.settings_status = ttk.Label(footer, text="", foreground="gray", font=FONT)
        self.settings_status.pack(anchor=tk.W, pady=(12, 4))

        bottom = ttk.Frame(footer)
        bottom.pack(fill=tk.X)

        self.test_btn = ttk.Button(bottom, text="测试连接", command=self._test_connection)
        self.test_btn.pack(side=tk.LEFT)

        ttk.Button(bottom, text="保存", command=self._save).pack(side=tk.RIGHT, padx=2)
        ttk.Button(bottom, text="取消", command=self._close).pack(side=tk.RIGHT, padx=2)

        # 内容区：提前创建所有 tab frame，用 pack_forget 隐藏
        self.content_area = ttk.Frame(main)
        self.content_area.pack(fill=tk.BOTH, expand=True)

        self.tab_frames = {}
        for code in self.TABS:
            f = self._make_tab_frame(code)
            self.tab_frames[code] = f

        self._switch_tab()

    def _make_tab_frame(self, code):
        f = ttk.Frame(self.content_area)

        if code == "general":
            self._make_general_tab(f)
            return f

        cfg = self.config["engines"].get(code, {})
        if code in ENGINE_API_MODES:
            mode = coerce_engine_api_mode(code, cfg.get("current_api"))
            self.api_types[code] = tk.StringVar(value=mode)

        if code == "deepl":
            self._make_radio(f, "Free API (api-free.deepl.com)", self.api_types[code], "free")
            self.entries[(code, "api_key_free")] = self._make_stacked_entry(
                f, "Free API Key:", cfg.get("api_key_free", ""), show="*"
            )
            ttk.Separator(f, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)
            self._make_radio(f, "Pro API (api.deepl.com)", self.api_types[code], "pro")
            self.entries[(code, "api_key_pro")] = self._make_stacked_entry(
                f, "Pro API Key:", cfg.get("api_key_pro", ""), show="*"
            )

        elif code == "baidu":
            self.entries[(code, "app_id")] = self._make_stacked_entry(
                f, "AppID:", cfg.get("app_id", "")
            )
            self.entries[(code, "secret_key")] = self._make_stacked_entry(
                f, "SecretKey:", cfg.get("secret_key", ""), show="*"
            )

        elif code == "google":
            self._make_radio(f, "免费接口", self.api_types[code], "free")
            ttk.Separator(f, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)
            self._make_radio(f, "Cloud Translation API", self.api_types[code], "cloud")
            self.entries[(code, "api_key")] = self._make_stacked_entry(
                f, "API Key:", cfg.get("api_key", ""), show="*"
            )

        elif code in AI_ENGINE_CODES:
            self._make_ai_tab(f, code, cfg)

        self.max_entries[code] = self._add_max_chars_to_tab(f, cfg)

        return f

    def _make_general_tab(self, parent):
        parent.columnconfigure(1, weight=1)
        for row, (field, (label, unit)) in enumerate(self.GENERAL_FIELDS.items()):
            ttk.Label(parent, text=f"{label}：").grid(row=row, column=0, sticky=tk.W)
            entry = ttk.Entry(parent, font=FONT)
            entry.insert(0, str(self.config[field]))
            entry.grid(row=row, column=1, sticky=tk.EW, padx=6, pady=2)
            ttk.Label(parent, text=unit).grid(row=row, column=2, sticky=tk.W)
            self.general_entries[field] = entry

    def _make_ai_tab(self, parent, code, cfg):
        defaults = DEFAULT_CONFIG["engines"][code]
        self.entries[(code, "name")] = self._make_row(parent, "名称:", cfg.get("name", ""))
        self.entries[(code, "api_key")] = self._make_row(
            parent, "API Key:", cfg.get("api_key", ""), show="*"
        )
        self.entries[(code, "base_url")] = self._make_row(
            parent, "Base URL:", cfg.get("base_url", defaults["base_url"])
        )
        self.entries[(code, "model")] = self._make_row(
            parent, "Model:", cfg.get("model", defaults["model"])
        )
        ttk.Separator(parent, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)
        self.entries[(code, "domain")] = self._make_row(parent, "领域/风格:", cfg.get("domain", ""))

    def _make_radio(self, parent, text, variable, value):
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.X, pady=(4, 2))
        ttk.Radiobutton(frame, text=text, variable=variable, value=value).pack(anchor=tk.W)

    def _make_stacked_entry(self, parent, label, default="", show=None):
        ttk.Label(parent, text=label).pack(anchor=tk.W)
        entry = ttk.Entry(parent, font=FONT, width=52, show=show)
        entry.insert(0, str(default))
        entry.pack(fill=tk.X, pady=(2, 10))
        return entry

    def _add_max_chars_to_tab(self, f, cfg):
        ttk.Separator(f, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(8, 6))
        row = ttk.Frame(f)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="最大字数:", width=10).pack(side=tk.LEFT)
        max_entry = ttk.Entry(row, font=FONT)
        max_entry.insert(0, str(cfg.get("max_chars", DEFAULT_MAX_CHARS)))
        max_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        return max_entry

    def _make_row(self, parent, label, default="", show=None):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text=label, width=10).pack(side=tk.LEFT)
        entry = ttk.Entry(row, font=FONT, show=show)
        entry.insert(0, str(default))
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        return entry

    def _switch_tab(self):
        self._test_id += 1
        for code, frame in self.tab_frames.items():
            frame.pack_forget()
        self.tab_frames[self.active_tab.get()].pack(fill=tk.BOTH, expand=True)
        self.settings_status.configure(text="")
        state = tk.DISABLED if self.active_tab.get() == "general" else tk.NORMAL
        self.test_btn.configure(state=state)

    # ---------- 读取/写入 ----------

    def _collect_values(self):
        """将所有 tab 的当前值写入 self.config"""
        if not self._collect_general_values():
            return False

        for code in self.TABS:
            if code != "general":
                if not self._collect_engine_values(code):
                    return False
        return True

    def _collect_general_values(self):
        for field, (label, _) in self.GENERAL_FIELDS.items():
            value = self._read_config_int(self.general_entries[field], field, label)
            if value is None:
                return False
            self.config[field] = value
        self.settings_status.configure(text="", foreground="gray")
        return True

    def _collect_engine_values(self, code):
        for (entry_code, field), entry in self.entries.items():
            if entry_code == code:
                self.config["engines"][code][field] = entry.get().strip()

        if code in self.api_types:
            self.config["engines"][code]["current_api"] = coerce_engine_api_mode(
                code, self.api_types[code].get()
            )

        if code in self.max_entries:
            max_chars = self._read_config_int(self.max_entries[code], "max_chars", "最大字数", code)
            if max_chars is None:
                return False
            self.config["engines"][code]["max_chars"] = max_chars

        if code in AI_ENGINE_CODES:
            self._apply_ai_defaults(code)
        return True

    def _apply_ai_defaults(self, code):
        defaults = DEFAULT_CONFIG["engines"][code]
        self.config["engines"][code]["name"] = (
            self.config["engines"][code]["name"] or defaults["name"]
        )
        self.config["engines"][code]["base_url"] = (
            self.config["engines"][code]["base_url"] or defaults["base_url"]
        )
        self.config["engines"][code]["model"] = (
            self.config["engines"][code]["model"] or defaults["model"]
        )

    def _save(self):
        if self._saving or not self._collect_values():
            return
        if not self._validate_engine_names():
            return
        self._saving = True
        self._test_id += 1
        self.form.pack_forget()
        self.saving_notice.pack(fill=tk.BOTH, expand=True)
        self.dialog.focus_set()
        self._save_fields(self.config, on_done=self._on_saved)

    def _on_saved(self, future):
        self._saving = False
        if future.result():
            self.callback(self.config)
            self._close()
            return
        self.saving_notice.pack_forget()
        self.form.pack(fill=tk.BOTH, expand=True)
        self._switch_tab()
        self.settings_status.configure(
            text="配置保存失败，请检查 config.json 格式及 user_data 目录读写权限。",
            foreground="red",
        )

    def _validate_engine_names(self):
        used = {}
        for code in BUILTIN_ENGINE_CODES:
            used[ENGINE_NAMES[code]] = code
        for code in AI_ENGINE_CODES:
            name = self.config["engines"][code]["name"]
            if name in used:
                entry = self.entries[(code, "name")]
                self._show_input_error(entry, f"名称“{name}”已被其他引擎使用", code)
                return False
            used[name] = code
        return True

    def _read_config_int(self, entry, field, label, tab="general"):
        try:
            return parse_config_int(field, entry.get())
        except ValueError:
            requirement = config_int_requirement(field)
            return self._show_input_error(entry, f"{label}请输入{requirement}", tab)

    def _show_input_error(self, entry, message, tab):
        if self.active_tab.get() != tab:
            self.active_tab.set(tab)
            self._switch_tab()
        self.settings_status.configure(text=message, foreground="red")
        entry.focus_set()
        entry.selection_range(0, tk.END)
        return None

    # ---------- 测试连接 ----------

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
        config_snapshot = copy.deepcopy(self.config)
        self._test_id += 1
        test_id = self._test_id
        self.settings_status.configure(text="测试中...", foreground="gray")
        self.test_btn.configure(state=tk.DISABLED)

        def worker():
            try:
                tr = create_translator(code, config_snapshot)
                result = tr.translate("hello", "auto", "zh")
                self._schedule_test_result(self._on_test_ok, result, test_id)
            except Exception as e:
                self._schedule_test_result(self._on_test_fail, str(e), test_id)

        Thread(target=worker, daemon=True).start()

    def _schedule_test_result(self, callback, *args):
        if self._closed:
            return
        try:
            self.dialog.after(0, callback, *args)
        except (tk.TclError, RuntimeError):
            pass

    def _on_test_ok(self, result, test_id):
        if self._closed or test_id != self._test_id or not self.dialog.winfo_exists():
            return
        short = result[:30] + "..." if len(result) > 30 else result
        self.settings_status.configure(text=f"连接成功: {short}", foreground="green")
        self.test_btn.configure(state=tk.NORMAL)

    def _on_test_fail(self, msg, test_id):
        if self._closed or test_id != self._test_id or not self.dialog.winfo_exists():
            return
        self.settings_status.configure(text=f"连接失败: {msg}", foreground="red")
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

        self.dialog = tk.Toplevel(parent)
        self.dialog.withdraw()
        apply_window_icon(self.dialog)
        self.dialog.title("翻译历史")
        self.dialog.resizable(True, True)
        self.dialog.minsize(400, 280)
        self.dialog.transient(parent)
        if topmost:
            self.dialog.attributes("-topmost", True)

        self._build_ui()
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
        self.status_label.pack(side=tk.LEFT)

        self.restore_btn = ttk.Button(bf, text="回填", command=self._on_select)
        self.restore_btn.pack(side=tk.RIGHT)
        self.clear_history_btn = ttk.Button(bf, text="清空历史", command=self._clear)
        self.clear_history_btn.pack(side=tk.RIGHT, padx=2)

        # Treeview 样式：增高行 + 字体
        style = ttk.Style()
        style.configure("History.Treeview", font=FONT, rowheight=34)
        style.configure("History.Treeview.Heading", font=FONT_BOLD)

        # Treeview：两列——原文（自适应）+ 时间（固定居右）
        lf = ttk.Frame(main)
        lf.pack(fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(lf, columns=("source", "time"), show="headings",
                                 selectmode="browse", style="History.Treeview")
        self.tree.heading("source", text="翻译原文")
        self.tree.heading("time", text="时间")
        self.tree.column("source", minwidth=80, stretch=True)
        self.tree.column("time", width=140, minwidth=140, stretch=False, anchor="e")

        # 禁止拖动列分隔线
        self.tree.bind("<Button-1>", self._prevent_separator_resize, add="+")
        self.tree.bind("<B1-Motion>", self._prevent_separator_resize, add="+")

        sb = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        self.tree.bind("<Double-Button-1>", self._on_select)
        self.tree.bind("<Return>", self._on_select)
        self.tree.bind("<<TreeviewSelect>>", self._refresh_buttons)
        self._refresh_buttons()

    def _loaded(self, future):
        if not self.dialog.winfo_exists():
            return
        self._busy = False
        try:
            entries = future.result()
        except (OSError, ValueError):
            self.status_label.configure(text="无法读取 history.json", foreground="red")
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
        self.status_label.configure(
            text=f"共 {len(entries)}/{self.history_mgr.max_items} 条", foreground="gray"
        )
        self._refresh_buttons()

    def _prevent_separator_resize(self, event):
        if self.tree.identify_region(event.x, event.y) == "separator":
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

    def _on_select(self, event=None):
        sel = self.tree.selection()
        if self._busy or not sel:
            return
        idx = self.tree.index(sel[0])
        if 0 <= idx < len(self.history):
            self.callback(self.history[idx])
            self.dialog.destroy()

    def _clear(self):
        if self._busy or not self.history:
            return
        self._busy = True
        self.status_label.configure(text="正在清空历史…", foreground="gray")
        self._refresh_buttons()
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

    def _refresh_buttons(self, event=None):
        has_history = not self._busy and bool(self.history)
        has_selection = not self._busy and bool(self.tree.selection())
        self.clear_history_btn.configure(state=tk.NORMAL if has_history else tk.DISABLED)
        self.restore_btn.configure(state=tk.NORMAL if has_selection else tk.DISABLED)
