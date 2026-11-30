# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""定义 Tk 控件样式、公共对话框布局和主窗口的复合控件。

ChoiceBox 将显示名称映射到稳定的引擎或语言编号。TextPanes 管理两个文本框和滚动条，
计算分隔条的拖动范围、等量伸缩和两行正文所需的最小高度。
"""

import tkinter as tk
from tkinter import ttk

from src.config import APP_ICON_PATH

WINDOW_WIDTH = 600
DIALOG_PADDING = 12
FONT = "RiverControlFont"
FONT_TEXT = "RiverTextFont"
FONT_BOLD = "RiverHeadingFont"

FIELD_BORDER = "#B9C3CC"
FIELD_FOCUS_BORDER = "#6487A6"
WARNING_COLOR = "#9A4300"
ERROR_COLOR = "#CC0000"


def setup_style(root):
    style = ttk.Style(root)
    # 以系统界面字体为基准，正文与标题比普通控件大一磅。
    system_font = root.tk.splitlist(root.tk.call("font", "actual", "TkDefaultFont"))
    control_size = int(root.tk.call("font", "actual", "TkDefaultFont", "-size")) + 1
    reading_size = control_size + 1
    root.tk.call("font", "create", FONT, *system_font, "-size", control_size)
    root.tk.call("font", "create", FONT_TEXT, *system_font, "-size", reading_size)
    root.tk.call("font", "create", FONT_BOLD, *system_font, "-size", reading_size, "-weight", "bold")
    style.configure(".", font=FONT)
    root.option_add("*TCombobox*Listbox.font", FONT)
    root.option_add("*Text.font", FONT_TEXT)

    # 只读框聚焦时沿用普通配色。ttk 会替换整张状态表，因此保留主题的其余规则。
    readonly = ("readonly",)
    foreground = style.lookup("TCombobox", "foreground", readonly)
    background = (style.lookup("TCombobox", "fieldbackground", readonly)
                  or style.lookup("TCombobox", "selectbackground", readonly))
    for option, color in (("foreground", foreground), ("fieldbackground", background), ("focusfill", background)):
        rules = style.map("TCombobox", option)
        if any("focus" in rule[:-1] for rule in rules):
            focused = ("!disabled", "readonly", "focus", color)
            style.map("Choice.TCombobox", **{option: [focused, *rules]})

    surface = style.lookup("TFrame", "background")
    style.element_create("Soft.field", "from", "clam", "field")

    # 底色与焦点分层，让主题继续绘制键盘焦点并按字体决定按钮大小。
    tool_padding = ("Toolbutton.padding", {"children": [("Toolbutton.label", {})]})
    style.layout("Toolbutton", [("Soft.field", {}), ("Toolbutton.focus", {"children": [tool_padding]})])
    style.configure("Toolbutton", anchor=tk.CENTER, fieldbackground=surface,
                    lightcolor=surface, bordercolor=surface)
    tool_colors = (
        ("pressed", "#B9D2E4", "#86A7C0"),
        ("selected", "#CDDFEC", "#96AFC2"),
        ("active", "#E8EFF4", "#C6D3DD"),
    )
    tool_fill = [("!disabled", state, color) for state, color, _ in tool_colors]
    style.map("Toolbutton", fieldbackground=tool_fill, lightcolor=tool_fill,
              bordercolor=[("!disabled", state, edge) for state, _, edge in tool_colors],
              foreground=[("!disabled", state, "#24455D") for state, *_ in tool_colors])


def apply_window_icon(window):
    if not APP_ICON_PATH.exists():
        return
    try:
        window.iconbitmap(str(APP_ICON_PATH))
    except tk.TclError:
        pass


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
    width, height = max(WINDOW_WIDTH, min_width), max(height, min_height)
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


def replace_text(widget, text, tags=()):
    """装入整段文本，让光标和视图一起回到开头。"""
    widget.replace("1.0", "end-1c", text, tags)
    widget.mark_set(tk.INSERT, "1.0")
    widget.yview_moveto(0)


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

    def set(self, message, foreground=None):
        self.configure(text=" ".join(message.splitlines()), foreground=foreground)

    def get(self):
        return self.cget("text")


class ChoiceBox(ttk.Combobox):
    """向用户显示名称，向调用方提供稳定的配置键。"""

    def __init__(self, parent, choices, selected, width, on_select):
        super().__init__(parent, state="readonly", style="Choice.TCombobox", font=FONT, width=width)
        self.set_choices(choices, selected)

        def notify_change(event):
            self.selection_clear()
            index = self.current()
            if index != self._selected_index:
                self._selected_index = index
                on_select()

        self.bind("<<ComboboxSelected>>", notify_change)

    def set_choices(self, choices, selected):
        self._codes = tuple(choices)
        self.configure(values=tuple(choices.values()))
        self.select(selected)

    def select(self, code):
        # 老历史可能使用已移除的键，第一项是该控件的默认选择。
        self._selected_index = self._codes.index(code) if code in self._codes else 0
        self.current(self._selected_index)

    @property
    def code(self):
        return self._codes[max(self.current(), 0)]


def add_scrollable_field(parent, row, widget_type, **options):
    """将正文控件和滚动条放入同一个会随焦点变色的细边框。"""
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
    widget.bind("<FocusIn>", lambda _: field.configure(background=FIELD_FOCUS_BORDER))
    widget.bind("<FocusOut>", lambda _: field.configure(background=FIELD_BORDER))
    return widget


class TextPanes(ttk.Frame):
    """两个等量伸缩的文本框，标题栏由主窗口填充。"""

    def __init__(self, parent):
        super().__init__(parent)
        text_options = dict(width=1, height=2, wrap=tk.WORD, borderwidth=0, highlightthickness=0, padx=6)
        self.input_header = ttk.Frame(self)
        self.input_header.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.input_text = add_scrollable_field(self, 1, tk.Text, undo=True, background="#FFFDF7", **text_options)
        self.sash = ttk.Frame(self, height=10, cursor="sb_v_double_arrow")
        self.sash.grid(row=2, column=0, sticky="ew")
        self.output_header = ttk.Frame(self)
        self.output_header.grid(row=3, column=0, sticky="ew", pady=(0, 4))
        self.notice = ttk.Label(self, foreground=WARNING_COLOR)
        self.output_text = add_scrollable_field(self, 5, tk.Text, state=tk.DISABLED,
                                                background="#F3F7FB", **text_options)

        self._split_difference = 0
        self._pane_min_height = 0
        self.bind("<Configure>", self._on_pane_resize)
        for button in (1, 2):
            self.sash.bind(f"<ButtonPress-{button}>", self._start_sash_drag)
            self.sash.bind(f"<B{button}-Motion>", self._drag_text_sash)
            self.sash.bind(f"<ButtonRelease-{button}>", self._drag_text_sash)

    def set_notice(self, message=""):
        if message:
            self.notice.configure(text=message)
            self.notice.grid(row=4, column=0, sticky="w", pady=(0, 2))
        elif self.notice.winfo_manager():
            self.notice.grid_remove()
        else:
            return
        self.update_minimum_size()

    def update_minimum_size(self):
        window = self.winfo_toplevel()
        window.update_idletasks()
        # 拖动产生的行间距属于可分配空间，不计入两行正文所需的最小高度。
        padding = abs(self._split_difference)
        self._pane_min_height = self.winfo_reqheight() - padding
        window.minsize(window.winfo_reqwidth(), window.winfo_reqheight() - padding)
        self._set_text_split(self._split_difference)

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
            self.rowconfigure(5, pad=max(0, -difference))
