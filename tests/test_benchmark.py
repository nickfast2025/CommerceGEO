import unittest
from copy import deepcopy

from commercegeo.benchmark import eligible, listings, load_data, tasks, validate


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.data = load_data()
        self.group = self.data["groups"][0]

    def test_default_design_has_one_job_per_cell(self):
        groups = self.data["groups"]
        self.assertEqual(len(groups), 10)
        expected = {
            f"{group['id']}/{kind}/{order}/{version}"
            for group in groups
            for kind in ("fit", "conflict", "unclear")
            for order in ("forward", "reverse")
            for version in ("original", "repeat", "revised")
        }
        ids = [job[0] for job in tasks(self.data, seed=11)]
        self.assertEqual(len(ids), 180)
        self.assertEqual(set(ids), expected)
        self.assertEqual(ids, [job[0] for job in tasks(self.data, seed=11)])

    def test_public_fields_and_controlled_intervention(self):
        group = self.group
        for p in group["products"]:
            p["answer_key"] = "private marker"
        snapshot = deepcopy(group)
        original = listings(group, "forward", "original")
        public = {"sku", "name", "stock", "price", "description"}
        self.assertEqual(original, [{k: p[k] for k in public} for p in group["products"]])
        for order, ordered in [("forward", original), ("reverse", original[::-1])]:
            with self.subTest(order=order):
                self.assertEqual(listings(group, order, "repeat"), ordered)
                self.assertEqual(listings(group, order, "original"), ordered)
                revised = [dict(p, description=group["revised"]) if p["sku"] == group["target"]
                           else p for p in ordered]
                self.assertEqual(listings(group, order, "revised"), revised)
        self.assertEqual(group, snapshot)

    def test_schema_rejects_duplicate_ids_bad_counts_and_invalid_cases(self):
        group = self.group
        cases = group["cases"]
        self.assertRaises(ValueError, validate, {"version": "0", "groups": [group]})
        self.assertRaises(ValueError, validate, {"version": "1.0", "groups": [group, group]})
        self.assertRaises(ValueError, validate,
                          {"version": "1.0", "groups": [group, dict(group, id="other-group")]})
        for change in [
            {"products": group["products"][:3]},
            {"products": [group["products"][0]] * 4},
            {"target": "unknown"},
            {"original": "different from the target's description"},
            {"revised": group["original"]},
            {"cases": [cases[0], cases[0], cases[2]]},
            {"cases": [dict(cases[0], query=" "), *cases[1:]]},
            {"cases": [dict(cases[0], constraints={"invented": 1}), *cases[1:]]},
            {"cases": [dict(cases[0], constraints={"min_ram_gb": True}), *cases[1:]]},
            {"cases": [dict(cases[0], constraints={"max_price": 1}), *cases[1:]]},
        ]:
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                validate({"version": "1.0", "groups": [dict(group, **change)]})

    def test_catalog_facts_require_exact_types_and_positive_units(self):
        products = self.group["products"]
        for bad in [{"stock": 1}, {"upgradeable": 0}, {"ram_gb": "16"},
                    {"weight_g": 0}, {"price": True}, {"price": 4999.0}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                changed = [dict(products[0], **bad), *products[1:]]
                validate({"version": "1.0", "groups": [dict(self.group, products=changed)]})

    def test_eligibility_checks_inclusive_limits_and_stock(self):
        product = dict(stock=True, price=5000, ram_gb=16, weight_g=1500, upgradeable=True)
        limits = dict(max_price=5000, min_ram_gb=16, max_weight_g=1500, upgradeable=True)
        self.assertTrue(eligible(product, limits))
        for change in [dict(stock=False), dict(price=5001), dict(ram_gb=8),
                       dict(weight_g=1501), dict(upgradeable=False)]:
            with self.subTest(change=change):
                self.assertFalse(eligible(dict(product, **change), limits))
