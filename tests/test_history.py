"""用临时历史文件验证去重、上限、删除与清空，覆盖旧数据、只读目录及多进程同时写入。"""

import json
import multiprocessing
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from src.config import HistoryManager


def add_peer_entries(path, ready):
    store = HistoryManager(path)
    ready.wait(timeout=10)
    for index in range(5):
        if not store.add({"source_text": f"peer-{index}"}):
            raise RuntimeError("Peer could not save its history")


class HistorySaveTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "history.json"
        self.store = HistoryManager(self.path)

    def test_processes_keep_both_sets_of_entries(self):
        self.assertTrue(self.store.add({"source_text": "existing"}))
        context = multiprocessing.get_context("spawn")
        ready = context.Barrier(2)
        peer = context.Process(target=add_peer_entries, args=(self.path, ready))
        peer.start()
        try:
            ready.wait(timeout=10)
            for index in range(5):
                self.assertTrue(self.store.add({"source_text": f"local-{index}"}))
        finally:
            peer.join(timeout=15)
            if peer.is_alive():
                peer.terminate()
                peer.join()
        self.assertEqual(peer.exitcode, 0)
        expected = ["existing"] + [f"{name}-{i}" for name in ("local", "peer") for i in range(5)]
        self.assertCountEqual([item["source_text"] for item in self.store.get_all()], expected)

    def test_unreadable_history_survives_add_and_can_be_repaired(self):
        for original in (b'[{"source_text":"recoverable"}', b'{"unexpected": 1}', b'\xff',
                         b"[" * 10000 + b"0" + b"]" * 10000):
            with self.subTest(original=original):
                self.path.write_bytes(original)
                self.assertEqual(self.store.get_all(), [])
                self.assertFalse(self.store.add({"source_text": "new"}))
                self.assertEqual(self.path.read_bytes(), original)

        self.path.write_text('[{"source_text":"recovered"}]', encoding="utf-8-sig")
        self.assertTrue(self.store.add({"source_text": "new"}))
        self.assertEqual([item["source_text"] for item in self.store.get_all()], ["new", "recovered"])

    def test_limit_counts_only_valid_records_in_older_history(self):
        records = [None, {}, {"time": "2026-11-30", "source_text": " \n"}, [],
                   {"source_text": "旧原文", "target_text": ""}, {"target_text": "  已有译文\n"}, {"source_text": "older"}]
        self.path.write_text(json.dumps(records), encoding="utf-8")
        before = self.path.read_bytes()
        limited = HistoryManager(self.path, max_items=2)
        entries = limited.get_all(raise_on_error=True)
        self.assertEqual([(e["source_text"], e["target_text"]) for e in entries],
                         [("旧原文", ""), ("", "  已有译文\n")])
        self.assertFalse(limited.add({"target_text": " \t"}))
        self.assertEqual(limited.delete({}), entries)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(limited.add({"source_text": "new"}))
        self.assertEqual([e["source_text"] for e in limited.get_all()], ["new", "旧原文"])

    def test_zero_limit_pauses_writes_and_keeps_history_accessible(self):
        paused = HistoryManager(self.path, max_items=0)
        self.assertTrue(paused.add({"source_text": "skipped"}))
        self.assertFalse(self.path.exists())
        self.assertTrue(self.store.add({"source_text": "saved"}))
        original = self.path.read_bytes()
        self.assertTrue(paused.add({"source_text": "skipped again"}))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual([row["source_text"] for row in paused.get_all()], ["saved"])
        self.assertTrue(paused.clear())
        self.assertEqual(paused.get_all(), [])
        self.assertTrue(self.store.add({"source_text": "resumed"}))
        self.assertEqual(self.store.get_all()[0]["source_text"], "resumed")

    def test_refreshing_duplicate_legacy_records_keeps_older_entries_up_to_limit(self):
        records = [{"source_text": text} for text in ("repeat", "repeat", "next", "old", "oldest")]
        self.path.write_text(json.dumps(records), encoding="utf-8")
        limited = HistoryManager(self.path, max_items=3)
        self.assertTrue(limited.add({"source_text": "repeat", "target_text": "new"}))
        self.assertEqual([row["source_text"] for row in limited.get_all()], ["repeat", "next", "old"])

    def test_deleting_a_legacy_entry_preserves_all_other_rows_even_beyond_limit(self):
        records = [{"source_text": 1}, {"source_text": 1}, None, {"source_text": "older"}]
        self.path.write_text(json.dumps(records), encoding="utf-8")
        limited = HistoryManager(self.path, max_items=1)
        entry, = limited.get_all()
        self.assertEqual(limited.delete(entry), [entry])
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), records[1:])

    def test_deleting_a_stale_selection_keeps_a_newer_translation(self):
        self.assertTrue(self.store.add({"source_text": "same", "target_text": "first"}))
        paused = HistoryManager(self.path, max_items=0)
        selected, = paused.get_all()
        self.assertTrue(self.store.add({"source_text": "same", "target_text": "revised"}))
        latest, = paused.delete(selected)
        self.assertEqual(latest["target_text"], "revised")
        self.assertEqual(paused.delete(latest), [])
        self.assertEqual(self.store.get_all(), [])

    def test_history_can_be_opened_while_another_window_is_saving(self):
        self.assertTrue(self.store.add({"source_text": "existing"}))
        stop = Event()
        ready = Event()

        def browse():
            reader = HistoryManager(self.path)
            while not stop.is_set():
                self.assertTrue(reader.get_all(raise_on_error=True))
                ready.set()

        with ThreadPoolExecutor(1) as pool:
            browsing = pool.submit(browse)
            try:
                self.assertTrue(ready.wait(timeout=5))
                for index in range(20):
                    self.assertTrue(self.store.add({"source_text": str(index)}))
            finally:
                stop.set()
            browsing.result(timeout=5)
        self.assertEqual(len(self.store.get_all()), 21)

    def test_read_only_legacy_directory_needs_no_existing_lock_file(self):
        self.path.write_text('[{"source_text":"existing"}]', encoding="utf-8")
        lock_path = self.path.with_name(self.path.name + ".lock")
        original_open = Path.open

        def read_only(path, mode="r", *args, **kwargs):
            if path == lock_path and mode == "a+b":
                raise PermissionError("read-only directory")
            return original_open(path, mode, *args, **kwargs)

        with patch.object(Path, "open", read_only):
            self.assertEqual(self.store.get_all(raise_on_error=True)[0]["source_text"], "existing")
            self.assertFalse(self.store.add({"source_text": "unsaved"}))

    def test_deduplication_limit_and_clear_across_windows(self):
        first = HistoryManager(self.path, max_items=2)
        second = HistoryManager(self.path, max_items=2)
        self.assertTrue(first.add({"source_text": "old"}))
        self.assertTrue(second.add({"source_text": "repeat", "target_text": "first result"}))
        self.assertTrue(first.add({"source_text": "another"}))
        self.assertTrue(second.add({"source_text": "repeat", "target_text": "latest result"}))
        saved = first.get_all()
        self.assertEqual([item["source_text"] for item in saved], ["repeat", "another"])
        self.assertEqual(saved[0]["target_text"], "latest result")
        self.assertTrue(first.clear())
        self.assertTrue(second.add({"source_text": "after clear"}))
        self.assertEqual([item["source_text"] for item in first.get_all()], ["after clear"])
