"""用模拟 HTTP 或服务响应验证各引擎的请求格式、译文解析、超时、认证失败及格式错误提示。"""

import io
import json
import socket
import unittest
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs
from unittest.mock import patch

from src.translator import AuthError, NetworkError, ParseError, QuotaError, TranslationError, create_translator


class TranslatorResponseTests(unittest.TestCase):
    def test_google_free_posts_long_text_and_languages_as_form_data(self):
        text = "河水清澈 & +?\n" * 400
        response = io.BytesIO(b'[[["ok"]]]')
        with patch("urllib.request.urlopen", return_value=response) as send:
            create_translator("google", {}).translate(text, "auto", "en")
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, "https://translate.googleapis.com/translate_a/single")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Content-type"), "application/x-www-form-urlencoded")
        self.assertEqual(parse_qs(request.data.decode("ascii")),
                         {"client": ["gtx"], "sl": ["auto"], "tl": ["en"], "dt": ["t"], "q": [text]})

    def test_socket_timeouts_are_reported_for_connection_and_read(self):
        client = create_translator("google", {})
        for error in (socket.timeout(), URLError(socket.timeout())):
            with self.subTest(error=error), patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaisesRegex(NetworkError, "请求超时"):
                    client.translate("hello", "en", "zh")

    def test_http_error_closes_response_after_reading_api_message(self):
        body = io.BytesIO(b'{"error": {"message": "invalid key"}}')
        error = HTTPError("https://example.invalid", 401, "Unauthorized", {}, body)
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(AuthError, "invalid key"):
                create_translator("google", {}).translate("hello", "en", "zh")
        self.assertTrue(body.closed)

    def test_http_errors_use_the_status_for_web_pages_and_keep_service_messages(self):
        client = create_translator("google", {})
        cases = (
            (429, "text/html; charset=utf-8", b"<!DOCTYPE html><title>Verification</title>",
             QuotaError, "请求频率受限，请稍后再试"),
            (403, "", b" \n<HTML>Forbidden</HTML>", AuthError, "服务拒绝访问"),
            (503, "Text/HTML; charset=UTF-8", b"Gateway\n<html>Unavailable</html>",
             NetworkError, "翻译服务暂时不可用，请稍后再试"),
            (404, "application/xhtml+xml", b"<html>Missing</html>", TranslationError, "请求失败"),
            (429, "application/json", b'{"error":{"message":"Daily limit reached"}}', QuotaError, "Daily limit reached"),
            (429, "application/json", b'{"message":"<!DOCTYPE html><html>Verify</html>"}',
             QuotaError, "请求频率受限，请稍后再试"),
            (403, "text/html", b'{"message":"Model access denied"}', AuthError, "Model access denied"),
            (502, "text/plain", b"Upstream connection refused", NetworkError, "Upstream connection refused"),
        )
        for code, content_type, body, exception, message in cases:
            headers = {"Content-Type": content_type} if content_type else {}
            error = HTTPError("https://example.invalid", code, "", headers, io.BytesIO(body))
            with self.subTest(code=code, body=body), patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaises(exception) as raised:
                    client.translate("hello", "auto", "zh")
                self.assertEqual(str(raised.exception), f"HTTP {code}: {message}")

    def test_deepl_quota_and_rate_limit_codes_belong_to_deepl(self):
        deepl = create_translator("deepl", {"engines": {"deepl": {"api_key_free": "test"}}})
        google = create_translator("google", {})
        for client, code, exception, hint in (
            (deepl, 456, QuotaError, "使用限额"),
            (deepl, 529, QuotaError, "请求频率受限"),
            (google, 456, TranslationError, "请求失败"),
            (google, 529, NetworkError, "翻译服务暂时不可用"),
        ):
            error = HTTPError("https://example.invalid", code, "", {}, io.BytesIO())
            with self.subTest(client=type(client).__name__, code=code), patch("urllib.request.urlopen", side_effect=error):
                with self.assertRaisesRegex(exception, f"HTTP {code}: .*{hint}"):
                    client.translate("hello", "auto", "zh")

    def test_cloud_key_is_sent_only_with_the_initial_request(self):
        config = {"engines": {"google": {"current_api": "cloud", "api_key": "test"}}}
        response = io.BytesIO(b'{"data":{"translations":[{"translatedText":"ok"}]}}')
        with patch("urllib.request.urlopen", return_value=response) as send:
            create_translator("google", config).translate("hello", "auto", "zh")
        request = send.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(request.data)["q"], "hello")
        self.assertEqual(request.get_header("X-goog-api-key"), "test")
        self.assertNotIn("X-goog-api-key", request.headers)

    def check_responses(self, engine, settings, valid, expected, invalid):
        client = create_translator(engine, {"engines": {engine: settings}})
        with patch.object(client, "_request", return_value=valid):
            self.assertEqual(client.translate("source", "en", "zh"), expected)
        for response in invalid:
            with self.subTest(engine=engine, response=response):
                with patch.object(client, "_request", return_value=response):
                    with self.assertRaises(ParseError):
                        client.translate("source", "en", "zh")

    def test_baidu_segments(self):
        self.check_responses(
            "baidu", {"app_id": "test", "secret_key": "test"},
            {"trans_result": [{"dst": "A &amp; B"}, {"dst": "C"}]}, "A & B\nC",
            [None, {}, {"trans_result": 42}, {"trans_result": [42]},
             {"trans_result": [{"dst": 42}]}, {"trans_result": [{"dst": " "}]}],
        )

    def test_google_free_segments(self):
        self.check_responses(
            "google", {}, [[["A &amp; "], ["B"]]], "A & B",
            [None, [], [42], [[42]], [[[42]]], [[[" "]]], [[["&nbsp;"]]]],
        )

    def test_literal_url_parameters_survive_decoding_html_references(self):
        url = "https://example.org/?id=7&notified=1&copyMode=plain"
        self.check_responses(
            "google", {}, [[[url + " &notdraft; &notin; &amp; &#38; &#x4E2D; &amp;lt;"]]],
            url + " &notdraft; ∉ & & 中 &lt;", [],
        )

    def test_google_cloud_translations(self):
        self.check_responses(
            "google", {"current_api": "cloud", "api_key": "test"},
            {"data": {"translations": [{"translatedText": "A &amp; B"}]}}, "A & B",
            [None, {}, {"data": {"translations": []}}, {"data": {"translations": 42}},
             {"data": {"translations": [{"translatedText": " "}]}}],
        )

    def test_deepl_translations(self):
        for mode in ("free", "pro"):
            with self.subTest(mode=mode):
                self.check_responses(
                    "deepl", {"current_api": mode, f"api_key_{mode}": "test"},
                    {"translations": [{"text": "A &amp; B"}]}, "A & B",
                    [None, {}, {"translations": 42}, {"translations": [{"text": 42}]},
                     {"translations": [{"text": " "}]}],
                )

    def test_chat_completion_content_for_both_ai_engines(self):
        for engine in ("ai1", "ai2"):
            with self.subTest(engine=engine):
                self.check_responses(
                    engine, {"base_url": "https://example.invalid", "model": "test"},
                    {"choices": [{"message": {"content": " Use &lt; and &amp; "}}]},
                    "Use &lt; and &amp;",
                    [None, {}, {"choices": []}, {"choices": [{"message": {"content": 42}}]},
                     {"choices": [{"message": {"content": " "}}]}],
                )

    def test_chat_endpoint_keeps_proxy_prefix_and_query(self):
        base = "http://localhost:8000/proxy"
        query = "?api-version=2026&language=zh"
        for suffix in ("", "/", "/v1/", "/v1/chat/completions", "/v1/chat/completions/"):
            url = base + suffix + query + "#ignored"
            client = create_translator("ai1", {"engines": {"ai1": {"base_url": url, "model": "m"}}})
            with self.subTest(suffix=suffix), patch.object(client, "_request") as send:
                send.return_value = {"choices": [{"message": {"content": "译文"}}]}
                client.translate("text", "auto", "zh")
                self.assertEqual(send.call_args.args[0], base + "/v1/chat/completions" + query)

    def test_invalid_chat_endpoint_is_reported_before_sending(self):
        for url in ("localhost:8000", "file:///service", "https://", "https://[::1",
                    "http://localhost:port", "http://localhost:65536", "http://localhost:0"):
            client = create_translator("ai2", {"engines": {"ai2": {"base_url": url, "model": "m"}}})
            with self.subTest(url=url), patch.object(client, "_request") as send:
                with self.assertRaisesRegex(AuthError, "Base URL"):
                    client.translate("text", "auto", "zh")
                send.assert_not_called()
