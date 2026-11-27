# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""
配置管理与翻译历史管理
"""

import copy
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    RESOURCE_DIR = BASE_DIR

APP_ICON_PATH = RESOURCE_DIR / "assets" / "app.ico"

# ---- 默认配置 ----
DEFAULT_MAX_CHARS = 5000
MIN_ENGINE_MAX_CHARS = 100
MAX_ENGINE_MAX_CHARS = 100000
DEFAULT_REQUEST_TIMEOUT_SECONDS = 30
DEFAULT_AUTO_TRANSLATE_DELAY_MS = 1000
DEFAULT_CLIPBOARD_POLL_MS = 500
MIN_CLIPBOARD_POLL_MS = 100
MAX_CLIPBOARD_POLL_MS = 5000
DEFAULT_HISTORY_MAX_ITEMS = 50
MIN_HISTORY_MAX_ITEMS = 1
MAX_HISTORY_MAX_ITEMS = 200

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
}
VALID_LANGUAGE_CODES = tuple(LANGUAGES)

CONFIG_INT_FIELDS = {
    "request_timeout_seconds": (DEFAULT_REQUEST_TIMEOUT_SECONDS, 1, None),
    "auto_translate_delay_ms": (DEFAULT_AUTO_TRANSLATE_DELAY_MS, 0, 60000),
    "clipboard_poll_ms": (
        DEFAULT_CLIPBOARD_POLL_MS,
        MIN_CLIPBOARD_POLL_MS,
        MAX_CLIPBOARD_POLL_MS,
    ),
    "history_max_items": (
        DEFAULT_HISTORY_MAX_ITEMS,
        MIN_HISTORY_MAX_ITEMS,
        MAX_HISTORY_MAX_ITEMS,
    ),
}

ENGINE_INT_FIELDS = {
    "max_chars": (DEFAULT_MAX_CHARS, MIN_ENGINE_MAX_CHARS, MAX_ENGINE_MAX_CHARS),
}

INT_FIELD_SPECS = {**CONFIG_INT_FIELDS, **ENGINE_INT_FIELDS}

BOOL_FIELDS = (
    "always_on_top",
    "auto_translate",
    "auto_copy",
    "clipboard_translate",
)

ENGINE_API_MODES = {
    "google": ("free", "cloud"),
    "deepl": ("free", "pro"),
}

HISTORY_STRING_FIELDS = (
    "source_text",
    "source_lang",
    "target_text",
    "target_lang",
    "engine",
    "time",
)

HISTORY_DEDUPE_FIELDS = (
    "source_text",
    "source_lang",
    "target_lang",
    "engine",
)


def _int_in_range(value, min_value, max_value):
    if type(value) is not int:
        return False
    if value < min_value:
        return False
    return max_value is None or value <= max_value


def _coerce_choice(value, choices, default):
    return value if isinstance(value, str) and value in choices else default


def coerce_config_int(field, value):
    default, min_value, max_value = INT_FIELD_SPECS[field]
    if _int_in_range(value, min_value, max_value):
        return value
    return default


def parse_config_int(field, value):
    _default, min_value, max_value = INT_FIELD_SPECS[field]
    try:
        parsed = int(str(value).strip())
    except (ValueError, TypeError):
        raise ValueError(config_int_requirement(field))
    if _int_in_range(parsed, min_value, max_value):
        return parsed
    raise ValueError(config_int_requirement(field))


def config_int_requirement(field):
    _default, min_value, max_value = INT_FIELD_SPECS[field]
    if max_value is None and min_value == 1:
        return "大于 0 的整数"
    if max_value is None:
        return f"大于等于 {min_value} 的整数"
    return f"{min_value} ~ {max_value} 的整数"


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


def _write_json(path, data):
    """先写同目录临时文件再原子替换，避免写入中断破坏原文件。"""
    temporary_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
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
    except (OSError, TypeError, UnicodeError, ValueError):
        return False
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass


DEFAULT_CONFIG = {
    "current_engine": "google",
    "source_lang": "auto",
    "target_lang": "auto",
    "always_on_top": True,
    "auto_translate": True,
    "auto_copy": False,
    "clipboard_translate": False,
    "request_timeout_seconds": DEFAULT_REQUEST_TIMEOUT_SECONDS,
    "auto_translate_delay_ms": DEFAULT_AUTO_TRANSLATE_DELAY_MS,
    "clipboard_poll_ms": DEFAULT_CLIPBOARD_POLL_MS,
    "history_max_items": DEFAULT_HISTORY_MAX_ITEMS,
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
            "name": "自定义AI1",
            "api_key": "",
            "base_url": "https://api.deepseek.com",
            "model": "deepseek-v4-flash",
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


AI_ENGINE_CODES = ("ai1", "ai2")
BUILTIN_ENGINE_CODES = tuple(
    code for code in DEFAULT_CONFIG["engines"] if code not in AI_ENGINE_CODES
)


# ============================================================
#  配置管理
# ============================================================
def coerce_engine_api_mode(engine, value):
    default = DEFAULT_CONFIG["engines"][engine]["current_api"]
    return _coerce_choice(value, ENGINE_API_MODES[engine], default)


class ConfigManager:
    """负责 config.json 的读写，缺失时自动补默认值"""

    def __init__(self, path=None):
        self.path = Path(path) if path else BASE_DIR / "user_data" / "config.json"
        self._last_local = None

    def load(self):
        try:
            with _json_lock(self.path, reading=True):
                config = self._merge_defaults(self._read_file())
        except (OSError, ValueError):
            config = self._copy_default()
        self._last_local = copy.deepcopy(config)
        return config

    def save(self, config):
        if not isinstance(config, dict):
            return False
        try:
            if config == self._last_local and self.path.is_file():
                # 已有配置缺少新增字段时，仍需补写默认值。
                with _json_lock(self.path, reading=True):
                    stored = self._read_file()
                    if stored is not None and DEFAULT_CONFIG.keys() <= stored.keys():
                        return True
            with _json_lock(self.path):
                stored = self._read_file()
                if stored is None or self._last_local is None:
                    latest = config
                else:
                    latest = self._merge_defaults(stored)
                    self._apply_changes(latest, self._last_local, config)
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
            with self.path.open("r", encoding="utf-8-sig") as file:
                data = json.load(file)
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

    def _merge_defaults(self, loaded):
        """严格合并：仅保留默认配置中存在的 key，自动清理过期字段"""
        result = self._copy_default()
        if not isinstance(loaded, dict):
            return result

        loaded_engines = loaded.get("engines", {})
        if not isinstance(loaded_engines, dict):
            loaded_engines = {}

        for key in DEFAULT_CONFIG:
            if key not in loaded:
                continue
            if key != "engines":
                result[key] = loaded[key]
                continue

            for eng, defaults in DEFAULT_CONFIG["engines"].items():
                engine_loaded = loaded_engines.get(eng, {})
                if not isinstance(engine_loaded, dict):
                    continue
                # 仅保留该引擎默认中存在的字段
                result["engines"][eng].update(
                    {field: engine_loaded[field] for field in defaults if field in engine_loaded}
                )
        self._normalize_config(result)
        return result

    @staticmethod
    def _normalize_config(config):
        for field in CONFIG_INT_FIELDS:
            config[field] = coerce_config_int(field, config.get(field))
        for field in BOOL_FIELDS:
            if type(config.get(field)) is not bool:
                config[field] = DEFAULT_CONFIG[field]
        config["current_engine"] = _coerce_choice(
            config.get("current_engine"),
            DEFAULT_CONFIG["engines"],
            DEFAULT_CONFIG["current_engine"],
        )
        config["source_lang"] = _coerce_choice(
            config.get("source_lang"),
            VALID_LANGUAGE_CODES,
            DEFAULT_CONFIG["source_lang"],
        )
        config["target_lang"] = _coerce_choice(
            config.get("target_lang"),
            VALID_LANGUAGE_CODES,
            DEFAULT_CONFIG["target_lang"],
        )

        ConfigManager._normalize_engine_fields(config)

    @staticmethod
    def _normalize_engine_fields(config):
        engines = config.get("engines", {})
        if not isinstance(engines, dict):
            config["engines"] = ConfigManager._copy_default()["engines"]
            return

        for engine, defaults in DEFAULT_CONFIG["engines"].items():
            engine_config = engines.get(engine)
            if not isinstance(engine_config, dict):
                engines[engine] = copy.deepcopy(defaults)
                continue

            for field, default in defaults.items():
                value = engine_config.get(field)
                if field == "max_chars":
                    engine_config[field] = coerce_config_int("max_chars", value)
                elif field == "current_api":
                    engine_config[field] = coerce_engine_api_mode(engine, value)
                elif isinstance(default, str) and not isinstance(value, str):
                    engine_config[field] = default

    @staticmethod
    def _copy_default():
        return copy.deepcopy(DEFAULT_CONFIG)


# ============================================================
#  翻译历史管理
# ============================================================
class HistoryManager:
    """记录最近 N 条翻译历史，存 history.json"""

    def __init__(self, path=None, max_items=DEFAULT_HISTORY_MAX_ITEMS):
        self.path = Path(path) if path else BASE_DIR / "user_data" / "history.json"
        self.max_items = coerce_config_int("history_max_items", max_items)

    def get_all(self, *, raise_on_error=False):
        try:
            with _json_lock(self.path, reading=True):
                return self._read()
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            if raise_on_error:
                raise
            return []

    def add(self, entry):
        if not isinstance(entry, dict):
            return False
        normalized = self._normalize_entry(entry)
        dedupe_key = self._dedupe_key(normalized)
        try:
            with _json_lock(self.path):
                history = self._read()
                history = [item for item in history if self._dedupe_key(item) != dedupe_key]
                history.insert(0, normalized)
                return _write_json(self.path, history[: self.max_items])
        except (OSError, ValueError):
            return False

    def clear(self):
        try:
            with _json_lock(self.path):
                return _write_json(self.path, [])
        except OSError:
            return False

    # ------- private -------

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return []
        if not isinstance(data, list):
            raise ValueError("翻译历史应为 JSON 数组")
        history = []
        for entry in data:
            if isinstance(entry, dict):
                history.append(self._normalize_entry(entry))
        return history[: self.max_items]

    @staticmethod
    def _normalize_entry(entry):
        normalized = dict(entry)
        for field in HISTORY_STRING_FIELDS:
            value = normalized.get(field, "")
            if value is None:
                normalized[field] = ""
            else:
                normalized[field] = value if isinstance(value, str) else str(value)
        return normalized

    @staticmethod
    def _dedupe_key(entry):
        return tuple(entry.get(field, "") for field in HISTORY_DEDUPE_FIELDS)
