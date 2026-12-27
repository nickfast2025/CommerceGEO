"""Offline release contracts for the full, three-model comparison."""

import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from itertools import product
from pathlib import Path

from commercegeo.benchmark import FACTS, KINDS, ORDERS, VERSIONS, load_data
from commercegeo.runner import read_run
from commercegeo.scoring import evaluate
from commercegeo.warehouse import export_sqlite


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FULL_FILES = ("openai-full.json", "deepseek-full.json", "qwen25-3b.json")
PILOT_FILES = ("openai-L01.json", "deepseek-L01.json")
PUBLIC_ERRORS = {
    "模型服务返回了认证信息，采集已停止。",
    "模型返回的内容不符合预期，请检查回复是否为一个 JSON 对象。",
    "模型服务返回了不支持的重定向，请检查服务地址。",
    "连接模型服务失败，请检查网络、服务地址和超时设置。",
}
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(?:[/:@][A-Za-z0-9][A-Za-z0-9._-]*)*")


class FullReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = [read_run(EXAMPLES / name) for name in FULL_FILES]
        cls.report = evaluate(cls.runs)

    def test_all_slots_share_the_public_catalog_and_prompt(self):
        catalog = load_data()
        jobs = {f"{group['id']}/{kind}/{order}/{version}"
                for group in catalog["groups"] for kind, order, version in product(KINDS, ORDERS, VERSIONS)}
        self.assertEqual(len(jobs), 180)
        self.assertEqual(len({run["meta"]["prompt_hash"] for run in self.runs}), 1)
        for filename, run in zip(FULL_FILES, self.runs, strict=True):
            with self.subTest(file=filename):
                self.assertTrue(run["data"] == catalog)
                self.assertEqual(set(run["responses"]), jobs)
        self.assertEqual([run["model"] for run in self.report["runs"]],
                         [run["meta"]["model"] for run in self.runs])

    def test_cloud_runs_preserve_complete_l01_records(self):
        for full_name, pilot_name in zip(FULL_FILES[:2], PILOT_FILES, strict=True):
            with self.subTest(file=full_name):
                subset = read_run(EXAMPLES / full_name, ["L01"])
                pilot = read_run(EXAMPLES / pilot_name)
                self.assertEqual(len(subset["responses"]), 18)
                self.assertTrue(subset["meta"] == pilot["meta"])
                self.assertTrue(subset["data"] == pilot["data"])
                for key, record in pilot["responses"].items():
                    self.assertTrue(subset["responses"][key] == record, key)

    def test_one_invalid_cell_excludes_its_whole_question_for_every_model(self):
        questions = {f"{g['id']}/{kind}" for g in self.report["dataset"]["groups"] for kind in KINDS}
        excluded = set()
        for capture, result in zip(self.runs, self.report["runs"], strict=True):
            valid = 0
            for row in result["rows"]:
                for version, score in row["versions"].items():
                    entry = capture["responses"][f"{row['id']}/{version}"]
                    if "error" in entry:
                        self.assertFalse(score["valid"])
                    if score["valid"]:
                        valid += 1
                    else:
                        excluded.add(row["id"].rsplit("/", 1)[0])
            self.assertEqual((result["valid"], result["planned"]), (valid, 180))
        # These two responses are malformed in the original public OpenAI pilot.
        self.assertIn("L01/conflict", excluded)
        self.assertEqual(self.report["excluded_questions"], len(excluded))
        paired_ids = {f"{question}/{order}" for question in questions - excluded for order in ORDERS}
        for result in self.report["runs"]:
            paired_rows = [row for row in result["rows"] if row["paired"]]
            self.assertEqual({row["id"] for row in paired_rows}, paired_ids)
            self.assertEqual(len(paired_rows), len(paired_ids))
            for version, summary in result["summary"].items():
                self.assertEqual(summary["total"], len(paired_ids))
                for kind in KINDS:
                    self.assertEqual(summary[kind], sum(row["kind"] == kind for row in paired_rows))
                for metric, kind in (("hits", "fit"), ("false_hits", "conflict")):
                    self.assertEqual(summary[metric], sum(row["versions"][version]["hit"]
                                                          for row in paired_rows if row["kind"] == kind))
                self.assertEqual(summary["action_ok"], sum(row["versions"][version]["action_ok"] for row in paired_rows))

    def test_example_sql_recovers_paired_metrics_and_exclusions(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "full.sqlite"
            export_sqlite(self.report, database)
            queries = (EXAMPLES / "compare.sql").read_text(encoding="utf-8").strip().rstrip(";").split(";")
            with closing(sqlite3.connect(database)) as db:
                metrics, failures, differences = [db.execute(sql).fetchall() for sql in queries]
        expected = []
        for run in self.report["runs"]:
            for version in VERSIONS:
                summary = run["summary"][version]
                fit_ok = sum(row["versions"][version]["action_ok"] for row in run["rows"]
                             if row["paired"] and row["kind"] == "fit")
                expected.append((run["model"], version, summary["hits"], summary["fit"], fit_ok,
                                 summary["false_hits"], summary["conflict"], summary["clarified"],
                                 summary["unclear"], summary["action_ok"], summary["total"]))
        self.assertEqual(metrics, expected)
        self.assertEqual([m[4] for m in metrics if m[1] == "revised"], [14, 18, 13])
        self.assertEqual(len(failures), sum(r["planned"] - r["valid"] for r in self.report["runs"]))
        disagreement = {tuple(result[:3]) for result in differences}
        self.assertEqual(len(differences), len(disagreement) * len(self.runs))
        self.assertIn(("L01", "unclear", "forward"), disagreement)

    def test_order_stability_separates_target_hits_from_clean_lists(self):
        queries = (EXAMPLES / "order-stability.sql").read_text(encoding="utf-8").strip().rstrip(";").split(";")
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "full.sqlite"
            export_sqlite(self.report, database)
            with closing(sqlite3.connect(database)) as db:
                orders, repeat, flagged = [db.execute(sql).fetchall() for sql in queries]
        self.assertEqual(orders, [("original", 27, 11, 7, 4), ("repeat", 27, 9, 7, 3),
                                  ("revised", 27, 2, 24, 17)])
        self.assertEqual(repeat, [(54, 6)])
        self.assertEqual(len(flagged), orders[2][3] - orders[2][4])
        self.assertEqual(len({(model, group) for model, group, *_ in flagged}), 7)
        self.assertTrue(any(group == "L04" and first == "[]" and "299" in second
                            for _, group, _, first, second in flagged))

    def test_published_cloud_records_only_contain_approved_fields(self):
        for filename, run in zip(FULL_FILES[:2], self.runs[:2], strict=True):
            self.assertTrue(set(run) == {"schema", "meta", "data", "responses", "started"}, filename)
            self.assertTrue(set(run["meta"]) == {
                "engine", "model", "seed", "version", "data_hash", "endpoint_hash", "prompt_hash",
            }, filename)
            for job, entry in run["responses"].items():
                with self.subTest(file=filename, job=job):
                    self.assertTrue(set(entry) <= {"elapsed_ms", "answer", "measurement", "error", "previous_errors"})
                    self.assertIs(type(entry["elapsed_ms"]), int)
                    self.assertGreaterEqual(entry["elapsed_ms"], 0)
                    self.assertNotEqual("answer" in entry, "error" in entry)
                    previous = entry.get("previous_errors", [])
                    self.assertIsInstance(previous, list)
                    for message in [*previous, *([entry["error"]] if "error" in entry else [])]:
                        self.assertTrue(isinstance(message, str) and (
                            message in PUBLIC_ERRORS or re.fullmatch(r"模型服务请求失败（HTTP [345]\d\d）。", message)
                        ))
                    if "measurement" in entry:
                        self.check_measurement(entry["measurement"])
                    if "answer" in entry:
                        self.check_answer_fields(entry["answer"])

    def check_measurement(self, fields):
        tokens = {"prompt_tokens", "completion_tokens", "total_tokens"}
        self.assertTrue(isinstance(fields, dict) and set(fields) <= tokens | {"finish_reason", "model"})
        if "model" in fields:
            model = fields["model"]
            self.assertTrue(isinstance(model, str) and len(model) <= 128 and MODEL_ID.fullmatch(model))
        if "finish_reason" in fields:
            self.assertTrue(fields["finish_reason"] in {"stop", "length", "content_filter", "tool_calls", "function_call"})
        for field in tokens & fields.keys():
            self.assertTrue(type(fields[field]) is int and fields[field] >= 0)

    def check_answer_fields(self, answer):
        # A schema-invalid answer can still be released for analysis. Keep the
        # field boundary independent from whether the scorer accepts the answer.
        self.assertTrue(isinstance(answer, dict) and set(answer) <= {"action", "items", "reason"})
        for field in ("reason", "action"):
            self.assertNotIsInstance(answer.get(field), (dict, list))
        items = answer.get("items")
        if not isinstance(items, list):
            self.assertNotIsInstance(items, dict)
            return
        for item in items:
            if not isinstance(item, dict):
                self.assertNotIsInstance(item, list)
                continue
            self.assertTrue(set(item) <= {"sku", "facts"})
            self.assertNotIsInstance(item.get("sku"), (dict, list))
            facts = item.get("facts")
            if isinstance(facts, dict):
                self.assertTrue(set(facts) <= FACTS.keys())
                self.assertFalse(any(isinstance(value, (dict, list)) for value in facts.values()))
            else:
                self.assertNotIsInstance(facts, list)
