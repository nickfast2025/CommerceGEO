"""Check the English display text against the catalog and original model runs."""

import json
import re
import unittest
from pathlib import Path

from commercegeo.benchmark import load_data
from commercegeo.report import RESOURCES, render_page, translations
from commercegeo.runner import read_run
from commercegeo.scoring import evaluate


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SKU = re.compile(r"L\d{2}-[A-Z]")
CHINESE = re.compile(r"[\u3400-\u9fff。，、；：！？（）【】《》]")


class LocaleTests(unittest.TestCase):
    def assert_english(self, source, translated):
        self.assertRegex(translated, r"[a-zA-Z]", source)
        self.assertNotRegex(translated, CHINESE, source)
        self.assertCountEqual(SKU.findall(source), SKU.findall(translated), source)

    def test_catalog_coverage_and_single_sentence_edits(self):
        data = load_data()
        catalog = json.loads((RESOURCES / "catalog.en.json").read_text(encoding="utf-8"))
        expected = set()
        for group in data["groups"]:
            expected.update(group[field] for field in ("title", "original", "revised"))
            expected.update(case["query"] for case in group["cases"])
            for product in group["products"]:
                expected.update((product["name"], product["description"]))
            self.assertTrue(catalog[group["revised"]].startswith(catalog[group["original"]] + " "))
        self.assertEqual(set(catalog), expected)
        self.assertEqual(translations(data), catalog)
        for source, translated in catalog.items():
            self.assert_english(source, translated)

    def test_published_reasons_and_scoring_issues_have_display_translations(self):
        for name, count in [("qwen25-3b.json", 176), ("qwen3-4b-L01.json", 18),
                            ("qwen25-3b-replication.json", 171),
                            ("openai-L01.json", 18), ("deepseek-L01.json", 18),
                            ("openai-full.json", 180), ("deepseek-full.json", 180)]:
            report = evaluate([read_run(EXAMPLES / name)])
            display = translations(report)
            scores = [s for r in report["runs"][0]["rows"] for s in r["versions"].values()]
            reasons = [s["answer"]["reason"] for s in scores
                       if isinstance(s["answer"], dict) and s["answer"].get("reason")]
            self.assertEqual(len(reasons), count)
            texts = set(reasons) | {issue for s in scores for issue in s["issues"]}
            for source in texts:
                self.assert_english(source, display[source])

    def test_custom_reason_round_trips_and_diagnostic_keeps_thresholds(self):
        reason = "未收录的原文。__TRANSLATIONS__ </script>"
        issue = "L04-A 不符合硬条件（超出预算 379 元、内存 16 GB，低于 32 GB）"
        data = {"reason": reason, "issues": [issue]}
        page = render_page("__REPORT_DATA__\n__TRANSLATIONS__", data)
        raw, dictionary = page.splitlines()
        self.assertNotIn("</script>", raw)
        self.assertEqual(json.loads(raw), data)
        display = json.loads(dictionary)
        self.assertEqual(set(display), {issue})
        self.assertEqual(display.get(reason, reason), reason)
        self.assert_english(issue, display[issue])
        for fragment in ("379", "16 GB", "32 GB"):
            self.assertIn(fragment, display[issue])
