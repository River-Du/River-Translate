import tkinter as tk
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import main


class TranslationQueueTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        config = main.ConfigManager(path / "config.json")
        history = main.HistoryManager(path / "history.json")
        with ExitStack() as startup:
            startup.enter_context(patch.object(main, "ConfigManager", return_value=config))
            startup.enter_context(patch.object(main, "HistoryManager", return_value=history))
            startup.enter_context(patch.object(tk.Tk, "deiconify"))
            startup.enter_context(patch.object(tk.Tk, "after"))
            self.app = main.TranslatorApp()
        self.addCleanup(self.app.root.destroy)
        self.app.auto_translate_var.set(False)
        worker = patch.object(main.threading, "Thread")
        self.workers = worker.start()
        self.addCleanup(worker.stop)

    def start_with_pending_input(self):
        self.app.input_text.insert("1.0", "first")
        self.app._do_translate()
        request = self.workers.call_args.kwargs["args"][0]
        self.app._translate_clipboard_text("second")
        return request

    def finish(self, request):
        self.app._on_translate_ok(
            "first result", request.engine, request.source_language,
            request.display_target_language, request.text, request.request_id,
        )

    def test_history_restore_cancels_queued_request_even_for_the_same_text(self):
        request = self.start_with_pending_input()
        self.finish(request)
        self.app._on_history_select({"source_text": "second", "target_text": "saved result"})
        self.app.root.update()

        self.assertEqual(self.workers.call_count, 1)
        self.assertEqual(self.app.output_text.get("1.0", "end-1c"), "saved result")
        self.assertEqual(self.app.history_mgr.get_all(), [])

    def test_pending_text_is_translated_once(self):
        request = self.start_with_pending_input()
        self.app._translate_clipboard_text("third")
        self.finish(request)
        self.app.root.update()

        texts = [call.kwargs["args"][0].text for call in self.workers.call_args_list]
        self.assertEqual(texts, ["first", "third"])

    def test_editing_pending_text_does_not_submit_the_edit(self):
        request = self.start_with_pending_input()
        self.app.input_text.insert(tk.END, " (unsent edit)")
        self.app._on_input_change()
        self.finish(request)
        self.app.root.update()

        self.assertEqual(self.workers.call_count, 1)

    def test_queued_callback_rechecks_input_before_submitting(self):
        request = self.start_with_pending_input()
        self.finish(request)
        self.app.input_text.insert(tk.END, " (unsent edit)")
        self.app.root.update()

        self.assertEqual(self.workers.call_count, 1)
