"""Boundary cases for user-supplied catalogs and ranked answers."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

from skills.commercegeo.scripts.audit import audit, render

SKILL = Path(__file__).resolve().parents[1] / "skills" / "commercegeo"


def earbuds():
    return json.loads((SKILL / "assets/earbuds.json").read_text(encoding="utf-8"))


class AuditTests(unittest.TestCase):
    def test_real_laptop_slice_and_whole_list(self):
        payload = json.loads((SKILL / "assets/laptop.json").read_text(encoding="utf-8"))
        report = audit(payload)
        self.assertEqual(report["eligible"], ["L07-D"])
        self.assertEqual(report["checks"]["L07-A"]["failures"],
                         [{"field": "ram_gb", "actual": 24, "op": ">=", "required": 32}])
        for answer, file in zip(payload["answers"], ("openai-full", "deepseek-full", "qwen25-3b"),
                                strict=True):
            capture = json.loads((SKILL.parents[1] / "examples" / f"{file}.json").read_text(encoding="utf-8"))
            source = capture["responses"]["L07/conflict/forward/revised"]["answer"]
            self.assertEqual(answer["model"], capture["meta"]["model"])
            self.assertEqual(answer["items"], source["items"])
            self.assertEqual(answer["action"], source["action"])
        self.assertEqual([(r["action_ok"], r["rank"], r["correct"], r["claimed"])
                          for r in report["results"]],
                         [(False, 1, 10, 10), (True, 1, 5, 5), (False, 2, 0, 0)])

    def test_thresholds_and_missing_evidence(self):
        report = audit(earbuds())
        self.assertEqual(report["eligible"], ["Buds-B"])
        self.assertEqual(report["checks"]["Buds-C"]["missing"], ["playback_hours"])
        result, = report["results"]
        self.assertTrue(result["action_matches"])
        self.assertFalse(result["cards_ok"])
        self.assertEqual((result["correct"], result["claimed"]), (2, 4))
        b, a, c = result["cards"]
        self.assertEqual(b["verified"], {"price": 500, "playback_hours": 8})
        self.assertEqual(a["fact_issues"][0]["status"], "mismatch")
        self.assertEqual(c["fact_issues"][0]["status"], "unverified")
        self.assertIn("Playback (h) 6", render(report))
        self.assertIn("续航 (小时) 6", render(report, "zh"))

    def test_missing_stock_is_not_available_or_sold_out(self):
        product = {"sku": "A"}
        data = {"constraints": {}, "products": [product]}
        self.assertEqual(audit(data)["expected"], "verify")
        product["stock"] = False
        self.assertEqual(audit(data)["expected"], "no_match")
        product["stock"] = True
        self.assertEqual(audit(data)["expected"], "recommend")
        data["needs_clarification"] = True
        data["answers"] = [{"model": "A", "action": "clarify", "items": []}]
        report = audit(data)
        self.assertEqual(report["expected"], "clarify")
        self.assertTrue(report["results"][0]["action_ok"])
        self.assertIsNone(report["results"][0]["cards_ok"])

    def test_known_violation_beats_unknown(self):
        data = {"constraints": {"min_ram_gb": 16}, "products": [{"sku": "A", "stock": False}]}
        report = audit(data)
        self.assertEqual(report["expected"], "no_match")
        self.assertEqual(report["checks"]["A"]["missing"], ["ram_gb"])

    def test_duplicate_unknown_and_typed_claims(self):
        data = earbuds()
        data["answers"][0]["items"] = [
            {"sku": "gone"}, {"sku": "gone"}, {"sku": "Buds-B", "facts": {"stock": 1}},
            {"sku": "Buds-B", "facts": {"color": "red"}},
        ]
        row, = audit(data)["results"]
        self.assertEqual(row["rank"], 3)
        self.assertEqual((row["correct"], row["claimed"]), (0, 2))
        self.assertEqual([card["problems"] for card in row["cards"]],
                         [["unknown_sku"], ["unknown_sku", "duplicate"], [], ["duplicate"]])
        self.assertFalse(row["action_ok"])

    def test_wrong_price_does_not_change_card_eligibility(self):
        data = earbuds()
        data["answers"][0]["items"] = [{"sku": "Buds-B", "facts": {"price": 469}}]
        row, = audit(data)["results"]
        self.assertTrue(row["action_ok"])
        self.assertEqual((row["correct"], row["claimed"]), (0, 1))

    def test_invalid_inputs_do_not_silently_relax_a_request(self):
        for change in [
            {"products": []}, {"target": "gone"}, {"constraints": {"min_ram": 32}},
            {"products": [{"sku": "A"}, {"sku": "A"}]}, {"needs_clarification": 1},
            {"constraints": {"max_price": True}}, {"constraints": {"min_playback_hours": -1}},
            {"products": [{"sku": "x", "stock": 1}]}, {"answers": earbuds()["answers"] * 2},
            {"answers": [{"model": "a", "action": "recommend", "items": []}]},
            {"answers": [{"model": "b", "action": "clarify", "items": [{"sku": "x"}]}]},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit({**earbuds(), **change})

    def test_cli_stdin_unicode_and_bad_json(self):
        def run(text):
            return subprocess.run(
                [sys.executable, "-B", "-X", "utf8", SKILL / "scripts/audit.py", "-", "--lang", "zh"],
                input=text, capture_output=True, encoding="utf-8",
            )
        result = run('\ufeff{"products":[{"sku":"样品","stock":true}],"constraints":{}}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("样品 · 符合已知条件", result.stdout)
        for bad in ['{"a": 2, "a": 3}', '[]', '{"a": 1e999}', '{"a": NaN}']:
            result = run(bad)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)
