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
    DEFAULT_CONFIG,
    ENGINE_API_OPTIONS,
    ProviderNameConflict,
    USER_DATA_DIR,
    check_provider_names,
    normalize_config_text,
    parse_config_int,
)
from src.desktop import open_directory
from src.translator import create_translator
from src.widgets import (
    DIALOG_PADDING, ERROR_COLOR, FONT, SUCCESS_COLOR, StatusLabel, add_footer_button,
    bind_edit_menu, create_dialog, set_window_size, show_dialog,
)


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
        "google": "谷歌",
        "baidu": "百度",
        "deepl": "DeepL",
        "ai1": "AI 1",
        "ai2": "AI 2",
    }

    def __init__(self, parent, config, tasks, save_fields, callback, *, topmost=False):
        self._tasks = tasks
        self._save_fields = save_fields
        self.callback = callback
        self.entries = {}
        self._api_key_widgets = {}
        self._variables = {}
        self._saving = False
        self._tested_client = None

        self.dialog = create_dialog(parent, "设置", topmost)
        self.dialog.protocol("WM_DELETE_WINDOW", self._close)
        self._active_tab = config["current_engine"]

        self._build_ui(config)
        self.dialog.bind("<Control-s>", self._save)
        show_dialog(self.dialog, parent, 420, modal=True)

    def _close(self):
        if not self._saving:
            self.dialog.destroy()

    # ---------- UI ----------

    def _build_ui(self, config):
        main = ttk.Frame(self.dialog, padding=DIALOG_PADDING)
        main.pack(fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(main)
        for code in self.TABS:
            self.notebook.add(self._make_tab_frame(code, config), text=self.TAB_LABELS[code])
        bind_edit_menu(*self.entries.values())
        self.notebook.select(self.TABS.index(self._active_tab))
        self.notebook.bind("<Button-1>", self._select_tab)

        bottom = ttk.Frame(main)
        bottom.pack(side=tk.BOTTOM, fill=tk.X)
        self.test_btn = add_footer_button(bottom, 0, "测试连接", self._test_connection)
        bottom.columnconfigure(1, weight=1)
        add_footer_button(bottom, 2, "配置文件", self._open_data_folder)
        self.save_btn = add_footer_button(bottom, 3, "保存", self._save)
        self.settings_status = StatusLabel(main)
        self.settings_status.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 4))
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self._draft = {key: variable.get() for key, variable in self._variables.items()}
        self._saved = self._draft.copy()
        # 所有字段共用一个写入通知，关闭窗口时 Tk 会释放注册的 Python 回调。
        on_edit = self.dialog.register(self._on_field_edit)
        for (tab, field), variable in self._variables.items():
            self.dialog.tk.call("trace", "add", "variable", variable, "write", (on_edit, tab, field))
        self._sync_tab()
        self.notebook.bind("<<NotebookTabChanged>>", self._sync_tab)

    def _make_tab_frame(self, code, config):
        form = ttk.Frame(self.notebook, padding=("5p", "4p"))
        form.columnconfigure(1, weight=1)
        if code == "general":
            for field, (label, unit) in self.GENERAL_FIELDS.items():
                self._add_entry(form, code, field, label, config[field], unit=unit)
            row = form.grid_size()[1]
            ttk.Separator(form).grid(row=row, columnspan=3, sticky=tk.EW, pady=(8, 6))
            ttk.Label(form, text="主窗口大小").grid(row=row + 1, columnspan=3, sticky=tk.W, pady=(0, 4))
            self.size_actions = ttk.Frame(form)
            self.size_actions.grid(row=row + 2, columnspan=3, sticky=tk.W)
            for label, default in (("保存当前大小", False), ("恢复默认大小", True)):
                button = ttk.Button(self.size_actions, text=label, command=partial(self._save_window_size, default))
                button.pack(side=tk.LEFT, ipadx="3p", padx=(0, 6))
            return form

        cfg = config["engines"][code]
        if code in ENGINE_API_OPTIONS:
            self._add_api_choices(form, code, cfg)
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

    def _add_api_choices(self, form, code, cfg):
        options = ttk.Frame(form)
        options.grid(row=0, columnspan=2, sticky=tk.W, pady=(2, 4))
        row = self._add_field_row(form, "API Key")
        mode = self._variables[code, "current_api"] = tk.StringVar(form, value=cfg["current_api"])
        for value, (label, key_field) in ENGINE_API_OPTIONS[code].items():
            ttk.Radiobutton(options, text=label, variable=mode, value=value).pack(side=tk.LEFT, padx=(0, "6p"))
            if key_field:
                widget = self._make_entry(form, code, key_field, cfg[key_field], secret=True)
            else:
                widget = ttk.Label(form, text="无需填写")
            widget.grid(row=row, column=1, sticky=tk.EW, pady=2)
            self._api_key_widgets[code, value] = widget
            if value != cfg["current_api"]:
                widget.grid_remove()

    @staticmethod
    def _add_field_row(form, label):
        row = form.grid_size()[1]
        form.rowconfigure(row, uniform="fields")
        ttk.Label(form, text=f"{label}:").grid(row=row, column=0, sticky=tk.E, padx=(0, 8))
        return row

    def _make_entry(self, form, tab, field, value, *, secret):
        variable = self._variables[tab, field] = tk.StringVar(form, value=value)
        entry = ttk.Entry(form, width=12, font=FONT, textvariable=variable, show="*" if secret else "")
        self.entries[tab, field] = entry
        return entry

    def _add_entry(self, form, tab, field, label, value, *, unit="", secret=False):
        row = self._add_field_row(form, label)
        entry = self._make_entry(form, tab, field, value, secret=secret)
        entry.grid(row=row, column=1, sticky=tk.EW, pady=2)
        if unit:
            ttk.Label(form, text=unit).grid(row=row, column=2, sticky=tk.W, padx=(6, 0))

    def _select_tab(self, event):
        # 鼠标只切页。Tk 默认还会进入第一个输入框并全选文字。
        tab = self.notebook.tk.call(self.notebook, "index", f"@{event.x},{event.y}")
        if tab != "" and tab != self.notebook.index("current"):
            self.notebook.select(tab)
            self.dialog.focus_set()
        return "break"

    def _sync_tab(self, event=None):
        tab = self.TABS[self.notebook.index("current")]
        # select() 的通知可能晚于校验提示，同一页无需再次重置反馈。
        if event is not None and tab == self._active_tab:
            return
        self._active_tab = tab
        if tab == "general":
            self.test_btn.grid_remove()
        else:
            self.test_btn.grid()
        self._reset_feedback()

    # ---------- 读取/写入 ----------

    def _open_data_folder(self):
        try:
            USER_DATA_DIR.mkdir(exist_ok=True)
            open_directory(USER_DATA_DIR)
        except OSError as error:
            self._reset_feedback()
            self.settings_status.set(f"无法打开数据目录: {error}", ERROR_COLOR)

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
        try:
            check_provider_names(engines)
        except ProviderNameConflict as error:
            self._show_input_error(self.entries[error.engine, "name"], str(error))
            return
        return {**fields, "engines": engines}

    def _collect_engine_values(self, code):
        return {
            field: normalize_config_text(self._draft[code, field], default)
            for field, default in DEFAULT_CONFIG["engines"][code].items() if field != "max_chars"
        }

    def _save(self, event=None):
        if self._saving:
            return
        fields = self._collect_values()
        if fields is not None:
            self._submit_save(fields, "保存成功", on_success=partial(self._accept_draft, fields, self._draft.copy()))

    def _accept_draft(self, fields, submitted):
        # 恢复默认模型等规范化的值，同时保留写盘期间的新输入。
        for key, original in submitted.items():
            tab, field = key
            section = fields if tab == "general" else fields["engines"][tab]
            saved = str(section[field])
            self._saved[key] = saved
            if original != saved and self._draft[key] == original:
                self._variables[key].set(saved)

    def _save_window_size(self, default):
        window = self.dialog.master
        if default:
            width, height = DEFAULT_CONFIG["window_width"], DEFAULT_CONFIG["window_height"]
            message = "已恢复默认窗口大小"
            on_success = partial(set_window_size, window, width, height)
        else:
            width, height = window.winfo_width(), window.winfo_height()
            message = "已保存主窗口大小"
            on_success = None
        fields = {"window_width": width, "window_height": height}
        self._submit_save(fields, f"{message}（{width} × {height}）", replace=True, on_success=on_success)

    def _set_saving(self, saving):
        self._saving = saving
        for button in (self.save_btn, self.test_btn, *self.size_actions.winfo_children()):
            button.state(["disabled" if saving else "!disabled"])

    def _submit_save(self, fields, message, *, replace=False, on_success=None):
        self._set_saving(True)
        self._tested_client = None
        self.settings_status.set("正在保存配置…")
        self._save_fields(fields, replace=replace, on_done=partial(self._on_saved, fields, message, on_success))

    def _on_saved(self, fields, message, on_success, future):
        self._set_saving(False)
        try:
            saved = future.result()
        except ProviderNameConflict as error:
            self.settings_status.set(str(error), ERROR_COLOR)
            return
        except (OSError, ValueError):
            saved = False
        if not saved:
            self.settings_status.set("配置保存失败，请检查 config.json 格式及 user_data 目录读写权限。", ERROR_COLOR)
            return
        self.callback(fields)
        if on_success is not None:
            on_success()
        if self._draft != self._saved:
            self.settings_status.set(f"{message}，还有未保存的修改")
        else:
            self.settings_status.set(message, SUCCESS_COLOR)

    def _read_config_int(self, tab, field, label):
        try:
            return parse_config_int(field, self._draft[tab, field])
        except ValueError as error:
            self._show_input_error(self.entries[tab, field], f"{label}请输入{error}")

    def _show_input_error(self, entry, message):
        self.notebook.select(entry.master)
        self._sync_tab()
        self.settings_status.set(message, ERROR_COLOR)
        entry.focus_set()
        entry.selection_range(0, tk.END)

    # ---------- 表单反馈 ----------

    def _on_field_edit(self, tab, field, *_):
        key = (tab, field)
        value = self._variables[key].get()
        previous = self._draft[key]
        if value != previous:
            self._draft[key] = value
            if field == "current_api":
                self._api_key_widgets[tab, previous].grid_remove()
                self._api_key_widgets[tab, value].grid()
                self.dialog.focus_set()
            self._reset_feedback()

    def _reset_feedback(self):
        self._tested_client = None
        if not self._saving:
            self.test_btn.state(["!disabled"])
            self.settings_status.set("设置尚未保存" if self._draft != self._saved else "")

    # ---------- 测试连接 ----------

    def _test_connection(self):
        code = self._active_tab
        if self._saving or code == "general":
            return
        timeout_field = "request_timeout_seconds"
        timeout = self._read_config_int("general", timeout_field, self.GENERAL_FIELDS[timeout_field][0])
        if timeout is None:
            return
        fields = self._collect_engine_values(code)
        name = fields.get("name", self.TAB_LABELS[code])
        if code in ENGINE_API_OPTIONS:
            name = ENGINE_API_OPTIONS[code][fields["current_api"]][0]
        config = {"request_timeout_seconds": timeout, "engines": {code: fields}}
        self._tested_client = client = create_translator(code, config)
        self.settings_status.set(f"正在测试 {name}…")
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
            label, color = "连接失败", ERROR_COLOR
        else:
            label, color = "连接成功", SUCCESS_COLOR
        unsaved = "（设置尚未保存）" if self._draft != self._saved else ""
        self.settings_status.set(f"{name} {label}{unsaved}: {message}", color)
        self.test_btn.state(["!disabled"])
