"""Merchant actions, release decisions and offline evidence boundaries."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

from skills.commercegeo.scripts.audit import audit, render


def request(*items):
    return {
        "constraints": {},
        "products": [
            {"sku": "A", "family": "F", "stock": True, "price": 300, "ram_gb": 32},
            {"sku": "B", "family": "F", "stock": True, "price": 200, "ram_gb": 16},
            {"sku": "C", "stock": True},
        ],
        "answers": [{"model": "Run 1", "action": "recommend", "items": list(items)}],
    }


class MerchantAuditTests(unittest.TestCase):
    def test_omitted_observations_are_not_verified(self):
        report = audit(request({"sku": "A"}, {"sku": "B", "landing_sku": "B"}))
        row, = report["results"]
        a, b = row["cards"]
        self.assertEqual((row["verdict"], row["claimed"], row["needs_review"]), ("pass", 0, False))
        self.assertEqual(a["claim_status"], "not_checked")
        self.assertNotIn("landing", a)
        self.assertEqual(b["landing"]["price_status"], "not_checked")
        self.assertIsNone(b["landing"]["observed_price"])
        self.assertEqual(report["suggestions"], [])
        self.assertIn("落地页 · 未检查", render(report, "zh"))
        self.assertNotIn("Verified claims", render(report))

    def test_price_uses_destination_even_when_another_eligible_sku_opens(self):
        for dest, observed, catalog, price_status, verdict in [
            ("A", 300, 300, "match", "pass"),
            ("A", 299, 300, "mismatch", "block"),
            ("B", 200, 200, "match", "block"),
            ("B", 300, 200, "mismatch", "block"),
            ("gone", 200, None, "unverified", "block"),
        ]:
            with self.subTest(dest=dest, observed=observed):
                report = audit(request({"sku": "A", "landing_sku": dest, "landing_price": observed}))
                row, = report["results"]
                self.assertTrue(row["action_ok"])
                self.assertEqual(row["verdict"], verdict)
                self.assertEqual(row["cards"][0]["landing"], {
                    "sku": dest, "matches": dest == "A",
                    "status": "unknown_sku" if dest == "gone" else "eligible",
                    "observed_price": observed, "catalog_price": catalog,
                    "price_status": price_status,
                })
                if dest != "A":
                    task = next(s for s in report["suggestions"] if s["kind"] == "wrong_landing")
                    self.assertEqual((task["sku"], task["model"], task["position"]), ("A", "Run 1", 1))
                    self.assertIn(dest, task["zh"])

    def test_unknown_price_requires_review_and_never_becomes_catalog_truth(self):
        report = audit(request({"sku": "C", "facts": {"price": 150},
                                "landing_sku": "C", "landing_price": 150}))
        row, = report["results"]
        self.assertTrue(row["needs_review"])
        self.assertEqual(row["verdict"], "review")
        self.assertEqual(row["cards"][0]["claim_status"], "unverified")
        self.assertEqual(row["cards"][0]["landing"]["price_status"], "unverified")
        self.assertEqual({s["kind"] for s in report["suggestions"]},
                         {"unverified_claim", "unverified_price"})

    def test_landing_price_requires_sku_and_a_valid_number(self):
        for value in (None, True, 0, -1, "1", float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "landing_price"):
                audit(request({"sku": "A", "landing_sku": "A", "landing_price": value}))
        with self.assertRaisesRegex(ValueError, "landing_sku"):
            audit(request({"sku": "A", "landing_price": 300}))

    def test_mixed_claims_are_distinct_from_other_variant_and_unknown_cells(self):
        for ram, kind in [(32, "mixed_variants"), (16, "other_variant")]:
            report = audit(request({"sku": "A", "facts": {"price": 200, "ram_gb": ram}}))
            row, = report["results"]
            self.assertTrue(row["action_ok"])
            self.assertEqual(row["verdict"], "block")
            self.assertEqual(row["cards"][0]["variant_evidence"]["status"], kind)
            self.assertIn(kind, [s["kind"] for s in report["suggestions"]])
            self.assertIn("300", render(report, "zh"))
        data = request({"sku": "A", "facts": {"price": 200, "ram_gb": 32}})
        data["products"][2]["family"] = "F"
        card, = audit(data)["results"][0]["cards"]
        self.assertNotIn("variant_evidence", card)
        self.assertEqual(card["claim_status"], "mismatch")

    def test_all_cards_count_and_known_issues_override_unknowns(self):
        data = request({"sku": "C", "facts": {"color": "red"}}, {"sku": "A"})
        self.assertEqual(audit(data)["results"][0]["verdict"], "review")
        data["constraints"] = {"max_price": 300}
        row, = audit(data)["results"]
        self.assertFalse(row["action_ok"])
        self.assertEqual(row["verdict"], "review")
        for extra in [{"sku": "A"}, {"sku": "gone"}, {"sku": "B", "facts": {"stock": 1}}]:
            with self.subTest(extra=extra):
                data["answers"][0]["items"][1:] = [{"sku": "A"}, extra]
                self.assertEqual(audit(data)["results"][0]["verdict"], "block")
        data["answers"] = [{"model": "Run 2", "action": "no_match", "items": []}]
        self.assertEqual(audit(data)["results"][0]["verdict"], "block")

    def test_people_inclusive_and_known_violation_overrides_unknown(self):
        data = {
            "constraints": {"people": 3},
            "products": [
                {"sku": "Small", "stock": True, "max_people": 2},
                {"sku": "Large", "stock": True, "min_people": 4},
                {"sku": "Edge", "stock": True, "min_people": 3, "max_people": 3},
                {"sku": "Unknown", "stock": True, "min_people": 2, "max_people": None,
                 "description": "3 L for 3 diners"},
            ],
            "answers": [{"model": "Test", "action": "recommend", "items": [
                {"sku": "Edge", "facts": {"min_people": 3, "max_people": 3}},
                {"sku": "Unknown", "facts": {"max_people": 3}},
            ]}],
        }
        report = audit(data)
        self.assertEqual(report["eligible"], ["Edge"])
        checks = report["checks"]
        self.assertEqual(checks["Small"]["status"], "excluded")
        self.assertEqual(checks["Large"]["status"], "excluded")
        self.assertEqual(checks["Unknown"]["status"], "unverified")
        self.assertEqual(checks["Unknown"]["missing"], ["max_people"])
        row, = report["results"]
        self.assertEqual((row["correct"], row["claimed"]), (2, 3))
        tasks = report["suggestions"]
        priorities = [s["priority"] for s in tasks]
        self.assertEqual(priorities, ["high", "medium", "medium", "low", "low"])
        self.assertEqual((tasks[0]["sku"], tasks[0]["field"]), ("Unknown", "max_people"))
        self.assertIn("说明书", tasks[0]["zh"])
        self.assertIn("manual", tasks[0]["en"])
        self.assertNotIn("3", tasks[0]["zh"])
        del data["answers"]
        data["products"].pop(2)
        self.assertEqual(audit(data)["expected"], "verify")
        data["products"].pop()
        self.assertEqual(audit(data)["expected"], "no_match")

    def test_consolidated_people_task_keeps_each_unverified_claim(self):
        data = request({"sku": "A", "facts": {"min_people": 2, "max_people": 8}})
        data["constraints"] = {"people": 4}
        data["products"] = [{"sku": "A", "stock": True, "description": "3L 适合一家四口"}]
        report = audit(data)
        self.assertEqual(report["checks"]["A"]["missing"], ["min_people", "max_people"])
        self.assertEqual(len(report["results"][0]["cards"][0]["fact_issues"]), 2)
        task, = report["suggestions"]
        self.assertEqual((task["kind"], task["field"]), ("missing_required", "people"))
        self.assertIn("撤下", task["zh"])
        self.assertIn("manual", task["en"])
        self.assertNotIn("8", task["zh"])
        self.assertNotIn("4", task["en"])

    def test_invalid_people_and_inverted_range(self):
        for value in (True, 0, -1, 2.5, "2"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "people"):
                audit({"constraints": {"people": value}, "products": [{"sku": "A"}]})
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "max_people"):
                audit({"constraints": {}, "products": [{"sku": "A", "max_people": value}]})
        with self.assertRaisesRegex(ValueError, "min_people"):
            audit({"constraints": {}, "products": [{"sku": "A", "min_people": 4, "max_people": 2}]})

    def test_cli_gate_catches_claims_and_prices_separately_from_action(self):
        script = Path(__file__).resolve().parents[1] / "skills/commercegeo/scripts/audit.py"
        for item, code in [
            ({"sku": "A", "facts": {"price": 300}}, 0),
            ({"sku": "A", "facts": {"price": 200}}, 1),
            ({"sku": "A", "landing_sku": "A", "landing_price": 200}, 1),
            ({"sku": "C", "facts": {"price": 150}}, 1),
        ]:
            with self.subTest(item=item):
                out = subprocess.run(
                    [sys.executable, "-B", "-X", "utf8", script, "-", "--format", "json", "--fail-on-issue"],
                    input=json.dumps(request(item)), capture_output=True, encoding="utf-8",
                )
                self.assertEqual(out.returncode, code, out.stderr)
                self.assertTrue(json.loads(out.stdout)["results"][0]["action_ok"])
