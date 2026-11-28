import io
import json
import unittest
from unittest.mock import patch

from src.updates import available_update


class UpdateTests(unittest.TestCase):
    def test_compares_release_numbers_and_accepts_older_tag_format(self):
        for tag, expected in (("v1.4", None), ("v1.5", None), ("V1.5.0", None),
                              ("v1.5.1", "v1.5.1"), ("v1.10", "v1.10")):
            with self.subTest(tag=tag):
                response = io.BytesIO(json.dumps({"tag_name": tag}).encode())
                with patch("src.updates.urlopen", return_value=response):
                    self.assertEqual(available_update("V1.5.0"), expected)

    def test_invalid_release_cannot_be_reported_as_up_to_date(self):
        for body in (b"[]", b"{}", b"bad json", b'{"tag_name":"vNext"}'):
            with self.subTest(body=body), patch("src.updates.urlopen", return_value=io.BytesIO(body)):
                with self.assertRaises(ValueError):
                    available_update("V1.5.0")
