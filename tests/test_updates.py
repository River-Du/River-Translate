import io
import json
import unittest
from unittest.mock import patch

from src.updates import available_update
from tests.app_case import TranslatorAppTestCase


class UpdateTests(unittest.TestCase):
    def test_compares_release_numbers_and_accepts_older_tag_format(self):
        for tag, expected in (("v1.4", None), ("v1.5", None), ("V1.5.0", None),
                              ("v1.5.1", "v1.5.1"), ("v1.10", "v1.10")):
            with self.subTest(tag=tag):
                response = io.BytesIO(json.dumps({"tag_name": tag}).encode())
                with patch("src.updates.urlopen", return_value=response):
                    self.assertEqual(available_update("V1.5.0"), expected)

    def test_invalid_release_cannot_be_reported_as_up_to_date(self):
        for body in (b"[]", b"{}", b"bad json", b'{"tag_name":"vNext"}'):
            with self.subTest(body=body), patch("src.updates.urlopen", return_value=io.BytesIO(body)):
                with self.assertRaises(ValueError):
                    available_update("V1.5.0")


class UpdateFeedbackTests(TranslatorAppTestCase):
    def test_directory_build_retries_download_and_closes_after_handoff(self):
        self.app._open_help()
        main = self.app.help_window.winfo_children()[0]
        footer = next(w for w in main.winfo_children() if w.winfo_class() == "TFrame")
        status, button = footer.winfo_children()
        with patch("src.main.available_update", return_value="v2.0"), \
             patch("src.main.onedir_install", return_value="install"), \
             patch("src.main.prepare_update") as prepare, patch("src.main.launch_update") as launch, \
             patch.object(self.app, "_on_close") as close:
            button.invoke()
            self.workers.call_args.kwargs["target"]()
            self.app.root.update()
            self.assertEqual(button.cget("text"), "下载并重启")
            prepare.side_effect = OSError("offline")
            button.invoke()
            self.workers.call_args.kwargs["target"]()
            self.app.root.update()
            self.assertIn("更新失败", status.cget("text"))
            close.assert_not_called()
            launch.assert_not_called()
            prepare.side_effect = None
            button.invoke()
            self.workers.call_args.kwargs["target"]()
            self.app.root.update()
            launch.assert_called_once_with(prepare.return_value, "install")
            close.assert_called_once()

    def test_update_feedback_and_download_action_stay_in_help_footer(self):
        self.app._open_help()
        main = self.app.help_window.winfo_children()[0]
        footer = next(w for w in main.winfo_children() if w.winfo_class() == "TFrame")
        status, button = footer.winfo_children()
        with patch("src.main.available_update", side_effect=[OSError(), RecursionError(), None, "v2.0"]), \
                patch("src.main.webbrowser.open", return_value=False) as browser:
            for expected in ("检查失败", "检查失败", "暂无更新", "v2.0"):
                button.invoke()
                self.assertTrue(button.instate(["disabled"]))
                self.workers.call_args.kwargs["target"]()
                self.app.root.update()
                self.assertIn(expected, status.cget("text"))
                self.assertTrue(button.instate(["!disabled"]))
            browser.assert_not_called()
            self.assertEqual(button.cget("text"), "打开下载页")
            button.invoke()
            browser.assert_called_once()
            self.assertIn("无法打开浏览器", status.cget("text"))
