"""Language navigation, social previews and offline exports must agree."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
import json
import re

from scripts import share_kit as kit
from scripts.build_site import ROOT, build


class ShareKitTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = kit.build_kit()
        cls.copy = json.loads((kit.ROOT / "strings.json").read_text(encoding="utf-8"))

    def test_each_language_has_both_cases_and_an_entry_in_each_readme(self):
        self.assertEqual(len(set(kit.LANGUAGES)), 20)
        for name in ("README.md", "README.zh-CN.md"):
            readme = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn(kit.BASE + kit.KIT, readme)
            for code in kit.LANGUAGES:
                self.assertIn(kit.BASE + code + ".html", readme)
                self.assertIn(kit.BASE + "vote-" + code + ".html", readme)
                self.assertIn(self.copy[code]["about"], readme)
        for code, labels in self.copy.items():
            for vote in (True, False):
                with self.subTest(code=code, vote=vote):
                    filename = kit.filename(code, vote)
                    stem = ("vote-" if vote else "offer-") + code
                    page = self.pages[filename].decode()
                    url = kit.BASE + filename
                    self.assertIn(f'lang="{labels["lang"]}"', page)
                    self.assertIn('dir="rtl"' if code == "ar" else 'dir="ltr"', page.splitlines()[1])
                    self.assertIn(f'property="og:url" content="{url}"', page)
                    self.assertIn(f'property="og:image" content="{kit.BASE}{stem}.png"', page)
                    self.assertIn(f'href="{kit.ISSUES}{8 if vote else 7}"', page)
                    self.assertIn(f'href="{kit.filename(code, not vote)}"', page)
                    self.assertIn(f'href="{filename}" dir="auto" aria-current="page"', page)
                    self.assertEqual(page.count('rel="alternate"'), 20)
                    for tag in kit.LANGUAGES:
                        self.assertIn(f'href="{kit.filename(tag, vote)}"', page)
                    self.assertNotIn("<script src=", page)
                    for link in re.findall(r'(?:href|src)="([^"]+)"', page):
                        if not link.startswith(("https://", "#")):
                            self.assertIn(link, self.pages)
                    text = self.pages[stem + ".txt"].decode()
                    self.assertTrue(text.endswith(url + "\n"))
                    self.assertIn(labels["pollPost" if vote else "offerPost"], text)
                    self.assertEqual(labels["deadline"] in text, vote)
                    if vote:
                        self.assertIn("👍", text)
                        self.assertIn("👀", text)
                        self.assertIn(kit.CLOSES, page)
                    png = self.pages[stem + ".png"]
                    self.assertEqual(png[:8], bytes.fromhex("89504e470d0a1a0a"))
                    self.assertEqual([int.from_bytes(png[n:n+4], "big") for n in (16, 20)], [1200, 630])

    def test_zip_only_contains_the_published_files(self):
        with ZipFile(BytesIO(self.pages[kit.KIT])) as archive:
            self.assertEqual(len(archive.namelist()), 121)
            self.assertEqual(set(archive.namelist()), set(self.pages) - {kit.KIT})
            for name in archive.namelist():
                self.assertEqual(archive.read(name), self.pages[name])

    def test_unexpected_files_are_not_deployed(self):
        with TemporaryDirectory() as d:
            folder = Path(d) / "share"
            folder.mkdir()
            private = folder / "draft.txt"
            private.write_text("draft", encoding="utf-8")
            with self.assertRaises(ValueError):
                build(Path(d))
            self.assertEqual(list(folder.iterdir()), [private])
