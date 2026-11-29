# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""定义应用的配置格式、默认值和有效选项。

normalize_config 将已读取的数据整理成完整配置。设置表单与引擎共用数值范围和接口选项，
各窗口从配置生成 Provider 显示名。本模块也确定源码版与打包版的资源和用户数据路径。
"""

import copy
import sys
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
}

INT_FIELD_SPECS = {
    **CONFIG_INT_FIELDS,
    "max_chars": (DEFAULT_MAX_CHARS, 100, MAX_ENGINE_MAX_CHARS),
}

ENGINE_API_MODES = {
    "google": ("free", "cloud"),
    "deepl": ("free", "pro"),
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


def _coerce_choice(value, choices, default):
    return value if isinstance(value, str) and value in choices else default


def coerce_config_int(field, value):
    default, min_value, max_value = INT_FIELD_SPECS[field]
    if _int_in_range(value, min_value, max_value):
        return value
    return default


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
    return _coerce_choice(value, ENGINE_API_MODES[engine], default)


def _with_defaults(values, defaults):
    if not isinstance(values, dict):
        return copy.deepcopy(defaults)
    result = {}
    for key, default in defaults.items():
        value = values.get(key, default)
        if isinstance(default, dict):
            value = _with_defaults(value, default)
        elif type(value) is not type(default):
            value = default
        result[key] = value
    return result


def normalize_config(loaded):
    """按默认结构和类型读取配置，再校验数值范围和可选项。"""
    config = _with_defaults(loaded, DEFAULT_CONFIG)
    for field in CONFIG_INT_FIELDS:
        config[field] = coerce_config_int(field, config[field])
    config["current_engine"] = _coerce_choice(
        config["current_engine"], DEFAULT_CONFIG["engines"], DEFAULT_CONFIG["current_engine"]
    )
    for field in ("source_lang", "target_lang"):
        config[field] = _coerce_choice(config[field], LANGUAGES, DEFAULT_CONFIG[field])

    used_names = set(BUILTIN_ENGINE_NAMES.values())
    for engine, fields in config["engines"].items():
        limit = min(fields["max_chars"], MAX_ENGINE_MAX_CHARS)
        fields["max_chars"] = coerce_config_int("max_chars", limit)
        if engine in ENGINE_API_MODES:
            fields["current_api"] = coerce_engine_api_mode(engine, fields["current_api"])
        if engine in AI_ENGINE_CODES:
            default = DEFAULT_CONFIG["engines"][engine]["name"]
            name = fields["name"].strip() or default
            if name in used_names:
                name = default
                suffix = 2
                while name in used_names:
                    name = f"{default} {suffix}"
                    suffix += 1
            fields["name"] = name
            used_names.add(name)
    return config
