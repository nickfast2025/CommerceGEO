"""Check unsolved sheets, adjudication, browser semantics and the standalone archives."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from scripts import build_site, package_skill
from skills.commercegeo.scripts import audit, ricebench


ROOT = build_site.ROOT


class RiceTests(unittest.TestCase):
    def setUp(self):
        self.data = ricebench.replay()
        self.key = {o["id"]: o["expected"] for o in self.data["cases"]}

    def test_manufacturer_rows_and_labels(self):
        expected = [("NS-LGC05", 3, 450), ("NS-TSC10", 5.5, 610), ("NS-TSC18", 10, 820),
                    ("NS-ZCC10", 5.5, 680), ("NS-ZCC18", 10, 1000)]
        products = self.data["products"]
        self.assertEqual([(p["sku"], p["raw_rice_cups"], p["power_w"]) for p in products], expected)
        for p in products:
            self.assertEqual(p["source"], "https://zojirushi.com/products/" + p["sku"].replace("-", "")[:-2].lower())
        self.assertEqual(len(self.key), 12)
        self.assertEqual(set(self.key.values()), {"pass", "block", "review"})
        self.assertEqual([list(self.key.values()).count(k) for k in ("pass", "review", "block")], [4, 4, 4])
        self.assertEqual([self.key[k] for k in ("RC04", "RC05", "RC09", "RC10")],
                         ["pass", "block", "review", "block"])
        self.assertTrue(self.data["cases"][9]["evidence"]["missing"])

    def test_question_sheets_are_unlabeled_and_localized(self):
        for lang in ("en", "zh", "ja", "pt"):
            sheet = ricebench.questions(self.data, lang)
            self.assertEqual(sheet["language"], lang)
            self.assertEqual(sheet["response_template"]["answers"], dict.fromkeys(self.key, ""))
            self.assertEqual(set(sheet["cases"][0]), {"id", "sku", "query"})
            for c in sheet["cases"]:
                self.assertIsInstance(c["query"], str)
                self.assertEqual(set(c), {"id", "sku", "query"})
            path = ROOT / "examples" / "rice-questions" / f"{lang}.json"
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), sheet)

    def test_grader_does_not_drop_errors_or_invalid_submissions(self):
        sheet = {"language": "zh", "version": "rice-1.0", "answers": dict(self.key)}
        self.assertEqual(ricebench.grade(self.data, sheet)["correct"], 12)
        sheet["answers"].update(RC01="review", RC02="pass", RC03="pass")
        result = ricebench.grade(self.data, sheet)
        self.assertEqual(result["unsafe_passes"], ["RC02", "RC03"])
        self.assertEqual(result["correct"], 9)
        for invalid in ({"answers": {}}, {"version": "different"}, {"language": "xx"},
                        {"answers": dict(self.key, RC13="pass")}, {"answers": dict(self.key, RC01=True)}):
            with self.assertRaises(ValueError):
                ricebench.grade(self.data, {**sheet, **invalid})
        with self.assertRaises(ValueError):
            json.loads('{"RC01":"pass","RC01":"review"}', object_pairs_hook=audit._unique)

    def test_purchase_check_still_requires_stock(self):
        payload = {"products": [{"sku": "A", "raw_rice_cups": 5.5, "power_w": 610}],
                   "constraints": {"min_raw_rice_cups": 5.5, "max_power_w": 610}}
        self.assertEqual(audit.audit(payload)["expected"], "verify")
        payload["products"][0]["stock"] = True
        self.assertEqual(audit.audit(payload)["expected"], "recommend")
        payload["constraints"]["people"] = 2
        self.assertEqual(audit.audit(payload)["expected"], "verify")
        payload["constraints"]["max_power_w"] = 600
        self.assertEqual(audit.audit(payload)["expected"], "no_match")
        for value in (0, -1, True, "5.5", float("inf")):
            with self.assertRaises(ValueError):
                audit.constraint_rules({"min_raw_rice_cups": value})

    def test_page_is_local_and_contains_only_curated_examples(self):
        html = build_site.checker()
        self.assertIn("default-src 'none'", html)
        self.assertNotRegex(html, r"fetch\(|XMLHttpRequest|localStorage|sessionStorage|sendBeacon|<script src")
        self.assertNotRegex(html, r"__(RICE|SCRIPT|COPY)__")
        data = json.loads(html.split('id="rice">')[1].split("</script>")[0])
        self.assertEqual(data, self.data)
        labels = json.loads(html.split('id="translations">')[1].split("</script>")[0])
        for key in re.findall(r'data-i="(\w+)"', html):
            self.assertEqual(set(labels[key]), set(ricebench.LANGS))

    @unittest.skipUnless(shutil.which("node"), "Optional browser logic checks need Node")
    def test_offer_logic(self):
        subprocess.run(["node", str(ROOT / "tests" / "check-offers.cjs")], check=True)

    def test_archive_runs_without_repo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for chat in (False, True):
                dest = root / str(chat)
                archive = dest / "skill.zip"
                package_skill.package(package_skill.SKILL, archive, agensi=chat)
                with ZipFile(archive) as z:
                    z.extractall(dest)
                base = dest if chat else dest / "commercegeo"
                for name in ("LICENSE", "NOTICE.md"):
                    self.assertEqual((base / name).read_bytes(), (ROOT / name).read_bytes())
                cmd = [sys.executable, "-S", "-B", "-X", "utf8", "scripts/ricebench.py"]
                self.assertEqual(json.loads(subprocess.check_output(cmd, cwd=base))["counts"],
                                 {"pass": 4, "review": 4, "block": 4})
