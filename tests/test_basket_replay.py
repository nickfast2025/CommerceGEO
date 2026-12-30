"""Independent expected totals for the ten synthetic cross-store pairs."""

import json
import unittest

from scripts.basket_replay import FIXTURE, check_basket, fen, replay, snapshots
from skills.commercegeo.scripts.audit import audit


class BasketTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.payload = snapshots(self.data["base"], self.data["cases"][0])
        self.item = self.payload["answers"][1]["items"][1]

    def check(self, **overrides):
        options = dict(budget=300, threshold=300, discount=20,
                       participation={"A": True, "B": True, "C": False})
        row = audit(self.payload)["results"][1]
        return check_basket(row, **{**options, **overrides})

    def test_ten_pairs(self):
        expected = [
            (29000, 31000, "block"), (28000, 30000, "block"),
            (29001, 30001, "block"), (30000, 33000, "block"),
            (24000, 25000, "block"), (29899, 29999, "block"),
            (28000, 30000, "pass"), (27000, 28000, "pass"),
            (29000, 29000, "pass"), (29000, None, "review"),
        ]
        rows = list(replay(self.data))
        self.assertEqual(len(rows), len(expected))
        for i, (row, (before, after, verdict)) in enumerate(zip(rows, expected), 1):
            with self.subTest(case=row["id"]):
                self.assertEqual(row["id"], f"B{i:02}")
                a, b = row["before"], row["after"]
                self.assertEqual((a["list_verdict"], b["list_verdict"]), ("pass", "pass"))
                self.assertEqual((a["total_fen"], a["verdict"]), (before, "pass"))
                self.assertEqual((b["total_fen"], b["verdict"]), (after, verdict))
        self.assertEqual(rows[-1]["after"]["bounds_fen"], [29000, 31000])

    def test_unknown_seller_participation_is_not_a_discount(self):
        self.assertEqual(self.check(participation={"A": True})["reason"], "unknown_discount")
        self.assertEqual(self.check(participation={"A": True}, budget=289)["verdict"], "block")
        self.assertEqual(self.check(participation={"A": True}, threshold=208)["total_fen"], 29000)
        self.assertEqual(self.check(participation={"A": True, "C": True})["total_fen"], 29000)

    def test_card_verdict_survives_a_generous_budget(self):
        self.item["landing_sku"] = "RC-12"
        self.assertEqual(self.check(budget=999)["verdict"], "block")
        self.item["landing_sku"] = self.item["sku"]
        self.item["landing_price"] = 101
        self.assertEqual(self.check(budget=999)["verdict"], "block")
        del self.item["landing_price"]
        self.assertEqual(self.check(budget=999)["verdict"], "review")

    def test_missing_offer_cannot_be_treated_as_free(self):
        del self.payload["offers"]
        for product in self.payload["products"]:
            product["stock"] = True
        for answer in self.payload["answers"]:
            for item in answer["items"]:
                del item["landing_seller"], item["facts"], item["landing_price"]
        self.assertEqual(self.check()["reason"], "missing_offer")

    def test_invalid_rules(self):
        for bad in (True, "208", 0, -1, 10.001, float("inf"), float("nan")):
            with self.subTest(amount=bad), self.assertRaises(ValueError):
                fen(bad)
        with self.assertRaises(ValueError):
            self.check(discount=301)
        with self.assertRaises(ValueError):
            self.check(participation={"C": "false"})
        with self.assertRaises(ValueError):
            check_basket({"action": "clarify"}, budget=300, threshold=200,
                         discount=20, participation={})
