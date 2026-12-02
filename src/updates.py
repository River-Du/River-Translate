# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""查询 GitHub 正式发行版，为 Windows x64 目录版准备更新。

按版本、文件名和 SHA-256 信息选择附件，下载后校验大小、摘要及 ZIP 目录结构。
更新助手就绪后将安装决定交回界面。由助手启动的新版在主窗口初始化后写入启动确认。
"""

import hashlib
import json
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
import zlib
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPOSITORY = "River-Du/River-Translate"
PROJECT_URL = f"https://github.com/{REPOSITORY}"
RELEASES_URL = f"{PROJECT_URL}/releases"
EXE_NAME = "River Translate.exe"
UPDATE_HELPER = Path("_internal/assets/apply-update.ps1")
UPDATE_DIR = ".river-update"
UPDATE_BUSY = f"已有更新正在安装或需要恢复，请检查 {UPDATE_DIR}"


def parse_version(tag):
    match = re.fullmatch(r"[vV]?([0-9]+)\.([0-9]+)(?:\.([0-9]+))?", tag)
    if not match:
        raise ValueError("无法识别发行版本号")
    return tuple(map(int, match.groups(default="0")))


def latest_update(current_version):
    """返回同一次查询中的版本和附件信息，供显示和下载共同使用。"""
    request = Request(
        f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "River-Translate"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            release = json.load(response)
    except HTTPError as error:
        error.close()
        raise
    tag = release.get("tag_name") if isinstance(release, dict) else None
    if not isinstance(tag, str):
        raise ValueError("发行信息缺少版本号")
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("发行信息不是正式版")
    return release if parse_version(tag) > parse_version(current_version) else None


def onedir_install():
    if not getattr(sys, "frozen", False) or sysconfig.get_platform() != "win-amd64":
        return None
    exe = Path(sys.executable).resolve()
    bundle = getattr(sys, "_MEIPASS", None)
    if (exe.name == EXE_NAME and bundle and Path(bundle).resolve() == exe.parent / "_internal"
            and (exe.parent / UPDATE_HELPER).is_file()):
        return exe.parent
    return None


def confirm_update_startup():
    if os.environ.pop("RIVER_TRANSLATE_UPDATE_STARTUP", None) == "1":
        install = onedir_install()
        if install is not None:
            try:
                (install / UPDATE_DIR / f"started-{os.getpid()}").touch()
            except OSError:
                pass  # 助手会保留备份并提示；已经打开的新版仍可使用。


@dataclass(frozen=True)
class Package:
    url: str
    size: int
    sha256: str


class PackageMismatch(ValueError):
    """附件不可用或与发布信息不符，重试前应重新查询。"""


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
    if (install / UPDATE_DIR).exists():
        raise ValueError(UPDATE_BUSY)
    with tempfile.TemporaryDirectory(prefix=".river-download-", dir=install) as stage:
        folder = Path(stage) / "package"
        folder.mkdir()
        with tempfile.TemporaryFile(dir=folder) as archive:
            _download(package, archive, cancelled, report)
            report("校验通过，正在解压…")
            try:
                with zipfile.ZipFile(archive) as contents:
                    _extract_package(contents, folder, cancelled)
            except (zipfile.BadZipFile, EOFError, zlib.error) as error:
                raise PackageMismatch("更新包已损坏，请重新检查更新") from error
        shutil.copyfile(install / UPDATE_HELPER, folder / UPDATE_HELPER.name)
        _check_cancelled(cancelled)
        report("正在启动更新助手…")
        return _launch_update(folder, install, cancelled)


def _download(package, archive, cancelled, report):
    checksum = hashlib.sha256()
    size = 0
    last_percent = 0
    try:
        connection = urlopen(package.url, timeout=30)
    except HTTPError as error:
        error.close()
        if error.code in (404, 410):
            raise PackageMismatch("发布附件已不可用，请重新检查更新") from error
        raise
    with connection as response:
        for chunk in _read_chunks(response, cancelled):
            size += len(chunk)
            if size > package.size:
                raise PackageMismatch("更新包大小与发布信息不符")
            archive.write(chunk)
            checksum.update(chunk)
            percent = size * 100 // package.size
            if percent >= last_percent + 5 or percent == 100:
                report(f"已下载 {percent}%")
                last_percent = percent
        if size < package.size and response.headers.get("Content-Length") == str(package.size):
            raise OSError("连接提前结束，更新包未下载完整")
    _check_cancelled(cancelled)
    if size != package.size or checksum.hexdigest() != package.sha256:
        raise PackageMismatch("更新包与发布信息不符，请重新检查更新")


def _read_chunks(stream, cancelled):
    while True:
        _check_cancelled(cancelled)
        chunk = stream.read1(256 * 1024)
        if not chunk:
            return
        yield chunk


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
            raise PackageMismatch("更新包路径无效，请重新检查更新")
        if member.is_dir():
            continue
        if parts[1:] != [EXE_NAME] and parts[1:2] != ["_internal"]:
            raise PackageMismatch("更新包不是 Windows 目录版，请重新检查更新")
        target = folder.joinpath(*parts[1:])
        target.parent.mkdir(parents=True, exist_ok=True)
        with package.open(member) as source, target.open("xb") as out:
            for chunk in _read_chunks(source, cancelled):
                out.write(chunk)
    required = (EXE_NAME, "_internal/assets/app.ico", UPDATE_HELPER)
    if not all((folder / item).is_file() for item in required):
        raise PackageMismatch("更新包不完整，请重新检查更新")


def _launch_update(folder, install, cancelled):
    """等待助手就绪，返回一次性确认函数。"""
    # Windows 的 rename 不覆盖已有目录，同时阻止两个实例同时安装。
    ready = install / UPDATE_DIR
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        folder.rename(ready)
    except FileExistsError:
        raise ValueError(UPDATE_BUSY) from None
    process = None
    try:
        # 取消更新后，退出中的助手也应释放安装目录。
        process = subprocess.Popen(
            [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(ready / UPDATE_HELPER.name), str(os.getpid())],
            stdin=subprocess.PIPE, cwd=powershell.parent, creationflags=subprocess.CREATE_NO_WINDOW,
        )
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
