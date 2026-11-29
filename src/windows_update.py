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
from threading import Thread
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
    if cancelled.is_set():
        raise ValueError("下载已取消")


def start_update(package, install, cancelled, report):
    """助手就绪后返回确认函数。传入 True 开始安装，False 放弃安装。"""
    _check_cancelled(cancelled)
    with tempfile.TemporaryDirectory(prefix=".river-download-", dir=install) as stage:
        folder = Path(stage) / "package"
        folder.mkdir()
        with tempfile.TemporaryFile(dir=folder) as archive:
            _download(package, archive, cancelled, report)
            report("校验通过，正在解压…")
            with zipfile.ZipFile(archive) as contents:
                _extract_package(contents, folder, cancelled)
        shutil.copyfile(install / "_internal/assets/apply-update.ps1", folder / "apply-update.ps1")
        _check_cancelled(cancelled)
        report("正在启动更新助手…")
        return _launch_update(folder, install, cancelled)


def _download(package, archive, cancelled, report):
    checksum = hashlib.sha256()
    last_percent = 0
    with urlopen(package.url, timeout=30) as response:
        for chunk in iter(lambda: response.read1(256 * 1024), b""):
            _check_cancelled(cancelled)
            size = archive.tell() + len(chunk)
            if size > package.size:
                raise ValueError("更新包大小异常")
            archive.write(chunk)
            checksum.update(chunk)
            percent = size * 100 // package.size
            if percent >= last_percent + 5 or percent == 100:
                report(f"已下载 {percent}%")
                last_percent = percent
    _check_cancelled(cancelled)
    if archive.tell() != package.size or checksum.hexdigest() != package.sha256:
        raise ValueError("更新包校验失败")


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


def _launch_update(folder, install, cancelled):
    """等待助手就绪，返回一次性确认函数。"""
    # Windows 的 rename 不覆盖已有目录，同时阻止两个实例同时安装。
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
                break
            time.sleep(0.1)
        else:
            raise OSError("更新助手未就绪，请检查 PowerShell 是否允许运行更新脚本")
        # 取消后回收助手进程，确认安装时允许主程序先于助手退出。
        Thread(target=process.wait, daemon=True).start()
    except BaseException:
        if process is not None:
            # 尚未发出安装许可；此时助手不能改动安装目录。
            process.kill()
            process.wait()
            process.stdin.close()
        ready.rename(folder)
        raise

    def confirm(accepted):
        with process.stdin:
            if accepted:
                process.stdin.write(b"INSTALL\n")

    return confirm
