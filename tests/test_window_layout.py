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

    def drag_sash(self, target):
        pane = self.app.text_pane
        y = pane.sash_coord(0)[1] + 2
        for event, mouse_y in (("<ButtonPress-1>", y), ("<B1-Motion>", target + 2),
                               ("<ButtonRelease-1>", target + 2)):
            pane.event_generate(event, x=30, y=mouse_y)
            self.root.update()

    def test_resizing_changes_both_text_heights_by_equal_amounts_after_drag(self):
        top, bottom = self.app.input_text, self.app.output_text
        minimum = self.root.minsize()[1]
        original = minimum + 300
        self.resize(original)
        self.assertLessEqual(abs(top.winfo_height() - bottom.winfo_height()), 1)
        middle = self.app.text_pane.sash_coord(0)[1]
        for offset in (0, 85, -85):
            with self.subTest(offset=offset):
                self.drag_sash(middle + offset)
                self.assertEqual(self.app.text_pane.sash_coord(0)[1], middle + offset)
                initial = (top.winfo_height(), bottom.winfo_height())
                for delta in (100, 101, -80):
                    self.resize(original + delta)
                    changes = (top.winfo_height() - initial[0], bottom.winfo_height() - initial[1])
                    self.assertEqual(sum(changes), delta)
                    self.assertLessEqual(abs(changes[0] - changes[1]), 1)
                if offset:
                    self.resize(minimum + 100)
                    smaller = bottom if offset > 0 else top
                    self.assertEqual(smaller.winfo_height(), smaller.winfo_reqheight())
                self.resize(minimum)
                self.drag_sash(self.app.text_pane.sash_coord(0)[1])
                self.resize(original)
                self.assertEqual((top.winfo_height(), bottom.winfo_height()), initial)
                self.resize(original, width=760)
                self.assertEqual((top.winfo_height(), bottom.winfo_height()), initial)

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
