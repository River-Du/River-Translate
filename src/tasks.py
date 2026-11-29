# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""Tk 在主线程分发后台任务结果。文件操作按提交顺序执行，网络请求可独立完成。"""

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
