"""验证请求使用提交时的设置、网络任务可独立完成，以及成功或失败结果如何交回 Tk 并影响历史。"""

from threading import Event, get_ident
from unittest.mock import patch

from src.translator import AuthError, NetworkError, TranslationRequest
from tests.app_case import TranslatorAppTestCase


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
