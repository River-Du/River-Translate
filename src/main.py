# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""创建 Tk 主窗口，协调原文输入、翻译请求和译文操作。

TranslatorApp 将按钮、输入停顿和新复制的文本接入同一翻译流程，跟踪当前请求和待译原文。
请求完成后由主窗口核对原文，决定是否显示译文、复制结果和写入历史。
"""

import copy
import sys
import tkinter as tk
from datetime import datetime
from functools import partial
from pathlib import Path
from tkinter import ttk

# 直接运行 src/main.py 时，包的父目录才需要加入搜索路径。
if __name__ == "__main__" and not __package__ and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import LANGUAGES, MAX_ENGINE_MAX_CHARS, engine_names
from src.desktop import ClipboardMonitor, configure_windows_process
from src.settings import SettingsDialog
from src.storage import ConfigManager, HistoryManager
from src.tasks import WindowTasks
from src.translator import AuthError, TranslationRequest
from src.updates import confirm_update_startup
from src.views import HistoryDialog, open_help
from src.widgets import FONT_BOLD, FONT_BTN, WINDOW_WIDTH, ChoiceBox, TextPanes, apply_window_icon, setup_style

APP_DISPLAY_NAME = "River Translate"
APP_VERSION = "V1.5.1"
TARGET_LANGUAGE_DISPLAY = {**LANGUAGES, "auto": "自动中英"}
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
    "「自动翻译」在停止输入后翻译，打开设置可取消本次等待。等待时间可在「设置 → 通用」调整。\n"
    "「译后复制」在翻译成功后将译文放入剪贴板。点击图钉可切换窗口置顶，浅蓝底色表示已置顶。\n\n"
    "【历史与配置】\n"
    "双击记录可恢复原文、译文、语言和引擎。选中一条后点击「删除」或按 Delete 可删除该条记录。\n"
    "将历史记录上限设为 0 可暂停记录并保留已有历史。\n"
    "「设置 → 配置文件」打开 user_data 目录，其中可能包含 API Key 和翻译文本。\n\n"
    "【更新】\n"
    "点击下方「检查更新」查看结果。Windows x64 目录版可下载并重启，其他版本可打开发布页手动升级。\n\n"
    "项目地址  https://github.com/River-Du/River-Translate"
)


class TranslatorApp:
    def __init__(self):
        configure_windows_process()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(f"{APP_DISPLAY_NAME}  {APP_VERSION}")
        self.root.geometry(f"{WINDOW_WIDTH}x640")
        apply_window_icon(self.root)

        # 配置 & 历史
        self.config_mgr = ConfigManager()
        self.config = self.config_mgr.load()
        self._network = WindowTasks(self.root)
        self._config_tasks = WindowTasks(self.root, ordered=True)
        self.history_mgr = HistoryManager(max_items=self.config["history_max_items"])
        self._history_tasks = WindowTasks(self.root, ordered=True)
        self._history_save = None
        self._clipboard = ClipboardMonitor(self.root, self._translate_clipboard_text)

        self._config_tasks.submit(self.config_mgr.save, copy.deepcopy(self.config))

        # 运行时状态
        self._closed = False
        self._active_request = None
        self._auto_translate_job = None
        self._settings_window = None
        self.help_window = None
        self._pending_text = None
        self._result_text = None

        # 建 UI
        setup_style(self.root)
        self._setup_ui()
        self._update_char_count()
        self.editor.update_minimum_size()
        self.root.bind("<Escape>", self._on_global_clear)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.deiconify()

        # 加载完毕后应用置顶 + 聚焦输入框
        self.root.after(80, self._apply_topmost_on_start)
        self.root.after(120, self.input_text.focus_set)
        self._update_clipboard_polling()
        confirm_update_startup()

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
            self.root, value=self.config["clipboard_translate"]
        )
        ttk.Checkbutton(opt_frame, text="复制即译",
                        variable=self.clipboard_translate_var,
                        state=tk.NORMAL if self._clipboard.supported else tk.DISABLED,
                        command=self._on_clipboard_translate_toggle).grid(row=0, column=0, sticky=tk.W)

        self.auto_translate_var = tk.BooleanVar(self.root, value=self.config["auto_translate"])
        ttk.Checkbutton(opt_frame, text="自动翻译",
                        variable=self.auto_translate_var,
                        command=self._on_auto_translate_toggle).grid(row=1, column=0, sticky=tk.W, pady=(2, 0))

        self.auto_copy_var = tk.BooleanVar(self.root, value=self.config["auto_copy"])
        ttk.Checkbutton(opt_frame, text="译后复制",
                        variable=self.auto_copy_var,
                        command=self._save_config).grid(row=0, column=1, padx=(14, 0))

        # ---- 引擎、设置和置顶 ----
        engine_frame = ttk.Frame(main)
        engine_frame.pack(fill=tk.X, pady=(0, 8))

        engine_label = ttk.Label(engine_frame, text="引擎：")
        engine_label.pack(side=tk.LEFT)
        self.engine_combo = ChoiceBox(engine_frame, engine_names(self.config), self.config["current_engine"],
                                      width=9, on_select=self._on_selection_change)
        self.engine_combo.pack(side=tk.LEFT)

        self.topmost_var = tk.BooleanVar(self.root, value=self.config["always_on_top"])
        self.topmost_btn = ttk.Checkbutton(
            engine_frame, text="📌", width=3, style="TButton",
            variable=self.topmost_var, command=self._toggle_topmost,
        )

        self.help_btn = ttk.Button(engine_frame, text="❔", width=3, command=self._open_help)
        self.help_btn.pack(side=tk.RIGHT)
        self.settings_btn = ttk.Button(engine_frame, text="⚙", width=3, command=self._open_settings)
        self.settings_btn.pack(side=tk.RIGHT, padx=(0, 4))
        self.topmost_btn.pack(side=tk.RIGHT, padx=(0, 6))

        # ---- 分隔 ----
        ttk.Separator(main, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(0, 6))

        # ---- 输入/输出区域 ----
        self.editor = TextPanes(main)
        self.editor.pack(fill=tk.BOTH, expand=True)
        in_header = self.editor.input_header
        input_label = ttk.Label(in_header, text="原文", font=FONT_BOLD)
        label_gap = max(0, engine_label.winfo_reqwidth() - input_label.winfo_reqwidth())
        input_label.pack(side=tk.LEFT, padx=(0, label_gap))
        self.src_combo = ChoiceBox(in_header, LANGUAGES, self.config["source_lang"],
                                   width=7, on_select=self._on_selection_change)
        self.src_combo.pack(side=tk.LEFT)

        self.swap_btn = ttk.Button(in_header, text="⇄", width=0, command=self._do_swap)
        self.swap_btn.pack(side=tk.LEFT, padx=4)

        self.tgt_combo = ChoiceBox(in_header, TARGET_LANGUAGE_DISPLAY, self.config["target_lang"],
                                   width=7, on_select=self._on_selection_change)
        self.tgt_combo.pack(side=tk.LEFT)

        self.char_label = ttk.Label(in_header, width=11, anchor=tk.E, foreground="gray")
        self.char_label.pack(side=tk.RIGHT)

        # ---- 输入框 ----
        self.input_text = self.editor.input_text
        self.input_text.bind("<<Modified>>", self._on_text_modified)
        self.input_text.bind("<Shift-Return>", self._on_input_newline)
        self.input_text.bind("<Control-Return>", self._on_input_newline)
        self.input_text.bind("<Return>", self._on_input_enter)

        # ---- 输出区域头（标签 + 操作按钮） ----
        out_header = self.editor.output_header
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

        self.output_text = self.editor.output_text
        self.output_text.tag_configure("error", foreground="#CC0000")
        self.output_text.tag_configure("loading", foreground="#888888")

    # ========== 快捷键 ==========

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
        self._network.close()
        self.root.destroy()

    # ========== 语言/引擎切换 ==========

    def _on_selection_change(self):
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
        if auto_translate and self.auto_translate_var.get() and self._settings_window is None:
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
            self.root.after_cancel(self._auto_translate_job)
            self._auto_translate_job = None

    def _cancel_translation_state(self):
        self._pending_text = None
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
        enabled = not self._closed and self._settings_window is None and self.clipboard_translate_var.get()
        self._clipboard.configure(self.config["clipboard_poll_ms"] if enabled else None)

    def _translate_clipboard_text(self, text):
        if not text.strip():
            return
        if text == self.input_text.get("1.0", "end-1c"):
            return

        self.input_text.replace("1.0", "end-1c", text)
        self._on_input_change(auto_translate=False)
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

    def _save_config_fields(self, fields, on_done=None):
        return self._config_tasks.submit(self.config_mgr.save_fields, fields, on_done=on_done)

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

        request = TranslationRequest.from_config(text, self.config)
        self._set_active_request(request)
        self._set_output_message("翻译中...")
        self._network.submit(request.translate, on_done=partial(self._on_translated, request))

    def _on_translated(self, request, future):
        if request is not self._active_request:
            return
        if request.text != self.input_text.get("1.0", "end-1c").strip():
            self._set_output_message("输入内容已更改，已忽略本次翻译结果")
        else:
            try:
                result = future.result()
            except AuthError as error:
                self._set_output_message(str(error) or "请先配置 API 密钥", error=True)
            except Exception as error:
                self._set_output_message(f"错误: {error}", error=True)
            else:
                self._set_result(result)
                if self.auto_copy_var.get():
                    self._do_copy()
                if self.history_mgr.max_items:
                    self._save_history(request, result)

        self._set_active_request(None)
        if self._pending_text is not None:
            self.root.after(0, self._run_pending_translation, self._pending_text)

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

    def _run_pending_translation(self, text):
        if self._active_request is None and text == self._pending_text:
            self._pending_text = None
            if text == self.input_text.get("1.0", "end-1c").strip():
                self._do_translate()

    def _set_active_request(self, request):
        self._active_request = request
        translating = request is not None
        controls = tk.DISABLED if translating else tk.NORMAL
        self.settings_btn.configure(state=controls)
        self.swap_btn.configure(state=controls)
        for combo in (self.engine_combo, self.src_combo, self.tgt_combo):
            combo.configure(state=tk.DISABLED if translating else "readonly")
        if translating:
            label, color, pressed = "终止翻译", "#D83B01", "#A4262C"
        else:
            label, color, pressed = "翻译", "#0078D4", "#106EBE"
        self.translate_btn.configure(text=label, bg=color, activebackground=pressed)

    def _set_output_message(self, msg, error=False):
        self._result_text = None
        tag = "error" if error else "loading"
        self._replace_output(msg, tag=tag)

    def _set_result(self, text):
        self._result_text = text if text.strip() else None
        self._replace_output(text)

    def _replace_output(self, text, tag=None):
        self._history_save = None
        self.editor.set_notice()
        self.copy_btn.configure(state=tk.NORMAL if self._result_text is not None else tk.DISABLED)
        self.output_text.configure(state=tk.NORMAL)
        self.output_text.replace("1.0", "end-1c", text, (tag,) if tag else ())
        self.output_text.configure(state=tk.DISABLED)

    # ========== 其他操作 ==========

    def _do_swap(self):
        if self._active_request is not None:
            return
        src = self.src_combo.code
        tgt = self.tgt_combo.code
        self.src_combo.select(tgt)
        self.tgt_combo.select(src)

        if self._result_text is not None:
            self.input_text.replace("1.0", "end-1c", self._result_text)
        self._set_result("")
        self._on_selection_change()

    def _do_copy(self):
        if self._result_text is not None:
            self._copy_to_clipboard(self._result_text)

    def _copy_to_clipboard(self, text):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            return
        self._clipboard.mark_current()

    def _do_clear(self):
        self._cancel_translation_state()
        self.input_text.delete("1.0", tk.END)
        self._set_result("")
        self._on_input_change(auto_translate=False)

    # ========== 设置弹窗 ==========

    def _open_settings(self):
        if self._active_request is not None or self._settings_window is not None:
            return
        self._cancel_auto_translate()
        self._pending_text = None
        settings = SettingsDialog(
            self.root,
            self.config,
            self._network,
            self._save_config_fields,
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
            self.help_window.focus_force()
            return

        self.help_window = open_help(self.root, HELP_TEXT, APP_VERSION, self._network,
                                     self._on_close, topmost=self.topmost_var.get())

    def _on_settings_saved(self, fields):
        self.config.update(fields)
        limit = self.config["history_max_items"]
        if limit != self.history_mgr.max_items:
            # 已排队的操作继续使用提交时的上限。
            self.history_mgr = HistoryManager(self.history_mgr.path, max_items=limit)

        self.engine_combo.set_choices(engine_names(self.config), self.config["current_engine"])
        self._update_char_count()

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
        self.engine_combo.select(entry.get("engine"))
        self.src_combo.select(entry.get("source_lang"))
        self.tgt_combo.select(entry.get("target_lang"))
        self.input_text.replace("1.0", "end-1c", entry.get("source_text", ""))

        self._set_result(entry.get("target_text", ""))

        self._save_config()
        self._on_input_change(auto_translate=False)

    # ========== 运行 ==========

    def run(self):
        self.root.mainloop()


# ============================================================
#  入口
# ============================================================
if __name__ == "__main__":
    app = TranslatorApp()
    app.run()
