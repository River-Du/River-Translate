# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""
River Translate - 主界面 (tkinter)
零外部依赖，启动即用
"""

import copy
import ctypes
import sys
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from threading import Event, Thread
import tkinter as tk
from tkinter import font, ttk

# 直接运行 src/main.py 时，包的父目录才需要加入搜索路径。
if __name__ == "__main__" and not __package__ and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import (
    AI_ENGINE_CODES,
    BUILTIN_ENGINE_CODES,
    DEFAULT_CONFIG,
    LANGUAGES,
    MAX_ENGINE_MAX_CHARS,
    ConfigManager,
    HistoryManager,
    snapshot_translation_config,
)
from src.file_tasks import FileTasks
from src.translator import (
    DEFAULT_ENGINE_NAMES,
    ENGINE_NAMES,
    AuthError,
    create_translator,
    resolve_target_language,
)
from src.views import (
    FONT,
    FONT_BOLD,
    FONT_BTN,
    MAIN_WINDOW_HEIGHT,
    MAIN_WINDOW_WIDTH,
    HistoryDialog,
    SettingsDialog,
    apply_window_icon,
    open_help,
)
from src.updates import RELEASES_URL, latest_update
from src.windows_update import (
    confirm_update_startup, launch_update, onedir_install, prepare_update, select_package,
)

APP_DISPLAY_NAME = "River Translate"
APP_VERSION = "V1.5.1"
APP_USER_MODEL_ID = "River.Translate.App"
FIELD_BORDER = "#B9C3CC"
FIELD_FOCUS_BORDER = "#6487A6"
CONTROL_FOREGROUND = "#343A40"
DISABLED_FOREGROUND = "#898E93"
CONTROL_HEIGHT = 36

TARGET_LANGUAGE_DISPLAY = {**LANGUAGES, "auto": "自动中英"}
SOURCE_DISPLAY_TO_LANGUAGE = {display: code for code, display in LANGUAGES.items()}
TARGET_DISPLAY_TO_LANGUAGE = {display: code for code, display in TARGET_LANGUAGE_DISPLAY.items()}
HELP_TEXT = (
    f"{APP_DISPLAY_NAME}  {APP_VERSION}\n\n"
    "【快捷键】\n"
    "在原文框内按 Enter 翻译，按 Ctrl + Enter 或 Shift + Enter 换行。\n"
    "Esc 清空原文和译文。翻译中按 Esc 终止等待，程序会忽略随后返回的结果。\n\n"
    "【语言】\n"
    "源语言可设为「自动检测」。\n"
    "「自动中英」每个汉字计 3 票，其他字母各计 1 票。汉字票数超过半数时译为英语，否则译为中文。\n"
    "⇄ 交换语言方向，自动选项随位置互换。有译文时将其移入原文框，并清空译文框。\n\n"
    "【翻译引擎】\n"
    "谷歌免费接口可直接试用。谷歌 Cloud 和 DeepL 需要 API Key，百度需要 AppID 和 SecretKey。\n"
    "AI 1 和 AI 2 可分别连接兼容 OpenAI 的服务。在设置中填写接口地址和模型名，按需填写密钥和翻译要求。\n\n"
    "【可选功能】\n"
    "「复制即译」将新复制的文本填入原文框并翻译，打开设置期间暂停。\n"
    "「自动翻译」在停止输入后翻译，等待时间可在「设置 → 通用」调整。\n"
    "「译后复制」在翻译成功后将译文放入剪贴板。点击图钉可切换窗口置顶，浅蓝底色表示已置顶。\n\n"
    "【历史与配置】\n"
    "双击记录可恢复原文、译文、语言和引擎。选中一条后点击「删除」或按 Delete 可删除该条记录。\n"
    "将历史记录上限设为 0 可暂停记录并保留已有历史。\n"
    "「设置 → 配置文件」打开 user_data 目录，其中可能包含 API Key 和翻译文本。\n\n"
    "项目地址  https://github.com/River-Du/River-Translate"
)


@dataclass(frozen=True)
class TranslationRequest:
    request_id: int
    engine: str
    config: dict
    text: str
    source_language: str
    target_language: str
    display_target_language: str


def _configure_windows_process():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def _add_text_box(pane, row, **options):
    field = tk.Frame(pane, background=FIELD_BORDER, borderwidth=1)
    field.grid(row=row, column=0, sticky="nsew")
    pane.rowconfigure(row, weight=1)
    # 正文与外框共用网格单元，拖动分隔条时一次布局即可同步移动和缩放正文。
    text = tk.Text(pane, font=FONT, width=1, height=2, wrap=tk.WORD,
                   borderwidth=0, highlightthickness=0, padx=4, **options)
    scrollbar = ttk.Scrollbar(pane, command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)
    text.grid(row=row, column=0, sticky="nsew", padx=(1, 1 + scrollbar.winfo_reqwidth()), pady=1)
    # 滚动条相对外框定位，与正文同属 pane，避免拖动时先随外框位移再改变高度。
    scrollbar.place(in_=field, relx=1, anchor=tk.NE, relheight=1)
    text.bind("<FocusIn>", lambda _: field.configure(background=FIELD_FOCUS_BORDER))
    text.bind("<FocusOut>", lambda _: field.configure(background=FIELD_BORDER))
    return text


# ============================================================
#  主窗口
# ============================================================
class TranslatorApp:
    def __init__(self):
        _configure_windows_process()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(f"{APP_DISPLAY_NAME}  {APP_VERSION}")
        self.root.geometry(f"{MAIN_WINDOW_WIDTH}x{MAIN_WINDOW_HEIGHT}")
        apply_window_icon(self.root)

        # 配置 & 历史
        self.config_mgr = ConfigManager()
        self.config = self.config_mgr.load()
        self._config_tasks = FileTasks(self.root)
        self.history_mgr = HistoryManager(max_items=self.config["history_max_items"])
        self._history_tasks = FileTasks(self.root)
        self._history_save = None
        self._get_clipboard_sequence_number = self._init_clipboard_sequence_api()

        # 同步 AI 名称到引擎列表
        self._sync_ai_names()
        self._config_tasks.submit(self.config_mgr.save, copy.deepcopy(self.config))

        # 运行时状态
        self._closed = False
        self._active_request = None
        self._auto_translate_job = None
        self._clipboard_job = None
        self._clipboard_last_sequence = None
        self._settings_window = None
        self._pending_text = None
        self._translation_id = 0
        self._result_text = None

        # 建 UI
        self._setup_style()
        self._setup_ui()
        self._update_char_count()
        self._update_minimum_size()
        self._bind_keys()
        self.root.deiconify()

        # 加载完毕后应用置顶 + 聚焦输入框
        self.root.after(80, self._apply_topmost_on_start)
        self.root.after(120, self.input_text.focus_set)
        self._poll_clipboard()
        confirm_update_startup()

    # ========== 样式 ==========

    def _setup_style(self):
        style = ttk.Style()
        for theme in ("vista", "clam", "default"):
            if theme in style.theme_names():
                style.theme_use(theme)
                break
        for control in ("TButton", "TCheckbutton", "TRadiobutton", "TCombobox"):
            style.configure(control, font=FONT, foreground=CONTROL_FOREGROUND)
            style.map(control, foreground=[("disabled", DISABLED_FOREGROUND)])
        style.configure("TCheckbutton", padding=(2, 0))
        extra = max(0, CONTROL_HEIGHT - font.Font(root=self.root, font=FONT).metrics("linespace") - 4)
        top, bottom = extra // 2, extra - extra // 2
        style.element_create("Compact.field", "from", "clam", "field")
        for name, content, padx in (("Compact.TCombobox", "Combobox.textarea", 2),
                                    ("TButton", "Button.label", 4)):
            style.layout(name, [
                ("Compact.field", {"sticky": "nswe", "children": [
                    ("padding", {"sticky": "nswe", "children": [(content, {"sticky": "nswe"})]}),
                ]}),
            ])
            style.configure(name, bordercolor=FIELD_BORDER, lightcolor="white", fieldbackground="white",
                            padding=(padx, top, padx, bottom))
            style.map(name, bordercolor=[("focus", FIELD_FOCUS_BORDER)])
        style.configure("TButton", anchor=tk.CENTER, shiftrelief=0)
        style.map("TButton", fieldbackground=[("!disabled", "pressed", "#B8D5EC"),
                                              ("!disabled", "selected", "#C7DEEF"),
                                              ("!disabled", "active", "#E9F3FB")])
        style.map("Compact.TCombobox", fieldbackground=[("readonly", "white")])
        style.configure("TLabel", font=FONT)
        style.configure("TEntry", font=FONT)
        self.root.option_add("*TCombobox*Listbox.font", FONT)
        self.root.option_add("*TCombobox*Listbox.foreground", CONTROL_FOREGROUND)

    # ========== UI 搭建 ==========

    def _setup_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # ---- 底部栏（先锚定到最底部，防止窗口缩小时被吞） ----
        bottom = ttk.Frame(main)
        bottom.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))

        self.translate_btn = tk.Button(bottom, text="翻译", width=8,
                                       command=self._on_translate_button,
                                       bg="#0078D4", fg="white", font=FONT_BTN,
                                       activebackground="#106EBE", activeforeground="white",
                                       relief=tk.FLAT, padx=8, pady=3)
        self.translate_btn.pack(side=tk.LEFT, padx=2, pady=2)

        opt_frame = ttk.Frame(bottom)
        opt_frame.pack(side=tk.RIGHT, padx=(8, 0))

        self.clipboard_translate_var = tk.BooleanVar(
            value=self.config["clipboard_translate"]
        )
        ttk.Checkbutton(opt_frame, text="复制即译",
                        variable=self.clipboard_translate_var,
                        command=self._on_clipboard_translate_toggle).grid(row=0, column=0, sticky=tk.W)

        self.auto_translate_var = tk.BooleanVar(value=self.config["auto_translate"])
        ttk.Checkbutton(opt_frame, text="自动翻译",
                        variable=self.auto_translate_var,
                        command=self._on_auto_translate_toggle).grid(row=1, column=0, sticky=tk.W, pady=(2, 0))

        self.auto_copy_var = tk.BooleanVar(value=self.config["auto_copy"])
        ttk.Checkbutton(opt_frame, text="译后复制",
                        variable=self.auto_copy_var,
                        command=self._save_config).grid(row=0, column=1, padx=(14, 0))

        # ---- 引擎、设置和置顶 ----
        engine_frame = ttk.Frame(main)
        engine_frame.pack(fill=tk.X, pady=(0, 8))

        self.engine_var = tk.StringVar(value=ENGINE_NAMES[self.config["current_engine"]])
        engine_label = ttk.Label(engine_frame, text="引擎：")
        engine_label.pack(side=tk.LEFT)
        self.engine_combo = ttk.Combobox(engine_frame, textvariable=self.engine_var,
                                         values=list(ENGINE_NAMES.values()),
                                         state="readonly", width=9, font=FONT)
        self.engine_combo.pack(side=tk.LEFT)
        self.engine_combo.bind("<<ComboboxSelected>>", self._on_engine_select)

        self.topmost_var = tk.BooleanVar(value=self.config["always_on_top"])
        self.topmost_btn = ttk.Checkbutton(
            engine_frame, text="📌", width=3, style="TButton",
            variable=self.topmost_var, command=self._toggle_topmost,
        )

        self.help_window = None
        self.help_btn = ttk.Button(engine_frame, text="❔", width=3, command=self._open_help)
        self.help_btn.pack(side=tk.RIGHT)
        self.settings_btn = ttk.Button(engine_frame, text="⚙", width=3, command=self._open_settings)
        self.settings_btn.pack(side=tk.RIGHT, padx=(0, 4))
        self.topmost_btn.pack(side=tk.RIGHT, padx=(0, 6))

        # ---- 分隔 ----
        ttk.Separator(main, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(0, 6))

        # ---- 输入/输出区域 ----
        pane = ttk.Frame(main)
        pane.pack(fill=tk.BOTH, expand=True)
        pane.columnconfigure(0, weight=1)
        self.text_sash = ttk.Frame(pane, height=10, cursor="sb_v_double_arrow")
        self.text_sash.grid(row=2, column=0, sticky="ew")
        self._split_difference = 0
        self._pane_min_height = 0
        pane.bind("<Configure>", self._on_pane_resize)
        for button in (1, 2):
            self.text_sash.bind(f"<ButtonPress-{button}>", self._start_sash_drag)
            self.text_sash.bind(f"<B{button}-Motion>", self._drag_text_sash)
            self.text_sash.bind(f"<ButtonRelease-{button}>", self._drag_text_sash)

        # ---- 输入区域头（标签、语言选择和字数） ----
        in_header = ttk.Frame(pane)
        in_header.grid(row=0, column=0, sticky="ew", pady=(0, 2))
        input_label = ttk.Label(in_header, text="原文", font=FONT_BOLD)
        label_gap = max(0, engine_label.winfo_reqwidth() - input_label.winfo_reqwidth())
        input_label.pack(side=tk.LEFT, padx=(0, label_gap))
        self.src_var = tk.StringVar(value=self._source_code_to_display(self.config["source_lang"]))
        self.src_combo = ttk.Combobox(
            in_header, textvariable=self.src_var, values=list(LANGUAGES.values()),
            state="readonly", width=7, font=FONT,
        )
        self.src_combo.pack(side=tk.LEFT)
        self.src_combo.bind("<<ComboboxSelected>>", self._on_lang_select)

        self.swap_btn = ttk.Button(in_header, text="⇄", width=0, command=self._do_swap)
        self.swap_btn.pack(side=tk.LEFT, padx=4)

        self.tgt_var = tk.StringVar(value=self._target_code_to_display(self.config["target_lang"]))
        self.tgt_combo = ttk.Combobox(
            in_header, textvariable=self.tgt_var, values=list(TARGET_LANGUAGE_DISPLAY.values()),
            state="readonly", width=7, font=FONT,
        )
        self.tgt_combo.pack(side=tk.LEFT)
        self.tgt_combo.bind("<<ComboboxSelected>>", self._on_lang_select)
        for combo in (self.engine_combo, self.src_combo, self.tgt_combo):
            combo.configure(style="Compact.TCombobox")
            combo.bind("<<ComboboxSelected>>", lambda event: event.widget.selection_clear(), add="+")

        self.char_label = ttk.Label(in_header, width=11, anchor=tk.E, font=FONT, foreground="gray")
        self.char_label.pack(side=tk.RIGHT)

        # ---- 输入框 ----
        self.input_text = _add_text_box(pane, 1, undo=True, background="#FFFDF7")
        self.input_text.bind("<<Modified>>", self._on_text_modified)
        self.input_text.bind("<Shift-Return>", self._on_input_newline)
        self.input_text.bind("<Control-Return>", self._on_input_newline)
        self.input_text.bind("<Return>", self._on_input_enter)

        # ---- 输出区域头（标签 + 操作按钮） ----
        out_header = ttk.Frame(pane)
        out_header.grid(row=3, column=0, sticky="ew", pady=(0, 2))
        ttk.Label(out_header, text="译文", font=FONT_BOLD).pack(side=tk.LEFT)

        self.copy_btn = ttk.Button(
            out_header, text="复制", width=5, command=self._do_copy, state=tk.DISABLED
        )
        self.copy_btn.pack(side=tk.RIGHT, padx=2)

        self.clear_btn = ttk.Button(out_header, text="清空", width=5, command=self._do_clear)
        self.clear_btn.pack(side=tk.RIGHT, padx=2)

        self.history_btn = ttk.Button(
            out_header, text="历史", width=5, command=self._open_history
        )
        self.history_btn.pack(side=tk.RIGHT, padx=2)

        self.history_warning = ttk.Label(
            pane, text="历史未保存，请检查 history.json 和目录权限。", foreground="#9A4300",
        )

        # ---- 输出框 ----
        self.output_text = _add_text_box(pane, 5, state=tk.DISABLED, background="#F3F7FB")
        self.output_text.tag_configure("error", foreground="#CC0000")
        self.output_text.tag_configure("loading", foreground="#888888")

    def _update_minimum_size(self):
        self.root.update_idletasks()
        # 拖动产生的行间距属于可分配空间，不计入两行正文所需的最小高度。
        padding = abs(self._split_difference)
        self._pane_min_height = self.text_sash.master.winfo_reqheight() - padding
        self.root.minsize(self.root.winfo_reqwidth(), self.root.winfo_reqheight() - padding)
        self._set_text_split(self._split_difference)

    def _start_sash_drag(self, event):
        self._drag_origin = event.y_root, self._split_difference

    def _drag_text_sash(self, event):
        start_y, difference = self._drag_origin
        self._set_text_split(difference + 2 * (event.y_root - start_y))

    def _on_pane_resize(self, event):
        self._set_text_split(self._split_difference)

    def _set_text_split(self, difference):
        pane = self.text_sash.master
        extra = max(0, pane.winfo_height() - self._pane_min_height)
        difference = max(-extra, min(extra, difference))
        if difference != self._split_difference:
            self._split_difference = difference
            pane.rowconfigure(1, pad=max(0, difference))
            pane.rowconfigure(5, pad=max(0, -difference))

    # ========== 快捷键 ==========

    def _bind_keys(self):
        self.root.bind("<Escape>", self._on_global_clear)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_global_clear(self, event=None):
        if self._active_request is not None:
            self._terminate_translation()
            return "break"
        self._do_clear()
        return "break"

    def _on_input_enter(self, event):
        self._do_translate()
        return "break"

    def _on_input_newline(self, event=None):
        self.input_text.insert(tk.INSERT, "\n")
        return "break"

    def _on_close(self):
        if self._closed:
            return
        self._closed = True
        self._update_clipboard_polling()
        self._cancel_auto_translate()
        self._cancel_translation_state()
        self._save_config()
        self._config_tasks.close()
        self._history_tasks.close()
        self.root.destroy()

    # ========== 语言/引擎切换 ==========

    def _source_code_to_display(self, code):
        return LANGUAGES.get(code, LANGUAGES["auto"])

    def _target_code_to_display(self, code):
        return TARGET_LANGUAGE_DISPLAY.get(code, TARGET_LANGUAGE_DISPLAY["auto"])

    def _source_display_to_code(self, display):
        return SOURCE_DISPLAY_TO_LANGUAGE.get(display, "auto")

    def _target_display_to_code(self, display):
        return TARGET_DISPLAY_TO_LANGUAGE.get(display, "auto")

    def _on_lang_select(self, event=None):
        self._save_config()
        self._on_input_change()

    def _on_engine_select(self, event=None):
        index = self.engine_combo.current()
        if index < 0:
            return
        self.config["current_engine"] = tuple(ENGINE_NAMES)[index]
        self._save_config()
        self._on_input_change()

    def _on_text_modified(self, event):
        if self.input_text.edit_modified():
            self._on_input_change()

    def _on_input_change(self, *, auto_translate=True):
        self.input_text.edit_modified(False)
        text = self.input_text.get("1.0", "end-1c")
        self._update_char_count(text)
        normalized_text = text.strip()
        if self._pending_text != normalized_text:
            self._pending_text = None

        self._cancel_auto_translate()
        if not normalized_text:
            return
        if self._active_request is not None and normalized_text == self._active_request.text:
            return
        if auto_translate and self.auto_translate_var.get():
            self._auto_translate_job = self.root.after(
                self.config["auto_translate_delay_ms"], self._run_auto_translate
            )

    def _run_auto_translate(self):
        self._auto_translate_job = None
        self._do_translate()

    def _update_char_count(self, text=None):
        if text is None:
            text = self.input_text.get("1.0", "end-1c")
        n = len(text)
        limit = self._get_max_chars()
        self.char_label.configure(
            text=f"{n}/{limit}" if n <= MAX_ENGINE_MAX_CHARS else f"超限/{limit}",
            foreground="red" if n >= limit * 0.85 else "gray",
        )

    def _cancel_auto_translate(self):
        if self._auto_translate_job is not None:
            try:
                self.root.after_cancel(self._auto_translate_job)
            except tk.TclError:
                pass
            self._auto_translate_job = None

    def _cancel_translation_state(self):
        self._pending_text = None
        self._translation_id += 1
        if self._active_request is not None:
            self._set_active_request(None)

    def _terminate_translation(self):
        if self._active_request is None:
            return
        self._cancel_auto_translate()
        self._cancel_translation_state()
        self._set_output_message("已终止翻译")

    def _on_auto_translate_toggle(self):
        self._save_config()
        self._pending_text = None
        if self.auto_translate_var.get():
            self._on_input_change()
        else:
            self._cancel_auto_translate()

    def _on_clipboard_translate_toggle(self):
        self._save_config()
        self._update_clipboard_polling()

    def _update_clipboard_polling(self):
        if self._clipboard_job is not None:
            self.root.after_cancel(self._clipboard_job)
        self._clipboard_last_sequence = None
        self._poll_clipboard()

    def _poll_clipboard(self):
        self._clipboard_job = None
        if self._closed or self._settings_window is not None or not self.clipboard_translate_var.get():
            return

        sequence = self._get_clipboard_sequence()
        if sequence is not None:
            previous = self._clipboard_last_sequence
            self._clipboard_last_sequence = sequence
            if previous is not None and sequence != previous:
                try:
                    text = self.root.clipboard_get()
                except tk.TclError:
                    pass  # 剪贴板暂不可读或内容不是文本。
                else:
                    self._translate_clipboard_text(text)
        self._clipboard_job = self.root.after(self.config["clipboard_poll_ms"], self._poll_clipboard)

    def _reset_clipboard_baseline(self):
        self._clipboard_last_sequence = self._get_clipboard_sequence()

    def _init_clipboard_sequence_api(self):
        if sys.platform != "win32":
            return None
        try:
            get_sequence = ctypes.windll.user32.GetClipboardSequenceNumber
            get_sequence.restype = ctypes.c_uint
            return get_sequence
        except (AttributeError, OSError):
            return None

    def _get_clipboard_sequence(self):
        if self._get_clipboard_sequence_number is None:
            return None
        try:
            return int(self._get_clipboard_sequence_number())
        except OSError:
            return None

    def _translate_clipboard_text(self, text):
        if not text.strip():
            return
        if text == self.input_text.get("1.0", "end-1c"):
            return

        self.input_text.delete("1.0", tk.END)
        self.input_text.insert("1.0", text)
        self._on_input_change(auto_translate=False)
        self._do_translate()

    def _get_max_chars(self):
        return self.config["engines"][self.config["current_engine"]]["max_chars"]

    def _save_config(self):
        preferences = {
            "current_engine": self.config["current_engine"],
            "source_lang": self._source_display_to_code(self.src_var.get()),
            "target_lang": self._target_display_to_code(self.tgt_var.get()),
            "always_on_top": self.topmost_var.get(),
            "auto_translate": self.auto_translate_var.get(),
            "auto_copy": self.auto_copy_var.get(),
            "clipboard_translate": self.clipboard_translate_var.get(),
        }
        self.config.update(preferences)
        return self._save_config_fields(preferences)

    def _save_config_fields(self, fields, on_done=None):
        return self._config_tasks.submit(
            self.config_mgr.save_fields, copy.deepcopy(fields), on_done=on_done
        )

    # ========== 置顶 ==========

    def _apply_topmost_on_start(self):
        if self.topmost_var.get():
            self.root.attributes("-topmost", True)

    def _toggle_topmost(self):
        self.root.attributes("-topmost", self.topmost_var.get())
        if self.help_window is not None and self.help_window.winfo_exists():
            self.help_window.attributes("-topmost", self.topmost_var.get())
        self._save_config()

    # ========== 核心翻译流程 ==========

    def _on_translate_button(self):
        if self._active_request is not None:
            self._terminate_translation()
        else:
            self._do_translate()

    def _do_translate(self):
        self._cancel_auto_translate()
        text = self.input_text.get("1.0", "end-1c").strip()
        if self._active_request is not None:
            self._pending_text = text if text and text != self._active_request.text else None
            return
        self._pending_text = None

        if not text:
            self._set_output_message("请输入要翻译的文本", error=True)
            return

        max_chars = self._get_max_chars()
        if len(text) > max_chars:
            self._set_output_message(f"文本过长（{len(text)}/{max_chars}），请精简后重试", error=True)
            return

        engine = self.config["current_engine"]
        src_code = self._source_display_to_code(self.src_var.get())
        tgt_code = self._target_display_to_code(self.tgt_var.get())
        request_tgt_code = resolve_target_language(tgt_code, text)

        self._translation_id += 1
        request = TranslationRequest(
            request_id=self._translation_id,
            engine=engine,
            config=snapshot_translation_config(self.config, engine),
            text=text,
            source_language=src_code,
            target_language=request_tgt_code,
            display_target_language=tgt_code,
        )
        self._set_active_request(request)
        self._set_output_message("翻译中...")
        Thread(target=self._translate_worker, args=(request,), daemon=True).start()

    def _translate_worker(self, request: TranslationRequest):
        try:
            translator = create_translator(request.engine, request.config)
            result = translator.translate(
                request.text,
                request.source_language,
                request.target_language,
            )
        except AuthError as e:
            message = str(e) or "请先配置 API 密钥"
        except Exception as e:
            message = f"错误: {e}"
        else:
            self._schedule_on_main(self._on_translate_ok, request, result)
            return
        self._schedule_on_main(self._on_translate_fail, request, message)

    def _schedule_on_main(self, callback, *args):
        if self._closed:
            return
        try:
            self.root.after(0, callback, *args)
        except (tk.TclError, RuntimeError):
            pass

    def _on_translate_ok(self, request: TranslationRequest, result: str):
        if not self._accept_translation(request):
            return

        self._set_result(result)

        if self.auto_copy_var.get():
            self._do_copy()

        if self.history_mgr.max_items:
            self._save_history(request, result)
        self._finish_translation(request)

    def _save_history(self, request, result):
        entry = {
            "source_text": request.text,
            "source_lang": request.source_language,
            "target_text": result,
            "target_lang": request.display_target_language,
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
                self.history_warning.grid(row=4, column=0, sticky="w", pady=(0, 2))
                self._update_minimum_size()

    def _on_translate_fail(self, request: TranslationRequest, message: str):
        if not self._accept_translation(request):
            return
        self._set_output_message(message, error=True)
        self._finish_translation(request)

    def _accept_translation(self, request):
        if request is not self._active_request:
            return False
        if request.text == self.input_text.get("1.0", "end-1c").strip():
            return True
        self._set_output_message("输入内容已更改，已忽略本次翻译结果")
        self._finish_translation(request)
        return False

    def _finish_translation(self, request):
        self._set_active_request(None)
        if self._pending_text is not None:
            self.root.after(0, self._run_pending_translation, request.request_id)

    def _run_pending_translation(self, request_id):
        if request_id != self._translation_id:
            return
        text = self._pending_text
        self._pending_text = None
        if text is not None and text == self.input_text.get("1.0", "end-1c").strip():
            self._do_translate()

    def _set_active_request(self, request):
        self._active_request = request
        translating = request is not None
        combo_state = tk.DISABLED if translating else "readonly"
        self.settings_btn.configure(state=tk.DISABLED if translating else tk.NORMAL)
        if translating:
            self.translate_btn.configure(
                text="终止翻译", state=tk.NORMAL, bg="#D83B01", activebackground="#A4262C"
            )
        else:
            self.translate_btn.configure(
                text="翻译", state=tk.NORMAL, bg="#0078D4", activebackground="#106EBE"
            )
        self.engine_combo.configure(state=combo_state)
        self.src_combo.configure(state=combo_state)
        self.tgt_combo.configure(state=combo_state)
        self.swap_btn.configure(state=tk.DISABLED if translating else tk.NORMAL)

    def _set_output_message(self, msg, error=False):
        self._result_text = None
        tag = "error" if error else "loading"
        self._replace_output(msg, tag=tag)

    def _set_result(self, text):
        self._result_text = text if text.strip() else None
        self._replace_output(text)

    def _replace_output(self, text, tag=None):
        self._history_save = None
        if self.history_warning.winfo_manager():
            self.history_warning.grid_remove()
            self._update_minimum_size()
        self.copy_btn.configure(state=tk.NORMAL if self._result_text is not None else tk.DISABLED)
        self.output_text.configure(state=tk.NORMAL)
        self.output_text.replace("1.0", "end-1c", text, (tag,) if tag else ())
        self.output_text.configure(state=tk.DISABLED)

    # ========== 其他操作 ==========

    def _do_swap(self):
        if self._active_request is not None:
            return
        src = self._source_display_to_code(self.src_var.get())
        tgt = self._target_display_to_code(self.tgt_var.get())
        self.src_var.set(self._source_code_to_display(tgt))
        self.tgt_var.set(self._target_code_to_display(src))

        if self._result_text is not None:
            self.input_text.replace("1.0", "end-1c", self._result_text)
        self._set_result("")
        self._on_lang_select()

    def _do_copy(self):
        if self._result_text is not None:
            self._copy_to_clipboard(self._result_text)

    def _copy_to_clipboard(self, text):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            return
        if self.clipboard_translate_var.get():
            self._reset_clipboard_baseline()

    def _do_clear(self):
        self._cancel_auto_translate()
        self._cancel_translation_state()
        self.input_text.delete("1.0", tk.END)
        self._set_result("")
        self._update_char_count()

    # ========== 设置弹窗 ==========

    def _open_settings(self):
        if self._active_request is not None or self._settings_window is not None:
            return
        settings = SettingsDialog(
            self.root,
            self.config,
            self._save_config_fields,
            self._on_settings_saved,
            self.config["current_engine"],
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
            self.help_window.focus_force()
            return

        self.help_window = open_help(self.root, HELP_TEXT, self._check_updates, topmost=self.topmost_var.get())

    def _check_updates(self, button, status):
        status.configure(text="正在检查…")
        button.configure(state=tk.DISABLED)

        def worker():
            try:
                release = latest_update(APP_VERSION)
            except (OSError, ValueError, HTTPException, RecursionError):
                self._schedule_on_main(finish, "检查失败，请稍后重试。")
            else:
                message = f"发现新版本 {release['tag_name']}" if release else f"当前版本 {APP_VERSION}，暂无更新。"
                self._schedule_on_main(finish, message, release)

        def finish(message, release=None):
            if not button.winfo_exists():
                return
            status.configure(text=message)
            button.configure(state=tk.NORMAL)
            if release:
                tag = release["tag_name"]
                install = onedir_install()
                package = select_package(release) if install else None
                if package:
                    cancelled = Event()
                    button.bind("<Destroy>", lambda _: cancelled.set())
                    button.configure(text="下载并重启", command=lambda: self._download_update(
                        package, install, button, status, cancelled))
                else:
                    if install:
                        status.configure(text=f"{tag} 暂无可校验的目录版")
                    button.configure(text="打开下载页", command=lambda: open_release(tag))

        def open_release(tag):
            try:
                if webbrowser.open(f"{RELEASES_URL}/tag/{tag}"):
                    return
            except (OSError, webbrowser.Error):
                pass
            status.configure(text="无法打开浏览器，请稍后重试。")

        Thread(target=worker, daemon=True).start()

    def _download_update(self, package, install, button, status, cancelled):
        button.configure(state=tk.DISABLED)
        status.configure(text="正在下载并校验更新包…")
        window = button.winfo_toplevel()
        window.grab_set()

        def worker():
            try:
                with prepare_update(package, install, cancelled) as stage:
                    approval = launch_update(stage, install, cancelled)
            except Exception as error:
                if not cancelled.is_set():
                    self._schedule_on_main(finish, None, str(error))
            else:
                if cancelled.is_set():
                    approval.close()
                else:
                    self._schedule_on_main(finish, approval, "")

        def finish(approval, error):
            if approval is not None:
                try:
                    with approval:
                        if cancelled.is_set():
                            return
                        approval.write(b"INSTALL\n")
                except OSError as exc:
                    error = str(exc)
                else:
                    self._on_close()
                    return
            if button.winfo_exists():
                window.grab_release()
                status.configure(text=f"更新失败：{error}", wraplength=max(150, status.winfo_width()))
                button.configure(state=tk.NORMAL)

        Thread(target=worker, daemon=False).start()

    def _on_settings_saved(self, fields):
        self.config.update(fields)
        self._sync_ai_names()
        limit = self.config["history_max_items"]
        if limit != self.history_mgr.max_items:
            # 已排队的操作继续使用提交时的上限。
            self.history_mgr = HistoryManager(self.history_mgr.path, max_items=limit)

        self.engine_combo.configure(values=list(ENGINE_NAMES.values()))
        self.engine_var.set(ENGINE_NAMES[self.config["current_engine"]])
        self._update_char_count()

    def _sync_ai_names(self):
        ENGINE_NAMES.update(DEFAULT_ENGINE_NAMES)
        used = {DEFAULT_ENGINE_NAMES[key] for key in BUILTIN_ENGINE_CODES}
        for key in AI_ENGINE_CODES:
            default = DEFAULT_CONFIG["engines"][key]["name"]
            name = self.config["engines"][key]["name"].strip()
            unique_name = self._unique_engine_name(name or default, default, used)
            self.config["engines"][key]["name"] = unique_name
            ENGINE_NAMES[key] = unique_name
            used.add(unique_name)

    def _unique_engine_name(self, name, default, used):
        if name not in used:
            return name
        if default not in used:
            return default
        idx = 2
        while f"{default} {idx}" in used:
            idx += 1
        return f"{default} {idx}"

    # ========== 历史弹窗 ==========

    def _open_history(self):
        HistoryDialog(
            self.root,
            self.history_mgr,
            self._history_tasks,
            self._on_history_select,
            topmost=self.topmost_var.get(),
        )

    def _on_history_select(self, entry):
        if entry is None:
            return
        self._cancel_auto_translate()
        self._cancel_translation_state()
        engine = entry.get("engine")
        if engine not in ENGINE_NAMES:
            engine = DEFAULT_CONFIG["current_engine"]
        self.src_var.set(self._source_code_to_display(entry.get("source_lang")))
        self.tgt_var.set(self._target_code_to_display(entry.get("target_lang")))
        self.engine_var.set(ENGINE_NAMES[engine])
        self.config["current_engine"] = engine

        self.input_text.delete("1.0", tk.END)
        self.input_text.insert("1.0", entry.get("source_text", ""))

        self._set_result(entry.get("target_text", ""))

        self._on_input_change(auto_translate=False)
        self._save_config()

    # ========== 运行 ==========

    def run(self):
        self.root.mainloop()


# ============================================================
#  入口
# ============================================================
if __name__ == "__main__":
    app = TranslatorApp()
    app.run()
