import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from commercegeo.scoring import evaluate
from commercegeo.warehouse import export_sqlite


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "qwen25-3b.json"


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        self.run = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "report.db"

    def test_example_scores_match_sql_and_each_run_has_an_id(self):
        report = evaluate([self.run, self.run], k=2)
        self.assertEqual(export_sqlite(report, self.path), self.path)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM observations").fetchone(),
                             (sum(r["planned"] for r in report["runs"]),))
            for run_id, run in enumerate(report["runs"], 1):
                self.assertEqual(db.execute("SELECT model, k FROM runs WHERE run_id = ?",
                                            (run_id,)).fetchone(), (run["model"], 2))
                for variant, summary in run["summary"].items():
                    result = db.execute("""
                        SELECT paired_responses, passed_responses, correct_actions,
                               facts_claimed, facts_correct
                        FROM paired_summary WHERE run_id = ? AND variant = ?
                    """, (run_id, variant)).fetchone()
                    passed = sum(not r["versions"][variant]["issues"] for r in run["rows"] if r["paired"])
                    self.assertEqual(result, (summary["total"], passed, summary["action_ok"],
                                              summary["claimed"], summary["correct"]))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_invalid_answers_and_unknown_skus_retain_missing_values(self):
        del self.run["responses"]["L01/fit/forward/original"]
        self.run["responses"]["L01/conflict/forward/revised"] = {"answer": {
            "action": "recommend", "reason": "测试",
            "items": [{"sku": "invented"}, {"sku": "L01-D"}, {"sku": "L01-D"}],
        }}
        export_sqlite(evaluate([self.run]), self.path)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("""
                SELECT paired, valid, action, rank, hit, action_ok, passed, claimed, correct
                FROM observations WHERE group_id='L01' AND kind='fit'
                    AND display_order='forward' AND variant='original'
            """).fetchone(), (0, 0, None, None, None, None, None, None, None))
            result = db.execute("""
                SELECT position, sku, in_catalog, eligible, price, stock
                FROM observations JOIN recommendations USING (observation_id)
                WHERE group_id='L01' AND kind='conflict' AND display_order='forward'
                    AND variant='revised' ORDER BY position
            """).fetchall()
            self.assertEqual(result, [(1, "invented", 0, None, None, None),
                                      (2, "L01-D", 1, 0, 4999, 0),
                                      (3, "L01-D", 1, 0, 4999, 0)])

    def test_bundled_questions_reproduce_the_diagnostic(self):
        report = evaluate([self.run])
        export_sqlite(report, self.path)
        sql = EXAMPLE.with_name("questions.sql").read_text(encoding="utf-8")
        with closing(sqlite3.connect(self.path)) as db:
            rows = [db.execute(q).fetchall() for q in sql.split(";") if q.strip()]
        self.assertEqual(len(rows), 4)
        answers = report["runs"][0]["summary"]["revised"]
        self.assertEqual(sum(row[2] for row in rows[1]), answers["accurate_answers"])
        self.assertEqual(sum(row[3] for row in rows[1]),
                         answers["wrong_decisions_with_accurate_facts"])
        self.assertEqual(len(rows[2]), 21)
        self.assertEqual(len(rows[3]), 16)

    def test_failure_never_replaces_a_file_or_leaves_partial_output(self):
        report = evaluate([self.run])
        for existing in (b"keep this text", None):
            if existing is None:
                with closing(sqlite3.connect(self.path)) as db:
                    db.execute("CREATE TABLE keep_me (id INTEGER)")
            else:
                self.path.write_bytes(existing)
            before = self.path.read_bytes()
            with self.assertRaises(FileExistsError):
                export_sqlite(report, self.path)
            self.assertEqual(self.path.read_bytes(), before)
            self.path.unlink()
        del report["runs"][0]["rows"][0]["expected"]
        with self.assertRaises(KeyError):
            export_sqlite(report, self.path)
        self.assertEqual(list(self.path.parent.iterdir()), [])
