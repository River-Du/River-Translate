# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""在 user_data 中读写配置和翻译历史。

ConfigManager 根据本窗口上次保存的状态，将本次更改合并到磁盘配置。
HistoryManager 管理历史去重、条数上限和删除。每个 JSON 文件有独立的跨进程锁，写入时使用原子替换。
"""

import copy
import json
import os
import tempfile
import time
from contextlib import contextmanager
from itertools import islice
from pathlib import Path

from src.config import (
    DEFAULT_CONFIG, DEFAULT_HISTORY_MAX_ITEMS, USER_DATA_DIR, coerce_config_int, normalize_config,
)


HISTORY_DEDUPE_FIELDS = ("source_text", "source_lang", "target_lang", "engine")
HISTORY_STRING_FIELDS = (*HISTORY_DEDUPE_FIELDS, "target_text", "time")


@contextmanager
def _json_lock(path, *, reading=False):
    # JSON 会被原子替换，各进程锁定同一个独立文件，关闭句柄即释放锁。
    lock_path = path.with_name(path.name + ".lock")
    if reading:
        try:
            lock_file = lock_path.open("rb")
        except FileNotFoundError:
            try:
                lock_file = lock_path.open("a+b")
            except PermissionError:
                # 只读目录中的旧数据可能没有锁文件，仍允许查看。
                yield
                return
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock_file = lock_path.open("a+b")
    with lock_file:
        if os.name == "nt":
            import msvcrt
            lock_file.seek(0)
            # CRT 的阻塞锁按秒重试，保留十秒上限，缩短短时占用后的等待。
            deadline = time.monotonic() + 10
            while True:
                try:
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except PermissionError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
        else:
            import fcntl
            fcntl.flock(lock_file, fcntl.LOCK_SH if reading else fcntl.LOCK_EX)
        yield


def _read_json(path):
    with path.open("r", encoding="utf-8-sig") as file:
        try:
            return json.load(file)
        except RecursionError as error:
            raise ValueError("JSON 嵌套层数过多") from error


def _write_json(path, data):
    """先写同目录临时文件再原子替换，避免写入中断破坏原文件。"""
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(data, temporary_file, ensure_ascii=False, indent=2)
        os.replace(temporary_path, path)
        temporary_path = None
        return True
    except (OSError, TypeError, ValueError, RecursionError):
        return False
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass


def _same_config(stored, expected):
    # JSON 的 true、1、1.0 在 Python 中相等，配置字段的类型却不同。
    if type(stored) is not type(expected):
        return False
    if isinstance(expected, dict):
        return stored.keys() == expected.keys() and all(
            _same_config(stored[key], value) for key, value in expected.items()
        )
    return stored == expected


class ConfigManager:
    """负责 config.json 的读写，缺失时自动补默认值"""

    def __init__(self, path=None):
        self.path = Path(path) if path else USER_DATA_DIR / "config.json"
        self._last_local = None

    def load(self):
        try:
            with _json_lock(self.path, reading=True):
                config = normalize_config(self._read_file())
        except (OSError, ValueError):
            config = copy.deepcopy(DEFAULT_CONFIG)
        self._last_local = copy.deepcopy(config)
        return config

    def save(self, config):
        if not isinstance(config, dict):
            return False
        try:
            if config == self._last_local and self.path.is_file():
                with _json_lock(self.path, reading=True):
                    stored = self._read_file()
                    if _same_config(stored, normalize_config(stored)):
                        return True
            with _json_lock(self.path):
                stored = self._read_file()
                if stored is not None and self._last_local is not None:
                    self._apply_changes(stored, self._last_local, config)
                else:
                    stored = config
                latest = normalize_config(stored)
                if not _write_json(self.path, latest):
                    return False
        except (OSError, ValueError):
            return False
        # 窗口仍显示自己的设置。用本地快照判断下次改动，避免回写其他窗口的字段。
        self._last_local = copy.deepcopy(config)
        return True

    def save_fields(self, fields):
        """将一个界面的顶层字段合并到本窗口最近保存的配置中。"""
        if not isinstance(fields, dict):
            return False
        base = self._last_local if self._last_local is not None else self.load()
        return self.save({**base, **fields})

    # ------- private -------

    def _read_file(self):
        try:
            data = _read_json(self.path)
        except FileNotFoundError:
            return None
        if not isinstance(data, dict):
            raise ValueError("配置文件的根节点应为 JSON 对象")
        return data

    @staticmethod
    def _apply_changes(latest, previous, local):
        for key in previous.keys() - local.keys():
            latest.pop(key, None)
        for key, value in local.items():
            if key in previous and value == previous[key]:
                continue
            if (
                isinstance(value, dict)
                and isinstance(previous.get(key), dict)
                and isinstance(latest.get(key), dict)
            ):
                ConfigManager._apply_changes(latest[key], previous[key], value)
            else:
                latest[key] = value


class HistoryManager:
    """记录最近 N 条翻译历史，存 history.json"""

    def __init__(self, path=None, max_items=DEFAULT_HISTORY_MAX_ITEMS):
        self.path = Path(path) if path else USER_DATA_DIR / "history.json"
        self.max_items = coerce_config_int("history_max_items", max_items)

    def get_all(self, *, raise_on_error=False):
        try:
            with _json_lock(self.path, reading=True):
                return self._visible_entries(self._read())
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            if raise_on_error:
                raise
            return []

    def add(self, entry):
        if not isinstance(entry, dict):
            return False
        if self.max_items == 0:
            return True  # 暂停记录，保留已有历史。
        normalized = self._normalize_entry(entry)
        dedupe_key = self._dedupe_key(normalized)
        try:
            with _json_lock(self.path):
                history = self._visible_entries(self._read())
                history = [item for item in history if self._dedupe_key(item) != dedupe_key]
                history.insert(0, normalized)
                return _write_json(self.path, history[: self.max_items])
        except (OSError, ValueError):
            return False

    def delete(self, entry):
        """删除选中的那一条，并返回最新的可见记录。其他窗口已替换的记录予以保留。"""
        selected = self._normalize_entry(entry)
        with _json_lock(self.path):
            records = self._read()
            for index, record in enumerate(records):
                if isinstance(record, dict) and self._normalize_entry(record) == selected:
                    del records[index]
                    if not _write_json(self.path, records):
                        raise OSError("无法写入翻译历史")
                    break
            return self._visible_entries(records)

    def clear(self):
        try:
            with _json_lock(self.path):
                return _write_json(self.path, [])
        except OSError:
            return False

    # ------- private -------

    def _read(self):
        try:
            data = _read_json(self.path)
        except FileNotFoundError:
            return []
        if not isinstance(data, list):
            raise ValueError("翻译历史应为 JSON 数组")
        return data

    def _visible_entries(self, records):
        entries = (entry for entry in records if isinstance(entry, dict))
        return [self._normalize_entry(entry) for entry in islice(entries, self.max_items or None)]

    @staticmethod
    def _normalize_entry(entry):
        normalized = dict(entry)
        for field in HISTORY_STRING_FIELDS:
            value = normalized.get(field, "")
            normalized[field] = "" if value is None else str(value)
        return normalized

    @staticmethod
    def _dedupe_key(entry):
        return tuple(entry[field] for field in HISTORY_DEDUPE_FIELDS)
