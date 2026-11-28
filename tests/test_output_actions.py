from unittest.mock import patch

from tests.app_case import TranslatorAppTestCase


class OutputActionTests(TranslatorAppTestCase):
    def setUp(self):
        super().setUp()
        self.app.src_var.set(self.app._source_code_to_display("en"))
        self.app.tgt_var.set(self.app._target_code_to_display("zh"))
        self.app._on_lang_select()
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
                self.assertEqual(self.app.src_var.get(), self.app._source_code_to_display(tgt))
                self.assertEqual(self.app.tgt_var.get(), self.app._target_code_to_display(src))
                self.assertEqual((self.app.config["source_lang"], self.app.config["target_lang"]), (tgt, src))
                self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "translated")
                self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "")

    def test_swap_after_failure_keeps_source_and_only_changes_languages(self):
        request = self.start_translation("original")
        self.assertTrue(self.app.swap_btn.instate(["disabled"]))
        self.app._on_translate_fail(request, "错误: offline")
        self.app._do_copy()
        self.copy.assert_not_called()
        self.assertTrue(self.app.copy_btn.instate(["disabled"]))
        self.app.swap_btn.invoke()
        self.assertEqual(self.app.input_text.get("1.0", "end-1c"), "original")
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "")
        self.assertEqual(self.app._source_display_to_code(self.app.src_var.get()), "zh")
        self.assertEqual(self.app._target_display_to_code(self.app.tgt_var.get()), "en")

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
        self.assertTrue(self.app.history_warning.winfo_manager())
        self.assertIn("历史未保存", self.app.history_warning.cget("text"))
        self.app.copy_btn.invoke()
        self.copy.assert_called_once_with("translation")
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "translation")

        self.app.history_mgr.path.write_text("[]", encoding="utf-8")
        self.finish_translation(self.start_translation("next"), "new result")
        self.wait_for(lambda: self.app._history_save is None)
        self.assertEqual(self.app.history_warning.winfo_manager(), "")
        self.assertEqual(self.app.root.minsize()[1], normal_height)
        self.assertEqual(self.app.history_mgr.get_all()[0]["target_text"], "new result")
