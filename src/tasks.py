# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""执行后台任务，在 Tk 主线程交付结果及进度回调。

WindowTasks 可独立执行网络请求，也可用单个工作线程按提交顺序处理文件操作。
有待交付的回调时才轮询 Future。窗口关闭时撤销轮询，已入队的文件操作继续执行。
"""

from concurrent.futures import Future, ThreadPoolExecutor
from threading import Thread


class WindowTasks:
    def __init__(self, root, *, ordered=False):
        self._root = root
        self._executor = ThreadPoolExecutor(max_workers=1) if ordered else None
        self._callbacks = {}
        self._timer = None
        self._closed = False

    def submit(self, operation, *args, on_done=None, on_poll=None, daemon=True, **kwargs):
        if self._closed:
            raise RuntimeError("窗口已关闭")
        if self._executor is not None:
            future = self._executor.submit(operation, *args, **kwargs)
        else:
            future = Future()
            Thread(target=_run, args=(future, operation, args, kwargs), daemon=daemon).start()
        if on_done is not None:
            self._callbacks[future] = (on_done, on_poll)
            self._schedule()
        return future

    def _schedule(self):
        if self._callbacks and self._timer is None:
            self._timer = self._root.after(20, self._deliver)

    def _deliver(self):
        self._timer = None
        try:
            for future, (done, poll) in tuple(self._callbacks.items()):
                if self._closed:  # 上一个回调可能已关闭窗口。
                    break
                if future.done():
                    del self._callbacks[future]
                    done(future)
                elif poll is not None:
                    poll()
        finally:
            self._schedule()

    def close(self, *, wait=False):
        self._closed = True
        if self._timer is not None:
            self._root.after_cancel(self._timer)
            self._timer = None
        self._callbacks.clear()
        if self._executor is not None:
            self._executor.shutdown(wait=wait)


def _run(future, operation, args, kwargs):
    if future.set_running_or_notify_cancel():
        try:
            result = operation(*args, **kwargs)
        except BaseException as error:
            future.set_exception(error)
        else:
            future.set_result(result)
