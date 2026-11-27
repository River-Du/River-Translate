from threading import Thread, get_ident
from unittest.mock import patch

from src import main
from src.translator import AuthError, NetworkError
from tests.app_case import TranslatorAppTestCase


class TranslationWorkerTests(TranslatorAppTestCase):
    def test_worker_returns_to_tk_and_saves_the_original_language_selection(self):
        worker_threads = []

        def translate(text, source, target):
            worker_threads.append(get_ident())
            return "translated"

        on_saved = self.app._on_history_saved

        def finish(future):
            on_saved(future)
            self.app.root.quit()

        with patch.object(main, "Thread", Thread), patch.object(main, "create_translator") as factory:
            client = factory.return_value
            client.translate.side_effect = translate
            self.app.input_text.insert("1.0", "source")
            with patch.object(self.app, "_on_history_saved", side_effect=finish):
                timeout = self.app.root.after(5000, self.app.root.quit)
                self.app.root.after(0, self.app._do_translate)
                self.app.run()
                self.app.root.after_cancel(timeout)

        client.translate.assert_called_once_with("source", "auto", "zh")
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
                with patch.object(main, "create_translator", side_effect=error):
                    self.app._translate_worker(request)
                self.wait_for(lambda: self.app._active_request is None)
                self.assertEqual(self.app.output_text.get("1.0", "end-1c"), expected)
                self.assertTrue(self.app.copy_btn.instate(["disabled"]))
