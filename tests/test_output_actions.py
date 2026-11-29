"""验证语言交换、回填、复制与清空，并检查终止翻译和历史写入失败时译文及按钮的状态。"""

from unittest.mock import patch

from tests.app_case import TranslatorAppTestCase


class OutputActionTests(TranslatorAppTestCase):
    def setUp(self):
        super().setUp()
        self.app.src_combo.select("en")
        self.app.tgt_combo.select("zh")
        self.app._on_selection_change()
        clipboard = patch.object(self.app, "_copy_to_clipboard")
        self.copy = clipboard.start()
        self.addCleanup(clipboard.stop)

    def test_swap_maps_languages_to_their_new_side(self):
        for src, tgt in (("auto", "auto"), ("auto", "ja"), ("ja", "auto"), ("en", "ja"), ("es", "ar")):
            with self.subTest(src=src, tgt=tgt):
                self.app._on_history_select({
                    "source_lang": src, "target_lang": tgt,
                    "source_text": "original", "target_text": "translated",
                })
                self.assertTrue(self.app.swap_btn.instate(["!disabled"]))
                self.app.swap_btn.invoke()
                self.assertEqual(self.app.src_combo.code, tgt)
                self.assertEqual(self.app.tgt_combo.code, src)
                self.assertEqual((self.app.config["source_lang"], self.app.config["target_lang"]), (tgt, src))
                self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "translated")
                self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "")

    def test_swap_after_failure_keeps_source_and_only_changes_languages(self):
        request = self.start_translation("original")
        self.assertTrue(self.app.swap_btn.instate(["disabled"]))
        self.finish_translation(request, OSError("offline"))
        self.app._do_copy()
        self.copy.assert_not_called()
        self.assertTrue(self.app.copy_btn.instate(["disabled"]))
        self.app.swap_btn.invoke()
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "original")
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "")
        self.assertEqual(self.app.src_combo.code, "zh")
        self.assertEqual(self.app.tgt_combo.code, "en")

    def test_copy_follows_history_restore_new_request_termination_and_clear(self):
        self.assertTrue(self.app.copy_btn.instate(["disabled"]))
        record = {"source_text": "original", "target_text": "restored"}
        self.app._on_history_select(record)
        self.app.copy_btn.invoke()
        self.copy.assert_called_once_with("restored")
        self.start_translation("next")
        self.assertTrue(self.app.copy_btn.instate(["disabled"]))
        self.app._terminate_translation()
        self.app.copy_btn.invoke()
        self.assertTrue(self.app.copy_btn.instate(["disabled"]))
        self.app._on_history_select(record)
        self.app._do_clear()
        self.app._do_copy()
        self.copy.assert_called_once_with("restored")
        self.assertTrue(self.app.copy_btn.instate(["disabled"]))

    def test_real_result_can_match_a_status_and_keeps_whitespace(self):
        request = self.start_translation("original")
        result = "  翻译中...\n"
        self.app.auto_copy_var.set(True)
        self.finish_translation(request, result)
        self.assertFalse(self.app.output_text.tag_ranges("loading"))
        self.copy.assert_called_once_with(result)
        self.app.copy_btn.invoke()
        self.copy.assert_called_with(result)
        self.app.swap_btn.invoke()
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), result)
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "")
        self.assertTrue(self.app.copy_btn.instate(["disabled"]))

    def test_restoring_a_long_history_entry_shows_both_texts_from_the_start(self):
        app = self.app
        app.root.attributes("-alpha", 0)
        app.root.deiconify()
        texts = (app.input_text, app.output_text)
        for word in ("old", "new"):
            app._on_history_select({"source_text": (word + " source\n") * 200,
                                    "target_text": (word + " result\n") * 200})
            app.root.update()
            for text in texts:
                self.assertEqual(text.yview()[0], 0)
                text.yview_moveto(0.7)
                self.assertGreater(text.yview()[0], 0)

    def test_history_write_failure_leaves_result_available(self):
        self.app.root.update_idletasks()
        toolbar = self.app.copy_btn.master
        normal_width = toolbar.winfo_reqwidth()
        normal_height = self.app.root.minsize()[1]
        self.app.history_mgr.path.write_bytes(b'[{"source_text":"recoverable"}')
        self.finish_translation(self.start_translation("original"), "translation")
        self.wait_for(lambda: self.app._history_save is None)
        self.app.root.update_idletasks()
        self.assertEqual(toolbar.winfo_reqwidth(), normal_width)
        self.assertGreater(self.app.root.minsize()[1], normal_height)
        self.assertTrue(self.app.editor.notice.winfo_manager())
        self.assertIn("历史未保存", self.app.editor.notice.cget("text"))
        self.app.copy_btn.invoke()
        self.copy.assert_called_once_with("translation")
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "translation")

        self.app.history_mgr.path.write_text("[]", encoding="utf-8")
        self.finish_translation(self.start_translation("next"), "new result")
        self.wait_for(lambda: self.app._history_save is None)
        self.assertEqual(self.app.editor.notice.winfo_manager(), "")
        self.assertEqual(self.app.root.minsize()[1], normal_height)
        self.assertEqual(self.app.history_mgr.get_all()[0]["target_text"], "new result")
