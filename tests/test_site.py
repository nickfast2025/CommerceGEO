"""Regression tests for the offline demo and the Pages artifact boundary."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

from scripts.build_site import EXAMPLES, ROOT, build
from scripts import share_kit


class SiteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "staging"

    def test_six_offline_pages_are_reproducible_alongside_the_share_directory(self):
        build(self.out)
        build(self.out)
        self.assertEqual({p.name for p in self.out.iterdir()},
                         {"index.html", "report.html", "comparison.html", "pilot.html", "full.html", "check.html", "7", "share", "evidence"})
        for p in self.out.glob("*.html"):
            self.assertEqual(p.read_bytes(), (EXAMPLES / p.name).read_bytes())
            page = p.read_text(encoding="utf-8")
            # Offline pages need no remote resources. Only explicit navigation
            # from the landing page to this project and its share page is allowed.
            repo = "https://github.com/nickfast2025/CommerceGEO"
            allowed = []
            if p.name == "index.html":
                allowed = [repo + "/blob/main/docs/skill.md",
                           share_kit.BASE + "ja.html", share_kit.BASE + "en.html#languages",
                           repo + "/issues/8", repo + "/issues/7",
                           "https://nickfast2025.github.io/CommerceGEO/7/",
                           repo + "/issues/9", repo + "/issues/6", repo]
            self.assertEqual(re.findall(r'<a href="(https?://[^"]+)"', page), allowed)
            self.assertNotRegex(re.sub(r'<a href="https?://[^"]+"', '<a', page),
                                r'(?:src|href)=["\x27](?:https?:)?//')
            if p.name != "index.html":
                self.assertIn('href="index.html"', page)

    def test_landing_page_claims_and_examples_match_evaluated_rows(self):
        build(self.out)

        def payload(name, key):
            text = (self.out / name).read_text(encoding="utf-8")
            return json.loads(text.split(f'id="{key}">')[1].split("</script>")[0])

        page = payload("index.html", "payload")
        report = payload("report.html", "data")["runs"][0]
        self.assertEqual((page["accurate"], page["wrong"], page["questions"]), (19, 9, 26))
        self.assertEqual(page["summary"], report["summary"])
        pilot = payload("pilot.html", "data")
        self.assertEqual(pilot["excluded_questions"], 1)
        self.assertEqual(len(page["pilot"]), 4)
        for mini, run in zip(page["pilot"], pilot["runs"], strict=True):
            self.assertEqual(mini["model"], run["model"])
            self.assertEqual((mini["valid"], mini["planned"]), (run["valid"], 18))
            for version, values in run["summary"].items():
                self.assertEqual(mini["versions"][version], [values["clarified"], values["unclear"]])
        self.assertRegex((self.out / "index.html").read_text(encoding="utf-8"), r'href="full\.html(?:[?#][^"]*)?"')
        summary = json.loads((EXAMPLES / "full.json").read_text(encoding="utf-8"))
        self.assertEqual(page["full"], summary)
        full = payload("full.html", "data")
        for key in ("k", "data_hash", "excluded_questions"):
            self.assertEqual(full[key], summary[key])
        for run, counts in zip(full["runs"], summary["runs"], strict=True):
            self.assertEqual({k: v for k, v in run.items() if k != "rows"}, counts)
        self.assertEqual([(s["original"]["hits"], s["revised"]["hits"],
                           s["original"]["false_hits"], s["revised"]["false_hits"],
                           s["revised"]["fit"], s["revised"]["conflict"], s["revised"]["total"])
                          for s in page["replication"]],
                         [(7, 12, 3, 4, 16, 14, 42), (8, 12, 3, 2, 16, 14, 42)])
        external = page["external"]
        self.assertEqual(external["common_queries"], 1864)
        self.assertEqual(set(external["top_k"]), {"1", "3", "5"})
        self.assertEqual(external["top_k"]["3"]["opposite_transitions"], 19)
        for record in external["top_k"].values():
            for counts in record["judges"].values():
                change = counts["after"] - counts["before"]
                self.assertEqual(change, counts["entered"] - counts["exited"])
                self.assertAlmostEqual(counts["net_pp"], change * 100 / external["common_queries"])
        rows = {r["id"]: r for r in report["rows"] if r["paired"]}
        self.assertEqual({rows[s["id"]]["kind"] for s in page["cases"]},
                         {"fit", "conflict", "unclear"})
        for case in page["cases"]:
            row = rows[case["id"]]
            self.assertEqual(case["query"], row["query"])
            self.assertEqual(case["versions"], row["versions"])

    def test_merchant_demo_checks_the_same_two_cards_after_each_edit(self):
        build(self.out)
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="#merchant"', html)
        self.assertEqual(html.count('id="merchant"'), 1)
        self.assertEqual(re.findall(r'data-card="(\w+)"', html), ["link", "listing"])
        self.assertEqual(re.findall(r'data-evidence="(\w+)"', html), ["fits", "outside"])
        demo = json.loads(html.split('id="payload">')[1].split("</script>")[0])["merchant"]
        original, fixed = demo["original"], demo["fixed"]
        self.assertEqual(original["unknown"], {
            "destination": "RC-30", "price": 269, "people": None,
            "matched": 1, "qualified": 1, "verdict": "block",
        })
        for evidence, people, qualified, verdict in (
            ("unknown", None, 1, "review"), ("fits", [1, 3], 2, "pass"), ("outside", [3, 4], 1, "block")
        ):
            with self.subTest(evidence=evidence):
                self.assertEqual(original[evidence], dict(original["unknown"], people=people, qualified=qualified))
                self.assertEqual(fixed[evidence], dict(original[evidence], destination="RC-12",
                                                       price=208, matched=2, verdict=verdict))

    def test_store_switch_keeps_the_quote_and_checks_destination_price_and_stock(self):
        build(self.out)
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="#offers"', html)
        self.assertEqual(html.count('id="offers"'), 1)
        offers = json.loads(html.split('id="payload">')[1].split("</script>")[0])["offers"]
        self.assertEqual(re.findall(r'data-seller="(\w+)"', html), list(offers))
        self.assertEqual(offers, {
            "A": dict(quoted=208, price=208, stock=True, status="match", verdict="pass"),
            "B": dict(quoted=208, price=229, stock=True, status="price_mismatch", verdict="block"),
            "C": dict(quoted=208, price=208, stock=False, status="sold_out", verdict="block"),
            "unknown": dict(quoted=208, price=208, stock=None, status="unverified", verdict="review"),
        })

    def test_basket_demo_has_ten_pairs_and_a_label_for_every_add_on(self):
        build(self.out)
        html = (self.out / "index.html").read_text(encoding="utf-8")
        rows = json.loads(html.split('id="payload">')[1].split("</script>")[0])["baskets"]
        self.assertEqual([r["after"]["verdict"] for r in rows],
                         ["block"] * 6 + ["pass"] * 3 + ["review"])
        self.assertIn('id="basket"', html)
        self.assertIn('id="basketCase"', html)
        self.assertIn('href="#basket"', html)
        for row in rows:
            self.assertEqual(len(row["name"]), 2)
            self.assertTrue(all(row["name"]))
            self.assertEqual(row["before"]["subtotal_fen"], row["after"]["subtotal_fen"])
            self.assertEqual(row["before"]["list_verdict"], "pass")
            self.assertEqual(row["after"]["list_verdict"], "pass")

    def test_share_cards_are_localized_and_point_to_the_same_issue(self):
        build(self.out)
        folder = self.out / "7"
        url = "https://nickfast2025.github.io/CommerceGEO/7/"
        issue = "https://github.com/nickfast2025/CommerceGEO/issues/7"
        self.assertEqual({p.name for p in folder.iterdir()}, {
            "index.html", "zh.html", "pt.html", "price-en.png", "price-zh.png", "price-pt.png",
        })
        for lang, locale, name in (("en", "en", "index.html"), ("zh", "zh-CN", "zh.html"),
                                   ("pt", "pt-BR", "pt.html")):
            text = (folder / name).read_text(encoding="utf-8")
            canonical = url if lang == "en" else url + name
            image = f"price-{lang}.png"
            self.assertIn(f'<html lang="{locale}">', text)
            self.assertIn(f'property="og:url" content="{canonical}"', text)
            self.assertIn(f'property="og:image" content="{url}{image}"', text)
            self.assertIn(f'value="{canonical}"', text)
            self.assertEqual(text.count(f'href="{issue}"'), 2)
            self.assertEqual(text.count('aria-current="page"'), 1)
            self.assertIn("208", text)
            self.assertIn("229", text)
            self.assertNotIn("<script src=", text)
            png = (folder / image).read_bytes()
            self.assertEqual(png, (ROOT / "site" / image).read_bytes())
            self.assertEqual(png[:8], bytes.fromhex("89504e470d0a1a0a"))
            self.assertEqual([int.from_bytes(png[n:n+4], "big") for n in (16, 20)], [1200, 630])
        extra = folder / "private.txt"
        extra.write_text("unpublished", encoding="utf-8")
        with self.assertRaises(ValueError):
            build(self.out)
        self.assertEqual(extra.read_text(encoding="utf-8"), "unpublished")

    def test_build_rejects_extra_files_without_removing_them(self):
        self.out.mkdir()
        local = self.out / "private.json"
        local.write_text("sample", encoding="utf-8")
        with self.assertRaises(ValueError):
            build(self.out)
        self.assertEqual(list(self.out.iterdir()), [local])
        self.assertEqual(local.read_text(encoding="utf-8"), "sample")

    def test_readme_figures_and_repository_links(self):
        for name in ("architecture.svg", "results.svg"):
            self.assertTrue(ElementTree.parse(ROOT / "docs" / name).getroot().tag.endswith("svg"))
        for directory in (ROOT, ROOT / "docs", EXAMPLES / "offer-evidence"):
            for path in directory.glob("*.md"):
                links = re.findall(r'\]\(([^)]+)\)', path.read_text(encoding="utf-8"))
                for link in links:
                    if link.startswith("https://nickfast2025.github.io/"):
                        url = urlsplit(link)
                        self.assertTrue(url.path.startswith("/CommerceGEO/"), link)
                        page = url.path.removeprefix("/CommerceGEO/") or "index.html"
                        if page == "check.html":
                            self.assertIn(url.query, {"lang=en", "lang=zh", "lang=ja", "lang=pt"})
                            self.assertIn(url.fragment, {"", "quiz", "audit"})
                            self.assertTrue((EXAMPLES / page).is_file())
                            continue
                        if page in ("evidence/stock.html", "evidence/seller.html"):
                            self.assertFalse(url.query)
                            self.assertIn(url.fragment, {"ja", "en", "zh", "pt"})
                            continue
                        if page.startswith("share/"):
                            self.assertIn(page[6:], {share_kit.KIT} | {
                                share_kit.filename(k, vote) for k in share_kit.LANGUAGES for vote in (False, True)
                            })
                            self.assertFalse(url.query)
                            self.assertIn(url.fragment, ("", "languages"))
                            continue
                        if page in ("7/", "7/zh.html", "7/pt.html"):
                            self.assertFalse(url.query or url.fragment)
                            continue
                        self.assertIn(page, {"index.html", "full.html", "comparison.html",
                                             "pilot.html", "report.html"})
                        self.assertIn(url.query, {"lang=en", "lang=zh"})
                        if path.name.endswith(".zh-CN.md"):
                            self.assertEqual(url.query, "lang=zh", link)
                        if url.fragment:
                            text = (EXAMPLES / page).read_text(encoding="utf-8")
                            if page == "index.html":
                                self.assertIn(url.fragment, re.findall(r'<section [^>]*\bid="([^"]+)"', text), link)
                            else:
                                data = json.loads(text.split('id="data">')[1].split("</script>")[0])
                                self.assertIn(url.fragment, {r["id"] for r in data["runs"][0]["rows"]}, link)
                        continue
                    if not link.startswith(("https://", "#")):
                        # A translation directory is also a valid repository link.
                        self.assertTrue((directory / link.split("#")[0]).exists(), link)

    def test_locales_are_embedded_on_every_page(self):
        build(self.out)
        for path in self.out.glob("*.html"):
            page = path.read_text(encoding="utf-8")
            with self.subTest(page=path.name):
                self.assertIn('<html lang="en">',page)
                self.assertLess(page.index('data-lang="en"'), page.index('data-lang="zh"'))
                self.assertIn('data-lang="en"', page)
                self.assertIn('data-lang="zh"', page)
                self.assertIn('langLink(', page)
                self.assertNotRegex(page, r'__(?:LANG_\w+|TRANSLATIONS|REPORT_DATA)__')
                dictionary = json.loads(page.split('id="translations">')[1].split("</script>")[0])
                self.assertTrue(dictionary)
                if path.name == "index.html":
                    data = json.loads(page.split('id="payload">')[1].split("</script>")[0])
                    for case in data["cases"]:
                        self.assertIn(case["query"], dictionary)
                        self.assertIn(case["addition"], dictionary)
                        for item in case["versions"].values():
                            self.assertIn(item["answer"]["reason"], dictionary)
                            self.assertTrue(set(item["issues"]).issubset(dictionary))
