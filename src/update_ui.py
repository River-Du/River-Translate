"""帮助页底部的版本检查、下载进度和安装确认。"""

import tkinter as tk
import webbrowser
from http.client import HTTPException
from threading import Event, Thread
from tkinter import ttk

from src.updates import RELEASES_URL, latest_update
from src.windows_update import onedir_install, select_package, start_update


class UpdateFooter(ttk.Frame):
    def __init__(self, parent, version, schedule, close_app):
        super().__init__(parent)
        self.version = version
        self.schedule = schedule
        self.close_app = close_app
        self.cancelled = None
        self.status = ttk.Label(self)
        self.action = ttk.Button(self, text="检查更新", command=self._check)
        self.secondary = ttk.Button(self, text="发布页", command=self._cancel_or_open_release)
        self.action.pack(side=tk.RIGHT)
        self.status.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(1, e.width)))
        self.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event):
        if self.cancelled is not None:
            self.cancelled.set()

    def _check(self):
        self.status.configure(text="正在检查…")
        self.action.configure(state=tk.DISABLED)

        def worker():
            try:
                release = latest_update(self.version)
            except (OSError, ValueError, HTTPException, RecursionError):
                self.schedule(self._checked, None, "检查失败，请稍后重试。")
            else:
                self.schedule(self._checked, release)

        Thread(target=worker, daemon=True).start()

    def _checked(self, release, error=None):
        if not self.winfo_exists():
            return
        self.action.configure(state=tk.NORMAL)
        if not release:
            self.status.configure(text=error or f"当前版本 {self.version}，暂无更新。")
            return
        tag = release["tag_name"]
        self.release_url = f"{RELEASES_URL}/tag/{tag}"
        self.install = onedir_install()
        self.package = select_package(release) if self.install else None
        self.status.configure(text=f"发现新版本 {tag}")
        if self.package:
            self.action.configure(text="下载并重启", command=self._download)
            self.secondary.pack(side=tk.RIGHT, before=self.status, padx=(0, 4))
        else:
            if self.install:
                self.status.configure(text=f"{tag} 暂无可校验的目录版")
            self.action.configure(text="打开下载页", command=self._cancel_or_open_release)

    def _cancel_or_open_release(self):
        if self.cancelled is not None:
            self.cancelled.set()
            self.secondary.configure(state=tk.DISABLED)
            self.status.configure(text="正在取消…")
            return
        try:
            if webbrowser.open(self.release_url):
                return
        except (OSError, webbrowser.Error):
            pass
        self.status.configure(text="无法打开浏览器，请稍后重试。")

    def _download(self):
        self.cancelled = stop = Event()
        self.action.configure(state=tk.DISABLED)
        self.secondary.configure(text="取消更新")
        self.status.configure(text="正在连接下载服务器…")
        self.winfo_toplevel().grab_set()

        def progress(message):
            if not stop.is_set():
                self.status.configure(text=message)

        def worker():
            try:
                confirm = start_update(self.package, self.install, stop,
                                       lambda msg: self.schedule(progress, msg))
            except Exception as error:
                self.schedule(self._finish, None, str(error))
            else:
                if stop.is_set():
                    confirm(False)
                    confirm = None
                self.schedule(self._finish, confirm)

        Thread(target=worker, daemon=False).start()

    def _finish(self, confirm, error=None):
        cancelled = self.cancelled.is_set()
        self.cancelled = None
        if confirm is not None:
            try:
                confirm(not cancelled)
            except OSError as exc:
                error = str(exc)
            else:
                if not cancelled:
                    self.close_app()
                    return
        if self.winfo_exists():
            self.winfo_toplevel().grab_release()
            self.status.configure(text="已取消更新。" if cancelled else f"更新失败：{error}")
            self.secondary.configure(text="发布页", state=tk.NORMAL)
            self.action.configure(text="重新下载", state=tk.NORMAL)
