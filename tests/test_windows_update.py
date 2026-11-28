import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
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

    def prepare(self, extra=None, corrupt=False):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as package:
            for path in ["River Translate.exe", "_internal/assets/app.ico"] + ([extra] if extra else []):
                package.writestr("River Translate/" + path, b"new")
        data = archive.getvalue()
        release = {"tag_name": "v2.0", "draft": False, "prerelease": False, "assets": [{
            "name": "River.Translate.v2.0.windows-x64.zip", "state": "uploaded", "size": len(data),
            "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
        }]}
        with patch.object(updater, "get_release", return_value=release), \
             patch.object(updater, "urlopen", return_value=io.BytesIO(b"!" + data[1:] if corrupt else data)):
            return updater.prepare_update("v2.0", self.install)

    def test_preparation_leaves_installation_untouched(self):
        with self.prepare() as stage:
            package = Path(stage) / "package"
            self.assertEqual((package / "River Translate.exe").read_bytes(), b"new")
            self.assertEqual((package / "apply-update.ps1").read_bytes(), b"installed helper")
            self.assertFalse((self.install / "River Translate.exe").exists())

    def test_unusable_downloads_leave_no_staging_files(self):
        for extra, corrupt in ((None, True), ("user_data/config.json", False),
                               ("_internal/../../outside", False)):
            with self.subTest(extra=extra, corrupt=corrupt), self.assertRaises(ValueError):
                self.prepare(extra, corrupt)
            self.assertEqual(list(self.install.iterdir()), [self.runtime])
