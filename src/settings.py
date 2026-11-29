# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""管理设置窗口的表单草稿、连接测试和保存反馈。

切换页签时保留输入。连接测试使用当前页的参数，保存时校验全部页签并提交一份快照。
写盘成功后通知主窗口应用该快照，保存期间继续编辑的内容留在表单中。
"""

import tkinter as tk
from functools import partial
from tkinter import ttk

from src.config import (
    AI_ENGINE_CODES,
    BUILTIN_ENGINE_NAMES,
    DEFAULT_CONFIG,
    USER_DATA_DIR,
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
    # 接口名称也用于测试反馈。每个接口只启用自己的密钥框。
    API_OPTIONS = {
        "google": {"free": ("谷歌免费接口", None), "cloud": ("Google Cloud", "api_key")},
        "deepl": {"free": ("DeepL Free", "api_key_free"), "pro": ("DeepL Pro", "api_key_pro")},
    }

    def __init__(self, parent, config, tasks, save_fields, callback, initial_tab=None, topmost=False):
        self._tasks = tasks
        self._save_fields = save_fields
        self.callback = callback
        self.entries = {}
        self._variables = {}
        self._changes = {}
        self._saving = False
        self._tested_client = None

        self.dialog = create_dialog(parent, "设置", topmost)
        self.dialog.protocol("WM_DELETE_WINDOW", self._close)
        self.active_tab = tk.StringVar(
            self.dialog,
            value=initial_tab if initial_tab in self.TABS else config["current_engine"],
        )

        self._build_ui(config)
        self.dialog.bind("<Control-s>", self._save)
        show_dialog(self.dialog, parent, WINDOW_WIDTH, 420, modal=True)

    def _close(self):
        if not self._saving:
            self._tested_client = None
            self.dialog.destroy()

    # ---------- UI ----------

    def _build_ui(self, config):
        main = ttk.Frame(self.dialog, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=(0, 4))

        for code in self.TABS:
            ttk.Radiobutton(btn_frame, text=self.TAB_LABELS[code],
                            variable=self.active_tab, value=code,
                            command=self._switch_tab).pack(side=tk.LEFT, padx=6)

        ttk.Separator(main, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(4, 5))

        # 先创建表单，Tab 顺序从页签经过输入框，最后到达底部按钮。
        self.content_area = ttk.Frame(main)
        self.tab_frames = {code: self._make_tab_frame(code, config) for code in self.TABS}

        footer = ttk.Frame(main)
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        self.settings_status = wrapping_label(footer, foreground="gray")
        self.settings_status.pack(fill=tk.X, pady=(12, 4))
        self.settings_status.bind("<Configure>", self._fit_content, add="+")

        bottom = ttk.Frame(footer)
        bottom.pack(fill=tk.X)

        bottom.columnconfigure(0, weight=1)
        button_width = 9
        self.test_btn = ttk.Button(bottom, text="测试连接", width=button_width, command=self._test_connection)
        self.test_btn.grid(row=0, column=0, sticky=tk.W)
        config_btn = ttk.Button(bottom, text="配置文件", width=button_width, command=self._open_data_folder)
        config_btn.grid(row=0, column=1, padx=(0, 6))
        self.save_btn = ttk.Button(bottom, text="保存", width=button_width, command=self._save)
        self.save_btn.grid(row=0, column=2)
        self.content_area.pack(fill=tk.BOTH, expand=True)

        self._saved = self._form_values()
        on_edit = self.dialog.register(self._on_field_edit)
        for (tab, field), entry in self.entries.items():
            entry.configure(validate="key", validatecommand=(on_edit, tab, field, "%P"))
        for code in self.API_OPTIONS:
            self._on_api_mode_change(code)
        self._switch_tab()

    def _make_tab_frame(self, code, config):
        form = ttk.Frame(self.content_area)
        form.columnconfigure(1, weight=1)
        if code == "general":
            for field, (label, unit) in self.GENERAL_FIELDS.items():
                self._add_entry(form, code, field, label, config[field], unit=unit)
            return form

        cfg = config["engines"][code]
        if code in self.API_OPTIONS:
            mode = self._variables[code, "current_api"] = tk.StringVar(form, value=cfg["current_api"])
            for value, (label, key_field) in self.API_OPTIONS[code].items():
                radio = ttk.Radiobutton(form, text=label, variable=mode, value=value,
                                        command=partial(self._on_api_mode_change, code))
                radio.grid(row=form.grid_size()[1], column=0, columnspan=2, sticky=tk.W, pady=(5, 2))
                if key_field:
                    self._add_entry(form, code, key_field, "API Key", cfg[key_field], secret=True)
        elif code == "baidu":
            self._add_entry(form, code, "app_id", "AppID", cfg["app_id"])
            self._add_entry(form, code, "secret_key", "SecretKey", cfg["secret_key"], secret=True)
        elif code in AI_ENGINE_CODES:
            for field, label in (("name", "Provider"), ("api_key", "API Key"), ("base_url", "Base URL"),
                                 ("model", "Model"), ("domain", "翻译要求")):
                self._add_entry(form, code, field, label, cfg[field], secret=field == "api_key")

        ttk.Separator(form).grid(row=form.grid_size()[1], columnspan=2, sticky=tk.EW, pady=(8, 6))
        self._add_entry(form, code, "max_chars", "最大字数", cfg["max_chars"])
        return form

    def _add_entry(self, form, tab, field, label, value, *, unit="", secret=False):
        row = form.grid_size()[1]
        ttk.Label(form, text=f"{label}:").grid(row=row, column=0, sticky=tk.W, padx=(0, 8))
        variable = self._variables[tab, field] = tk.StringVar(form, value=value)
        entry = ttk.Entry(form, font=FONT, textvariable=variable, show="*" if secret else "")
        self.entries[tab, field] = entry
        entry.grid(row=row, column=1, sticky=tk.EW, pady=2)
        if unit:
            ttk.Label(form, text=unit).grid(row=row, column=2, sticky=tk.W, padx=(6, 0))

    def _switch_tab(self):
        tab = self.active_tab.get()
        frame = self.tab_frames[tab]
        if frame.winfo_manager():
            return
        for previous in self.content_area.pack_slaves():
            previous.pack_forget()
        frame.pack(fill=tk.BOTH, expand=True)
        if tab == "general":
            self.test_btn.grid_remove()
        else:
            self.test_btn.grid()
        self._reset_feedback()
        self.dialog.update_idletasks()
        self._fit_content()

    def _fit_content(self, event=None):
        self.dialog.minsize(self.dialog.winfo_reqwidth(), self.dialog.winfo_reqheight())

    # ---------- 读取/写入 ----------

    def _open_data_folder(self):
        try:
            USER_DATA_DIR.mkdir(exist_ok=True)
            open_directory(USER_DATA_DIR)
        except OSError as error:
            self._reset_feedback()
            self.settings_status.configure(text=f"无法打开数据目录: {error}", foreground="red")

    def _form_values(self):
        return {key: variable.get() for key, variable in self._variables.items()}

    def _collect_values(self):
        """从所有页签读取一次保存所需的完整快照。"""
        fields = {}
        for field, (label, _) in self.GENERAL_FIELDS.items():
            value = self._read_config_int("general", field, label)
            if value is None:
                return
            fields[field] = value
        engines = {}
        for code in DEFAULT_CONFIG["engines"]:
            limit = self._read_config_int(code, "max_chars", "最大字数")
            if limit is None:
                return
            engines[code] = {**self._collect_engine_values(code), "max_chars": limit}
        if self._validate_engine_names(engines):
            return {**fields, "engines": engines}

    def _collect_engine_values(self, code):
        return {field: self._variables[code, field].get().strip() or default
                for field, default in DEFAULT_CONFIG["engines"][code].items() if field != "max_chars"}

    def _save(self, event=None):
        if self._saving:
            return
        fields = self._collect_values()
        if fields is None:
            return
        self._saving = True
        self._tested_client = None
        self.test_btn.state(["disabled"])
        self.save_btn.state(["disabled"])
        self.settings_status.configure(text="正在保存配置…", foreground="gray")
        self._save_fields(fields, on_done=partial(self._on_saved, fields, self._form_values()))

    def _on_saved(self, fields, submitted, future):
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
        # 恢复默认模型等规范化的值，同时保留写盘期间的新输入。
        for key, variable in self._variables.items():
            tab, field = key
            section = fields if tab == "general" else fields["engines"][tab]
            saved = str(section[field])
            if submitted[key] != saved and variable.get() == submitted[key]:
                variable.set(saved)
            self._saved[key] = saved
        self._changes = {key: value for key, value in self._form_values().items() if value != self._saved[key]}
        if self._changes:
            self.settings_status.configure(text="已保存，当前还有未保存的修改", foreground="gray")
        else:
            self.settings_status.configure(text="保存成功", foreground="green")

    def _validate_engine_names(self, engines):
        used = set(BUILTIN_ENGINE_NAMES.values())
        for code in AI_ENGINE_CODES:
            name = engines[code]["name"]
            if name in used:
                entry = self.entries[(code, "name")]
                self._show_input_error(entry, f"其他引擎已使用此 Provider: {name}", code)
                return False
            used.add(name)
        return True

    def _read_config_int(self, tab, field, label):
        entry = self.entries[tab, field]
        try:
            return parse_config_int(field, entry.get())
        except ValueError as error:
            self._show_input_error(entry, f"{label}请输入{error}", tab)

    def _show_input_error(self, entry, message, tab):
        self._reset_feedback()
        if self.active_tab.get() != tab:
            self.active_tab.set(tab)
            self._switch_tab()
        self.settings_status.configure(text=message, foreground="red")
        entry.focus_set()
        entry.selection_range(0, tk.END)

    # ---------- 表单反馈 ----------

    def _on_api_mode_change(self, code):
        mode = self._variables[code, "current_api"].get()
        for value, (_, field) in self.API_OPTIONS[code].items():
            if field:
                self.entries[code, field].state(["!disabled" if value == mode else "disabled"])
        self._on_field_edit(code, "current_api", mode)

    def _on_field_edit(self, tab, field, value):
        key = (tab, field)
        if value == self._changes.get(key, self._saved[key]):
            return True
        if value == self._saved[key]:
            self._changes.pop(key, None)
        else:
            self._changes[key] = value
        self._reset_feedback()
        return True  # ttk.Entry 在接受本次编辑前提供新值。

    def _reset_feedback(self):
        self._tested_client = None
        if not self._saving:
            self.test_btn.state(["disabled" if self.active_tab.get() == "general" else "!disabled"])
            self.settings_status.configure(text="设置尚未保存" if self._changes else "", foreground="gray")

    # ---------- 测试连接 ----------

    def _test_connection(self):
        code = self.active_tab.get()
        if self._saving or code == "general":
            return
        timeout_field = "request_timeout_seconds"
        timeout = self._read_config_int("general", timeout_field, self.GENERAL_FIELDS[timeout_field][0])
        if timeout is None:
            return
        fields = self._collect_engine_values(code)
        name = self.TAB_LABELS[code]
        if code in self.API_OPTIONS:
            name = self.API_OPTIONS[code][fields["current_api"]][0]
        config = {"request_timeout_seconds": timeout, "engines": {code: fields}}
        self._tested_client = client = create_translator(code, config)
        self.settings_status.configure(text=f"正在测试 {name}…", foreground="gray")
        self.test_btn.state(["disabled"])
        self._tasks.submit(client.translate, "hello", "auto", "zh",
                           on_done=partial(self._show_test_result, client, name))

    def _show_test_result(self, client, name, future):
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
        unsaved = "（设置尚未保存）" if self._changes else ""
        self.settings_status.configure(text=f"{name} {label}{unsaved}: {message}", foreground=color)
        self.test_btn.state(["!disabled"])
