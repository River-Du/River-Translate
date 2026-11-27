import tkinter as tk

from tests.app_case import TranslatorAppTestCase


class TranslationQueueTests(TranslatorAppTestCase):
    def test_late_result_cannot_finish_a_new_request_with_the_same_text(self):
        first = self.start_translation("same")
        self.app._terminate_translation()
        second = self.start_translation("same")
        self.finish_translation(first, "old result")
        self.app._on_translate_fail(first, "old error")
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

        texts = [call.kwargs["args"][0].text for call in self.workers.call_args_list]
        self.assertEqual(texts, ["first", "third"])

    def test_editing_pending_text_does_not_submit_the_edit(self):
        request = self.start_with_pending_input()
        self.app.input_text.insert(tk.END, " (unsent edit)")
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
