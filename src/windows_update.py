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
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from urllib.request import urlopen

from src.updates import RELEASES_URL


def onedir_install():
    if getattr(sys, "frozen", False) and sysconfig.get_platform() == "win-amd64":
        exe = Path(sys.executable).resolve()
        runtime = exe.parent / "_internal"
        bundle_dir = getattr(sys, "_MEIPASS", None)
        if (exe.name == "River Translate.exe" and bundle_dir and Path(bundle_dir).resolve() == runtime
                and (runtime / "assets" / "apply-update.ps1").is_file()):
            return exe.parent
    return None


def confirm_update_startup():
    if os.environ.pop("RIVER_TRANSLATE_UPDATE_STARTUP", None) == "1":
        install = onedir_install()
        if install is not None:
            try:
                (install / ".river-update" / f"started-{os.getpid()}").touch()
            except OSError:
                pass  # 助手会保留备份并提示；已经打开的新版仍可使用。


@dataclass(frozen=True)
class Package:
    url: str
    size: int
    sha256: str


def select_package(release):
    tag = release["tag_name"]
    assets = release.get("assets")
    if not isinstance(assets, list):
        return None
    for name in (f"River.Translate.{tag}.windows-x64.zip", f"River.Translate.{tag}.zip"):
        for asset in assets:
            if not isinstance(asset, dict) or asset.get("name") != name or asset.get("state") != "uploaded":
                continue
            size, digest = asset.get("size"), asset.get("digest")
            if (type(size) is int and size > 0 and isinstance(digest, str)
                    and re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
                return Package(f"{RELEASES_URL}/download/{tag}/{name}", size, digest[7:])
    return None


def _check_cancelled(cancelled):
    if cancelled is not None and cancelled.is_set():
        raise ValueError("下载已取消")


def prepare_update(package, install, cancelled=None):
    """在安装目录的同一卷暂存已校验的新版本。返回对象负责清理临时目录。"""
    _check_cancelled(cancelled)
    stage = tempfile.TemporaryDirectory(prefix=".river-download-", dir=install)
    folder = Path(stage.name) / "package"
    try:
        folder.mkdir()
        checksum = hashlib.sha256()
        with tempfile.TemporaryFile(dir=folder) as archive:
            with urlopen(package.url, timeout=30) as response:
                for chunk in iter(lambda: response.read1(256 * 1024), b""):
                    _check_cancelled(cancelled)
                    if archive.tell() + len(chunk) > package.size:
                        raise ValueError("更新包大小异常")
                    archive.write(chunk)
                    checksum.update(chunk)
            if archive.tell() != package.size or checksum.hexdigest() != package.sha256:
                raise ValueError("更新包校验失败")
            with zipfile.ZipFile(archive) as contents:
                _extract_package(contents, folder, cancelled)
        shutil.copyfile(install / "_internal/assets/apply-update.ps1", folder / "apply-update.ps1")
    except BaseException:
        stage.cleanup()
        raise
    return stage


def _extract_package(package, folder, cancelled):
    # Python 3.13 added ntpath.isreserved as the replacement for PurePath.is_reserved.
    is_reserved = getattr(ntpath, "isreserved", None) or (lambda name: PureWindowsPath(name).is_reserved())
    for member in package.infolist():
        _check_cancelled(cancelled)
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
    required = ("River Translate.exe", "_internal/assets/app.ico", "_internal/assets/apply-update.ps1")
    if not all((folder / item).is_file() for item in required):
        raise ValueError("更新包不完整，请前往发布页手动升级")


def launch_update(stage, install, cancelled):
    """等待助手就绪，返回确认管道。关闭管道而未确认时，助手会放弃安装。"""
    # Windows 的 rename 不覆盖已有目录，同时阻止两个实例同时安装。
    folder = Path(stage) / "package"
    ready = install / ".river-update"
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        folder.rename(ready)
    except FileExistsError:
        raise ValueError("已有更新正在安装或需要恢复，请检查 .river-update")
    process = None
    try:
        process = subprocess.Popen([str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                    "-File", str(ready / "apply-update.ps1"), str(os.getpid())],
                                   stdin=subprocess.PIPE, cwd=install, creationflags=subprocess.CREATE_NO_WINDOW)
        deadline = time.monotonic() + 30
        while process.poll() is None and time.monotonic() < deadline:
            _check_cancelled(cancelled)
            if (ready / "helper-ready").is_file():
                return process.stdin
            time.sleep(0.1)
        raise OSError("更新助手未就绪，请检查 PowerShell 是否允许运行更新脚本")
    except BaseException:
        if process is not None:
            # 尚未发出安装许可；此时助手不能改动安装目录。
            process.kill()
            process.wait()
            process.stdin.close()
        ready.rename(folder)
        raise
