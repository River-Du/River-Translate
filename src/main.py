# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""
River Translate - 主界面 (tkinter)
零外部依赖，启动即用
"""

import copy
import ctypes
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Thread
import tkinter as tk
from tkinter import ttk

# 直接运行 src/main.py 时，包的父目录才需要加入搜索路径。
if __name__ == "__main__" and not __package__ and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import (
    AI_ENGINE_CODES,
    BUILTIN_ENGINE_CODES,
    ConfigManager,
    HistoryManager,
    LANGUAGES,
    DEFAULT_CONFIG,
    DEFAULT_CLIPBOARD_POLL_MS,
    DEFAULT_HISTORY_MAX_ITEMS,
    DEFAULT_MAX_CHARS,
    DEFAULT_REQUEST_TIMEOUT_SECONDS,
    coerce_config_int,
)
from src.file_tasks import FileTasks
from src.translator import (
    ENGINE_NAMES,
    DEFAULT_ENGINE_NAMES,
    AuthError,
    create_translator,
    resolve_target_language,
)
from src.views import (
    FONT,
    FONT_BOLD,
    FONT_BTN,
    MAIN_WINDOW_HEIGHT,
    MAIN_WINDOW_MIN_WIDTH,
    MAIN_WINDOW_WIDTH,
    HistoryDialog,
    SettingsDialog,
    apply_window_icon,
    center_on_parent,
)

APP_DISPLAY_NAME = "River Translate"
APP_VERSION = "V1.4"
APP_USER_MODEL_ID = "River.Translate.App"

SOURCE_LANGUAGE_DISPLAY = dict(LANGUAGES)
TARGET_LANGUAGE_DISPLAY = dict(LANGUAGES)
TARGET_LANGUAGE_DISPLAY["auto"] = "自动中英"
SOURCE_DISPLAY_TO_LANGUAGE = {display: code for code, display in SOURCE_LANGUAGE_DISPLAY.items()}
TARGET_DISPLAY_TO_LANGUAGE = {display: code for code, display in TARGET_LANGUAGE_DISPLAY.items()}
HELP_TEXT = (
    f"欢迎使用 {APP_DISPLAY_NAME} !\n\n"
    "【项目地址】\n"
    "https://github.com/river-du/river-translate\n\n"
    "【快捷键】\n"
    "Enter ：翻译\n"
    "Ctrl/Shift + Enter ：换行\n"
    "Escape：清空输入输出；翻译中按Escape终止\n\n"
    "【语言】\n"
    "源语言可设为「自动检测」。\n"
    "目标语言可设为「自动中英」：根据输入首个有效文字字符自动选择中文或英语。\n"
    "指定源语言和目标语言后可交换方向。有译文时也会交换原文和译文。\n\n"
    "【翻译引擎】\n"
    "「谷歌翻译」: 免费接口无需配置，开箱即用。\n"
    "「百度翻译」: 国内可直接使用，需在设置中配置。\n"
    "「DeepL」: 翻译质量高，需在设置中配置。\n"
    "「自定义AI」: 支持OpenAI兼容接口如DeepSeek等，需在设置中配置，可填写「领域/风格」来调整翻译风格。\n\n"
    "【可选功能】\n"
    "剪贴板翻译 ：检测到新剪贴板内容时自动翻译。\n"
    "自动翻译 ：停止输入后自动翻译，等待时间可在设置的「通用」页调整。\n"
    "自动复制 ：翻译完成后自动复制译文到剪贴板。\n"
    "置顶 ：主窗口始终保持在其他窗口上方。\n\n"
    "【历史记录】\n"
    "翻译历史自动保存并去重，支持回填到输入框。\n\n"
    "【常见问题】\n"
    "谷歌免费接口不可用 : 受网络环境影响，国内可能无法访问，请切换其他引擎。\n"
    "恢复默认设置 : 删除user_data/config.json后重启应用。\n"
    "配置和历史保存在user_data目录，可能包含API_Key，请勿分享。\n"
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


def _without_dropdown_arrow(layout):
    """保留当前主题的边框、焦点和文本区域，去掉箭头及其占位。"""
    elements = []
    for name, options in layout:
        if name.endswith("downarrow"):
            continue
        if "children" in options:
            options["children"] = _without_dropdown_arrow(options["children"])
        elements.append((name, options))
    return elements


def _add_text_box(area, **options):
    body = ttk.Frame(area)
    body.pack(fill=tk.BOTH, expand=True)
    text = tk.Text(body, font=FONT, height=2, wrap=tk.WORD,
                   relief=tk.SOLID, borderwidth=1, **options)
    scrollbar = ttk.Scrollbar(body, command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)
    # 两行正文决定所需高度，滚动条跟随正文伸缩。
    body.configure(height=text.winfo_reqheight())
    body.pack_propagate(False)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    text.pack(fill=tk.BOTH, expand=True)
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
        self.history_mgr = HistoryManager(
            max_items=self.config.get("history_max_items", DEFAULT_HISTORY_MAX_ITEMS)
        )
        self._history_tasks = FileTasks(self.root)
        self._history_save = None
        self.clipboard_poll_ms = self.config.get("clipboard_poll_ms", DEFAULT_CLIPBOARD_POLL_MS)
        self._get_clipboard_sequence_number = self._init_clipboard_sequence_api()

        # 同步 AI 名称到引擎列表
        self._sync_ai_names()
        self._config_tasks.submit(self.config_mgr.save, copy.deepcopy(self.config))

        # 运行时状态
        self._closed = False
        self._active_request = None
        self._auto_translate_job = None
        self._clipboard_last_sequence = None
        self._pending_text = None
        self._skip_next_auto_translate = False
        self._translation_id = 0
        self._result_text = None

        # 建 UI
        self._setup_style()
        self._setup_ui()
        self._update_minimum_height()
        self._bind_keys()
        self.root.deiconify()

        # 加载完毕后应用置顶 + 聚焦输入框
        self.root.after(80, self._apply_topmost_on_start)
        self.root.after(120, lambda: self.input_text.focus_set())
        self.root.after(150, self._on_input_change)
        self.root.after(180, self._poll_clipboard)

    # ========== 样式 ==========

    def _setup_style(self):
        style = ttk.Style()
        for theme in ("vista", "clam", "default"):
            if theme in style.theme_names():
                style.theme_use(theme)
                break
        style.configure("TButton", font=FONT)
        style.configure("TCheckbutton", font=FONT)
        style.configure("TCombobox", font=FONT)
        style.layout("Compact.TCombobox", _without_dropdown_arrow(style.layout("TCombobox")))
        style.configure("TLabel", font=FONT)
        style.configure("TRadiobutton", font=FONT)
        style.configure("TEntry", font=FONT)
        style.configure("Disabled.TButton", foreground="#999999")
        self.root.option_add("*TCombobox*Listbox.font", FONT)

    # ========== UI 搭建 ==========

    def _setup_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # ---- 底部栏（先锚定到最底部，防止窗口缩小时被吞） ----
        bottom = ttk.Frame(main)
        bottom.pack(side=tk.BOTTOM, fill=tk.X)

        self.translate_btn = tk.Button(bottom, text="翻译", width=8,
                                       command=self._on_translate_button,
                                       bg="#0078D4", fg="white", font=FONT_BTN,
                                       activebackground="#106EBE", activeforeground="white",
                                       relief=tk.FLAT, padx=8, pady=6)
        self.translate_btn.pack(side=tk.LEFT, padx=2, pady=2)

        opt_frame = ttk.Frame(bottom)
        opt_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))
        opt_left = ttk.Frame(opt_frame)
        opt_left.pack(side=tk.LEFT)
        opt_right = ttk.Frame(opt_frame)
        opt_right.pack(side=tk.LEFT, padx=(34, 0), anchor=tk.N)

        self.clipboard_translate_var = tk.BooleanVar(
            value=self.config.get("clipboard_translate", False)
        )
        ttk.Checkbutton(opt_left, text="剪贴板翻译",
                        variable=self.clipboard_translate_var,
                        command=self._on_clipboard_translate_toggle).pack(anchor=tk.W)

        self.auto_translate_var = tk.BooleanVar(value=self.config.get("auto_translate", True))
        ttk.Checkbutton(opt_left, text="自动翻译",
                        variable=self.auto_translate_var,
                        command=self._on_auto_translate_toggle).pack(anchor=tk.W)

        self.auto_copy_var = tk.BooleanVar(value=self.config.get("auto_copy", False))
        ttk.Checkbutton(opt_right, text="自动复制",
                        variable=self.auto_copy_var,
                        command=self._save_config).pack(anchor=tk.NW)

        # ---- 引擎、设置和置顶 ----
        engine_frame = ttk.Frame(main)
        engine_frame.pack(fill=tk.X, pady=(0, 8))

        eng_display = ENGINE_NAMES.get(
            self.config["current_engine"],
            ENGINE_NAMES[DEFAULT_CONFIG["current_engine"]],
        )
        self.engine_var = tk.StringVar(value=eng_display)
        engine_label = ttk.Label(engine_frame, text="翻译引擎：")
        engine_label.pack(side=tk.LEFT)
        self.engine_combo = ttk.Combobox(engine_frame, textvariable=self.engine_var,
                                         values=list(ENGINE_NAMES.values()),
                                         state="readonly", width=9, font=FONT, style="Compact.TCombobox")
        self.engine_combo.pack(side=tk.LEFT)
        self.engine_combo.bind("<<ComboboxSelected>>", self._on_engine_select)

        self.topmost_var = tk.BooleanVar(value=self.config.get("always_on_top", True))
        self.topmost_cb = ttk.Checkbutton(engine_frame, text="置顶", variable=self.topmost_var,
                                          command=self._toggle_topmost)

        self.help_window = None
        self.help_btn = ttk.Button(engine_frame, text="❔", width=3, command=self._open_help)
        self.help_btn.pack(side=tk.RIGHT)
        self.settings_btn = ttk.Button(engine_frame, text="⚙", width=3, command=self._open_settings)
        self.settings_btn.pack(side=tk.RIGHT, padx=(0, 4))
        self.topmost_cb.pack(side=tk.RIGHT, padx=(0, 6))

        # ---- 分隔 ----
        ttk.Separator(main, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(0, 6))

        # ---- 输入/输出区域 ----
        pane = ttk.Frame(main)
        pane.pack(fill=tk.BOTH, expand=True)
        pane.grid_propagate(False)
        pane.columnconfigure(0, weight=1)
        self.text_areas = (ttk.Frame(pane), ttk.Frame(pane))
        input_area, output_area = self.text_areas
        input_area.grid(row=0, column=0, sticky="nsew")
        output_area.grid(row=2, column=0, sticky="nsew")
        self.text_sash = ttk.Frame(pane, height=10, cursor="sb_v_double_arrow")
        self.text_sash.grid(row=1, column=0, sticky="ew")
        pane.bind("<Configure>", self._limit_text_split)
        for button in (1, 2):
            self.text_sash.bind(f"<ButtonPress-{button}>", self._start_sash_drag)
            self.text_sash.bind(f"<B{button}-Motion>", self._drag_text_sash)

        # ---- 输入区域头（标签、语言选择和字数） ----
        in_header = ttk.Frame(input_area)
        in_header.pack(fill=tk.X, pady=(0, 2))
        input_label = ttk.Label(in_header, text="输入文本", font=FONT_BOLD)
        label_gap = max(0, engine_label.winfo_reqwidth() - input_label.winfo_reqwidth())
        input_label.pack(side=tk.LEFT, padx=(0, label_gap))
        self.src_var = tk.StringVar(value=self._source_code_to_display(self.config["source_lang"]))
        self.src_combo = ttk.Combobox(
            in_header, textvariable=self.src_var, values=list(SOURCE_LANGUAGE_DISPLAY.values()),
            state="readonly", style="Compact.TCombobox", width=7, font=FONT,
        )
        self.src_combo.pack(side=tk.LEFT)
        self.src_combo.bind("<<ComboboxSelected>>", self._on_lang_select)

        self.swap_btn = ttk.Button(in_header, text="⇄", width=0, command=self._do_swap)
        self.swap_btn.pack(side=tk.LEFT, padx=4)

        self.tgt_var = tk.StringVar(value=self._target_code_to_display(self.config["target_lang"]))
        self.tgt_combo = ttk.Combobox(
            in_header, textvariable=self.tgt_var, values=list(TARGET_LANGUAGE_DISPLAY.values()),
            state="readonly", style="Compact.TCombobox", width=7, font=FONT,
        )
        self.tgt_combo.pack(side=tk.LEFT)
        self.tgt_combo.bind("<<ComboboxSelected>>", self._on_lang_select)
        self._refresh_swap_button_state()

        self.char_label = ttk.Label(in_header, text="0/5000", font=FONT, foreground="gray")
        self.char_label.pack(side=tk.RIGHT)

        # ---- 输入框 ----
        self.input_text = _add_text_box(input_area, undo=True, background="#FFFDF7")
        self.input_text.bind("<KeyRelease>", self._on_input_change)
        self.input_text.bind("<Shift-Return>", self._on_input_newline)
        self.input_text.bind("<Control-Return>", self._on_input_newline)
        self.input_text.bind("<Return>", self._on_input_enter)

        # ---- 输出区域头（标签 + 操作按钮） ----
        out_header = ttk.Frame(output_area)
        out_header.pack(fill=tk.X, pady=(0, 2))
        ttk.Label(out_header, text="翻译结果", font=FONT_BOLD).pack(side=tk.LEFT)

        self.copy_btn = ttk.Button(
            out_header, text="📋 复制", width=7, command=self._do_copy, state=tk.DISABLED
        )
        self.copy_btn.pack(side=tk.RIGHT, padx=2)

        self.clear_btn = ttk.Button(out_header, text="❌ 清空", width=7, command=self._do_clear)
        self.clear_btn.pack(side=tk.RIGHT, padx=2)

        self.history_btn = ttk.Button(
            out_header, text="📜 历史", width=7, command=self._open_history
        )
        self.history_btn.pack(side=tk.RIGHT, padx=2)

        self.history_warning = ttk.Label(
            output_area, text="历史未保存，请检查 history.json 和目录权限。", foreground="#9A4300",
        )

        # ---- 输出框 ----
        self.output_text = _add_text_box(output_area, state=tk.DISABLED, background="#F3F7FB")
        self.output_text.tag_configure("error", foreground="#CC0000")
        self.output_text.tag_configure("loading", foreground="#888888")

    def _update_minimum_height(self):
        self.root.update_idletasks()
        pane = self.text_sash.master
        controls_height = self.root.winfo_reqheight() - pane.winfo_reqheight()
        pane_height = self.text_sash.winfo_reqheight()
        for row, area in zip((0, 2), self.text_areas):
            minimum = area.winfo_reqheight()
            pane.rowconfigure(row, weight=1, minsize=minimum)
            pane_height += minimum
        self.root.minsize(MAIN_WINDOW_MIN_WIDTH, controls_height + pane_height)
        self._limit_text_split()

    def _limit_text_split(self, event=None):
        pane = self.text_sash.master
        available = pane.winfo_height() - self.text_sash.winfo_reqheight()
        extra = max(0, available - sum(area.winfo_reqheight() for area in self.text_areas))
        # 碰到两行下限就缩小高度差，反向拉大时两框能立即平分新增空间。
        for row in (0, 2):
            if pane.rowconfigure(row, "pad") > extra:
                pane.rowconfigure(row, pad=extra)

    def _start_sash_drag(self, event):
        self._sash_grip = event.y

    def _drag_text_sash(self, event):
        upper, lower = (area.winfo_height() - area.winfo_reqheight() for area in self.text_areas)
        delta = max(-upper, min(lower, event.y - self._sash_grip))
        if delta:
            pane = event.widget.master
            difference = (upper + delta) - (lower - delta)
            pane.rowconfigure(0, pad=max(0, difference))
            pane.rowconfigure(2, pad=max(0, -difference))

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
        self._cancel_auto_translate()
        self._skip_next_auto_translate = True
        self._do_translate()
        return "break"

    def _on_input_newline(self, event=None):
        self.input_text.insert(tk.INSERT, "\n")
        self._on_input_change()
        return "break"

    def _on_close(self):
        if self._closed:
            return
        self._closed = True
        self._cancel_auto_translate()
        self._cancel_translation_state()
        self._save_config()
        self._config_tasks.close()
        self._history_tasks.close()
        self.root.destroy()

    # ========== 语言/引擎切换 ==========

    def _source_code_to_display(self, code):
        return SOURCE_LANGUAGE_DISPLAY.get(code, SOURCE_LANGUAGE_DISPLAY["auto"])

    def _target_code_to_display(self, code):
        return TARGET_LANGUAGE_DISPLAY.get(code, TARGET_LANGUAGE_DISPLAY["auto"])

    def _source_display_to_code(self, display):
        return SOURCE_DISPLAY_TO_LANGUAGE.get(display, "auto")

    def _target_display_to_code(self, display):
        return TARGET_DISPLAY_TO_LANGUAGE.get(display, "auto")

    def _on_lang_select(self, event=None):
        self._refresh_swap_button_state()
        self._save_config()
        self._on_input_change()

    def _on_engine_select(self, event=None):
        index = self.engine_combo.current()
        if index < 0:
            return
        self.config["current_engine"] = tuple(ENGINE_NAMES)[index]
        self._save_config()
        self._on_input_change()

    def _on_input_change(self, event=None):
        text = self.input_text.get("1.0", "end-1c")
        self._update_char_count(text)
        normalized_text = text.strip()
        if self._pending_text != normalized_text:
            self._pending_text = None

        self._cancel_auto_translate()
        if self._skip_next_auto_translate:
            self._skip_next_auto_translate = False
            return
        if not normalized_text:
            return
        if self._active_request is not None and normalized_text == self._active_request.text:
            return
        if self.auto_translate_var.get():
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
            text=f"{n}/{limit}",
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
        if self.clipboard_translate_var.get():
            self._reset_clipboard_baseline()

    def _poll_clipboard(self):
        if self._closed:
            return

        try:
            if self.clipboard_translate_var.get():
                sequence = self._get_clipboard_sequence()
                if sequence is not None:
                    if self._clipboard_last_sequence is None:
                        self._clipboard_last_sequence = sequence
                    elif sequence != self._clipboard_last_sequence:
                        self._clipboard_last_sequence = sequence
                        text = self._get_clipboard_text()
                        if text is not None:
                            self._translate_clipboard_text(text)
        except tk.TclError:
            pass

        self.root.after(self.clipboard_poll_ms, self._poll_clipboard)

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

    def _get_clipboard_text(self):
        try:
            return self.root.clipboard_get()
        except tk.TclError:
            return None

    def _translate_clipboard_text(self, text):
        if not text or not text.strip():
            return
        if text == self.input_text.get("1.0", "end-1c"):
            return

        self._skip_next_auto_translate = True
        self.input_text.delete("1.0", tk.END)
        self.input_text.insert("1.0", text)
        self._on_input_change()
        self._do_translate()

    def _get_max_chars(self):
        code = self.config["current_engine"]
        try:
            value = int(
                self.config.get("engines", {})
                .get(code, {})
                .get("max_chars", DEFAULT_MAX_CHARS)
            )
        except (ValueError, TypeError):
            return DEFAULT_MAX_CHARS
        return coerce_config_int("max_chars", value)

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
            self._apply_child_topmost(self.help_window)
        self._save_config()

    def _apply_child_topmost(self, window):
        window.attributes("-topmost", self.topmost_var.get())

    # ========== 核心翻译流程 ==========

    def _on_translate_button(self):
        if self._active_request is not None:
            self._terminate_translation()
        else:
            self._do_translate()

    def _do_translate(self):
        text = self.input_text.get("1.0", "end-1c").strip()
        if self._active_request is not None:
            self._pending_text = text if text and text != self._active_request.text else None
            return
        self._pending_text = None
        self._cancel_auto_translate()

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

        # 深拷贝当前请求配置，避免子线程与设置弹窗竞态
        engine_cfg = copy.deepcopy(self.config.get("engines", {}).get(engine, {}))
        request_config = {
            "request_timeout_seconds": self.config.get(
                "request_timeout_seconds",
                DEFAULT_REQUEST_TIMEOUT_SECONDS,
            ),
            "engines": {engine: engine_cfg},
        }
        self._translation_id += 1
        request = TranslationRequest(
            request_id=self._translation_id,
            engine=engine,
            config=request_config,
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

        # 自动复制
        if self.auto_copy_var.get():
            self._do_copy()

        # 记历史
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
        self._finish_translation(request)

    def _on_history_saved(self, future):
        if future is self._history_save:
            self._history_save = None
            if not future.result():
                self.history_warning.pack(before=self.output_text.master, anchor=tk.W, pady=(0, 2))
                self._update_minimum_height()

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
        if translating:
            self.swap_btn.configure(state=tk.DISABLED, style="Disabled.TButton")
        else:
            self._refresh_swap_button_state()

    def _refresh_swap_button_state(self):
        disabled = (
            self._active_request is not None
            or self._source_display_to_code(self.src_var.get()) == "auto"
            or self._target_display_to_code(self.tgt_var.get()) == "auto"
        )
        state = tk.DISABLED if disabled else tk.NORMAL
        style = "Disabled.TButton" if disabled else "TButton"
        self.swap_btn.configure(state=state, style=style)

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
            self.history_warning.pack_forget()
            self._update_minimum_height()
        self.copy_btn.configure(state=tk.NORMAL if self._result_text is not None else tk.DISABLED)
        self.output_text.configure(state=tk.NORMAL)
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert("1.0", text)
        if tag:
            self.output_text.tag_add(tag, "1.0", tk.END)
        self.output_text.configure(state=tk.DISABLED)

    # ========== 其他操作 ==========

    def _do_swap(self):
        if self._active_request is not None:
            return
        src = self.src_var.get()
        tgt = self.tgt_var.get()
        if (
            self._source_display_to_code(src) == "auto"
            or self._target_display_to_code(tgt) == "auto"
        ):
            return

        self.src_var.set(tgt)
        self.tgt_var.set(src)
        self._refresh_swap_button_state()

        new_result = ""
        if self._result_text is not None:
            new_result = self.input_text.get("1.0", "end-1c")
            self.input_text.delete("1.0", tk.END)
            self.input_text.insert("1.0", self._result_text)
        self._set_result(new_result)

        self._on_input_change()
        self._save_config()

    def _do_copy(self):
        if self._result_text is not None:
            self._copy_to_clipboard(self._result_text)

    def _copy_to_clipboard(self, text):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            return False
        if self.clipboard_translate_var.get():
            self._reset_clipboard_baseline()
        return True

    def _do_clear(self):
        self._cancel_auto_translate()
        self._cancel_translation_state()
        self.input_text.delete("1.0", tk.END)
        self._set_result("")
        self._update_char_count()

    # ========== 设置弹窗 ==========

    def _open_settings(self):
        if self._active_request is not None:
            return
        SettingsDialog(
            self.root,
            self.config,
            self._save_config_fields,
            self._on_settings_saved,
            self.config["current_engine"],
            topmost=self.topmost_var.get(),
        )

    def _open_help(self):
        if self.help_window is not None and self.help_window.winfo_exists():
            self.help_window.lift()
            self.help_window.focus_force()
            return

        win = tk.Toplevel(self.root)
        win.withdraw()
        apply_window_icon(win)
        self.help_window = win
        win.title("帮助")
        win.resizable(False, False)
        win.transient(self.root)
        self._apply_child_topmost(win)

        main = ttk.Frame(win, padding=14)
        main.pack(fill=tk.BOTH, expand=True)

        text_frame = ttk.Frame(main)
        text_frame.pack(fill=tk.BOTH, expand=True)

        help_text_widget = tk.Text(
            text_frame,
            wrap=tk.WORD,
            font=FONT,
            width=58,
            height=18,
            relief=tk.SOLID,
            borderwidth=1,
            padx=8,
            pady=8,
        )
        scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, command=help_text_widget.yview)
        help_text_widget.configure(yscrollcommand=scrollbar.set)
        help_text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        help_text_widget.insert("1.0", HELP_TEXT)
        help_text_widget.configure(state=tk.DISABLED)

        button_row = ttk.Frame(main)
        button_row.pack(fill=tk.X, pady=(12, 0))
        ttk.Button(button_row, text="关闭", command=self._close_help).pack(side=tk.RIGHT)
        win.protocol("WM_DELETE_WINDOW", self._close_help)
        center_on_parent(win, self.root, 560, 520)
        win.deiconify()

    def _close_help(self):
        if self.help_window is None:
            return
        try:
            self.help_window.destroy()
        except tk.TclError:
            pass
        self.help_window = None

    def _on_settings_saved(self, fields):
        self.config.update(fields)
        self._sync_ai_names()
        self.clipboard_poll_ms = self.config.get("clipboard_poll_ms", DEFAULT_CLIPBOARD_POLL_MS)
        limit = self.config["history_max_items"]
        if limit != self.history_mgr.max_items:
            # 已排队的操作继续使用提交时的上限。
            self.history_mgr = HistoryManager(self.history_mgr.path, max_items=limit)

        self.engine_combo.configure(values=list(ENGINE_NAMES.values()))
        self.engine_var.set(ENGINE_NAMES[self.config["current_engine"]])
        self._on_input_change()

    def _sync_ai_names(self):
        for key in BUILTIN_ENGINE_CODES:
            name = DEFAULT_ENGINE_NAMES[key]
            ENGINE_NAMES[key] = name

        used = {DEFAULT_ENGINE_NAMES[key] for key in BUILTIN_ENGINE_CODES}
        for key in AI_ENGINE_CODES:
            default = DEFAULT_CONFIG["engines"][key]["name"]
            name = self.config.get("engines", {}).get(key, {}).get("name", "").strip()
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

    def _safe_engine_code(self, code, default=DEFAULT_CONFIG["current_engine"]):
        return code if code in ENGINE_NAMES else default

    def _safe_lang_code(self, code, default="auto"):
        if code not in LANGUAGES:
            return default
        return code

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
        self._skip_next_auto_translate = True

        src_code = self._safe_lang_code(entry.get("source_lang"), default="auto")
        tgt_code = self._safe_lang_code(
            entry.get("target_lang"),
            default=DEFAULT_CONFIG["target_lang"],
        )
        engine = self._safe_engine_code(entry.get("engine"))

        self.src_var.set(self._source_code_to_display(src_code))
        self.tgt_var.set(self._target_code_to_display(tgt_code))
        self._refresh_swap_button_state()
        eng_name = ENGINE_NAMES.get(engine, ENGINE_NAMES[DEFAULT_CONFIG["current_engine"]])
        self.engine_var.set(eng_name)
        self.config["current_engine"] = engine

        self.input_text.delete("1.0", tk.END)
        self.input_text.insert("1.0", entry.get("source_text", ""))

        self._set_result(entry.get("target_text", ""))

        self._on_input_change()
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
