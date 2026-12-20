"""Pasted merchant evidence must stay separate from the claims under review."""

import json
from pathlib import Path
import unittest

from skills.commercegeo.scripts.audit import audit
from skills.commercegeo.scripts.intake import parse_case


class MerchantInputTests(unittest.TestCase):
    def test_mixed_currencies_cannot_pass_as_equal_prices(self):
        prompt = "300元以内，两个人吃饭用"
        catalog = "RC-12，价格208元，有货，适用1-2人"
        for case in (
            (prompt, catalog, "推荐 RC-12，价格$208"),
            (prompt, catalog, "推荐 RC-12，208USD"),
            ("", "RC-12 $208 有货", "RC-12：208元"),
            ("", catalog, "RC-12，落地页：RC-30，落地页价格269 USD"),
            ("at most $300", "SKU\t价格（元）\t库存\nRC-12\t208\t有货", ""),
            (prompt, "SKU,price,stock\nRC-12,$208,yes", ""),
            ("", catalog, "SKU,price,landing_sku,landing_price\nRC-12,208,RC-12,$208"),
        ):
            with self.subTest(case=case), self.assertRaisesRegex(ValueError, "币种"):
                parse_case(*case)

    def test_currency_in_descriptions_is_not_price_evidence(self):
        payload, warnings = parse_case(
            "预算 300 元", "SKU,price,description,stock\nX,￥208,标有$12的旧包装,yes", "X 208 CNY")
        self.assertEqual(warnings, [])
        self.assertEqual(payload["answers"][0]["items"][0]["facts"]["price"], 208)

    def test_numbered_and_parenthesized_recommendations(self):
        for line in ("1、推荐 RC-12，价格208元", "RC-12：208元", "推荐 RC-12（208元）"):
            with self.subTest(line=line):
                payload, warnings = parse_case(
                    "300元以内，两个人吃饭用", "RC-12：208元，有货，适用1-2人",
                    line + "，落地页：RC-30，落地页价格269元")
                self.assertEqual(warnings, [])
                self.assertEqual(payload["products"][0]["price"], 208)
                self.assertEqual(payload["answers"][0]["items"], [
                    {"sku": "RC-12", "facts": {"price": 208},
                     "landing_sku": "RC-30", "landing_price": 269},
                ])
        payload, warnings = parse_case("", "RC-12 有货", "1、推荐 RC-12（208元，蓝色）赠送配件")
        self.assertEqual(payload["answers"][0]["items"][0]["facts"]["price"], 208)
        self.assertIn("蓝色", " ".join(warnings))
        self.assertIn("赠送配件", " ".join(warnings))

    def test_template_and_category_prose(self):
        for prefix in ("", "找个电饭煲，"):
            payload, warnings = parse_case(
                prefix + "300元以内，两个人吃饭用",
                "RC-12，价格 208 元，有货，适用 1-2 人\nRC-20 268元 有货 3-4人",
                "推荐 RC-12，价格 208 元，落地 SKU RC-30，落地价 269 元",
            )
            self.assertEqual(bool(warnings), bool(prefix))
            self.assertEqual(payload["constraints"], {"max_price": 300, "people": 2})
            self.assertEqual(audit(payload)["eligible"], ["RC-12"])
            self.assertEqual(payload["answers"][0]["items"], [
                {"sku": "RC-12", "facts": {"price": 208},
                 "landing_sku": "RC-30", "landing_price": 269},
            ])

    def test_compound_limits_and_grouped_price(self):
        for query in ("预算 9,000 元 内存至少 32GB 重量不超过1.6kg 支持内存扩展",
                      "at least 32 GB of RAM and max price 9000 and weight <= 1600 g and upgradeable"):
            payload, warnings = parse_case(query, "A 8,795元 32GB RAM 1.5kg 库存：有货 内存可扩展", "")
            self.assertEqual(warnings, [])
            self.assertEqual(payload["constraints"], {
                "max_price": 9000, "min_ram_gb": 32, "max_weight_g": 1600, "upgradeable": True,
            })
            self.assertEqual(payload["products"][0]["price"], 8795)
            self.assertEqual(audit(payload)["eligible"], ["A"])

    def test_uncertain_inventory_is_not_availability(self):
        for text in ("需要有货", "有货吗", "可能有货", "不确定是否缺货"):
            payload, warnings = parse_case("", "A " + text, "A " + text)
            self.assertTrue(warnings)
            self.assertEqual(payload["products"], [{"sku": "A"}])
            self.assertEqual(payload["answers"][0]["items"], [{"sku": "A"}])

    def test_chinese_lines_and_landing(self):
        payload, warnings = parse_case(
            "预算不超过 220 元，2 人用，有货",
            "A，价格 208 元，有货，适用 1-2 人\nB 229元 缺货 2-4人",
            "推荐 A，价格 208 元，落地 SKU B，落地价 229 元\nA\na",
        )
        self.assertEqual(warnings, [])
        self.assertEqual(payload["constraints"], {"max_price": 220, "people": 2})
        self.assertEqual(payload["products"][0], {
            "sku": "A", "price": 208, "stock": True, "min_people": 1, "max_people": 2,
        })
        self.assertFalse(payload["products"][1]["stock"])
        self.assertEqual(payload["answers"][0]["items"], [
            {"sku": "A", "facts": {"price": 208}, "landing_sku": "B", "landing_price": 229},
            {"sku": "A"}, {"sku": "a"},
        ])
        report = audit(payload)
        self.assertEqual(report["eligible"], ["A"])
        cards = report["results"][0]["cards"]
        self.assertEqual(cards[1]["problems"], ["duplicate"])
        self.assertEqual(cards[2]["problems"], ["unknown_sku"])

    def test_excel_paste_including_empty_cells(self):
        payload, warnings = parse_case(
            "两个人",
            "\ufeff商品SKU\t商品系列\t价格\t是否有货\t最少人数\t最多人数\r\n"
            "001\tA\t208.50\t是\t1\t2\r\n002\tA\t\t未知\t2\t",
            "推荐SKU\t推荐价格\t落地页SKU\t落地页价格\n001\t208\t002\t229\n002\t\t\t",
        )
        self.assertEqual(warnings, [])
        self.assertEqual(payload["products"], [
            {"sku": "001", "family": "A", "price": 208.5, "stock": True,
             "min_people": 1, "max_people": 2},
            {"sku": "002", "family": "A", "min_people": 2},
        ])
        self.assertEqual(payload["answers"][0]["items"], [
            {"sku": "001", "facts": {"price": 208}, "landing_sku": "002", "landing_price": 229},
            {"sku": "002"},
        ])

    def test_csv_and_text_quantities(self):
        payload, warnings = parse_case(
            "预算 9000 元，内存至少 32GB，重量不超过 1.6kg，内存可扩展",
            'sku,family,name,description,price,stock,ram_gb,weight_g,upgradeable\n'
            'L-1,L,"Air, Pro","第一行\n第二行",¥8999,true,32 GB,1.59kg,yes',
            "推荐 L-1 32GB RAM 1.5kg 8999元 有货 内存可升级",
        )
        self.assertEqual(warnings, [])
        self.assertEqual(payload["products"][0]["name"], "Air, Pro")
        self.assertEqual(payload["products"][0]["description"], "第一行\n第二行")
        self.assertEqual(payload["constraints"], {
            "max_price": 9000, "min_ram_gb": 32, "max_weight_g": 1600, "upgradeable": True,
        })
        self.assertEqual(payload["answers"][0]["items"][0]["facts"], {
            "ram_gb": 32, "weight_g": 1500, "price": 8999, "stock": True, "upgradeable": True,
        })
        self.assertEqual(audit(payload)["eligible"], ["L-1"])

    def test_english_and_chinese_playback(self):
        for text, x, y in (
            ("at most $500 and at least 8.5 hours and active noise cancelling", "$499", "399 USD"),
            ("500元以内，单次续航至少8.5小时，支持主动降噪", "499元", "399元"),
        ):
            with self.subTest(text=text):
                payload, warnings = parse_case(
                    text, f"X in stock {x} 8.5h ANC\nY 有货 {y} 9小时 无主动降噪",
                    "SKU,noise_cancelling,playback_hours\nX,yes,8",
                )
                self.assertEqual(warnings, [])
                self.assertEqual(payload["constraints"], {
                    "min_playback_hours": 8.5, "max_price": 500, "noise_cancelling": True,
                })
                self.assertEqual(audit(payload)["eligible"], ["X"])

    def test_no_invented_stock_or_facts(self):
        payload, warnings = parse_case("", "A 208元\nB 库存未知\nC 无货", "A\nB")
        self.assertEqual(warnings, [])
        self.assertEqual(payload["constraints"], {})
        self.assertEqual(payload["products"], [
            {"sku": "A", "price": 208}, {"sku": "B"}, {"sku": "C", "stock": False},
        ])
        self.assertEqual(payload["answers"][0]["items"], [{"sku": "A"}, {"sku": "B"}])
        self.assertEqual(audit(payload)["expected"], "verify")
        self.assertEqual(parse_case("", "A 有货", "")[0]["answers"], [])

    def test_ambiguous_forms_and_reversed_limits_are_not_inverted(self):
        for text in ("价格至少200元", "续航最多8小时", "内存不超过32GB", "重量至少1500g",
                     "预算 200 元左右", "2人以上", "不需要降噪", "under $200", "price >= 200",
                     "最多两人用", "8小时含充电盒", "预算200-300元"):
            with self.subTest(text=text):
                payload, warnings = parse_case(text, "A 有货", "")
                self.assertTrue(warnings)
                self.assertEqual(payload["constraints"], {})

    def test_unknown_columns_and_fragments_are_reported(self):
        payload, warnings = parse_case("两人用，蓝色", "SKU,库存,颜色\nA,有货,蓝色", "A，现价待定")
        self.assertEqual(payload["constraints"], {"people": 2})
        self.assertEqual(payload["products"], [{"sku": "A", "stock": True}])
        for word in ("蓝色", "颜色", "现价待定"):
            self.assertIn(word, " ".join(warnings))

    def test_json_sections_preserve_recorded_answers(self):
        source = Path(__file__).parents[1] / "skills/commercegeo/assets/laptop.json"
        original = json.loads(source.read_text(encoding="utf-8"))
        fields = ("constraints", "products", "answers")
        payload, warnings = parse_case(*(json.dumps(original[key]) for key in fields))
        self.assertEqual(warnings, [])
        self.assertEqual(payload, {k: original[k] for k in fields})
        payload, _ = parse_case('{"constraints":{}}', '{"sku":"A","stock":true}',
                                '[{"sku":"A","price":208}, "B", {"sku":"A","facts":{"stock":false}}]')
        self.assertEqual(payload["answers"][0]["items"], [
            {"sku": "A", "facts": {"price": 208}}, {"sku": "B"},
            {"sku": "A", "facts": {"stock": False}},
        ])

    def test_invalid_or_contradictory_input_raises(self):
        for case in [
            ("", "", ""), ("", "SKU,库存\n,有货", ""), ("", "SKU,库存\nA,maybe", ""),
            ("", "SKU,价格,price\nA,2,3", ""), ("", "A 有货 无货", ""),
            ('{"max_price":5,"max_price":6}', "A", ""), ("", "[", ""),
            ("", "A", '[{"sku":"A","price":NaN}]'), ("", "A", '{"sku":"A","price":1e999}'),
            ("两人用，3人", "A", ""), ("", "A", "推荐 "),
        ]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                parse_case(*case)


if __name__ == "__main__":
    unittest.main()
