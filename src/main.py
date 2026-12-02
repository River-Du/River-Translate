# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""创建 Tk 主窗口，协调原文输入、翻译请求和译文操作。

TranslatorApp 将按钮、输入停顿和新复制的文本接入同一翻译流程，跟踪当前请求和待译原文。
请求完成后由主窗口核对原文，决定是否显示译文、复制结果和写入历史。
"""

import sys
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from tkinter import ttk

# 直接运行 src/main.py 时，包的父目录才需要加入搜索路径。
if __name__ == "__main__" and not __package__ and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import LANGUAGES, MAX_SOURCE_CHARS, ConfigManager, HistoryManager, engine_names
from src.desktop import ClipboardMonitor, configure_windows_process
from src.settings import SettingsDialog
from src.tasks import WindowTasks
from src.translator import AuthError, TranslationRequest
from src.updates import confirm_update_startup
from src.views import HistoryDialog, open_help
from src.widgets import (
    ERROR_COLOR, FONT_BOLD, ChoiceBox, TextPanes,
    apply_window_icon, replace_text, set_window_size, setup_style, style_toolbar,
)

APP_DISPLAY_NAME = "River Translate"
APP_VERSION = "V1.7.0"
APP_AUTHOR = "River Du"
APP_RELEASE_DATE = "2026-12-02"
TARGET_LANGUAGE_DISPLAY = {**LANGUAGES, "auto": "自动中英"}
TRANSLATE_BUTTON_OPTIONS = {"text": "翻译", "bg": "#0078D4", "activebackground": "#106EBE"}
STOP_BUTTON_OPTIONS = {"text": "终止", "bg": "#D83B01", "activebackground": "#A4262C"}


@dataclass(frozen=True)
class _PendingTranslation:
    text: str
    automatic: bool
    manual_copies: int


class TranslatorApp:
    def __init__(self):
        configure_windows_process()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(f"{APP_DISPLAY_NAME}  {APP_VERSION}")
        apply_window_icon(self.root)

        # 配置 & 历史
        self.config_mgr = ConfigManager()
        self.config = self.config_mgr.load()
        set_window_size(self.root, self.config["window_width"], self.config["window_height"])
        self._network = WindowTasks(self.root)
        self._config_tasks = WindowTasks(self.root, ordered=True)
        self.history_mgr = HistoryManager(max_items=self.config["history_max_items"])
        self._history_tasks = WindowTasks(self.root, ordered=True)
        self._history_save = None
        self._clipboard = ClipboardMonitor(self.root, self._translate_clipboard_text)

        # 用刚加载的快照在后台补齐配置文件。
        self._save_config_fields({})

        # 运行时状态
        self._closed = False
        self._active_request = None
        self._manual_copies = 0
        self._auto_translate_job = None
        self._settings_window = None
        self.help_window = None
        self._pending = None
        self._accepted_source = ""
        self._translated_source = None
        self._result_text = ""

        # 建 UI
        setup_style(self.root)
        self._setup_ui()
        self._apply_topmost(save=False)
        self._update_char_count()
        self.editor.update_minimum_size()
        self.root.bind("<Escape>", self._on_global_clear)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.deiconify()
        self.input_text.focus_set()
        self._update_clipboard_polling()
        confirm_update_startup()

    # ========== UI 搭建 ==========

    def _setup_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # ---- 底部栏（先锚定到最底部，防止窗口缩小时被吞） ----
        bottom = ttk.Frame(main)
        bottom.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
        bottom.columnconfigure(0, weight=1)

        self.translate_btn = tk.Button(
            bottom, command=self._on_translate_button, font=FONT_BOLD, fg="white", activeforeground="white",
            relief=tk.FLAT, borderwidth=0, padx="5p", pady=1, **TRANSLATE_BUTTON_OPTIONS,
        )
        self.translate_btn.grid(row=0, column=0, sticky=tk.W)

        self.auto_translate_var = tk.BooleanVar(self.root, value=self.config["auto_translate"])
        self.clipboard_translate_var = tk.BooleanVar(
            self.root, value=self.config["clipboard_translate"]
        )
        self.auto_copy_var = tk.BooleanVar(self.root, value=self.config["auto_copy"])
        options = (
            ttk.Checkbutton(bottom, text="自动翻译", variable=self.auto_translate_var,
                            command=self._on_auto_translate_toggle),
            ttk.Checkbutton(bottom, text="复制即译", variable=self.clipboard_translate_var,
                            state=tk.NORMAL if self._clipboard.supported else tk.DISABLED,
                            command=self._on_clipboard_translate_toggle),
            ttk.Checkbutton(bottom, text="译后复制", variable=self.auto_copy_var, command=self._save_config),
        )
        for column, option in enumerate(options, start=1):
            option.grid(row=0, column=column, padx=("3p", 0))

        self.editor = TextPanes(main)
        self.editor.pack(fill=tk.BOTH, expand=True)
        header = self.editor.header
        header.columnconfigure(4, weight=1)
        header.rowconfigure((0, 2), uniform="choices")

        # ---- 引擎、设置和置顶 ----
        ttk.Label(header, text="引擎：").grid(row=0, column=0, sticky=tk.W)
        self.engine_combo = self._add_choice("current_engine", engine_names(self.config), row=0, column=1)

        toolbar = ttk.Frame(header)
        toolbar.grid(row=0, column=2, columnspan=3, sticky="nse")
        toolbar.rowconfigure(0, weight=1)
        pin, gear, question = style_toolbar(toolbar)
        self.topmost_var = tk.BooleanVar(self.root, value=self.config["always_on_top"])
        self.topmost_btn = ttk.Checkbutton(
            toolbar, text=pin, variable=self.topmost_var, command=self._apply_topmost,
        )
        self.settings_btn = ttk.Button(toolbar, text=gear, style="Icon.TButton", command=self._open_settings)
        self.help_btn = ttk.Button(toolbar, text=question, style="Icon.TButton", command=self._open_help)
        for column, button in enumerate((self.topmost_btn, self.settings_btn, self.help_btn)):
            toolbar.columnconfigure(column, uniform="tools")
            button.grid(row=0, column=column, sticky="nsew", padx=("1p", 0))

        ttk.Separator(header).grid(row=1, column=0, columnspan=5, sticky=tk.EW, pady=6)

        # ---- 原文标题栏 ----
        ttk.Label(header, text="原文", font=FONT_BOLD).grid(row=2, column=0, sticky=tk.W)
        self.src_combo = self._add_choice("source_lang", LANGUAGES, row=2, column=1)

        self.swap_btn = ttk.Button(header, text="⇄", width=-2, command=self._do_swap)
        self.swap_btn.grid(row=2, column=2, sticky=tk.NS, padx="2p")

        self.tgt_combo = self._add_choice("target_lang", TARGET_LANGUAGE_DISPLAY, row=2, column=3)

        self.char_label = ttk.Label(header, width=5, anchor=tk.E, font="TkDefaultFont")
        self._count_gray = ttk.Style(header).lookup("TLabel", "foreground", ("disabled",))
        self.char_label.grid(row=2, column=4, sticky=tk.E, padx=("2p", 0))

        # ---- 输入框 ----
        self.input_text = self.editor.input_text
        self.input_text.bind("<<Modified>>", self._on_text_modified)
        self.input_text.bind("<KeyPress>", self._check_input)
        self.input_text.bind("<<Paste>>", partial(self._check_input, selection="CLIPBOARD"))
        self.input_text.bind("<<PasteSelection>>", partial(self._check_input, selection="PRIMARY"))
        self.input_text.bind("<Return>", self._on_input_enter)

        # ---- 输出区域头（标签 + 操作按钮） ----
        out_header = self.editor.output_header
        ttk.Label(out_header, text="译文", font=FONT_BOLD).pack(side=tk.LEFT)

        self.copy_btn = ttk.Button(out_header, text="复制", width=5, command=lambda: self._copy_text(self._result_text),
                                   state=tk.DISABLED)
        self.clear_btn = ttk.Button(out_header, text="清空", width=5, command=self._do_clear)
        self.history_btn = ttk.Button(out_header, text="历史", width=5, command=self._open_history)
        for button in (self.copy_btn, self.clear_btn, self.history_btn):
            button.pack(side=tk.RIGHT, padx=(4, 0))

        self.output_text = self.editor.output_text
        self.output_text.tag_configure("error", foreground=ERROR_COLOR)
        self.output_text.tag_configure("status", foreground="#59636D")

    # ========== 快捷键 ==========

    def _on_global_clear(self, event=None):
        if self._active_request is not None:
            self._terminate_translation()
        else:
            self._do_clear()
        return "break"

    def _on_input_enter(self, event):
        if event.state & (0x0001 | 0x0004):  # Shift 或 Ctrl 时交给 Text 原生换行和撤销。
            return self._check_input(event)
        self._do_translate()
        return "break"

    def _on_close(self):
        if self._closed:
            return
        self._closed = True
        self._update_clipboard_polling()
        self._cancel_translation()
        self._save_config()
        self._config_tasks.close()
        self._history_tasks.close()
        self._network.close()
        self.root.destroy()

    # ========== 语言/引擎切换 ==========

    def _add_choice(self, field, choices, *, row, column):
        combo = ChoiceBox(self.editor.header, choices, self.config[field])
        combo.grid(row=row, column=column, sticky=tk.NS)

        def selected(_):
            combo.selection_clear()
            if combo.code != self.config[field]:
                self._on_selection_change()

        combo.bind("<<ComboboxSelected>>", selected)
        # 列表展开时保留原生焦点，收起后可直接在原文框继续输入。
        combo.bind("<FocusIn>", lambda _: combo.instate(["focus", "!pressed"], self.input_text.focus_set))
        return combo

    def _on_selection_change(self):
        self._translated_source = None
        self._save_config()
        self._on_input_change()

    def _on_text_modified(self, event):
        if self.input_text.edit_modified():
            self._on_input_change()

    def _check_input(self, event, *, selection=None):
        field = self.input_text
        text = event.char
        if selection:
            try:
                text = field.selection_get(selection=selection)
            except tk.TclError:
                return
        elif not text.isprintable() and text not in ("\r", "\n", "\t"):
            return
        room = MAX_SOURCE_CHARS - len(text)
        if len(self._accepted_source) <= room:
            return
        if room < 0:
            return "break"
        # PRIMARY 和 X11 上的剪贴板粘贴都直接插入，不替换选区。
        if not selection or (selection == "CLIPBOARD" and field.tk.call("tk", "windowingsystem") != "x11"):
            bounds = field.tag_ranges(tk.SEL)
            if bounds and len(field.get("1.0", bounds[0])) + len(field.get(bounds[1], "end-1c")) <= room:
                return
        return "break"

    def _set_source(self, text):
        if len(text) > MAX_SOURCE_CHARS:
            return False
        replace_text(self.input_text, text)
        return True

    def _on_input_change(self, *, auto_translate=True):
        text = self.editor.source_text
        if len(text) > MAX_SOURCE_CHARS:
            # 部分原生编辑可绕过按键绑定，Tk 的一次撤销也可能包含先前的键入。
            self.input_text.edit_undo()
            if self.editor.source_text != self._accepted_source:
                self.input_text.replace("1.0", "end-1c", self._accepted_source)
            self.input_text.edit_modified(False)
            return
        self._accepted_source = text
        self.input_text.edit_modified(False)
        self._update_char_count()
        self._cancel_auto_translate()
        if self._pending is not None and self._pending.text == text:
            return
        self._pending = None
        if not text.strip():
            return
        if self._active_request is not None and text == self._active_request.text:
            return
        if auto_translate and self.auto_translate_var.get() and self._settings_window is None:
            pending = _PendingTranslation(text, True, self._manual_copies)
            self._auto_translate_job = self.root.after(
                self.config["auto_translate_delay_ms"], self._do_translate, pending
            )

    def _update_char_count(self):
        n = min(len(self._accepted_source), MAX_SOURCE_CHARS)
        limit = self._get_max_chars()
        color = self._count_gray
        if n >= limit:
            color = ERROR_COLOR
        elif n >= limit * 0.85:
            color = "#C45A00"
        self.char_label.configure(text=str(n), foreground=color)

    def _cancel_auto_translate(self):
        if self._auto_translate_job is not None:
            self.root.after_cancel(self._auto_translate_job)
            self._auto_translate_job = None

    def _cancel_translation(self):
        self._cancel_auto_translate()
        self._pending = None
        if self._active_request is not None:
            self._set_active_request(None)

    def _terminate_translation(self):
        self._cancel_translation()
        self._show_output("翻译已终止", tag="status")

    def _on_auto_translate_toggle(self):
        self._save_config()
        if self.auto_translate_var.get():
            self._on_input_change()
        else:
            self._cancel_auto_translate()
            if self._pending is not None and self._pending.automatic:
                self._pending = None

    def _on_clipboard_translate_toggle(self):
        self._save_config()
        self._update_clipboard_polling()

    def _update_clipboard_polling(self):
        enabled = not self._closed and self._settings_window is None and self.clipboard_translate_var.get()
        self._clipboard.configure(self.config["clipboard_poll_ms"] if enabled else None)

    def _translate_clipboard_text(self, text):
        if len(text) > MAX_SOURCE_CHARS:
            self._manual_copies += 1  # 正在翻译的旧请求应保留这次复制的长原文。
            return
        if not text.strip():
            return
        if text != self.editor.source_text:
            replace_text(self.input_text, text)
            self._on_input_change(auto_translate=False)
        elif text == self._translated_source:
            return
        self._do_translate()

    def _get_max_chars(self):
        return self.config["engines"][self.config["current_engine"]]["max_chars"]

    def _save_config(self):
        preferences = {
            "current_engine": self.engine_combo.code,
            "source_lang": self.src_combo.code,
            "target_lang": self.tgt_combo.code,
            "always_on_top": self.topmost_var.get(),
            "auto_translate": self.auto_translate_var.get(),
            "auto_copy": self.auto_copy_var.get(),
            "clipboard_translate": self.clipboard_translate_var.get(),
        }
        self.config.update(preferences)
        return self._save_config_fields(preferences)

    def _save_config_fields(self, fields, on_done=None, **options):
        return self._config_tasks.submit(self.config_mgr.save_fields, fields, on_done=on_done, **options)

    # ========== 置顶 ==========

    def _apply_topmost(self, *, save=True):
        pinned = self.topmost_var.get()
        self.topmost_btn.configure(style="Icon.Toolbutton" if pinned else "Icon.TButton")
        self.root.attributes("-topmost", pinned)
        if self.help_window is not None and self.help_window.winfo_exists():
            self.help_window.attributes("-topmost", pinned)
        if save:
            self._save_config()

    # ========== 核心翻译流程 ==========

    def _on_translate_button(self):
        if self._active_request is not None:
            self._terminate_translation()
        else:
            self._do_translate()

    def _do_translate(self, pending=None):
        text = self.editor.source_text
        self._pending = None
        if pending is None:
            self._cancel_auto_translate()
            pending = _PendingTranslation(text, False, self._manual_copies)
        else:
            self._auto_translate_job = None
            if pending.text != text:
                return
        if self._active_request is not None:
            if text.strip() and text != self._active_request.text:
                self._pending = pending
            return

        if not text.strip():
            self._show_output("请输入或粘贴原文", tag="status")
            self.input_text.focus_set()
            return

        max_chars = self._get_max_chars()
        if len(text) > max_chars:
            self._show_output(f"文本过长（{len(text)}/{max_chars}），请精简后重试", tag="error")
            return

        request = TranslationRequest.from_config(text, self.config)
        self._set_active_request(request)
        self._show_output("翻译中…", tag="status")
        self._network.submit(request.translate, on_done=partial(self._on_translated, request, pending.manual_copies))

    def _on_translated(self, request, manual_copies, future):
        if request is not self._active_request:
            return
        if request.text != self.editor.source_text:
            self._show_output("输入内容已更改，已忽略本次翻译结果", tag="status")
        else:
            try:
                result = future.result()
            except AuthError as error:
                self._show_output(str(error) or "请先配置 API 密钥", tag="error")
            except Exception as error:
                self._show_output(f"错误: {error}", tag="error")
            else:
                self._show_output(result, source=request.text)
                # 从发起翻译到收到译文，期间手动复制的文字优先。
                if (manual_copies == self._manual_copies and self.auto_copy_var.get()
                        and self._clipboard.pending_sequence() is None):
                    self._clipboard.copy(result)
                if self.history_mgr.max_items:
                    self._save_history(request, result)

        self._set_active_request(None)
        if self._pending is not None:
            self.root.after(0, self._run_pending_translation, self._pending)

    def _save_history(self, request, result):
        entry = {
            "source_text": request.text,
            "source_lang": request.source_language,
            "target_text": result,
            "target_lang": request.target_language,
            "engine": request.engine,
            "time": datetime.now().isoformat(timespec="seconds"),
        }
        self._history_save = self._history_tasks.submit(
            self.history_mgr.add, entry, on_done=self._on_history_saved
        )

    def _on_history_saved(self, future):
        if future is self._history_save:
            self._history_save = None
            if not future.result():
                self.editor.set_notice("历史未保存，请检查 history.json 和目录权限。")

    def _run_pending_translation(self, pending):
        if self._pending is pending:
            self._do_translate(pending)

    def _set_active_request(self, request):
        self._active_request = request
        translating = request is not None
        state = ["disabled" if translating else "!disabled"]
        for control in (self.settings_btn, self.swap_btn, self.engine_combo, self.src_combo, self.tgt_combo):
            control.state(state)
        self.translate_btn.configure(STOP_BUTTON_OPTIONS if translating else TRANSLATE_BUTTON_OPTIONS)

    def _show_output(self, text, *, source=None, tag=None):
        """显示译文或提示。记录译文对应的原文，供复制、交换和剪贴板去重使用。"""
        self._result_text = text if source is not None and text.strip() else ""
        self._translated_source = source if self._result_text else None
        self._history_save = None
        self.editor.set_notice()
        self.copy_btn.state(["!disabled" if self._result_text else "disabled"])
        self.output_text.configure(state=tk.NORMAL)
        replace_text(self.output_text, text, (tag,) if tag else ())
        self.output_text.configure(state=tk.DISABLED)

    # ========== 其他操作 ==========

    def _do_swap(self):
        if self._result_text and not self._set_source(self._result_text):
            return
        src = self.src_combo.code
        tgt = self.tgt_combo.code
        self.src_combo.select(tgt)
        self.tgt_combo.select(src)

        self._show_output("")
        self._on_selection_change()
        self.input_text.focus_set()

    def _copy_text(self, text):
        copied = self._clipboard.copy(text)
        if copied:
            self._manual_copies += 1
        return copied

    def _do_clear(self):
        self._cancel_translation()
        replace_text(self.input_text, "")
        self._show_output("")
        self._on_input_change(auto_translate=False)
        self.input_text.focus_set()

    # ========== 设置弹窗 ==========

    def _open_settings(self):
        if self._active_request is not None or self._settings_window is not None:
            return
        self._cancel_translation()
        settings = SettingsDialog(
            self.root,
            self.config,
            self._network,
            partial(self._save_config_fields, raise_on_error=True),
            self._on_settings_saved,
            topmost=self.topmost_var.get(),
        )
        self._settings_window = settings.dialog
        self._update_clipboard_polling()
        self._settings_window.bind("<Destroy>", self._on_settings_closed)

    def _on_settings_closed(self, event):
        if event.widget is self._settings_window:
            self._settings_window = None
            self._update_clipboard_polling()

    def _open_help(self):
        if self.help_window is not None and self.help_window.winfo_exists():
            self.help_window.lift()
            self.help_window.focus_lastfor().focus_set()
            return

        self.help_window = open_help(
            self.root, APP_DISPLAY_NAME, APP_VERSION, self._network, self._on_close,
            author=APP_AUTHOR, release_date=APP_RELEASE_DATE, topmost=self.topmost_var.get(),
        )

    def _on_settings_saved(self, fields):
        previous_engines = self.config["engines"]
        self.config.update(fields)
        if self.config["engines"] != previous_engines:
            engine = self.config["current_engine"]
            if self.config["engines"][engine] != previous_engines[engine]:
                self._translated_source = None
            self.engine_combo.set_choices(engine_names(self.config), engine)
            self._update_char_count()
        limit = self.config["history_max_items"]
        if limit != self.history_mgr.max_items:
            # 已排队的操作继续使用提交时的上限。
            self.history_mgr = HistoryManager(self.history_mgr.path, max_items=limit)

    # ========== 历史弹窗 ==========

    def _open_history(self):
        HistoryDialog(
            self.root,
            self.history_mgr,
            self._history_tasks,
            self._on_history_select,
            copy_text=self._copy_text,
            topmost=self.topmost_var.get(),
        )

    def _on_history_select(self, entry):
        source = entry.get("source_text", "")
        if not self._set_source(source):
            return
        self._cancel_translation()
        self.engine_combo.select(entry.get("engine"))
        self.src_combo.select(entry.get("source_lang"))
        self.tgt_combo.select(entry.get("target_lang"))
        self._show_output(entry.get("target_text", ""), source=source)

        self._save_config()
        self._on_input_change(auto_translate=False)
        self.input_text.focus_set()

    # ========== 运行 ==========

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = TranslatorApp()
    app.run()
