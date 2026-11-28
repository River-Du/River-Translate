"""Windows x64 onedir installation and update staging."""

import hashlib
import ntpath
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile
from pathlib import Path, PureWindowsPath
from urllib.request import urlopen

from src.updates import REPOSITORY, get_release, parse_version


def onedir_install():
    if getattr(sys, "frozen", False) and sysconfig.get_platform() == "win-amd64":
        exe = Path(sys.executable).resolve()
        runtime = exe.parent / "_internal"
        bundle_dir = getattr(sys, "_MEIPASS", None)
        if (exe.name == "River Translate.exe" and bundle_dir and Path(bundle_dir).resolve() == runtime
                and (runtime / "assets" / "apply-update.ps1").is_file()):
            return exe.parent
    return None


def prepare_update(tag, install, cancelled=None):
    """在安装目录的同一卷暂存已校验的新版本。返回对象负责清理临时目录。"""
    parse_version(tag)
    release = get_release("tags/" + tag)
    if release["tag_name"] != tag or release["draft"] or release["prerelease"]:
        raise ValueError("该版本尚未正式发布")
    assets = {a["name"]: a for a in release["assets"] if a["state"] == "uploaded"}
    asset = assets.get(f"River.Translate.{tag}.windows-x64.zip") or assets.get(f"River.Translate.{tag}.zip", {})
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("该版本缺少可校验的 Windows 目录版")

    stage = tempfile.TemporaryDirectory(prefix=".river-download-", dir=install)
    folder = Path(stage.name) / "package"
    try:
        folder.mkdir()
        url = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{asset['name']}"
        checksum = hashlib.sha256()
        with tempfile.TemporaryFile(dir=folder) as archive:
            with urlopen(url, timeout=30) as response:
                for chunk in iter(lambda: response.read(256 * 1024), b""):
                    if cancelled is not None and cancelled.is_set():
                        raise ValueError("下载已取消")
                    if archive.tell() + len(chunk) > asset["size"]:
                        raise ValueError("更新包大小异常")
                    archive.write(chunk)
                    checksum.update(chunk)
            if archive.tell() != asset["size"] or "sha256:" + checksum.hexdigest() != digest:
                raise ValueError("更新包校验失败")
            with zipfile.ZipFile(archive) as package:
                _extract_package(package, folder)
        shutil.copyfile(install / "_internal/assets/apply-update.ps1", folder / "apply-update.ps1")
    except BaseException:
        stage.cleanup()
        raise
    return stage


def _extract_package(package, folder):
    # Python 3.13 added ntpath.isreserved as the replacement for PurePath.is_reserved.
    is_reserved = getattr(ntpath, "isreserved", None) or (lambda name: PureWindowsPath(name).is_reserved())
    for member in package.infolist():
        parts = member.filename.rstrip("/").split("/")
        if parts[0] != "River Translate" or any(
            not p or p.endswith((" ", ".")) or re.search(r'[\\:<>"|?*\x00-\x1f]', p)
            or is_reserved(p) for p in parts
        ):
            raise ValueError("更新包路径无效")
        if member.is_dir():
            continue
        if parts[1:] != ["River Translate.exe"] and parts[1:2] != ["_internal"]:
            raise ValueError("更新包不是 Windows 目录版")
        target = folder.joinpath(*parts[1:])
        target.parent.mkdir(parents=True, exist_ok=True)
        with package.open(member) as source, target.open("xb") as out:
            shutil.copyfileobj(source, out)
    if not (folder / "River Translate.exe").is_file() or not (folder / "_internal/assets/app.ico").is_file():
        raise ValueError("更新包不完整")


def launch_update(stage, install):
    # Windows 的 rename 不覆盖已有目录，同时阻止两个实例同时安装。
    folder = Path(stage.name) / "package"
    ready = install / ".river-update"
    try:
        folder.rename(ready)
    except FileExistsError:
        raise ValueError("已有更新正在安装或需要恢复，请检查 .river-update")
    try:
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        subprocess.Popen([str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                          "-File", str(ready / "apply-update.ps1"), str(os.getpid())],
                         cwd=install, creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError:
        ready.rename(folder)
        raise
