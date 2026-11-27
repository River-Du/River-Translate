# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""在后台顺序执行文件操作，由 Tk 主线程分发已完成的结果。"""

from collections import deque
from concurrent.futures import ThreadPoolExecutor


class FileTasks:
    def __init__(self, root):
        self._root = root
        self._worker = ThreadPoolExecutor(max_workers=1)
        self._callbacks = deque()
        self._timer = None

    def submit(self, operation, *args, on_done=None, **kwargs):
        future = self._worker.submit(operation, *args, **kwargs)
        if on_done is not None:
            self._callbacks.append((future, on_done))
            self._schedule_callbacks()
        return future

    def _schedule_callbacks(self):
        if self._callbacks and self._timer is None:
            self._timer = self._root.after(20, self._deliver_results)

    def _deliver_results(self):
        self._timer = None
        try:
            while self._callbacks and self._callbacks[0][0].done():
                future, callback = self._callbacks.popleft()
                callback(future)
        finally:
            self._schedule_callbacks()

    def close(self, *, wait=False):
        if self._timer is not None:
            self._root.after_cancel(self._timer)
            self._timer = None
        self._callbacks.clear()
        # 关闭窗口后，已排队的写入仍会在进程退出前完成。
        self._worker.shutdown(wait=wait)
