import io
import socket
import unittest
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from src.translator import AuthError, NetworkError, ParseError, create_translator


class TranslatorResponseTests(unittest.TestCase):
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
                    {"choices": [{"message": {"content": "translated"}}]}, "translated",
                    [None, {}, {"choices": []}, {"choices": [{"message": {"content": 42}}]},
                     {"choices": [{"message": {"content": " "}}]}],
                )
