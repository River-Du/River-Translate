import io
import json
import unittest
from unittest.mock import patch

from src.updates import RELEASES_URL, latest_update
from tests.app_case import TranslatorAppTestCase


class UpdateTests(unittest.TestCase):
    def test_compares_release_numbers_and_accepts_older_tag_format(self):
        for tag, newer in (("v1.4", False), ("v1.5", False), ("V1.5.0", False),
                           ("v1.5.1", True), ("v1.10", True)):
            with self.subTest(tag=tag):
                release = {"tag_name": tag, "assets": []}
                response = io.BytesIO(json.dumps(release).encode())
                with patch("src.updates.urlopen", return_value=response):
                    self.assertEqual(latest_update("V1.5.0"), release if newer else None)

    def test_invalid_release_cannot_be_reported_as_up_to_date(self):
        for body in (b"[]", b"{}", b"bad json", b'{"tag_name":"vNext"}',
                     b'{"tag_name":"v2.0","draft":true}', b'{"tag_name":"v2.0","prerelease":true}'):
            with self.subTest(body=body), patch("src.updates.urlopen", return_value=io.BytesIO(body)):
                with self.assertRaises(ValueError):
                    latest_update("V1.5.0")


class UpdateFeedbackTests(TranslatorAppTestCase):
    def open_help_footer(self):
        self.app._open_help()
        main = self.app.help_window.winfo_children()[0]
        footer = next(w for w in main.winfo_children() if w.winfo_class() == "TFrame")
        return footer.winfo_children()

    def test_directory_build_retries_download_and_closes_after_handoff(self):
        status, button = self.open_help_footer()
        with patch("src.main.latest_update", return_value={"tag_name": "v2.0"}), \
             patch("src.main.onedir_install", return_value="install"), \
             patch("src.main.select_package") as select, \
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
            self.assertIs(prepare.call_args.args[0], select.return_value)
            close.assert_not_called()
            launch.assert_not_called()
            prepare.side_effect = None
            launch.side_effect = OSError("助手未就绪")
            button.invoke()
            self.workers.call_args.kwargs["target"]()
            self.app.root.update()
            self.assertIn("助手未就绪", status.cget("text"))
            close.assert_not_called()
            launch.side_effect = None
            button.invoke()
            self.workers.call_args.kwargs["target"]()
            self.app.root.update()
            launch.return_value.write.assert_called_once_with(b"INSTALL\n")
            close.assert_called_once()

    def test_closing_help_before_handoff_cancels_installation(self):
        _, button = self.open_help_footer()
        with patch("src.main.latest_update", return_value={"tag_name": "v2.0"}), \
             patch("src.main.onedir_install", return_value="install"), patch("src.main.select_package"), \
             patch("src.main.prepare_update"), patch("src.main.launch_update") as launch, \
             patch.object(self.app, "_on_close") as close:
            button.invoke()
            self.workers.call_args.kwargs["target"]()
            self.app.root.update()
            button.invoke()
            self.workers.call_args.kwargs["target"]()
            self.app.help_window.destroy()
            self.app.root.update()
            launch.return_value.write.assert_not_called()
            close.assert_not_called()

    def test_update_feedback_and_download_action_stay_in_help_footer(self):
        status, button = self.open_help_footer()
        with patch("src.main.latest_update", side_effect=[OSError(), RecursionError(), None, {"tag_name": "v2.0"}]), \
                patch("src.main.onedir_install", return_value="install"), \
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
            browser.assert_called_once_with(RELEASES_URL + "/tag/v2.0")
            self.assertIn("无法打开浏览器", status.cget("text"))
