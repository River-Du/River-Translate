import hashlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from unittest.mock import patch

from src import windows_update as updater


class WindowsUpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.install = Path(tmp.name)
        self.runtime = self.install / "_internal"
        self.helper = self.runtime / "assets/apply-update.ps1"
        self.helper.parent.mkdir(parents=True)
        self.helper.write_bytes(b"installed helper")

    def test_only_frozen_windows_x64_directory_build_is_eligible(self):
        for frozen, platform, runtime, expected in (
            (False, "win-amd64", self.runtime, None),
            (True, "win-amd64", self.install / "_MEI123", None),
            (True, "linux-x86_64", self.runtime, None),
            (True, "win-amd64", self.runtime, self.install),
        ):
            with self.subTest(frozen=frozen, platform=platform, runtime=runtime), \
                 patch.object(sys, "frozen", frozen, create=True), \
                 patch.object(sys, "_MEIPASS", str(runtime), create=True), \
                 patch.object(sys, "executable", str(self.install / "River Translate.exe")), \
                 patch.object(updater.sysconfig, "get_platform", return_value=platform):
                self.assertEqual(updater.onedir_install(), expected)

    def prepare(self, extra=None, corrupt=False, cancel_after_download=None):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as package:
            for path in ["River Translate.exe", "_internal/assets/app.ico",
                         "_internal/assets/apply-update.ps1"] + ([extra] if extra else []):
                package.writestr("River Translate/" + path, b"new")
        data = archive.getvalue()
        release = {"tag_name": "v2.0", "draft": False, "prerelease": False, "assets": [{
            "name": "River.Translate.v2.0.windows-x64.zip", "state": "uploaded", "size": len(data),
            "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
        }]}

        @contextmanager
        def response():
            with io.BytesIO(b"!" + data[1:] if corrupt else data) as stream:
                yield stream
            if cancel_after_download is not None:
                cancel_after_download.set()

        with patch.object(updater, "urlopen", return_value=response()):
            return updater.prepare_update(updater.select_package(release), self.install, cancel_after_download)

    def test_preparation_leaves_installation_untouched(self):
        with self.prepare() as stage:
            package = Path(stage) / "package"
            self.assertEqual((package / "River Translate.exe").read_bytes(), b"new")
            self.assertEqual((package / "apply-update.ps1").read_bytes(), b"installed helper")
            self.assertFalse((self.install / "River Translate.exe").exists())

    @unittest.skipUnless(sys.platform == "win32", "requires Windows PowerShell")
    def test_helper_exiting_before_handoff_leaves_installation_untouched(self):
        with self.prepare() as stage:
            (Path(stage) / "package/apply-update.ps1").write_text("exit 1", encoding="ascii")
            with self.assertRaisesRegex(OSError, "未就绪"):
                updater.launch_update(stage, self.install, Event())
        self.assertEqual(list(self.install.iterdir()), [self.runtime])
        self.assertEqual(self.helper.read_bytes(), b"installed helper")

    def test_prefers_verified_platform_asset_and_accepts_legacy_name(self):
        legacy = {"name": "River.Translate.v2.0.zip", "state": "uploaded", "size": 128,
                  "digest": "sha256:" + "a" * 64}
        specific = {**legacy, "name": "River.Translate.v2.0.windows-x64.zip"}
        release = {"tag_name": "v2.0", "assets": [legacy, specific]}
        self.assertTrue(updater.select_package(release).url.endswith(specific["name"]))
        specific["digest"] = None
        self.assertTrue(updater.select_package(release).url.endswith(legacy["name"]))
        legacy["state"] = "starter"
        self.assertIsNone(updater.select_package(release))

    def test_cancel_before_download_or_during_extraction_leaves_no_stage(self):
        stop = Event()
        stop.set()
        with patch.object(updater, "urlopen") as download, self.assertRaisesRegex(ValueError, "取消"):
            updater.prepare_update(None, self.install, stop)
        download.assert_not_called()
        self.assertEqual(list(self.install.iterdir()), [self.runtime])

        # 归档校验完成之后关闭帮助页，也应在解压过程中退出。
        stop.clear()
        with self.assertRaisesRegex(ValueError, "取消"):
            self.prepare(cancel_after_download=stop)
        self.assertEqual(list(self.install.iterdir()), [self.runtime])

    def test_startup_acknowledgement_is_only_for_the_process_launched_by_updater(self):
        stage = self.install / ".river-update"
        stage.mkdir()
        marker = stage / f"started-{os.getpid()}"
        with patch.object(updater, "onedir_install", return_value=self.install), \
             patch.dict(os.environ, RIVER_TRANSLATE_UPDATE_STARTUP="1"):
            updater.confirm_update_startup()
            self.assertTrue(marker.is_file())
            marker.unlink()
            updater.confirm_update_startup()
            self.assertFalse(marker.exists())

    def test_unusable_downloads_leave_no_staging_files(self):
        for extra, corrupt in ((None, True), ("user_data/config.json", False),
                               ("_internal/../../outside", False)):
            with self.subTest(extra=extra, corrupt=corrupt), self.assertRaises(ValueError):
                self.prepare(extra, corrupt)
            self.assertEqual(list(self.install.iterdir()), [self.runtime])
