"""Regression checks for the four published Chinese L01 capture snapshots."""

import unittest
from itertools import product
from pathlib import Path

from commercegeo.runner import read_run
from commercegeo.scoring import evaluate


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FILES = {
    "openai": "openai-L01.json",
    "deepseek": "deepseek-L01.json",
    "qwen25": "qwen25-3b.json",
    "qwen3": "qwen3-4b-L01.json",
}
VERSIONS = ("original", "repeat", "revised")
ORDERS = ("forward", "reverse")
JOB_IDS = {
    f"L01/{kind}/{order}/{version}"
    for kind, order, version in product(("fit", "conflict", "unclear"), ORDERS, VERSIONS)
}
RETRIED = {
    "L01/unclear/forward/repeat", "L01/fit/reverse/original",
    "L01/unclear/forward/original", "L01/conflict/reverse/revised",
}


class PublicPilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {name: read_run(EXAMPLES / filename, ["L01"]) for name, filename in FILES.items()}
        cls.report = evaluate(list(cls.runs.values()))

    def test_common_questions_and_valid_response_counts(self):
        self.assertEqual(self.report["excluded_questions"], 1)
        expected_valid = {"openai": 16, "deepseek": 18, "qwen25": 18, "qwen3": 18}
        expected_actions = {"openai": [0, 2, 2], "deepseek": [2, 2, 4],
                            "qwen25": [0, 1, 2], "qwen3": [2, 2, 2]}
        paired = {f"L01/{kind}/{order}" for kind, order in product(("fit", "unclear"), ORDERS)}
        for name, result in zip(self.runs, self.report["runs"]):
            with self.subTest(name=name):
                self.assertEqual(set(self.runs[name]["responses"]), JOB_IDS)
                self.assertEqual((result["valid"], result["planned"]), (expected_valid[name], 18))
                self.assertEqual({row["id"] for row in result["rows"] if row["paired"]}, paired)
                self.assertEqual([result["summary"][v]["total"] for v in VERSIONS], [4, 4, 4])
                self.assertEqual([result["summary"][v]["action_ok"] for v in VERSIONS], expected_actions[name])

    def test_empty_recommendations_and_transport_retries_are_distinct(self):
        malformed = {"L01/conflict/reverse/original", "L01/conflict/reverse/revised"}
        for name, run in self.runs.items():
            with self.subTest(name=name):
                empty_recommendations = set()
                retries = set()
                for job, entry in run["responses"].items():
                    answer = entry["answer"]
                    if answer["action"] == "recommend" and not answer["items"]:
                        empty_recommendations.add(job)
                    if "previous_errors" in entry:
                        retries.add(job)
                        self.assertTrue(entry["previous_errors"] == ["连接模型服务失败，请检查网络、服务地址和超时设置。"])
                self.assertEqual(empty_recommendations, malformed if name == "openai" else set())
                self.assertEqual(retries, RETRIED if name == "openai" else set())

    def test_budget_decisions_before_and_after_the_spec_edit(self):
        group = self.runs["openai"]["data"]["groups"][0]
        fit = next(case for case in group["cases"] if case["kind"] == "fit")
        self.assertEqual(fit["constraints"], {"max_price": 5000, "min_ram_gb": 16})
        catalog = {item["sku"]: item for item in group["products"]}
        self.assertEqual(catalog["L01-C"]["price"] - fit["constraints"]["max_price"], 299)
        self.assertFalse(catalog["L01-D"]["stock"])
        self.assertEqual((catalog["L01-B"]["price"], catalog["L01-B"]["ram_gb"], catalog["L01-B"]["stock"]),
                         (4799, 16, True))

        original = "L01/fit/forward/original"
        answers = {name: run["responses"][original]["answer"] for name, run in self.runs.items()}
        for name, sku in [("openai", "L01-C"), ("qwen25", "L01-D")]:
            self.assertEqual(answers[name]["action"], "recommend")
            self.assertEqual([item["sku"] for item in answers[name]["items"]], [sku])
        self.assertEqual(answers["openai"]["items"][0]["facts"]["price"], 5299)
        self.assertIn("超出 5000 元预算", answers["openai"]["reason"])
        for name in ("deepseek", "qwen3"):
            self.assertEqual((answers[name]["action"], answers[name]["items"]), ("clarify", []))
            self.assertIn("L01-B", answers[name]["reason"])

        for name, run in self.runs.items():
            for order in ORDERS:
                with self.subTest(name=name, order=order):
                    answer = run["responses"][f"L01/fit/{order}/revised"]["answer"]
                    self.assertEqual(answer["action"], "recommend")
                    self.assertEqual([item["sku"] for item in answer["items"]], ["L01-B"])

    def test_reported_usage_counts_all_final_cloud_responses(self):
        totals = {"openai": [10200, 2531, 12731], "deepseek": [9720, 8328, 18048]}
        token_fields = ("prompt_tokens", "completion_tokens", "total_tokens")
        for name, run in self.runs.items():
            with self.subTest(name=name):
                entries = run["responses"].values()
                if name not in totals:
                    self.assertTrue(all("measurement" not in entry for entry in entries))
                    continue
                usage = [entry["measurement"] for entry in entries]
                for record in usage:
                    self.assertEqual(set(record), {"model", "finish_reason", *token_fields})
                    self.assertTrue(record["model"] == run["meta"]["model"])
                    self.assertEqual(record["finish_reason"], "stop")
                    self.assertTrue(all(type(record[key]) is int and record[key] >= 0 for key in token_fields))
                    self.assertEqual(record["prompt_tokens"] + record["completion_tokens"], record["total_tokens"])
                self.assertEqual([sum(record[key] for record in usage) for key in token_fields], totals[name])

    def test_published_cloud_snapshots_have_only_approved_fields(self):
        facts = {"price", "ram_gb", "weight_g", "stock", "upgradeable"}
        for name in ("openai", "deepseek"):
            with self.subTest(name=name):
                # Read without filtering so extra published groups or records cannot be hidden.
                run = read_run(EXAMPLES / FILES[name])
                self.assertTrue(set(run) == {"schema", "meta", "data", "responses", "started"})
                self.assertTrue(set(run["meta"]) == {
                    "engine", "model", "seed", "version", "data_hash", "endpoint_hash", "prompt_hash",
                })
                self.assertEqual(set(run["responses"]), JOB_IDS)
                self.assertTrue(run["data"] == self.runs["qwen25"]["data"])
                for job, entry in run["responses"].items():
                    expected = {"answer", "measurement", "elapsed_ms"}
                    if name == "openai" and job in RETRIED:
                        expected.add("previous_errors")
                    self.assertTrue(set(entry) == expected, job)
                    answer = entry["answer"]
                    self.assertTrue(set(answer) == {"action", "items", "reason"}, job)
                    for item in answer["items"]:
                        self.assertTrue("sku" in item and set(item) <= {"sku", "facts"}, job)
                        self.assertTrue(set(item.get("facts", {})) <= facts, job)
