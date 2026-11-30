# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""定义 Tk 控件样式、公共对话框布局和主窗口的复合控件。

ChoiceBox 将显示名称映射到稳定的引擎或语言编号。TextPanes 管理两个文本框和滚动条，
计算分隔条的拖动范围、等量伸缩和两行正文所需的最小高度。
"""

import tkinter as tk
from tkinter import font, ttk

from src.config import APP_ICON_PATH

WINDOW_WIDTH = 600
FONT = ("Microsoft YaHei UI", 11)
FONT_BOLD = ("Microsoft YaHei UI", 11, "bold")
FONT_BTN = ("Microsoft YaHei UI", 13, "bold")

FIELD_BORDER = "#B9C3CC"
FIELD_FOCUS_BORDER = "#6487A6"
CONTROL_FOREGROUND = "#343A40"
DISABLED_FOREGROUND = "#898E93"
CONTROL_HEIGHT = 36


def setup_style(root):
    style = ttk.Style(root)
    for theme in ("vista", "clam", "default"):
        if theme in style.theme_names():
            style.theme_use(theme)
            break
    for control in ("TButton", "TCheckbutton", "TRadiobutton", "TCombobox"):
        style.configure(control, font=FONT, foreground=CONTROL_FOREGROUND)
        style.map(control, foreground=[("disabled", DISABLED_FOREGROUND)])
    style.configure("TCheckbutton", padding=(2, 0))
    extra = max(0, CONTROL_HEIGHT - font.Font(root=root, font=FONT).metrics("linespace") - 4)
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
    root.option_add("*TCombobox*Listbox.font", FONT)
    root.option_add("*TCombobox*Listbox.foreground", CONTROL_FOREGROUND)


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


def show_dialog(window, parent, width, height, *, modal=False):
    """以控件所需尺寸为下限，在父窗口中央打开对话框。"""
    window.update_idletasks()
    min_width, min_height = window.winfo_reqwidth(), window.winfo_reqheight()
    window.minsize(min_width, min_height)
    width, height = max(width, min_width), max(height, min_height)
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


class StatusText(ttk.Frame):
    """固定显示两行的只读提示，较长时可滚动查看。"""

    def __init__(self, parent):
        super().__init__(parent)
        style = ttk.Style(self)
        self.text = tk.Text(self, width=1, height=2, font=FONT, wrap=tk.WORD, state=tk.DISABLED,
                            borderwidth=0, highlightthickness=0, takefocus=False, cursor="arrow",
                            background=style.lookup("TFrame", "background") or None,
                            foreground=style.lookup("TLabel", "foreground") or None)
        scrollbar = ttk.Scrollbar(self, command=self.text.yview, takefocus=True)
        # 正文决定高度，始终为滚动条留出同样的宽度。
        self.text.pack(fill=tk.X, padx=(0, scrollbar.winfo_reqwidth()))

        def on_scroll(first, last):
            scrollbar.set(first, last)
            if float(first) > 0 or float(last) < 1:
                scrollbar.place(relx=1, anchor=tk.NE, relheight=1)
            else:
                scrollbar.place_forget()

        self.text.configure(yscrollcommand=on_scroll)

    def set(self, message, foreground=None):
        self.text.configure(state=tk.NORMAL, foreground=foreground)
        replace_text(self.text, message)
        self.text.configure(state=tk.DISABLED)

    def get(self):
        return self.text.get("1.0", "end-1c")


class ChoiceBox(ttk.Combobox):
    """向用户显示名称，向调用方提供稳定的配置键。"""

    def __init__(self, parent, choices, selected, width, on_select):
        super().__init__(parent, state="readonly", style="Compact.TCombobox", font=FONT, width=width)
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


class TextPanes(ttk.Frame):
    """两个等量伸缩的文本框，标题栏由主窗口填充。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.input_header = ttk.Frame(self)
        self.input_header.grid(row=0, column=0, sticky="ew", pady=(0, 2))
        self.input_text = _add_text_box(self, 1, undo=True, background="#FFFDF7")
        self.sash = ttk.Frame(self, height=10, cursor="sb_v_double_arrow")
        self.sash.grid(row=2, column=0, sticky="ew")
        self.output_header = ttk.Frame(self)
        self.output_header.grid(row=3, column=0, sticky="ew", pady=(0, 2))
        self.notice = ttk.Label(self, foreground="#9A4300")
        self.output_text = _add_text_box(self, 5, state=tk.DISABLED, background="#F3F7FB")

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
