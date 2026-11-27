from tests.app_case import TranslatorAppTestCase


class WindowLayoutTests(TranslatorAppTestCase):
    def test_both_panes_show_two_lines_at_minimum_height_after_drag(self):
        root = self.app.root
        root.attributes("-alpha", 0)
        root.deiconify()
        root.update()
        texts = (self.app.input_text, self.app.output_text)
        for text in texts:
            text.configure(state="normal")
            text.insert("1.0", "第一行\n第二行\n第三行")
            text.yview_moveto(0)

        width, minimum = root.minsize()
        for drag_y in (0, minimum + 200):
            with self.subTest(drag_y=drag_y):
                root.geometry(f"{width}x{minimum + 200}")
                root.update()
                self.app.text_pane.sash_place(0, 0, drag_y)
                root.update()
                root.geometry(f"{width}x{minimum}")
                root.update()
                for text in texts:
                    first = text.dlineinfo("1.0")
                    second = text.dlineinfo("2.0")
                    self.assertIsNotNone(second)
                    self.assertEqual(second[3], first[3])
                    self.assertIsNone(text.dlineinfo("3.0"))
