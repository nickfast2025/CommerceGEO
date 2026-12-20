"""Regression checks for observed before/after and two-SKU diagnostics."""

import copy
import json
import unittest

from skills.commercegeo.scripts import compare, merchant


def check(products, answers=(), constraints=None, target=""):
    return merchant.check({"requirements": json.dumps(constraints or {}),
                           "products": json.dumps(products), "answers": json.dumps(answers),
                           "target": target})


def answer(model, *skus):
    return {"model": model, "action": "recommend", "items": [{"sku": s} for s in skus]}


def cells(table):
    return {(r["sku"], r["field"]): (r["before"], r["after"]) for r in table["rows"]}


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.products = [{"sku": "A", "stock": True, "price": 208},
                         {"sku": "B", "stock": True, "price": 239}]

    def test_template_retest_separates_evidence_and_rank(self):
        fields = merchant.import_data(merchant.workbook.template(), "xlsx")
        old = merchant.check(fields)
        saved = copy.deepcopy(old)
        fields["products"] = fields["products"].rstrip() + "\t1\t2"
        fields["answers"] = fields["answers"].replace("RC-30", "RC-12").replace("269", "208")
        table = compare.changes(old, merchant.check(fields))
        values = cells(table)
        self.assertEqual(old, saved)
        self.assertEqual(values["RC-20", "已知条件"], ("待核实", "符合条件"))
        self.assertEqual(values["RC-20", "适用人数（需 2 人）"], ("缺资料", "1–2 人"))
        self.assertEqual(values["RC-12", "AI · 落地 SKU"], ("RC-30", "RC-12"))
        self.assertEqual(values["RC-12", "AI · 落地价"], ("269", "208"))
        self.assertEqual(values["RC-12", "AI · 跳转规格"], ("跳错款", "一致"))
        self.assertEqual(values["RC-12", "AI · 首次排名"], ("第 1 名", "第 1 名"))
        self.assertEqual(len(values), len(table["rows"]))
        self.assertTrue(all(isinstance(v, str) for row in table["rows"] for v in row.values()))

    def test_labels_not_array_indices_and_unfiltered_positions(self):
        a = check(self.products, [answer("M", "B"), answer("N", "A")])
        b = check(self.products, [answer("N", "B"), answer("M", "missing", "A", "A")])
        values = cells(compare.changes(a, b))
        self.assertEqual(values["A", "M · 首次排名"], ("未入选", "第 2 名"))
        self.assertEqual(values["A", "N · 首次排名"], ("第 1 名", "未入选"))
        self.assertEqual(values["B", "N · 首次排名"], ("未入选", "第 1 名"))
        missing = compare.changes(a, check(self.products, [answer("Z", "A")]))
        self.assertFalse(missing["rows"])
        self.assertIn("未采集", "".join(missing["notes"]))

    def test_unclear_changed_request_warnings_and_different_units_skip(self):
        a = check(self.products, [answer("M", "B")])
        for b in (check(self.products, [answer("M", "A")], {"max_price": 250}),
                  merchant.check({"products": "A 100元 有货", "unclear": True}),
                  merchant.check({"products": "A 有货", "requirements": "支持跨平台"}),
                  dict(a, currency="USD")):
            table = compare.changes(dict(a, currency="CNY"), b)
            self.assertEqual(table["rows"], [])
            self.assertTrue(table["notes"])

    def test_changed_sku_pool_shows_only_catalog_evidence(self):
        a = check(self.products, [answer("M", "B")])
        b = check(self.products[:1], [answer("M", "A")])
        table = compare.changes(a, b)
        self.assertEqual(cells(table), {("B", "商品目录"): ("在目录中", "未收录")})
        self.assertIn("范围不同", "".join(table["notes"]))

    def test_no_observation_is_distinct_from_omission_and_unchanged_answer(self):
        old = check(self.products, [answer("M", "B")], target="A")
        unrecorded = compare.changes(old, check(self.products))
        self.assertFalse(unrecorded["rows"])
        self.assertIn("未采集", "".join(unrecorded["notes"]))
        unchanged = compare.changes(old, old)
        self.assertIn("回答内容相同", "".join(unchanged["notes"]))
        self.assertEqual(cells(unchanged)["A", "M · 首次排名"], ("未入选", "未入选"))
        absent = check(self.products, [{"model": "M", "action": "no_match", "items": []}])
        self.assertEqual(cells(compare.changes(old, absent))["B", "M · 首次排名"],
                         ("第 1 名", "未列清单"))

    def test_dropped_link_evidence_cannot_prove_a_fix(self):
        first = answer("M", "B")
        first["items"][0].update(landing_sku="A", landing_price=239)
        baseline = check(self.products, [first])
        retest = check(self.products, [answer("M", "B")])
        table = compare.changes(baseline, retest)
        self.assertEqual(cells(table)["B", "M · 落地价与落地款目录价"], ("不一致", "未采集"))
        self.assertIn("不能据此认定", "".join(table["notes"]))

    def test_price_correction_and_removed_card(self):
        card = answer("M", "B")
        card["items"][0]["facts"] = {"price": 200}
        old = check(self.products, [card])
        card["items"][0]["facts"] = {"price": 239}
        corrected = check(self.products, [card])
        values = cells(compare.changes(old, corrected))
        self.assertEqual(values["B", "M · 推荐参数与目录"], ("不一致", "一致"))
        self.assertEqual(values["B", "M · 推荐价"], ("200", "239"))
        removed = check(self.products, [answer("M", "A")])
        values = cells(compare.changes(old, removed))
        self.assertEqual(values["B", "M · 推荐价"], ("200", "未入选"))

    def test_detected_currency_must_agree_across_distinct_uploads(self):
        cny = merchant.check({"products": "A 有货 208元"})
        usd = merchant.check({"products": "A 有货 208USD"})
        self.assertIn("币种不同", "".join(compare.changes(cny, usd)["notes"]))

    def test_diagnosis_uses_user_pair_and_does_not_copy_missing_facts(self):
        fields = merchant.import_data(merchant.workbook.template(), "xlsx")
        result = merchant.check(dict(fields, target="RC-30"))
        table = compare.rivals(result, "RC-20", "RC-12")
        values = cells(table)
        self.assertEqual(values["两款", "已知条件"], ("待核实", "符合条件"))
        self.assertEqual(values["两款", "适用人数（需 2 人）"], ("缺资料", "1–2 人"))
        self.assertEqual(values["两款", "价格（≤ 300）"], ("239", "208"))
        self.assertEqual(values["两款", "AI · 首次排名"], ("第 2 名", "第 1 名"))
        self.assertEqual(values["两款", "AI · 跳转规格"], ("一致", "跳错款"))
        self.assertIn("请核对产品说明书", "".join(table["notes"]))
        self.assertIn("无法判断", "".join(table["notes"]))

    def test_rival_missing_fields_and_actual_limits(self):
        self.products[0].update(max_people=2)
        self.products[1].update(stock=False, min_people=3)
        result = check(self.products, constraints={"people": 2, "max_price": 220})
        table = compare.rivals(result, "A", "B")
        self.assertEqual(cells(table)["两款", "已知条件"], ("待核实", "不符合"))
        self.assertEqual(cells(table)["两款", "库存状态（需有货）"], ("有货", "无货"))
        self.assertIn("下限待核实", cells(table)["两款", "适用人数（需 2 人）"][0])
        self.assertIn("未采集", "".join(table["notes"]))
        self.assertNotIn("首次排名", str(table["rows"]))

    def test_defensive_pair_input(self):
        result = check(self.products)
        for pair in (("A", "A"), ("A", "Z"), ("", "B"), ("A", []), (None, "B")):
            with self.subTest(pair=pair), self.assertRaisesRegex(ValueError, "不同 SKU"):
                compare.rivals(result, *pair)
        self.assertFalse(compare.rivals(dict(result, warnings=["x"]), "A", "B")["rows"])


if __name__ == "__main__":
    unittest.main()
