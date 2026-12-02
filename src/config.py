# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""定义应用配置，读写用户的配置与翻译历史。

设置表单和翻译客户端共用字段校验和引擎选项。ConfigManager 将本窗口的更改合并到磁盘配置，
HistoryManager 管理历史去重、条数上限与删除。两个 JSON 文件分别加锁，并使用原子替换写入。
"""

import copy
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from itertools import islice
from operator import itemgetter
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    RESOURCE_DIR = BASE_DIR

APP_ICON_PATH = RESOURCE_DIR / "assets" / "app.ico"
USER_DATA_DIR = BASE_DIR / "user_data"

# ---- 默认配置 ----
DEFAULT_MAX_CHARS = 5000
MAX_ENGINE_MAX_CHARS = 99999
DEFAULT_REQUEST_TIMEOUT_SECONDS = 30
DEFAULT_HISTORY_MAX_ITEMS = 50
DEFAULT_WINDOW_WIDTH = 600

LANGUAGES = {
    "auto": "自动检测",
    "zh": "中文",
    "en": "英语",
    "ja": "日语",
    "ko": "韩语",
    "fr": "法语",
    "de": "德语",
    "ru": "俄语",
    "es": "西班牙语",
    "ar": "阿拉伯语",
}

CONFIG_INT_FIELDS = {
    "request_timeout_seconds": (DEFAULT_REQUEST_TIMEOUT_SECONDS, 1, None),
    "auto_translate_delay_ms": (1000, 0, 60000),
    "clipboard_poll_ms": (500, 100, 5000),
    "history_max_items": (DEFAULT_HISTORY_MAX_ITEMS, 0, 200),
    "window_width": (DEFAULT_WINDOW_WIDTH, 1, None),
    "window_height": (640, 1, None),
}

INT_FIELD_SPECS = {
    **CONFIG_INT_FIELDS,
    "max_chars": (DEFAULT_MAX_CHARS, 100, MAX_ENGINE_MAX_CHARS),
}

# 接口编号、设置页名称和对应的密钥字段。免费公共接口无需密钥。
ENGINE_API_OPTIONS = {
    "google": {"free": ("谷歌免费接口", None), "cloud": ("Google Cloud", "api_key")},
    "deepl": {"free": ("DeepL Free", "api_key_free"), "pro": ("DeepL Pro", "api_key_pro")},
}

DEFAULT_CONFIG = {
    "current_engine": "google",
    "source_lang": "auto",
    "target_lang": "auto",
    "always_on_top": True,
    "auto_translate": True,
    "auto_copy": False,
    "clipboard_translate": False,
    **{name: spec[0] for name, spec in CONFIG_INT_FIELDS.items()},
    "engines": {
        "google": {"api_key": "", "current_api": "free", "max_chars": DEFAULT_MAX_CHARS},
        "baidu": {"app_id": "", "secret_key": "", "max_chars": DEFAULT_MAX_CHARS},
        "deepl": {
            "api_key_free": "",
            "api_key_pro": "",
            "current_api": "free",
            "max_chars": DEFAULT_MAX_CHARS,
        },
        "ai1": {
            "name": "DeepSeek",
            "api_key": "",
            "base_url": "https://api.deepseek.com",
            "model": "deepseek-flash",
            "domain": "",
            "max_chars": DEFAULT_MAX_CHARS,
        },
        "ai2": {
            "name": "自定义AI2",
            "api_key": "",
            "base_url": "",
            "model": "",
            "domain": "",
            "max_chars": DEFAULT_MAX_CHARS,
        },
    },
}

BUILTIN_ENGINE_NAMES = {"google": "谷歌翻译", "baidu": "百度翻译", "deepl": "DeepL"}
AI_ENGINE_CODES = tuple(code for code, fields in DEFAULT_CONFIG["engines"].items() if "name" in fields)


def _int_in_range(value, min_value, max_value):
    return type(value) is int and value >= min_value and (max_value is None or value <= max_value)


def normalize_config_text(value, default):
    """配置文件和设置表单都忽略两端空白，留空时使用字段默认值。"""
    return (value.strip() or default) if isinstance(value, str) else default


def _coerce_choice(value, choices, default):
    value = normalize_config_text(value, default)
    return value if value in choices else default


def coerce_config_int(field, value):
    default, min_value, max_value = INT_FIELD_SPECS[field]
    if field == "max_chars" and type(value) is int:
        value = min(value, max_value)  # 旧配置可能使用了更高的引擎字数上限。
    return value if _int_in_range(value, min_value, max_value) else default


def parse_config_int(field, value):
    _, lower, upper = INT_FIELD_SPECS[field]
    try:
        parsed = int(str(value).strip())
    except ValueError:
        pass
    else:
        if _int_in_range(parsed, lower, upper):
            return parsed
    requirement = f"{lower} ~ {upper} 的整数" if upper is not None else f"大于 {lower - 1} 的整数"
    raise ValueError(requirement)


def engine_names(config):
    """返回当前配置的显示名称，键的顺序与引擎选择框一致。"""
    return {code: fields["name"] if "name" in fields else BUILTIN_ENGINE_NAMES[code]
            for code, fields in config["engines"].items()}


def coerce_engine_api_mode(engine, value):
    default = DEFAULT_CONFIG["engines"][engine]["current_api"]
    return _coerce_choice(value, ENGINE_API_OPTIONS[engine], default)


def _normalize_fields(values, defaults):
    if not isinstance(values, dict):
        return copy.deepcopy(defaults)
    result = {}
    for key, default in defaults.items():
        value = values.get(key, default)
        if isinstance(default, dict):
            value = _normalize_fields(value, default)
        elif isinstance(default, str):
            value = normalize_config_text(value, default)
        elif type(default) is int:
            value = coerce_config_int(key, value)
        elif type(value) is not type(default):
            value = default
        result[key] = value
    return result


class ProviderNameConflict(ValueError):
    def __init__(self, engine, name):
        self.engine = engine
        super().__init__(f"Provider 名称“{name}”已被使用，请更换名称。")


def check_provider_names(engines, *, repair=False):
    """新提交的重名应提示用户，读取旧文件时为重名项分配可用的默认名称。"""
    used = set(BUILTIN_ENGINE_NAMES.values())
    for code in AI_ENGINE_CODES:
        name = engines[code]["name"]
        if name in used:
            if not repair:
                raise ProviderNameConflict(code, name)
            default = DEFAULT_CONFIG["engines"][code]["name"]
            name = default
            suffix = 2
            while name in used:
                name = f"{default} {suffix}"
                suffix += 1
            engines[code]["name"] = name
        used.add(name)


def normalize_config(loaded, *, repair_names=True):
    """按默认结构读取配置，校验字段值、引擎选项和 Provider 名称。"""
    config = _normalize_fields(loaded, DEFAULT_CONFIG)
    for field, choices in (("current_engine", config["engines"]), ("source_lang", LANGUAGES),
                           ("target_lang", LANGUAGES)):
        config[field] = _coerce_choice(config[field], choices, DEFAULT_CONFIG[field])
    for engine in ENGINE_API_OPTIONS:
        fields = config["engines"][engine]
        fields["current_api"] = coerce_engine_api_mode(engine, fields["current_api"])
    check_provider_names(config["engines"], repair=repair_names)
    return config


def _same_config(left, right):
    # JSON 的 true、1、1.0 在 Python 中相等，配置字段的类型却不同。
    if left is right:
        return True
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            _same_config(value, right[key]) for key, value in left.items()
        )
    return left == right


class ConfigManager:
    """负责 config.json 的读写，缺失时自动补默认值"""

    def __init__(self, path=None):
        self.path = Path(path) if path else USER_DATA_DIR / "config.json"
        self._last_local = None

    def load(self):
        try:
            with _json_lock(self.path, reading=True):
                stored = _read_json(self.path, dict)
        except (OSError, ValueError):
            stored = None
        config = normalize_config(stored)
        self._last_local = copy.deepcopy(config)
        return config

    def save(self, config, *, raise_on_error=False, replace_fields=()):
        try:
            if not isinstance(config, dict):
                raise ValueError("配置应为字典")
            if not replace_fields and _same_config(config, self._last_local) and self.path.is_file():
                with _json_lock(self.path, reading=True):
                    stored = _read_json(self.path, dict)
                    if _same_config(stored, normalize_config(stored)):
                        return True
            with _json_lock(self.path):
                stored = _read_json(self.path, dict)
                if stored is not None and self._last_local is not None:
                    merged = normalize_config(stored)
                    self._apply_changes(merged, self._last_local, config)
                    for key in replace_fields:
                        merged[key] = config[key]
                else:
                    merged = config
                latest = normalize_config(merged, repair_names=False)
                if not _same_config(stored, latest):
                    _write_json(self.path, latest)
        except (OSError, ValueError):
            if raise_on_error:
                raise
            return False
        # 窗口仍显示自己的设置。用本地快照判断下次改动，避免回写其他窗口的字段。
        self._last_local = copy.deepcopy(config)
        return True

    def save_fields(self, fields, *, raise_on_error=False, replace=False):
        """合并本窗口的修改。需要成组写入的字段可用 replace 显式替换。"""
        replace_fields = fields if replace else ()
        if isinstance(fields, dict):
            base = self._last_local if self._last_local is not None else self.load()
            fields = {**base, **fields}
        return self.save(fields, raise_on_error=raise_on_error, replace_fields=replace_fields)

    @staticmethod
    def _apply_changes(latest, previous, local):
        if local is previous:
            return
        for key in previous.keys() - local.keys():
            latest.pop(key, None)
        for key, value in local.items():
            old = previous.get(key)
            if isinstance(value, dict) and isinstance(old, dict) and isinstance(latest.get(key), dict):
                ConfigManager._apply_changes(latest[key], old, value)
            elif key not in previous or not _same_config(value, old):
                latest[key] = value


HISTORY_DEDUPE_FIELDS = ("source_text", "source_lang", "target_lang", "engine")
HISTORY_STRING_FIELDS = (*HISTORY_DEDUPE_FIELDS, "target_text", "time")
_history_key = itemgetter(*HISTORY_DEDUPE_FIELDS)


class HistoryManager:
    """记录最近 N 条翻译历史，存 history.json"""

    def __init__(self, path=None, max_items=DEFAULT_HISTORY_MAX_ITEMS):
        self.path = Path(path) if path else USER_DATA_DIR / "history.json"
        self.max_items = coerce_config_int("history_max_items", max_items)

    def get_all(self, *, raise_on_error=False):
        try:
            with _json_lock(self.path, reading=True):
                records = self._read()
            return self._visible_entries(records)
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            if raise_on_error:
                raise
            return []

    def add(self, entry):
        normalized = self._normalize_entry(entry)
        if normalized is None:
            return False
        if self.max_items == 0:
            return True  # 暂停记录，保留已有历史。
        dedupe_key = _history_key(normalized)
        try:
            with _json_lock(self.path):
                entries = self._normalized_entries(self._read())
                older = (item for item in entries if _history_key(item) != dedupe_key)
                _write_json(self.path, [normalized, *islice(older, self.max_items - 1)])
            return True
        except (OSError, ValueError):
            return False

    def delete(self, entry):
        """删除选中的那一条，并返回最新的可见记录。其他窗口已替换的记录予以保留。"""
        selected = self._normalize_entry(entry)
        if selected is None:
            return self.get_all(raise_on_error=True)
        with _json_lock(self.path):
            records = self._read()
            for index, record in enumerate(records):
                if self._normalize_entry(record) == selected:
                    del records[index]
                    _write_json(self.path, records)
                    break
        return self._visible_entries(records)

    def clear(self):
        try:
            with _json_lock(self.path):
                _write_json(self.path, [])
            return True
        except OSError:
            return False

    # ------- private -------

    def _read(self):
        return _read_json(self.path, list) or []

    def _visible_entries(self, records):
        return list(islice(self._normalized_entries(records), self.max_items or None))

    def _normalized_entries(self, records):
        return filter(None, map(self._normalize_entry, records))

    @staticmethod
    def _normalize_entry(entry):
        if not isinstance(entry, dict):
            return None
        normalized = dict(entry)
        for field in HISTORY_STRING_FIELDS:
            value = normalized.get(field, "")
            normalized[field] = "" if value is None else str(value)
        if normalized["source_text"].strip() or normalized["target_text"].strip():
            return normalized
        return None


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


def _read_json(path, root_type):
    """文件缺失时返回 None。已有文件必须包含调用方需要的 JSON 对象或数组。"""
    try:
        with path.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)
    except FileNotFoundError:
        return None
    except RecursionError as error:
        raise ValueError("JSON 嵌套层数过多") from error
    if not isinstance(data, root_type):
        kind = "对象" if root_type is dict else "数组"
        raise ValueError(f"{path.name} 应为 JSON {kind}")
    return data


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
    except (TypeError, RecursionError) as error:
        raise ValueError("数据无法写入 JSON 文件") from error
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass
