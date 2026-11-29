"""验证从原文变化、请求排队到后台完成和译文交付的翻译流程。

队列用例控制输入、回填和请求完成的先后顺序。工作线程用例验证提交时的设置、
独立任务的完成顺序，以及结果与错误如何交回 Tk。
"""

import tkinter as tk
from threading import Event, get_ident
from unittest.mock import patch

from src.translator import AuthError, NetworkError, TranslationRequest
from tests.app_case import TranslatorAppTestCase


class TranslationQueueTests(TranslatorAppTestCase):
    def test_requests_and_history_keep_source_indentation_and_line_breaks(self):
        source = "    first line\n    second line\n"
        request = self.start_translation(source)
        self.assertEqual(request.text, source)
        self.finish_translation(request, "译文")
        self.wait_for(lambda: self.app._history_save is None)
        record, = self.app.history_mgr.get_all()
        self.assertEqual(record["source_text"], source)

    def test_whitespace_counts_toward_limit_and_blank_input_does_not_submit(self):
        self.app.config["engines"]["google"]["max_chars"] = 100
        for text, message in ((" " * 5 + "x" * 96 + "\n", "102/100"), (" \t\n", "请输入")):
            with self.subTest(message=message):
                self.assertIsNone(self.start_translation(text))
                self.app.root.update()
                self.assertEqual(self.app.char_label.cget("text"), f"{len(text)}/100")
                self.assertIn(message, self.app.output_text.get("1.0", "end-1c"))
                self.workers.assert_not_called()

    def test_text_edits_trigger_auto_translate_but_cursor_keys_do_not(self):
        self.app.auto_translate_var.set(True)
        self.app.config["auto_translate_delay_ms"] = 0
        root, text = self.app.root, self.app.input_text
        root.attributes("-alpha", 0)
        root.deiconify()
        root.update()
        text.focus_force()
        text.insert("1.0", "first")
        root.update()
        self.assertEqual(self.workers.call_count, 1)
        self.app._terminate_translation()
        text.event_generate("<KeyRelease-Left>")
        root.update()
        self.assertEqual(self.workers.call_count, 1)
        self.app._on_history_select({"source_text": "saved", "target_text": "history"})
        root.update()
        self.assertEqual(self.workers.call_count, 1)
        text.insert(tk.END, " edit")
        root.update()
        self.assertEqual(self.workers.call_count, 2)
        self.assertEqual(self.app._active_request.text, "saved edit")

    def test_late_result_cannot_finish_a_new_request_with_the_same_text(self):
        first = self.start_translation("same")
        self.app._terminate_translation()
        second = self.start_translation("same")
        self.finish_translation(first, "old result")
        self.finish_translation(first, OSError("old error"))
        self.assertIs(self.app._active_request, second)
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "翻译中...")
        self.finish_translation(second, "new result")
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "new result")

    def start_with_pending_input(self):
        request = self.start_translation("first")
        self.app._translate_clipboard_text("second")
        return request

    def test_history_restore_cancels_queued_request_even_for_the_same_text(self):
        request = self.start_with_pending_input()
        self.finish_translation(request, "first result")
        self.app._on_history_select({"source_text": "second", "target_text": "saved result"})
        self.app.root.update()

        self.assertEqual(self.workers.call_count, 1)
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "saved result")
        self.assertEqual(self.app.history_mgr.get_all(), [])

    def test_pending_text_is_translated_once(self):
        request = self.start_with_pending_input()
        self.app._translate_clipboard_text("third")
        self.finish_translation(request, "first result")
        self.app.root.update()

        texts = [call.args[0].__self__.text for call in self.workers.call_args_list]
        self.assertEqual(texts, ["first", "third"])

    def test_editing_pending_text_does_not_submit_the_edit(self):
        request = self.start_with_pending_input()
        self.app.input_text.insert(tk.END, "\n")
        self.app._on_input_change()
        self.finish_translation(request, "first result")
        self.app.root.update()

        self.assertEqual(self.workers.call_count, 1)

    def test_queued_callback_rechecks_input_before_submitting(self):
        request = self.start_with_pending_input()
        self.finish_translation(request, "first result")
        self.app.input_text.insert(tk.END, " (unsent edit)")
        self.app.root.update()

        self.assertEqual(self.workers.call_count, 1)


class TranslationWorkerTests(TranslatorAppTestCase):
    def test_terminated_worker_does_not_block_the_next_callback(self):
        release = Event()
        completed = []
        self.addCleanup(release.set)

        def record(future):
            completed.append((future.result(), get_ident()))

        first = self.submit(release.wait, 5, on_done=record)
        self.submit(lambda: "next", on_done=record)
        self.wait_for(lambda: bool(completed))
        self.assertFalse(first.done())
        self.assertEqual(completed, [("next", get_ident())])
        self.app._network.close()
        release.set()
        self.assertTrue(first.result(timeout=5))
        self.app.root.update()
        self.assertEqual(len(completed), 1)

    def test_request_keeps_the_provider_settings_it_started_with(self):
        config = self.app.config
        config["current_engine"] = "ai1"
        config["engines"]["ai1"]["model"] = "before"
        request = TranslationRequest.from_config("hello", config)
        config["engines"]["ai1"]["model"] = "after"
        config["request_timeout_seconds"] = 1
        self.assertEqual(request.client.model, "before")
        self.assertEqual(request.client.timeout, 30)

    def test_worker_returns_to_tk_and_saves_the_original_language_selection(self):
        worker_threads = []

        def translate(text, source, target):
            worker_threads.append(get_ident())
            return "translated"

        on_saved = self.app._on_history_saved

        def finish(future):
            on_saved(future)
            self.app.root.quit()

        self.workers.side_effect = self.submit
        with patch("src.translator.GoogleTranslator.translate", side_effect=translate) as translate_call:
            self.app.input_text.insert("1.0", "source")
            with patch.object(self.app, "_on_history_saved", side_effect=finish):
                timeout = self.app.root.after(5000, self.app.root.quit)
                self.app.root.after(0, self.app._do_translate)
                self.app.run()
                self.app.root.after_cancel(timeout)

        translate_call.assert_called_once_with("source", "auto", "zh")
        self.assertNotEqual(worker_threads[0], get_ident())
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "translated")
        self.assertIsNone(self.app._history_save)
        record, = self.app.history_mgr.get_all()
        self.assertEqual((record["source_text"], record["target_lang"]), ("source", "auto"))

    def test_worker_reports_auth_and_network_errors_through_the_same_callback(self):
        for error, expected in (
            (AuthError(), "请先配置 API 密钥"),
            (NetworkError("offline"), "错误: offline"),
        ):
            with self.subTest(error=type(error).__name__):
                request = self.start_translation("source")
                with patch.object(request.client, "translate", side_effect=error):
                    self.run_job()
                self.wait_for(lambda: self.app._active_request is None)
                self.assertEqual(self.app.output_text.get("1.0", "end-1c"), expected)
                self.assertTrue(self.app.copy_btn.instate(["disabled"]))
