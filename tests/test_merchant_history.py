"""Offline observation storage and read-only report export."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from skills.commercegeo.scripts import history


class MerchantHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "采集 #1.sqlite"
        offer = {"sku": "A", "seller": "甲店", "price": 208, "stock": True}
        landing = {"sku": "A", "seller": "甲店", "offer_price": 208,
                   "offer_stock": True, "offer_status": "match"}
        self.result = {
            "observed_at": "2026-12-27T13:15:00+08:00", "source": "商城", "currency": "CNY",
            "verdict": "pass", "warnings": [],
            "payload": {"constraints": {}, "products": [{"sku": "A"}], "offers": [offer]},
            "report": {"results": [{"cards": [{"landing": landing}]}]},
        }

    def cli(self, *args, status=0):
        proc = subprocess.run([sys.executable, "-B", "-S", "-X", "utf8", history.__file__,
                               self.path, *args], capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, status, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        return proc.stdout

    def test_duplicate_gets_original_id_but_changes_are_preserved(self):
        first = history.record(self.path, self.result)
        changed = json.loads(json.dumps(self.result))
        changed["payload"]["offers"][0]["stock"] = False
        second = history.record(self.path, changed)
        replay = dict(reversed(list(self.result.items())))
        self.assertEqual(history.record(self.path, replay), first)
        third = history.record(self.path, dict(self.result, source="门店"))
        self.assertEqual([r["id"] for r in history.read(self.path)], [first, second, third])
        self.assertEqual(history.read(self.path, first), self.result)
        self.assertEqual(history.read(self.path, second), changed)

    def test_cli_exports_summary_or_complete_report_without_writes(self):
        self.assertEqual(self.cli(status=2), "")
        self.assertFalse(self.path.exists())
        number = history.record(self.path, self.result)
        before = self.path.read_bytes(), self.path.stat().st_mtime_ns
        self.assertEqual(json.loads(self.cli()), [
            {"id": number, "observed_at": "2026-12-27T13:15:00+08:00", "source": "商城",
             "currency": "CNY", "verdict": "pass"}])
        self.assertEqual(json.loads(self.cli("--id", str(number))), self.result)
        self.assertEqual(self.cli("--id", "99", status=2), "")
        self.assertEqual((self.path.read_bytes(), self.path.stat().st_mtime_ns), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_explicit_time_zone_and_source_required_before_creation(self):
        self.assertEqual(history.validate_time("2026-12-27T05:15:00Z"),
                         history.validate_time(self.result["observed_at"]))
        for field, values in (
            ("observed_at", [None, 123, "2026-12-27", "2026-12-27T13:15:00",
                             "2026-02-29T13:15:00Z", "2026-12-27T13:15:00+08:65"]),
            ("source", [None, 123, "  "]),
        ):
            for value in values:
                data = self.result.copy()
                if value is None:
                    del data[field]
                else:
                    data[field] = value
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                    history.record(self.path, data)
        self.assertFalse(self.path.exists())

    def test_never_adopts_or_overwrites_an_unrelated_file(self):
        for content in (b"", b"keep", None):
            if content is None:
                with closing(sqlite3.connect(self.path)) as db:
                    db.execute("CREATE TABLE observations (id INTEGER)")
            else:
                self.path.write_bytes(content)
            before = self.path.read_bytes()
            with self.subTest(content=content), self.assertRaises(ValueError):
                history.record(self.path, self.result)
            with self.assertRaises(ValueError):
                history.read(self.path)
            self.assertEqual(self.path.read_bytes(), before)
            self.path.unlink()

    def test_reading_foreign_wal_database_leaves_no_sidecars(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE other (data)")
        before = list(self.path.parent.iterdir())
        with self.assertRaises(ValueError):
            history.read(self.path)
        self.assertEqual(list(self.path.parent.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
