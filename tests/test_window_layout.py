"""在真实 Tk 窗口中调整尺寸和拖动分隔条，检查控件对齐、两框等量伸缩、两行最小高度和高缩放布局。"""

from tkinter import font, ttk

from src.settings import SettingsDialog
from src.widgets import ERROR_COLOR, FIELD_BORDER, FIELD_FOCUS_BORDER, WARNING_COLOR
from tests.app_case import TranslatorAppTestCase


class WindowLayoutTests(TranslatorAppTestCase):
    def setUp(self):
        super().setUp()
        self.root = self.app.root
        self.root.attributes("-alpha", 0)
        self.root.deiconify()
        self.root.update()

    def resize(self, height, width=600):
        self.root.geometry(f"{width}x{height}")
        self.root.update()
        return self.app.input_text.winfo_height(), self.app.output_text.winfo_height()

    def test_startup_focus_respects_the_users_first_click(self):
        self.app.output_text.focus_force()
        self.root.after(200, self.root.quit)
        self.root.mainloop()
        self.assertEqual(self.root.focus_get(), self.app.output_text)

    def test_controls_and_reading_text_use_adjacent_font_sizes(self):
        def size(spec):
            return font.Font(root=self.root, font=spec).actual("size")

        control = size(ttk.Style(self.root).lookup("TButton", "font"))
        self.assertEqual(size(self.app.src_combo.cget("font")), control)
        for widget in (self.app.input_text, self.app.output_text, self.app.translate_btn):
            self.assertEqual(size(widget.cget("font")), control + 1)

    def test_language_controls_align_and_fit_at_minimum_width(self):
        app = self.app
        width, height = self.root.minsize()
        self.resize(height, width)
        self.assertEqual(app.engine_combo.winfo_rootx(), app.src_combo.winfo_rootx())
        for control in (app.swap_btn, app.tgt_combo):
            self.assertEqual(control.winfo_rooty(), app.src_combo.winfo_rooty())
            self.assertEqual(control.winfo_height(), app.src_combo.winfo_height())
        self.assertLessEqual(
            app.tgt_combo.winfo_rootx() + app.tgt_combo.winfo_width(), app.char_label.winfo_rootx()
        )
        style = ttk.Style(self.root)
        native_layout = style.layout("TCombobox")
        for combo in (app.engine_combo, app.src_combo, app.tgt_combo):
            self.assertTrue(combo.instate(["readonly"]))
            self.assertEqual(style.layout(combo.cget("style") or combo.winfo_class()), native_layout)
            for index, label in enumerate(combo["values"]):
                with self.subTest(label=label):
                    combo.current(index)
                    self.root.update_idletasks()
                    self.assertEqual(combo.xview(), (0.0, 1.0))

    def test_selecting_a_choice_keeps_keyboard_focus_and_normal_colors(self):
        lookup = ttk.Style(self.root).lookup
        native = "TCombobox"
        readonly = ("readonly",)
        field = lookup(native, "fieldbackground", readonly) or lookup(native, "selectbackground", readonly)
        for combo in (self.app.engine_combo, self.app.src_combo, self.app.tgt_combo):
            with self.subTest(combo=combo):
                combo.focus_force()
                combo.current(1)
                combo.event_generate("<<ComboboxSelected>>")
                self.root.update()
                self.assertTrue(combo.instate(["readonly", "focus"]))
                name = combo.cget("style") or native
                self.assertEqual(lookup(name, "foreground", combo.state()),
                                 lookup(native, "foreground", readonly))
                for option in ("focusfill", "fieldbackground"):
                    self.assertIn(lookup(name, option, combo.state()), ("", field))
                self.assertEqual(lookup(name, "foreground", ("disabled",)),
                                 lookup(native, "foreground", ("disabled",)))

    def test_toolbar_buttons_align_and_the_pin_reflects_its_setting(self):
        app = self.app
        buttons = (app.topmost_btn, app.settings_btn, app.help_btn)
        self.assertEqual(len({(b.winfo_rooty(), b.winfo_width(), b.winfo_height()) for b in buttons}), 1)
        style = ttk.Style(self.root)
        name = app.topmost_btn.cget("style")
        selected = style.lookup(name, "fieldbackground", ("selected",))
        self.assertNotEqual(selected, style.lookup(name, "fieldbackground", ("active",)))
        self.assertEqual(selected, style.lookup(name, "fieldbackground", ("active", "selected")))
        original = app.topmost_var.get()
        for pinned in (not original, original):
            app.topmost_btn.invoke()
            self.assertEqual(app.topmost_var.get(), pinned)
            self.assertEqual(app.topmost_btn.instate(["selected"]), pinned)

    def test_footer_fits_one_row_and_stays_in_place_while_translating(self):
        button = self.app.translate_btn
        bar = button.master
        options = [w for w in bar.winfo_children() if isinstance(w, ttk.Checkbutton)]
        self.assertEqual([w.cget("text") for w in options], ["自动翻译", "复制即译", "译后复制"])
        controls = [button, *options]
        self.app.input_text.insert("1.0", "example")
        width, height = self.root.minsize()
        for window_width in (width, width + 200):
            self.resize(height, window_width)
            self.assertEqual(button.winfo_x(), 0)
            self.assertEqual(options[-1].winfo_x() + options[-1].winfo_width(), bar.winfo_width())
            for w in controls:
                self.assertEqual(w.winfo_width(), w.winfo_reqwidth())
                self.assertLessEqual(abs(2 * w.winfo_y() + w.winfo_height() - bar.winfo_height()), 1)
            for left, right in zip(controls, controls[1:]):
                self.assertLess(left.winfo_x() + left.winfo_width(), right.winfo_x())

            layout = [w.winfo_geometry() for w in controls]
            for label in ("终止", "翻译"):
                button.invoke()
                self.root.update()
                self.assertEqual(button.cget("text"), label)
                self.assertEqual([w.winfo_geometry() for w in controls], layout)

    def test_character_counter_warns_before_the_limit_and_marks_overflow(self):
        app = self.app
        app.config["engines"][app.engine_combo.code]["max_chars"] = 100
        for count, color in ((84, "gray"), (85, WARNING_COLOR), (100, WARNING_COLOR), (101, ERROR_COLOR)):
            with self.subTest(count=count):
                app.input_text.replace("1.0", "end-1c", "字" * count)
                self.root.update()
                self.assertEqual(app.char_label.cget("text"), str(count))
                self.assertEqual(str(app.char_label.cget("foreground")), color)

    def test_pasting_over_the_maximum_shows_the_full_count_in_a_narrow_window(self):
        app = self.app
        width, height = self.root.minsize()
        self.resize(height, width)
        app.input_text.insert("1.0", ("x" * 99 + "\n") * 1000)
        self.root.update()
        self.assertEqual(app.char_label.cget("text"), "100000")
        self.assertGreaterEqual(app.char_label.winfo_width(), app.char_label.winfo_reqwidth())
        self.assertEqual(app.tgt_combo.xview(), (0.0, 1.0))
        app.clear_btn.invoke()
        self.root.update()
        self.assertEqual(app.char_label.cget("text"), "0")
        self.assertEqual(self.root.minsize(), (width, height))

    def test_character_counter_keeps_narrow_window_width_across_engines(self):
        app = self.app
        minimum = self.root.minsize()
        self.resize(minimum[1], minimum[0])
        app.input_text.insert("1.0", "x" * 101)
        width = app.char_label.winfo_width()
        engines = app.config["engines"]
        for index, fields in enumerate(engines.values()):
            fields["max_chars"] = (100, 99999)[index % 2]
        app._on_settings_saved({"engines": engines})
        for index, fields in enumerate(engines.values()):
            app.engine_combo.current(index)
            app.engine_combo.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertEqual(app.char_label.cget("text"), "101")
            color = ERROR_COLOR if fields["max_chars"] == 100 else "gray"
            self.assertEqual(str(app.char_label.cget("foreground")), color)
            self.assertEqual(app.char_label.winfo_width(), width)
            self.assertEqual(self.root.winfo_width(), minimum[0])
            self.assertEqual(self.root.minsize(), minimum)

    def drag_sash(self, target):
        sash = self.app.editor.sash
        start = sash.winfo_y()
        sash.event_generate("<ButtonPress-1>", x=30, y=2)
        sash.event_generate("<B1-Motion>", x=30, y=target - start + 2)
        self.root.update()
        dragged = sash.winfo_y()
        sash.event_generate("<ButtonRelease-1>", x=30, y=target - dragged + 2)
        self.root.update()
        self.assertEqual(sash.winfo_y(), dragged)

    def test_drag_uses_latest_motion_and_applies_release_immediately(self):
        self.resize(self.root.minsize()[1] + 300)
        sash = self.app.editor.sash
        start = sash.winfo_y()
        heights = []
        self.app.input_text.bind("<Configure>", lambda event: heights.append(event.height), add="+")
        sash.event_generate("<ButtonPress-2>", x=30, y=2)
        for offset in (40, 25, -30):
            sash.event_generate("<B2-Motion>", x=30, y=2 + offset)
        self.wait_for(lambda: sash.winfo_y() == start - 30)
        self.assertEqual(heights, [self.app.input_text.winfo_height()])
        sash.event_generate("<B2-Motion>", x=30, y=22)
        sash.event_generate("<ButtonRelease-2>", x=30, y=12)
        self.root.update()
        self.assertEqual(sash.winfo_y(), start - 20)

    def test_result_bottom_edge_stays_fixed_during_each_drag_layout(self):
        self.resize(self.root.minsize()[1] + 360)
        result = self.app.output_text
        self.app._set_result("line\n" * 300)
        result.yview_moveto(0.35)
        self.root.update()
        bottom = result.winfo_rooty() + result.winfo_height()
        field, = [w for w in result.master.grid_slaves(row=result.grid_info()["row"]) if w != result]
        scrollbar, = field.place_slaves()
        edges = []
        # 观察每个布局事件，捕捉正文或滚动条在同一帧内的短暂跳动。
        def record_edge(event):
            edges.append(result.winfo_rooty() + result.winfo_height())
            edges.append(scrollbar.winfo_rooty() + scrollbar.winfo_height())

        self.root.bind("<Configure>", record_edge, add="+")
        sash = self.app.editor.sash
        sash.event_generate("<ButtonPress-1>", x=30, y=2)
        for delta in (4, 8, -6, -4):
            sash.event_generate("<B1-Motion>", x=30, y=2 + delta)
            self.root.update()
        sash.event_generate("<ButtonRelease-1>", x=30, y=2)
        self.root.update()
        self.assertEqual(set(edges), {bottom})

    def test_resizing_changes_both_text_heights_by_equal_amounts_after_drag(self):
        top, bottom = self.app.input_text, self.app.output_text
        minimum = self.root.minsize()[1]
        original = minimum + 300
        input_height, output_height = self.resize(original)
        self.assertLessEqual(abs(input_height - output_height), 1)
        middle = self.app.editor.sash.winfo_y()
        for offset in (0, 85, -85):
            with self.subTest(offset=offset):
                self.drag_sash(middle + offset)
                self.assertEqual(self.app.editor.sash.winfo_y(), middle + offset)
                initial = (top.winfo_height(), bottom.winfo_height())
                for delta in (1, 2, 3, 4, 100, 101, -80):
                    current = self.resize(original + delta)
                    changes = (current[0] - initial[0], current[1] - initial[1])
                    self.assertEqual(sum(changes), delta)
                    self.assertLessEqual(abs(changes[0] - changes[1]), 1)
                self.assertEqual(self.resize(original), initial)
                self.assertEqual(self.resize(original, width=760), initial)

    def test_growing_after_either_pane_reaches_its_minimum_shares_the_first_pixels(self):
        minimum = self.root.minsize()[1]
        required = (self.app.input_text.winfo_reqheight(), self.app.output_text.winfo_reqheight())
        for smaller in (0, 1):
            with self.subTest(smaller=smaller):
                self.resize(minimum + 300)
                self.drag_sash(0 if smaller == 0 else minimum + 300)
                for extra in (300, 160, 0):
                    at_limit = self.resize(minimum + extra)
                    self.assertEqual(at_limit[smaller], required[smaller])
                    self.assertEqual(sum(at_limit), sum(required) + extra)
                    for growth in (2, 40):
                        expected = tuple(height + growth // 2 for height in at_limit)
                        self.assertEqual(self.resize(minimum + extra + growth), expected)

    def test_both_panes_show_two_lines_at_minimum_height_after_drag(self):
        texts = (self.app.input_text, self.app.output_text)
        for text in texts:
            text.configure(state="normal")
            text.insert("1.0", "第一行\n第二行\n第三行")
            text.yview_moveto(0)

        width, minimum = self.root.minsize()
        for drag_y in (0, minimum + 200):
            with self.subTest(drag_y=drag_y):
                self.resize(minimum + 200, width)
                self.drag_sash(drag_y)
                self.resize(minimum, width)
                for text in texts:
                    first = text.dlineinfo("1.0")
                    second = text.dlineinfo("2.0")
                    self.assertIsNotNone(second)
                    self.assertEqual(second[3], first[3])
                    self.assertIsNone(text.dlineinfo("3.0"))

    def test_help_text_receives_keyboard_navigation_on_open_and_return(self):
        self.app.input_text.focus_force()
        self.app.help_btn.invoke()
        self.root.update()
        window = self.app.help_window
        guide, = [w for w in window.winfo_children()[0].winfo_children() if w.winfo_class() == "Text"]
        field, = [w for w in guide.master.grid_slaves(row=0) if w != guide]
        scrollbar, = field.place_slaves()
        self.assertEqual(self.root.focus_get(), guide)
        self.assertEqual(field.cget("background"), FIELD_FOCUS_BORDER)
        self.assertEqual(guide.winfo_rootx(), field.winfo_rootx() + 1)
        self.assertEqual(scrollbar.winfo_rootx() + scrollbar.winfo_width(),
                         field.winfo_rootx() + field.winfo_width() - 1)
        guide.event_generate("<Down>")
        self.root.update()
        self.assertEqual(guide.yview()[0], 0)
        self.app.input_text.focus_force()
        self.root.update()
        self.assertEqual(field.cget("background"), FIELD_BORDER)
        self.app.help_btn.invoke()
        self.root.update()
        self.assertEqual(self.root.focus_get(), guide)
        guide.event_generate("<Next>")
        self.root.update()
        self.assertGreater(guide.yview()[0], 0)

    def test_help_centering_stays_within_the_virtual_desktop_at_either_corner(self):
        width, height = self.root.minsize()
        left, top = self.root.winfo_vrootx(), self.root.winfo_vrooty()
        right, bottom = left + self.root.winfo_vrootwidth(), top + self.root.winfo_vrootheight()
        for x, y in ((left, top), (right - width, bottom - height)):
            with self.subTest(x=x, y=y):
                self.root.geometry(f"{width}x{height}+{x}+{y}")
                self.root.update()
                self.app.help_btn.invoke()
                self.root.update()
                window = self.app.help_window
                self.assertGreaterEqual(window.winfo_x(), left)
                self.assertGreaterEqual(window.winfo_y(), top)
                self.assertLessEqual(window.winfo_x() + window.winfo_width(), right)
                self.assertLessEqual(window.winfo_y() + window.winfo_height(), bottom)
                window.destroy()

    def test_widening_help_reveals_the_message_with_equal_width_update_buttons(self):
        self.app.help_btn.invoke()
        window = self.app.help_window
        width, height = window.minsize()
        self.assertEqual(width, self.root.minsize()[0])
        window.update_idletasks()
        self.assertEqual(window.winfo_width(), self.root.winfo_width())
        window.geometry(f"{width}x{height}")
        self.root.update()
        footer = next(w for w in window.winfo_children()[0].winfo_children() if w.winfo_class() == "TFrame")
        status = footer.status
        narrow = status.winfo_width()
        line_height = status.winfo_height()
        status_font = ttk.Style(status).lookup(status.winfo_class(), "font")
        measure = font.Font(root=self.root, font=status_font).measure
        phrase = "更新失败，请检查网络连接后重试。"
        message = phrase * (narrow // measure(phrase) + 1)
        needed = measure(message)
        self.assertLess(narrow, needed)
        button_width = footer.action.winfo_width()
        status.set(message)
        for action, secondary in (("下载并重启", "主页"), ("重新下载", "取消更新")):
            footer.action.configure(text=action)
            footer.secondary.configure(text=secondary)
            self.root.update()
            self.assertEqual([b.winfo_width() for b in (footer.action, footer.secondary)], [button_width] * 2)
            self.assertEqual(status.winfo_width(), narrow)
        window.geometry(f"{width + needed - narrow + 16}x{height}")
        self.root.update()
        self.assertGreater(status.winfo_width(), needed)
        self.assertEqual(status.winfo_height(), line_height)
        self.assertEqual(status.get(), message)

    def test_settings_keyboard_save_keeps_the_form_open_and_focused(self):
        dialog = SettingsDialog(self.root, self.app.config, self.app._network, self.app._save_config_fields,
                                self.app._on_settings_saved, "general")
        entry = dialog.entries["general", "history_max_items"]
        self.root.update()
        self.assertEqual(entry.tk_focusNext().cget("text"), "配置文件")
        entry.focus_force()
        entry.delete(0, "end")
        entry.insert(0, "0")
        entry.event_generate("<Control-s>")
        self.wait_for(lambda: self.app.history_mgr.max_items == 0)
        self.assertEqual(self.root.focus_get(), entry)
        self.assertEqual(dialog.settings_status.get(), "保存成功")
        dialog._close()

    def test_dialogs_fit_their_controls_at_large_display_scaling(self):
        old_scale = self.root.tk.call("tk", "scaling")
        self.addCleanup(self.root.tk.call, "tk", "scaling", old_scale)
        self.root.tk.call("tk", "scaling", 2.667)
        dialog = SettingsDialog(self.root, self.app.config, self.app._network, self.app._save_config_fields,
                                self.app._on_settings_saved, "general")
        minimum = dialog.dialog.minsize()
        dialog.dialog.geometry("%dx%d" % minimum)
        for tab in (*dialog.TABS, "general"):
            dialog.active_tab.set(tab)
            dialog._switch_tab()
            self.root.update()
            self.assertEqual(dialog.dialog.minsize(), minimum)
            self.assertEqual((dialog.dialog.winfo_width(), dialog.dialog.winfo_height()), minimum)
            frame = dialog.tab_frames[tab]
            self.assertGreaterEqual(frame.winfo_height(), frame.winfo_reqheight())
            self.assertGreaterEqual(frame.winfo_width(), frame.winfo_reqwidth())
            buttons = sorted((b for b in dialog.save_btn.master.winfo_children() if b.winfo_ismapped()),
                             key=lambda b: b.winfo_x())
            expected = ["配置文件", "保存"] if tab == "general" else ["测试连接", "配置文件", "保存"]
            self.assertEqual([b.cget("text") for b in buttons], expected)
            self.assertEqual(len({b.winfo_width() for b in buttons}), 1)
        tabs = dialog.content_area.master.winfo_children()[0].winfo_children()
        self.assertTrue(all(tab.winfo_width() >= tab.winfo_reqwidth() for tab in tabs))
        dialog.dialog.geometry(f"{max(minimum[0], dialog.dialog.winfo_reqwidth())}x{minimum[1]}")
        self.root.update()
        widths = [tab.winfo_width() for tab in tabs]
        self.assertLessEqual(max(widths) - min(widths), 1)
        dialog._close()

        self.app._open_help()
        help_window = self.app.help_window
        help_window.geometry("1x1")
        self.root.update()
        controls = help_window.winfo_children()[0].winfo_children()
        self.assertTrue(all(w.winfo_ismapped() for w in controls))
        self.assertTrue(all(help_window.resizable()))
        guide = next(w for w in controls if w.winfo_class() == "Text")
        footer = next(w for w in controls if w.winfo_class() == "TFrame")
        heights = (guide.winfo_height(), footer.status.winfo_height())
        footer.action.configure(text="下载并重启")
        footer.secondary.configure(text="取消更新")
        footer.status.set("更新失败：\n" + "目录中的文件正在使用。" * 20)
        self.root.update()
        self.assertEqual((help_window.winfo_width(), help_window.winfo_height()), help_window.minsize())
        self.assertGreaterEqual(guide.winfo_height(), guide.winfo_reqheight())
        self.assertEqual((guide.winfo_height(), footer.status.winfo_height()), heights)
        self.assertNotIn("\n", footer.status.get())
        for button in (footer.action, footer.secondary):
            self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
        help_window.tk.call(help_window.protocol("WM_DELETE_WINDOW"))
        self.assertFalse(help_window.winfo_exists())
        self.app.help_btn.invoke()
        self.assertTrue(self.app.help_window.winfo_exists())
