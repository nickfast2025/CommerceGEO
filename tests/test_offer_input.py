"""Keep each observed seller distinct from the independent offer list."""

from io import BytesIO
import json
import unittest
from zipfile import ZipFile

from skills.commercegeo.scripts import merchant, workbook
from skills.commercegeo.scripts.intake import parse_case, parse_offers


class OfferInputTests(unittest.TestCase):
    def test_tables_preserve_identifiers_and_missing_facts(self):
        rows = parse_offers("\ufeffSKU\t店铺\t价格\t库存\r\n"
                            "001\t007\t208.50元\t有货\r\n001\tShop\t\t无货\r\n"
                            "001\tshop\t未知\t?\r\n002\t007\t230")
        self.assertEqual(rows, [
            {"sku": "001", "seller": "007", "price": 208.5, "stock": True},
            {"sku": "001", "seller": "Shop", "stock": False},
            {"sku": "001", "seller": "shop"},
            {"sku": "002", "seller": "007", "price": 230},
        ])
        self.assertEqual(parse_offers('seller,sku\n"Store, One",001'),
                         [{"sku": "001", "seller": "Store, One"}])
        self.assertEqual(parse_offers(json.dumps(rows)), rows)
        for empty in ("", "[]", "sku,seller\n"):
            self.assertEqual(parse_offers(empty), [])

    def test_currency_must_match_across_sections_and_sellers(self):
        notes = {}
        parse_case("预算 300 元", "A", "", metadata=notes)
        with self.assertRaisesRegex(ValueError, "币种"):
            parse_offers("sku,seller,price\nA,B,$208", metadata=notes)
        self.assertEqual(notes["currency"], "CNY")
        with self.assertRaisesRegex(ValueError, "币种"):
            parse_offers("sku,seller,price\nA,B,208 USD\nA,C,208元")
        notes = {}
        parse_offers("SKU,店铺,价格（元）\nA,$Store,208", metadata=notes)
        self.assertEqual(notes["currency"], "CNY")

    def test_invalid_tables_are_never_partially_imported(self):
        for bad in (
            None, "A 一店 208 有货", "sku,stock\nA,yes", "seller,price\nS,1",
            "SKU,店铺,seller\nA,S,S", "SKU,店铺,推荐价\nA,S,1", "sku,seller,other\nA,S,x",
            "sku,seller\nA,S\nA,S", "sku,seller\nA,", "sku,seller\n,S",
            "sku,seller\nA,S,1", 'sku,seller\nA,"S', "sku,seller,price\nA,S,0",
            "sku,seller,stock\nA,S,maybe",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_offers(bad)

    def test_strict_json_types_and_keys(self):
        row = {"sku": "A", "seller": "S", "price": None, "stock": None}
        self.assertEqual(parse_offers(json.dumps([row])), [row])
        for invalid in ({"sku": 1}, {"seller": ""}, {"seller": 2}, {"seller": "S\nS"},
                        {"stock": 1}, {"price": True}, {"price": -1}, {"extra": 1}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_offers(json.dumps([{**row, **invalid}]))
        for bad in (json.dumps(row), json.dumps([row, row]), '[{"sku":"A","seller":"x","seller":"y"}]',
                    '[{"sku":"A","seller":"x","price":NaN}]'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_offers(bad)

    def test_landing_seller_is_an_observation_outside_facts(self):
        item = {"sku": "A", "facts": {"price": 208}, "landing_sku": "A",
                "landing_seller": "007", "landing_price": 209}
        for answer in (
            "推荐 A，价格 208 元，落地 SKU A，落地店铺 007，落地价 209 元",
            "A price 208 landing sku A landing seller 007 landing price 209",
            "推荐SKU\t推荐价\t落地SKU\t落地店铺\t落地价\nA\t208\tA\t007\t209",
            "sku,price,landing_sku,landing_seller,landing_price\nA,208,A,007,209",
            json.dumps([item]),
        ):
            with self.subTest(answer=answer):
                payload, warnings = parse_case("", "A", answer)
                self.assertEqual(warnings, [])
                self.assertEqual(payload["answers"][0]["items"], [item])
        payload, warnings = parse_case("", "SKU,落地店铺\nA,X", "SKU,落地店铺\nA,")
        self.assertTrue(warnings)
        self.assertEqual(payload["products"], [{"sku": "A"}])
        self.assertEqual(payload["answers"][0]["items"], [{"sku": "A"}])


def _book(*sheets):
    data = [("商品目录", [["SKU"], ["001"]]), *sheets]
    return workbook._package(workbook._styles(), [(name, workbook._worksheet(rows))
                                                  for name, rows in data])


class OfferWorkbookTests(unittest.TestCase):
    def test_workbook_role_is_optional_and_distinct(self):
        self.assertNotIn("offers", workbook.read_workbook(workbook.template()))
        rows = [["SKU", "店铺", "价格", "库存"], ["001", "007", 208, "有货"]]
        for name in ("店铺报价", "Offers"):
            fields = workbook.read_workbook(_book((name, rows)))
            self.assertEqual(parse_offers(fields["offers"]),
                             [{"sku": "001", "seller": "007", "price": 208, "stock": True}])
        self.assertEqual(workbook.read_workbook(_book(("Offers", rows[:1])))["offers"], "")
        with self.assertRaisesRegex(ValueError, "重复"):
            workbook.read_workbook(_book(("Offers", rows), ("店铺报价", rows)))
        for labels in (["SKU", "价格"], ["店铺", "库存"], ["SKU", "店铺", "推荐价"]):
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                workbook.read_workbook(_book(("Offers", [labels])))

    def test_seller_in_worklist_is_literal_text_and_retains_the_fix(self):
        seller = "=A1&B2"
        fields = workbook.read_workbook(_book(
            ("店铺报价", [["SKU", "店铺", "价格", "库存"],
                       ["001", seller, 229, "有货"], ["001", "B", 208, "有货"]]),
            ("AI回答", [["推荐SKU", "落地SKU", "落地店铺", "落地价"], ["001", "001", seller, 208]])))
        result = merchant.check(fields)
        task = next(t for t in result["report"]["suggestions"] if t["kind"] == "offer_price_mismatch")
        with ZipFile(BytesIO(workbook.rectification(result))) as archive:
            xml = workbook._xml(archive, "xl/worksheets/sheet1.xml")
            self.assertIsNone(xml.find(".//{*}f"))
            rows = workbook._rows(xml, [], workbook._formats(archive), "整改清单")
        row = next(r for r in rows[2:] if r[3] == "落地店铺")
        self.assertIn(seller, row[4])
        self.assertIn("208", row[4])
        self.assertIn("229", row[4])
        self.assertEqual(row[5], task["zh"])

    def test_worklist_distinguishes_missing_observations_stock_and_budget(self):
        fields = {"requirements": "预算 220 元", "products": "A",
                  "offers": "SKU,店铺,价格,库存\nA,甲,208,有货\nA,乙,208,售罄\nA,丙,229,有货"}
        for answer, issue, evidence in (
            ("A", "店铺报价待核实", "落地店铺 未记录"),
            ("A，落地SKU A，落地店铺 甲", "店铺报价待核实", "页面价 未记录"),
            ("A，落地SKU A，落地店铺 乙，落地价 208 元", "落地店铺无货", "落地店铺 乙"),
            ("A，落地SKU A，落地店铺 丙，落地价 229 元", "落地店铺超出预算", "落地店铺 丙"),
        ):
            with self.subTest(answer=answer):
                result = merchant.check({**fields, "answers": answer})
                task = next(t for t in workbook._tasks(result) if t[3] == "落地店铺")
                self.assertEqual(task[2], issue)
                self.assertIn(evidence, task[4])


if __name__ == "__main__":
    unittest.main()
