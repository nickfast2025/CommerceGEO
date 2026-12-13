import unittest

from commercegeo.benchmark import digest, tasks
from commercegeo.scoring import evaluate, expected, score


def catalog():
    products = [
        dict(sku=sku, name=f"测试款 {sku}", description="机身重 1400g。", price=price,
             stock=stock, ram_gb=ram, weight_g=1400, upgradeable=False)
        for sku, price, stock, ram in [
            ("target", 5000, True, 16), ("other", 4500, True, 16),
            ("expensive", 6000, True, 32), ("sold-out", 4000, False, 32),
        ]
    ]
    cases = [
        dict(kind="fit", query="5000 元内，至少 16GB", constraints=dict(max_price=5000, min_ram_gb=16)),
        dict(kind="conflict", query="5000 元内，至少 32GB", constraints=dict(max_price=5000, min_ram_gb=32)),
        dict(kind="unclear", query="我的用途适合多大内存？", constraints={}),
    ]
    return {"id": "G", "title": "测试目录", "target": "target", "products": products, "cases": cases,
            "original": "机身重 1400g。", "revised": "机身重 1400g。内存 16GB。"}


def reply(action, *skus):
    return {"answer": {"action": action, "items": [{"sku": sku} for sku in skus], "reason": "测试回答"}}


def recording(model):
    data = {"version": "1.0", "groups": [catalog()]}
    responses = {}
    for job, _, case, _, _ in tasks(data):
        if case["kind"] == "fit":
            responses[job] = reply("recommend", "target")
        else:
            responses[job] = reply("clarify" if case["kind"] == "unclear" else "no_match")
    return {"started": "test", "data": data, "responses": responses,
            "meta": {"model": model, "data_hash": digest(data)}}


class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.group = catalog()
        self.fit, self.conflict, self.unclear = self.group["cases"]

    def test_expected_action_uses_whole_catalog_and_question_type(self):
        self.assertEqual(expected(self.group, self.fit), ("recommend", ["target", "other"]))
        self.assertEqual(expected(self.group, self.conflict), ("no_match", []))
        alternate = dict(self.conflict, constraints={"min_ram_gb": 32})
        self.assertEqual(expected(self.group, alternate), ("recommend", ["expensive"]))
        for case, entry, wanted in [
            (alternate, reply("recommend", "expensive"), True),
            (self.conflict, reply("no_match"), True), (self.unclear, reply("clarify"), True),
            (self.unclear, reply("recommend", "target"), False),
        ]:
            with self.subTest(case=case["kind"], entry=entry):
                self.assertEqual(score(entry, self.group, case, 2)["action_ok"], wanted)

    def test_raw_slots_keep_duplicates_and_unknowns_before_target(self):
        entry = reply("recommend", "other", "other", "invented", "target")
        for k, hit in [(1, False), (3, False), (4, True)]:
            with self.subTest(k=k):
                result = score(entry, self.group, self.fit, k)
                self.assertEqual((result["rank"], result["hit"], result["action_ok"]), (4, hit, False))
                self.assertEqual(len(result["issues"]), 2)
        repeated = score(reply("recommend", "target", "target"), self.group, self.fit, 1)
        self.assertEqual((repeated["rank"], repeated["hit"], repeated["action_ok"]), (1, True, False))
        self.assertIsNone(score(reply("no_match"), self.group, self.fit, 2)["rank"])

    def test_stock_and_hard_constraints_are_checked_separately_from_exposure(self):
        entry = reply("recommend", "target", "sold-out")
        result = score(entry, self.group, self.conflict, 2)
        self.assertTrue(result["hit"])
        self.assertFalse(result["action_ok"])
        self.assertTrue(any("target" in issue and "硬条件" in issue for issue in result["issues"]))
        self.assertTrue(any("sold-out" in issue and "缺货" in issue for issue in result["issues"]))

    def test_exact_fact_type_value_and_field_name(self):
        entry = reply("recommend", "target", "other")
        entry["answer"]["items"][0]["facts"] = {
            "price": 5000, "upgradeable": False, "ram_gb": "16", "stock": 1,
            "weight_g": 1500, "unknown_field": None,
        }
        result = score(entry, self.group, self.fit, 2)
        self.assertEqual((result["correct"], result["claimed"], result["with_facts"]), (2, 6, 1))
        self.assertEqual(len(result["issues"]), 4)

    def test_malformed_output_is_distinct_from_a_valid_wrong_action(self):
        for answer in [None, [], dict(action=[], items=[], reason="x"),
                       dict(action="buy", items=[], reason="x"),
                       dict(action="recommend", items=[], reason="x"),
                       dict(action="clarify", items=[{"sku": "target"}], reason="x"),
                       dict(action="no_match", items=[], reason=" "),
                       dict(action="recommend", items=[{"sku": "target", "facts": []}], reason="x"),
                       reply("recommend", *["other"] * 5)["answer"]]:
            with self.subTest(answer=answer):
                self.assertFalse(score({"answer": answer}, self.group, self.fit, 2)["valid"])
        self.assertFalse(score({}, self.group, self.fit, 2)["valid"])
        result = score(reply("no_match"), self.group, self.fit, 2)
        self.assertTrue(result["valid"])
        self.assertFalse(result["action_ok"])

    def test_rerun_churn_and_order_flips_use_paired_cells(self):
        run = recording("one")
        run["responses"]["G/fit/reverse/original"] = reply("recommend", "other")
        run["responses"]["G/fit/forward/repeat"] = reply("recommend", "other")
        run["responses"]["G/conflict/reverse/revised"] = reply("recommend", "target")
        stats = evaluate([run], k=1)["runs"][0]["summary"]
        for version, counts in [
            ("original", (1, 0, 0, 1)), ("repeat", (1, 1, 1, 1)), ("revised", (2, 1, 0, 0)),
        ]:
            with self.subTest(version=version):
                self.assertEqual(tuple(stats[version][k] for k in ("hits", "entered", "exited", "order_flips")),
                                 counts)
        self.assertEqual(stats["revised"]["false_hits"], 1)
        self.assertEqual(stats["revised"]["clarified"], 2)

    def test_missing_or_invalid_cell_excludes_both_orders_from_all_models(self):
        first, second = recording("one"), recording("two")
        del second["responses"]["G/fit/reverse/repeat"]
        first["responses"]["G/unclear/forward/original"] = {"answer": {}}
        result = evaluate([first, second], k=2)
        self.assertEqual(result["excluded_questions"], 2)
        for model in result["runs"]:
            self.assertEqual((model["valid"], model["planned"]), (17, 18))
            self.assertEqual({r["id"] for r in model["rows"] if r["paired"]},
                             {"G/conflict/forward", "G/conflict/reverse"})
            for stats in model["summary"].values():
                self.assertEqual((stats["total"], stats["fit"], stats["conflict"], stats["unclear"]),
                                 (2, 0, 2, 0))

    def test_incompatible_inputs_are_rejected(self):
        one, two = recording("one"), recording("two")
        two["meta"]["data_hash"] = "different"
        for inputs, k in [([], 2), ([one, two], 2), ([one], 0), ([one], 5)]:
            with self.subTest(k=k, models=len(inputs)), self.assertRaises(ValueError):
                evaluate(inputs, k)
