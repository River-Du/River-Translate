# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""将翻译请求转换为各服务的 HTTP 请求，并解析译文或服务错误。

TranslationRequest 保留提交时的原文、语言选项和客户端，执行时解析“自动中英”目标。
谷歌、百度和 DeepL 分别处理各自的接口。两个 AI 槽位共用 OpenAI 兼容客户端，各自读取设置。
"""

import hashlib
import html
import http.client
import json
import random
import re
import socket
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from html.entities import html5

from src.config import (
    DEFAULT_REQUEST_TIMEOUT_SECONDS,
    LANGUAGES,
    coerce_config_int,
    coerce_engine_api_mode,
)

# ============================================================
#  API 语言代码映射
# ============================================================
LANG_DEEPL = {
    "auto": None, "zh": "ZH", "en": "EN", "ja": "JA", "ko": "KO",
    "fr": "FR", "de": "DE", "ru": "RU", "es": "ES", "ar": "AR",
}

LANG_DEEPL_TARGET = {code: value for code, value in LANG_DEEPL.items() if value is not None}
LANG_DEEPL_TARGET["en"] = "EN-US"

LANG_BAIDU = {
    "auto": "auto", "zh": "zh", "en": "en", "ja": "jp", "ko": "kor",
    "fr": "fra", "de": "de", "ru": "ru", "es": "spa", "ar": "ara",
}

CJK_CHARACTER_NAME_PREFIXES = (
    "CJK UNIFIED IDEOGRAPH-",
    "CJK COMPATIBILITY IDEOGRAPH-",
)

CJK_CODEPOINT_RANGES = (
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2A6DF),
    (0x2A700, 0x2B73F),
    (0x2B740, 0x2B81F),
    (0x2B820, 0x2CEAF),
    (0x2CEB0, 0x2EBEF),
    (0x30000, 0x3134F),
)

BAIDU_AUTH_ERROR_CODES = ("52003", "58000", "58002", "90107")
BAIDU_NETWORK_ERROR_CODES = ("52001", "52002")
BAIDU_QUOTA_ERROR_CODES = ("54003", "54004", "54005")


def resolve_target_language(target_language: str, text: str) -> str:
    """自动中英按每个汉字 3 票、其他字母各 1 票判断，汉字票数较多时译为英语。"""
    if target_language != "auto":
        return target_language
    if text.isascii():
        return "zh"

    han = other_letters = 0
    for character in text:
        if is_chinese_character(character):
            han += 1
        elif character.isalpha():
            other_letters += 1
    return "en" if 3 * han > other_letters else "zh"


def is_chinese_character(character: str) -> bool:
    """判断单个字符是否为 CJK 汉字，并兼容旧版 Python 的 Unicode 数据库。"""
    if len(character) != 1:
        return False
    name = unicodedata.name(character, "")
    if name:
        return name.startswith(CJK_CHARACTER_NAME_PREFIXES)
    codepoint = ord(character)
    return any(start <= codepoint <= end for start, end in CJK_CODEPOINT_RANGES)


# ============================================================
#  异常类
# ============================================================
class TranslationError(Exception):
    pass


class NetworkError(TranslationError):
    pass


class AuthError(TranslationError):
    pass


class QuotaError(TranslationError):
    pass


class ParseError(TranslationError):
    pass


_HTML_REFERENCE = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]*|#(?:[0-9]+|[xX][0-9A-Fa-f]+));")


def _decode_reference(match):
    reference = match[0]
    if reference.startswith("&#"):
        return html.unescape(reference)
    return html5.get(reference[1:], reference)


def _translation_text(value, error_message):
    if isinstance(value, str):
        # 译文是纯文本。仅还原完整的字符引用，保留网址中的 &copyMode 等参数。
        text = _HTML_REFERENCE.sub(_decode_reference, value)
        if text.strip():
            return text
    raise ParseError(error_message)


def _validate_language_pair(source_language, target_language):
    if not isinstance(source_language, str) or source_language not in LANGUAGES:
        raise TranslationError(f"不支持的源语言: {source_language}")
    if target_language == "auto":
        raise TranslationError("目标语言必须解析为具体语言")
    if not isinstance(target_language, str) or target_language not in LANGUAGES:
        raise TranslationError(f"不支持的目标语言: {target_language}")


def _map_language(mapping, language, role):
    try:
        return mapping[language]
    except (KeyError, TypeError):
        raise TranslationError(f"{role}语言尚未被当前引擎支持: {language}") from None


# ============================================================
#  基础翻译器
# ============================================================
class BaseTranslator(ABC):
    timeout = DEFAULT_REQUEST_TIMEOUT_SECONDS
    _HTTP_ERRORS = {
        401: (AuthError, "身份验证失败，请检查认证信息"),
        403: (AuthError, "服务拒绝访问"),
        408: (NetworkError, "请求超时"),
        429: (QuotaError, "请求频率受限，请稍后再试"),
    }

    @abstractmethod
    def translate(self, text, source_lang, target_lang):
        pass

    def _request(self, url, data, headers=None, *, form=False):
        try:
            if form:
                body = urllib.parse.urlencode(data).encode("ascii")
                content_type = "application/x-www-form-urlencoded"
            else:
                body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                content_type = "application/json"
            request = urllib.request.Request(url, data=body, headers={"Content-Type": content_type})
            for name, value in (headers or {}).items():
                if name.lower() in ("authorization", "x-goog-api-key"):
                    request.add_unredirected_header(name, value)
                else:
                    request.add_header(name, value)
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8-sig"))
        except urllib.error.HTTPError as e:
            try:
                with e:
                    err_body = e.read().decode("utf-8-sig", errors="replace")
            except (OSError, http.client.HTTPException, ValueError):
                err_body = ""
            self._handle_http_error(e.code, err_body, (e.headers or {}).get("Content-Type", ""))
        except urllib.error.URLError as e:
            reason = e.reason
            reason_text = str(reason).lower()
            is_timeout = (
                isinstance(reason, (TimeoutError, socket.timeout))
                or "timed out" in reason_text
                or "timeout" in reason_text
            )
            if is_timeout:
                raise NetworkError("请求超时") from e
            raise NetworkError("网络连接失败，请检查网络") from e
        except (TimeoutError, socket.timeout) as e:
            raise NetworkError("请求超时") from e
        except (http.client.HTTPException, OSError) as e:
            raise NetworkError("网络连接失败，请检查网络") from e
        except UnicodeDecodeError as e:
            raise ParseError("响应编码异常，无法解析") from e
        except json.JSONDecodeError as e:
            raise ParseError("响应格式异常，无法解析") from e
        except (TypeError, UnicodeError, ValueError) as e:
            raise TranslationError("请求地址或参数格式异常") from e

    def _handle_http_error(self, code, body, content_type):
        if code in self._HTTP_ERRORS:
            error, hint = self._HTTP_ERRORS[code]
        elif 500 <= code < 600:
            error, hint = NetworkError, "翻译服务暂时不可用，请稍后再试"
        else:
            error, hint = TranslationError, "请求失败"
        detail = self._extract_error_message(body, content_type)
        raise error(f"HTTP {code}: {detail or hint}")

    def _extract_error_message(self, body, content_type):
        if not body:
            return ""
        try:
            err = json.loads(body)
        except json.JSONDecodeError:
            err = None
        if isinstance(err, dict):
            error = err.get("error")
            if isinstance(error, str):
                msg = error
            else:
                fields = error if isinstance(error, dict) else err
                msg = fields.get("message") or fields.get("error_msg")
        else:
            media_type = content_type.partition(";")[0].strip().lower()
            if media_type in ("text/html", "application/xhtml+xml"):
                return ""
            msg = body.strip()[:200]
        detail = str(msg).strip() if msg is not None else ""
        return "" if re.match(r"<(?:!doctype\s+html|html)\b", detail, re.I) else detail


# ============================================================
#  DeepL 翻译器（免费/付费接口各自独立 API Key）
# ============================================================
class DeepLTranslator(BaseTranslator):
    _HTTP_ERRORS = {
        **BaseTranslator._HTTP_ERRORS,
        456: (QuotaError, "已达到 DeepL 使用限额，请检查账户用量"),
        529: BaseTranslator._HTTP_ERRORS[429],
    }

    def __init__(self, config):
        self.current_api = coerce_engine_api_mode("deepl", config.get("current_api"))
        self.api_key = str(config.get(f"api_key_{self.current_api}") or "")

    def translate(self, text, source_lang, target_lang):
        if not self.api_key:
            raise AuthError("请先配置 DeepL API 密钥")
        _validate_language_pair(source_lang, target_lang)

        host = "api-free.deepl.com" if self.current_api == "free" else "api.deepl.com"
        url = f"https://{host}/v2/translate"

        params = {
            "text": [text],
            "target_lang": _map_language(LANG_DEEPL_TARGET, target_lang, "目标"),
        }
        src = _map_language(LANG_DEEPL, source_lang, "源")
        if src:
            params["source_lang"] = src

        result = self._request(url, params, {"Authorization": f"DeepL-Auth-Key {self.api_key}"})
        if not isinstance(result, dict):
            raise ParseError("DeepL API 响应格式异常")
        translations = result.get("translations", [])
        if not isinstance(translations, list) or not translations:
            raise ParseError("未获得翻译结果")

        try:
            translated = translations[0]["text"]
        except (KeyError, TypeError):
            raise ParseError("DeepL API 响应格式异常")
        return _translation_text(translated, "DeepL API 响应格式异常")


# ============================================================
#  百度翻译器
# ============================================================
class BaiduTranslator(BaseTranslator):
    def __init__(self, config):
        self.app_id = str(config.get("app_id") or "")
        self.secret_key = str(config.get("secret_key") or "")

    def translate(self, text, source_lang, target_lang):
        if not self.app_id or not self.secret_key:
            raise AuthError("请先配置百度翻译 AppID 和 SecretKey")
        _validate_language_pair(source_lang, target_lang)

        url = "https://fanyi-api.baidu.com/api/trans/vip/translate"

        salt = str(random.randint(32768, 65536))
        src = _map_language(LANG_BAIDU, source_lang, "源")
        tgt = _map_language(LANG_BAIDU, target_lang, "目标")

        sign_raw = self.app_id + text + salt + self.secret_key
        sign = hashlib.md5(sign_raw.encode("utf-8")).hexdigest()

        params = {
            "q": text, "from": src, "to": tgt,
            "appid": self.app_id, "salt": salt, "sign": sign,
        }

        result = self._request(url, params, form=True)
        if not isinstance(result, dict):
            raise ParseError("百度翻译响应格式异常")

        if "error_code" in result:
            code = str(result["error_code"])
            msg = result.get("error_msg", "未知错误")
            if code == "54001":
                raise AuthError("百度翻译签名错误，请检查 SecretKey")
            if code in BAIDU_AUTH_ERROR_CODES:
                raise AuthError(f"百度翻译认证失败: {msg}")
            if code in BAIDU_NETWORK_ERROR_CODES:
                raise NetworkError(f"百度翻译服务异常: {msg}")
            if code in BAIDU_QUOTA_ERROR_CODES:
                raise QuotaError(f"百度翻译频率或配额受限: {msg}")
            raise TranslationError(f"百度翻译错误 ({code}): {msg}")

        translations = result.get("trans_result", [])
        if not isinstance(translations, list):
            raise ParseError("百度翻译响应格式异常")
        if not translations:
            raise ParseError("未获得翻译结果")

        parts = []
        for item in translations:
            if not isinstance(item, dict):
                raise ParseError("百度翻译响应格式异常")
            part = item.get("dst", "")
            if part is None or part == "":
                continue
            if not isinstance(part, str):
                raise ParseError("百度翻译响应格式异常")
            parts.append(part)
        return _translation_text("\n".join(parts), "百度翻译响应格式异常")


# ============================================================
#  OpenAI 格式翻译器（兼容 OpenAI / Ollama / vLLM 等）
# ============================================================
class OpenAITranslator(BaseTranslator):
    def __init__(self, config):
        self.api_key = str(config.get("api_key") or "")
        self.base_url = str(config.get("base_url") or "").strip()
        self.model = str(config.get("model") or "").strip()
        self.instructions = str(config.get("domain") or "").strip()

    def translate(self, text, source_lang, target_lang):
        if not self.base_url:
            raise AuthError("请先配置 Base URL")
        if not self.model:
            raise AuthError("请先配置 Model")
        _validate_language_pair(source_lang, target_lang)

        url = self._chat_completions_url()

        src_name = "" if source_lang == "auto" else LANGUAGES[source_lang]
        tgt_name = LANGUAGES[target_lang]
        system_prompt = (
            f"你是一个翻译助手。请将用户输入的{src_name}文本翻译为{tgt_name}，"
            "只输出译文，不要添加任何解释或额外内容。"
        )

        if self.instructions:
            system_prompt += f"\n翻译要求：\n{self.instructions}"

        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            "temperature": 0.3,
        }

        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else None
        result = self._request(url, body, headers)

        try:
            content = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            content = None
        if not isinstance(content, str):
            raise ParseError("响应格式异常，请检查 Base URL 和 Model 是否正确")
        content = content.strip()
        if not content:
            raise ParseError("未获得翻译结果")
        return content

    def _chat_completions_url(self):
        try:
            url = urllib.parse.urlsplit(self.base_url)
            if url.scheme not in ("http", "https") or not url.hostname or url.port == 0:
                raise ValueError
        except ValueError:
            raise AuthError("Base URL 需填写完整的 http:// 或 https:// 地址。若指定端口，请填 1–65535。") from None
        path = url.path.rstrip("/")
        if not path.endswith("/chat/completions"):
            path += "/chat/completions" if path.endswith("/v1") else "/v1/chat/completions"
        return url._replace(path=path, fragment="").geturl()


# ============================================================
#  谷歌翻译器（免费公共接口 / Cloud Translation API）
# ============================================================
class GoogleTranslator(BaseTranslator):
    def __init__(self, config):
        self.api_key = str(config.get("api_key") or "")
        self.current_api = coerce_engine_api_mode("google", config.get("current_api"))

    def translate(self, text, source_lang, target_lang):
        _validate_language_pair(source_lang, target_lang)
        if self.current_api == "cloud":
            return self._translate_cloud(text, source_lang, target_lang)
        return self._translate_free(text, source_lang, target_lang)

    def _translate_free(self, text, src, tgt):
        url = "https://translate.googleapis.com/translate_a/single"
        params = {"client": "gtx", "sl": src, "tl": tgt, "dt": "t", "q": text}
        headers = {"User-Agent": "Mozilla/5.0"}

        result = self._request(url, params, headers, form=True)

        if not isinstance(result, list) or not result or not result[0]:
            raise ParseError("未获得翻译结果")

        segments = result[0]
        if not isinstance(segments, list):
            raise ParseError("Google 免费接口响应格式异常")
        translation_parts = []
        for item in segments:
            if not item:
                continue
            if not isinstance(item, (list, tuple)):
                raise ParseError("Google 免费接口响应格式异常")
            part = item[0]
            if part is None or part == "":
                continue
            if not isinstance(part, str):
                raise ParseError("Google 免费接口响应格式异常")
            translation_parts.append(part)
        return _translation_text("".join(translation_parts), "翻译结果为空")

    def _translate_cloud(self, text, src, tgt):
        if not self.api_key:
            raise AuthError("请先配置 Google Cloud API Key")

        url = "https://translation.googleapis.com/language/translate/v2"
        body = {"q": text, "target": tgt, "format": "text"}
        if src != "auto":
            body["source"] = src

        result = self._request(url, body, {"X-Goog-Api-Key": self.api_key})

        try:
            translations = result["data"]["translations"]
            if not translations:
                raise ParseError("未获得翻译结果")
            translated = translations[0]["translatedText"]
        except (KeyError, IndexError, TypeError):
            raise ParseError("Google Cloud API 响应格式异常，请检查 API Key")
        return _translation_text(translated, "Google Cloud API 响应格式异常，请检查 API Key")


# ============================================================
#  工厂
# ============================================================
ENGINES = {
    "google": GoogleTranslator,
    "baidu": BaiduTranslator,
    "deepl": DeepLTranslator,
    "ai1": OpenAITranslator,
    "ai2": OpenAITranslator,
}


def create_translator(engine_name, config):
    engine_config = config.get("engines", {}).get(engine_name, {})
    cls = ENGINES.get(engine_name)
    if cls is None:
        raise TranslationError(f"不支持的翻译引擎: {engine_name}")
    translator = cls(engine_config)
    translator.timeout = coerce_config_int(
        "request_timeout_seconds", config.get("request_timeout_seconds")
    )
    return translator


@dataclass(frozen=True)
class TranslationRequest:
    """一次翻译的原文、用户选择和已配置的客户端，与后续的界面修改独立。"""

    text: str
    engine: str
    source_language: str
    target_language: str
    client: BaseTranslator = field(repr=False)

    @classmethod
    def from_config(cls, text, config):
        engine = config["current_engine"]
        return cls(text, engine, config["source_lang"], config["target_lang"], create_translator(engine, config))

    def translate(self):
        target = resolve_target_language(self.target_language, self.text)
        return self.client.translate(self.text, self.source_language, target)
