import subprocess
import sys
import unittest
from pathlib import Path
from textwrap import dedent


class PackageImportTests(unittest.TestCase):
    def test_engines_can_be_imported_before_the_ui_in_a_fresh_process(self):
        check = dedent("""
            import sys
            path = sys.path.copy()
            from src import storage, translator, main
            assert main.TranslationRequest is translator.TranslationRequest
            assert main.ConfigManager is storage.ConfigManager
            assert sys.path == path
        """)
        result = subprocess.run(
            [sys.executable, "-B", "-c", check],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
