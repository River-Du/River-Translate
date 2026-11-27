import tkinter as tk
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import main


class TranslatorAppTestCase(unittest.TestCase):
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

    def start_translation(self, text):
        self.app.input_text.delete("1.0", tk.END)
        self.app.input_text.insert("1.0", text)
        self.app._do_translate()
        return self.workers.call_args.kwargs["args"][0]

    def finish_translation(self, request, result):
        self.app._on_translate_ok(
            result, request.engine, request.source_language,
            request.display_target_language, request.text, request.request_id,
        )
