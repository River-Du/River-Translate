# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""管理设置窗口的表单草稿、连接测试和保存反馈。

切换页签时保留输入。连接测试使用当前页的参数，保存时校验全部页签并提交一份快照。
写盘成功后通知主窗口应用该快照，保存期间继续编辑的内容留在表单中。
"""

import copy
import tkinter as tk
from functools import partial
from tkinter import ttk

from src.config import (
    AI_ENGINE_CODES,
    BUILTIN_ENGINE_NAMES,
    CONFIG_INT_FIELDS,
    DEFAULT_CONFIG,
    ENGINE_API_MODES,
    USER_DATA_DIR,
    coerce_engine_api_mode,
    parse_config_int,
)
from src.desktop import open_directory
from src.translator import create_translator
from src.widgets import FONT, WINDOW_WIDTH, create_dialog, show_dialog, wrapping_label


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

    def __init__(self, parent, config, tasks, save_fields, callback, initial_tab=None, topmost=False):
        self.config = {key: copy.deepcopy(config[key]) for key in (*CONFIG_INT_FIELDS, "engines")}
        self._tasks = tasks
        self._save_fields = save_fields
        self.callback = callback
        self.general_entries = {}
        self.entries = {}
        self.api_types = {}
        self.max_entries = {}
        self._saving = False
        self._edited_during_save = False
        self._tested_client = None

        self.dialog = create_dialog(parent, "设置", topmost)
        self.dialog.protocol("WM_DELETE_WINDOW", self._close)
        self.active_tab = tk.StringVar(
            self.dialog,
            value=initial_tab if initial_tab in self.TABS else config["current_engine"],
        )

        self._build_ui()
        show_dialog(self.dialog, parent, WINDOW_WIDTH, 500, modal=True)

    def _close(self):
        if not self._saving:
            self._tested_client = None
            self.dialog.destroy()

    # ---------- UI ----------

    def _build_ui(self):
        main = ttk.Frame(self.dialog, padding=12)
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

        self.settings_status = wrapping_label(footer, foreground="gray")
        self.settings_status.pack(fill=tk.X, pady=(12, 4))
        self.settings_status.bind("<Configure>", self._fit_content, add="+")

        bottom = ttk.Frame(footer)
        bottom.pack(fill=tk.X)

        self.test_btn = ttk.Button(bottom, text="测试连接", command=self._test_connection)
        self.test_btn.pack(side=tk.LEFT)

        self.save_btn = ttk.Button(bottom, text="保存", command=self._save)
        self.save_btn.pack(side=tk.RIGHT, padx=2)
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
            self.api_types[code] = tk.StringVar(self.dialog, value=mode)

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
        self._tested_client = None
        for frame in self.tab_frames.values():
            frame.pack_forget()
        self.tab_frames[self.active_tab.get()].pack(fill=tk.BOTH, expand=True)
        if not self._saving:
            self.settings_status.configure(text="")
        state = tk.DISABLED if self._saving or self.active_tab.get() == "general" else tk.NORMAL
        self.test_btn.configure(state=state)
        self.dialog.update_idletasks()
        self._fit_content()

    def _fit_content(self, event=None):
        self.dialog.minsize(self.dialog.winfo_reqwidth(), self.dialog.winfo_reqheight())

    # ---------- 读取/写入 ----------

    def _open_config_folder(self):
        try:
            USER_DATA_DIR.mkdir(exist_ok=True)
            open_directory(USER_DATA_DIR)
        except OSError as error:
            self._on_field_edit()
            self.settings_status.configure(text=f"无法打开配置目录: {error}", foreground="red")

    def _collect_values(self):
        """校验所有页签，保留尚未显示的配置。"""
        for field, (label, _) in self.GENERAL_FIELDS.items():
            value = self._read_config_int(self.general_entries[field], field, label)
            if value is None:
                return False
            self.config[field] = value
        return all(self._collect_engine_values(code) for code in self.config["engines"])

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
        if self._saving or not self._collect_values() or not self._validate_engine_names():
            return
        self._saving = True
        self._edited_during_save = False
        self._tested_client = None
        self.test_btn.state(["disabled"])
        self.save_btn.state(["disabled"])
        self.settings_status.configure(text="正在保存配置…", foreground="gray")
        fields = copy.deepcopy(self.config)
        self._save_fields(fields, on_done=partial(self._on_saved, fields))

    def _on_saved(self, fields, future):
        self._saving = False
        self.save_btn.state(["!disabled"])
        if self.active_tab.get() != "general":
            self.test_btn.state(["!disabled"])
        if not future.result():
            self.settings_status.configure(
                text="配置保存失败，请检查 config.json 格式及 user_data 目录读写权限。",
                foreground="red",
            )
            return
        self.callback(fields)
        if self._edited_during_save:
            self.settings_status.configure(text="已保存，当前还有未保存的修改", foreground="gray")
        else:
            for (code, field), entry in self.entries.items():
                saved = fields["engines"][code][field]
                if entry.get() != saved:
                    entry.delete(0, tk.END)
                    entry.insert(0, saved)
            self.settings_status.configure(text="保存成功", foreground="green")

    def _validate_engine_names(self):
        used = set(BUILTIN_ENGINE_NAMES.values())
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
        if self._tested_client is not None:
            if code != self.active_tab.get() or self.api_types[code].get() == self._tested_client.current_api:
                return
        self._on_field_edit()

    def _on_field_edit(self):
        if self._saving:
            self._edited_during_save = True
        else:
            self.settings_status.configure(text="")
            if self._tested_client is not None:
                self._tested_client = None
                self.test_btn.configure(state=tk.NORMAL)
        return True  # ttk.Entry 的编辑校验需要返回 True 才会接受输入。

    def _test_connection(self):
        code = self.active_tab.get()
        if self._saving or code == "general":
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
        self._tested_client = client = create_translator(code, self.config)
        self.settings_status.configure(text="测试中...", foreground="gray")
        self.test_btn.configure(state=tk.DISABLED)
        self._tasks.submit(client.translate, "hello", "auto", "zh", on_done=partial(self._show_test_result, client))

    def _show_test_result(self, client, future):
        if client is not self._tested_client or not self.dialog.winfo_exists():
            return
        try:
            message = future.result()
        except Exception as error:
            message = str(error)
            label, color, limit = "连接失败", "red", 100
        else:
            label, color, limit = "连接成功", "green", 30
        message = " ".join(message.split())
        if len(message) > limit:
            message = message[:limit] + "…"
        self.settings_status.configure(text=f"{label}: {message}", foreground=color)
        self.test_btn.configure(state=tk.NORMAL)
