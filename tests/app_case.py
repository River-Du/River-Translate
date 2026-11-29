"""为窗口测试创建真实的 Tk 主窗口，将配置和历史隔离在临时目录。

默认接管网络任务的提交，让用例控制返回顺序，也可使用真实工作线程。提供推进 Tk 事件、
交付模拟结果和关闭窗口后等待文件任务结束的方法。
"""

import gc
import time
import tkinter as tk
import unittest
from concurrent.futures import Future
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import main


class TranslatorAppTestCase(unittest.TestCase):
    def setUp(self):
        # 在主线程回收上个测试的 Tk 对象，再启动新窗口的后台线程。
        gc.collect()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        config = main.ConfigManager(path / "config.json")
        history = main.HistoryManager(path / "history.json")
        with ExitStack() as startup:
            startup.enter_context(patch.object(main, "ConfigManager", return_value=config))
            startup.enter_context(patch.object(main, "HistoryManager", return_value=history))
            startup.enter_context(patch.object(tk.Tk, "deiconify"))
            startup.enter_context(patch.object(tk.Tk, "after"))
            self.app = main.TranslatorApp()
        self.addCleanup(self.close_app)
        self.app.auto_translate_var.set(False)
        self.submit = self.app._network.submit
        worker = patch.object(self.app._network, "submit")
        self.workers = worker.start()
        self.addCleanup(worker.stop)

    def close_app(self):
        self.app._on_close()
        self.app._config_tasks.close(wait=True)
        self.app._history_tasks.close(wait=True)

    def wait_for(self, predicate):
        deadline = time.monotonic() + 5
        while not predicate():
            self.assertLess(time.monotonic(), deadline, "Timed out waiting for Tk callback")
            self.app.root.update()
            time.sleep(0.005)

    def start_translation(self, text):
        self.app.input_text.delete("1.0", tk.END)
        self.app.input_text.insert("1.0", text)
        self.app._do_translate()
        return self.app._active_request

    def finish_translation(self, request, result):
        future = Future()
        if isinstance(result, Exception):
            future.set_exception(result)
        else:
            future.set_result(result)
        self.app._on_translated(request, future)

    def run_job(self, call=None):
        call = call or self.workers.call_args
        operation, *args = call.args
        future = Future()
        try:
            future.set_result(operation(*args))
        except Exception as error:
            future.set_exception(error)
        self.app.root.after(0, lambda: call.kwargs["on_done"](future))
