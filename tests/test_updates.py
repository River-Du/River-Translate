"""验证发行标签比较、帮助页的软件信息，以及手动下载、重试、取消和安装交接。"""

import io
import json
import unittest
from unittest.mock import patch

from src.updates import PROJECT_URL, RELEASES_URL, latest_update
from tests.app_case import TranslatorAppTestCase


class UpdateTests(unittest.TestCase):
    def test_compares_release_numbers_and_accepts_older_tag_format(self):
        for current, tag, newer in (
            ("V1.5.1", "v1.6", True), ("V1.6", "v1.5.1", False), ("V1.6", "v1.6", False),
            ("V1.6", "v1.6.0", False), ("V1.6", "v1.6.1", True), ("V1.6", "v1.10", True),
        ):
            with self.subTest(current=current, tag=tag):
                release = {"tag_name": tag, "assets": []}
                response = io.BytesIO(json.dumps(release).encode())
                with patch("src.updates.urlopen", return_value=response):
                    self.assertEqual(latest_update(current), release if newer else None)

    def test_invalid_release_cannot_be_reported_as_up_to_date(self):
        for body in (b"[]", b"{}", b"bad json", b'{"tag_name":"vNext"}',
                     b'{"tag_name":"v2.0","draft":true}', b'{"tag_name":"v2.0","prerelease":true}'):
            with self.subTest(body=body), patch("src.updates.urlopen", return_value=io.BytesIO(body)):
                with self.assertRaises(ValueError):
                    latest_update("V1.5.0")


class UpdateFeedbackTests(TranslatorAppTestCase):
    def test_about_uses_the_main_program_release_details(self):
        details = dict(APP_DISPLAY_NAME="Sample Translate", APP_VERSION="V9.1",
                       APP_AUTHOR="Sample Author", APP_RELEASE_DATE="2030-02-03")
        with patch.multiple("src.main", **details):
            self.app.help_btn.invoke()
        frame = self.app.help_window.winfo_children()[0]
        guide = next(w for w in frame.winfo_children() if w.winfo_class() == "Text")
        about = guide.get("1.0", "end-1c").partition("关于软件\n")[2]
        self.assertEqual(about.splitlines()[:5], [
            f"软件名称：{details['APP_DISPLAY_NAME']}", f"作者：{details['APP_AUTHOR']}",
            f"版本号：{details['APP_VERSION']}", f"发布日期：{details['APP_RELEASE_DATE']}", "---",
        ])

    def open_help_footer(self):
        self.app._open_help()
        main = self.app.help_window.winfo_children()[0]
        footer = next(w for w in main.winfo_children() if w.winfo_class() == "TFrame")
        return footer.status, footer.action

    def test_directory_build_retries_download_and_closes_after_handoff(self):
        with patch("src.updates.latest_update", return_value={"tag_name": "v2.0"}), \
             patch("src.updates.onedir_install", return_value="install"), \
             patch("src.updates.select_package") as select, \
             patch("src.updates.start_update") as start, \
             patch("src.views.webbrowser.open") as browser, \
             patch.object(self.app, "_on_close") as close:
            status, button = self.open_help_footer()
            button.invoke()
            self.run_job()
            self.app.root.update()
            self.assertEqual(button.cget("text"), "下载并重启")
            secondary = button.master.secondary
            self.assertEqual(secondary.cget("text"), "主页")
            secondary.invoke()
            browser.assert_called_once_with(PROJECT_URL)
            start.side_effect = OSError("offline")
            button.invoke()
            self.run_job()
            self.app.root.update()
            self.assertIn("更新失败", status.get())
            self.assertIs(start.call_args.args[0], select.return_value)
            close.assert_not_called()
            self.assertEqual(button.cget("text"), "重新下载")
            start.side_effect = None
            button.invoke()
            self.run_job()
            secondary.invoke()  # 助手已经就绪，主线程尚未确认安装。
            self.app.root.update()
            self.assertIn("已取消", status.get())
            self.assertEqual(secondary.cget("text"), "主页")
            browser.assert_called_once_with(PROJECT_URL)
            start.return_value.assert_called_once_with(False)
            start.return_value.reset_mock()
            close.assert_not_called()
            button.invoke()
            self.run_job()
            self.app.root.update()
            start.return_value.assert_called_once_with(True)
            close.assert_called_once()

    def test_closing_help_before_handoff_cancels_installation(self):
        with patch("src.updates.latest_update", return_value={"tag_name": "v2.0"}), \
             patch("src.updates.onedir_install", return_value="install"), patch("src.updates.select_package"), \
             patch("src.updates.start_update") as start, \
             patch.object(self.app, "_on_close") as close:
            status, button = self.open_help_footer()
            button.invoke()
            self.run_job()
            self.app.root.update()
            button.invoke()
            self.run_job()
            self.app.help_window.destroy()
            self.app.root.update()
            start.return_value.assert_called_once_with(False)
            close.assert_not_called()

    def test_update_feedback_and_download_action_stay_in_help_footer(self):
        with patch("src.updates.latest_update", side_effect=[OSError(), RecursionError(), None, {"tag_name": "v2.0"}]), \
                patch("src.updates.onedir_install", return_value="install"), \
                patch("src.views.webbrowser.open", return_value=False) as browser:
            status, button = self.open_help_footer()
            for expected in ("检查失败", "检查失败", "暂无更新", "v2.0"):
                button.invoke()
                self.assertTrue(button.instate(["disabled"]))
                self.run_job()
                self.app.root.update()
                self.assertIn(expected, status.get())
                self.assertTrue(button.instate(["!disabled"]))
            browser.assert_not_called()
            self.assertEqual(button.cget("text"), "打开下载页")
            button.invoke()
            browser.assert_called_once_with(RELEASES_URL + "/tag/v2.0")
            self.assertIn("无法打开浏览器", status.get())

    def test_manual_build_only_offers_release_page(self):
        with patch("src.updates.latest_update", return_value={"tag_name": "v2.0"}), \
             patch("src.updates.onedir_install", return_value=None), \
             patch("src.updates.select_package") as select, patch("src.views.webbrowser.open") as browser:
            status, button = self.open_help_footer()
            self.app.root.attributes("-alpha", 0)
            self.app.help_window.attributes("-alpha", 0)
            self.app.root.deiconify()
            self.app.root.update()
            initial_width = status.winfo_width()
            button.invoke()
            self.run_job()
            self.app.root.update()
            select.assert_not_called()
            self.assertFalse(button.master.secondary.winfo_manager())
            self.assertGreater(status.winfo_width(), initial_width)
            self.assertIn("v2.0", status.get())
            button.invoke()
            browser.assert_called_once_with(RELEASES_URL + "/tag/v2.0")

    def test_home_page_remains_available_after_a_failed_check(self):
        with patch("src.updates.latest_update", side_effect=OSError()), patch("src.views.webbrowser.open") as browser:
            status, button = self.open_help_footer()
            button.invoke()
            self.run_job()
            self.app.root.update()
            self.assertIn("检查失败", status.get())
            page = button.master.secondary
            self.assertEqual(page.cget("text"), "主页")
            self.assertTrue(page.winfo_manager())
            browser.assert_not_called()
            page.invoke()
            browser.assert_called_once_with(PROJECT_URL)
