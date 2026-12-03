# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""定义 Tk 控件样式、公共对话框布局和主窗口的复合控件。

ChoiceBox 将显示名称映射到稳定的引擎或语言编号。TextPanes 管理两个文本框和滚动条，
计算分隔条的拖动范围、等量伸缩和两行正文所需的最小高度。
"""

import re
import tkinter as tk
from functools import partial
from tkinter import ttk

from src.config import APP_ICON_PATH, DEFAULT_WINDOW_WIDTH

DIALOG_PADDING = 12
FONT = "RiverControlFont"
FONT_TEXT = "RiverTextFont"
FONT_BOLD = "RiverHeadingFont"

FIELD_BORDER = "#B9C3CC"
FIELD_TEXT = "#202830"
ACCENT_COLOR = "#0078D4"
ERROR_COLOR = "#FF0000"
SUCCESS_COLOR = "#236943"

_NON_ALNUM = re.compile(r"[\W_]+")
_HAN_KANA_RUN = re.compile(
    r"[\u3005\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9f\U00020000-\U0003ffff]+"
)


def setup_style(root):
    # 以系统界面字体为基准，正文与标题比普通控件大一磅。
    system_font = root.tk.splitlist(root.tk.call("font", "actual", "TkDefaultFont"))
    control_size = int(root.tk.call("font", "actual", "TkDefaultFont", "-size")) + 1
    control_font = (*system_font, "-size", control_size)
    reading_font = (*system_font, "-size", control_size + 1)
    root.tk.call("font", "create", FONT, *control_font)
    root.tk.call("font", "create", FONT_TEXT, *reading_font)
    root.tk.call("font", "create", FONT_BOLD, *reading_font, "-weight", "bold")
    style = ttk.Style(root)
    style.configure(".", font=FONT)
    tab_width = root.tk.call("font", "measure", FONT, "0" * 7)
    style.configure("TNotebook", tabposition="nw", mintabwidth=tab_width)
    style.configure("TNotebook.Tab", font=FONT, anchor=tk.CENTER, padding=(0, "2p"))
    style.map("TNotebook.Tab", font=[("selected", (*control_font, "-weight", "bold"))])
    for widget_class in ("Button", "TButton", "TCheckbutton", "TRadiobutton", "TCombobox", "TNotebook"):
        root.option_add(f"*{widget_class}.takeFocus", 0)
    root.option_add("*Menu.font", FONT)
    root.option_add("*TCombobox*Listbox.font", FONT)
    root.option_add("*Text.font", FONT_TEXT)


def style_toolbar(parent):
    """工具栏共用按钮边框，按可用字体返回图钉、齿轮和问号。"""
    families = parent.tk.splitlist(parent.tk.call("font", "families"))
    family = next((name for name in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if name in families), None)
    icon_family = family or parent.tk.call("font", "actual", FONT, "-family")
    font = (icon_family, parent.tk.call("font", "actual", FONT, "-size"))
    style = ttk.Style(parent)
    style.configure("Icon.TButton", font=font, anchor=tk.CENTER, width=0, padding=("4p", "2p"), default=tk.NORMAL)
    style.map("Icon.TButton", font=[("selected", (*font, "bold"))],
              foreground=[("selected", ACCENT_COLOR)], relief=[("selected", tk.SUNKEN)])
    return ("\ue718", "\ue713", "\ue897") if family else ("📌", "⚙", "?")


def apply_window_icon(window):
    try:
        window.iconbitmap(str(APP_ICON_PATH))
    except tk.TclError:
        pass


def set_window_size(window, width, height):
    """按指定宽高显示普通窗口，并遵守窗口管理器的尺寸上限。"""
    if window.tk.call("tk", "windowingsystem") == "x11":
        window.attributes("-zoomed", False)
    elif window.state() == "zoomed":
        window.state("normal")
    max_width, max_height = window.maxsize()
    window.geometry(f"{min(width, max_width)}x{min(height, max_height)}")


def create_dialog(parent, title, topmost):
    window = tk.Toplevel(parent)
    window.withdraw()
    window.title(title)
    window.transient(parent)
    window.attributes("-topmost", topmost)
    apply_window_icon(window)
    return window


def show_dialog(window, parent, height, *, modal=False):
    """沿用主窗口的最小宽度，按内容定最小高度，在父窗口中央打开。"""
    window.update_idletasks()
    min_width, min_height = parent.minsize()[0], window.winfo_reqheight()
    window.minsize(min_width, min_height)
    width, height = max(DEFAULT_WINDOW_WIDTH, min_width), max(height, min_height)
    x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    # 使用虚拟桌面边界，保留左侧或上方副屏的负坐标。
    left, top = window.winfo_vrootx(), window.winfo_vrooty()
    x = max(left, min(x, left + window.winfo_vrootwidth() - width))
    y = max(top, min(y, top + window.winfo_vrootheight() - height))
    window.geometry(f"{width}x{height}+{x}+{y}")
    window.deiconify()
    if modal:
        window.grab_set()
        window.focus_set()


def replace_text(widget, text, tags=()):
    """整段替换算作一次编辑，光标和视图一起回到开头。"""
    widget.edit_separator()
    widget.replace("1.0", "end-1c", text, tags)
    widget.mark_set(tk.INSERT, "1.0")
    widget.yview_moveto(0)


def _prefers_char_wrap(line):
    """只比较字母和数字，空格和标点不影响段落的换行方式。"""
    if line.isascii() or not _HAN_KANA_RUN.search(line):
        return False
    content = _NON_ALNUM.sub("", line)
    other_count = len(_HAN_KANA_RUN.sub("", content))
    return len(content) - other_count > other_count


def update_text_wrap(field, text):
    """汉字或假名占多数的段落按字换行，其余沿用 Text 原生的按词换行。"""
    ranges = []
    lines = () if text.isascii() else text.split("\n")
    for number, line in enumerate(lines, 1):
        if not _prefers_char_wrap(line):
            continue
        start, end = f"{number}.0", f"{number + 1}.0"
        if ranges and ranges[-1] == start:
            ranges[-1] = end
        else:
            ranges.extend((start, end))

    # 连续段落共用一个标签范围；编辑未改变范围时，避免重新排版。
    if ranges != list(map(str, field.tag_ranges("char_wrap"))):
        field.tag_remove("char_wrap", "1.0", tk.END)
        if ranges:
            field.tag_add("char_wrap", *ranges)


def text_selection(field):
    """返回正文选区，排除 Tk 在最后一行末尾附加的换行。"""
    bounds = field.tag_ranges(tk.SEL)
    if bounds:
        start, end = bounds
        if field.compare(end, "==", tk.END):
            end = "end-1c"
        if field.compare(start, "<", end):
            return start, end
    return ()


def bind_edit_menu(*fields):
    """同一窗口的文本框共用右键菜单，编辑操作沿用 Tk 的快捷键事件。"""
    menu = tk.Menu(fields[0].winfo_toplevel(), tearoff=False)

    def popup(event, actions):
        field = event.widget
        field.focus_set()
        if isinstance(field, ttk.Entry):
            selected = field.selection_present()
            if not selected:
                field.icursor(f"@{event.x}")
        else:
            selected = text_selection(field)
            if not selected:
                field.mark_set(tk.INSERT, f"@{event.x},{event.y}")
        menu.delete(0, tk.END)
        for label, action, allowed in actions:
            enabled = allowed and (selected or action not in ("<<Cut>>", "<<Copy>>"))
            menu.add_command(label=label, command=partial(field.event_generate, action),
                             state=tk.NORMAL if enabled else tk.DISABLED)
        menu.tk_popup(event.x_root, event.y_root)

    for field in fields:
        editable = str(field.cget("state")) == tk.NORMAL
        copyable = not (isinstance(field, ttk.Entry) and field.cget("show"))
        actions = (
            ("剪切", "<<Cut>>", editable and copyable), ("复制", "<<Copy>>", copyable),
            ("粘贴", "<<Paste>>", editable), ("全选", "<<SelectAll>>", True),
        )
        for _, action, allowed in actions:
            if not allowed:
                field.bind(action, lambda _: "break")
        field.bind("<<ContextMenu>>", partial(popup, actions=actions))


def add_footer_button(parent, column, text, command, *, min_chars=7):
    """同一底栏的按钮按最长标题等宽，随主题字体定高。"""
    button = ttk.Button(parent, text=text, command=command, width=-min_chars)
    parent.columnconfigure(column, uniform="actions")
    button.grid(row=0, column=column, sticky=tk.EW, padx=(4, 0) if column else (0, 4))
    return button


class StatusLabel(ttk.Label):
    """保留完整提示，让 Tk 按可用宽度从右侧裁剪。"""

    def __init__(self, parent):
        super().__init__(parent, width=1, anchor=tk.W)

    def set(self, message, foreground=""):
        self.configure(text=" ".join(message.splitlines()), foreground=foreground)


class ChoiceBox(ttk.Combobox):
    """向用户显示名称，向调用方提供稳定的配置键。"""

    def __init__(self, parent, choices, selected):
        super().__init__(parent, state="readonly", font=FONT, width=9, exportselection=False)
        self.set_choices(choices, selected)

    def set_choices(self, choices, selected):
        self._codes = tuple(choices)
        self.configure(values=tuple(choices.values()))
        self.select(selected)

    def select(self, code):
        # 老历史可能使用已移除的键，第一项是该控件的默认选择。
        self.current(self._codes.index(code) if code in self._codes else 0)

    @property
    def code(self):
        return self._codes[max(self.current(), 0)]


def add_scrollable_field(parent, row, widget_type, **options):
    """让正文控件和滚动条共用一圈细边框。"""
    field = tk.Frame(parent, background=FIELD_BORDER, borderwidth=1)
    field.grid(row=row, column=0, sticky="nsew")
    parent.columnconfigure(0, weight=1)
    parent.rowconfigure(row, weight=1)
    # 正文和滚动条与外框同级，拖动分隔条时 Tk 在一次布局中移动并缩放它们。
    widget = widget_type(parent, **options)
    scrollbar = ttk.Scrollbar(parent, command=widget.yview)
    widget.configure(yscrollcommand=scrollbar.set)
    widget.grid(row=row, column=0, sticky="nsew", padx=(1, 1 + scrollbar.winfo_reqwidth()), pady=1)
    scrollbar.place(in_=field, relx=1, anchor=tk.NE, relheight=1)
    return widget


class TextPanes(ttk.Frame):
    """管理原文与译文的等量伸缩，工具栏内容由主窗口填充。"""

    def __init__(self, parent):
        super().__init__(parent)
        text_options = dict(width=1, height=2, wrap=tk.WORD, borderwidth=0, highlightthickness=0,
                            padx="4p", pady="1.5p", foreground=FIELD_TEXT, insertbackground=FIELD_TEXT)
        self.header = ttk.Frame(self)
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.input_text = add_scrollable_field(self, 1, tk.Text, undo=True, maxundo=100,
                                               background="#FFFDF7", **text_options)
        self.sash = ttk.Frame(self, height=10, cursor="sb_v_double_arrow")
        self.sash.grid(row=2, column=0, sticky="ew")
        self.output_header = ttk.Frame(self)
        self.output_header.grid(row=3, column=0, sticky="ew", pady=(0, 4))
        self.output_text = add_scrollable_field(self, 4, tk.Text, state=tk.DISABLED,
                                                background="#F3F7FB", **text_options)
        for field in (self.input_text, self.output_text):
            field.tag_configure("char_wrap", wrap=tk.CHAR)

        self._split_difference = 0
        for button in (1, 2):
            self.sash.bind(f"<ButtonPress-{button}>", self._start_sash_drag)
            self.sash.bind(f"<B{button}-Motion>", self._drag_text_sash)
            self.sash.bind(f"<ButtonRelease-{button}>", self._drag_text_sash)

    @property
    def source_text(self):
        """保留用户输入的换行，只排除 Tk 自动附加的最后一个换行。"""
        return self.input_text.get("1.0", "end-1c")

    def set_initial_minimum_size(self):
        window = self.winfo_toplevel()
        window.update_idletasks()
        self._pane_min_height = self.winfo_reqheight()
        window.minsize(window.winfo_reqwidth(), window.winfo_reqheight())
        self.bind("<Configure>", self._on_pane_resize)

    def _start_sash_drag(self, event):
        self._drag_origin = event.y_root, self._split_difference

    def _drag_text_sash(self, event):
        start_y, difference = self._drag_origin
        self._set_text_split(difference + 2 * (event.y_root - start_y))

    def _on_pane_resize(self, event):
        self._set_text_split(self._split_difference)

    def _set_text_split(self, difference):
        extra = max(0, self.winfo_height() - self._pane_min_height)
        difference = max(-extra, min(extra, difference))
        if difference != self._split_difference:
            self._split_difference = difference
            self.rowconfigure(1, pad=max(0, difference))
            self.rowconfigure(4, pad=max(0, -difference))
