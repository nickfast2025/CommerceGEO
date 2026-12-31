"""Verify the distributable ZIP and run its laptop example outside the repo."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from scripts.package_skill import package


ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "LICENSE", "NOTICE.md", "assets/rice.json", "scripts/ricebench.py",
    "SKILL.md", "agents/openai.yaml", "scripts/audit.py", "scripts/compare.py",
    "references/input.md", "assets/laptop.json", "assets/earbuds.json", "assets/variants.json",
    "assets/offers.json",
    "scripts/intake.py", "scripts/workbook.py", "scripts/merchant.py", "scripts/workbench.py", "scripts/history.py",
    "web/index.html", "web/style.css", "web/app.js", "web/mark.svg", "Start-CommerceGEO.cmd",
}


class SkillPackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.skill = self.base / "fixture"
        self.out = self.base / "runs" / "skill.zip"
        for name in FILES:
            path = self.skill / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())

    def test_only_allowlisted_files_and_reproducible_after_extraction(self):
        (self.skill / "assets/private.json").write_bytes(b"private")
        (self.skill / "scripts/local.py").write_bytes(b"extra")
        digest = package(self.skill, self.out)
        self.assertEqual(digest, hashlib.sha256(self.out.read_bytes()).hexdigest())
        self.assertEqual(digest, package(self.skill, self.out))
        with ZipFile(self.out) as archive:
            self.assertCountEqual(archive.namelist(), [f"commercegeo/{name}" for name in FILES])
            for name in FILES:
                self.assertEqual(archive.read(f"commercegeo/{name}"), name.encode())
            archive.extractall(self.base)
        extracted = self.base / "commercegeo"
        os.utime(extracted / "SKILL.md", (1000000000, 1000000000))
        second = self.base / "second.zip"
        package(extracted, second)
        self.assertEqual(self.out.read_bytes(), second.read_bytes())

    def test_chat_and_desktop_import_same_workbook(self):
        case = self.base / "order.xlsx"
        outputs = []
        for chat in (False, True):
            dest = self.base / ("chat" if chat else "desktop")
            out = dest / "package.zip"
            package(ROOT / "skills/commercegeo", out, agensi=chat)
            with ZipFile(out) as archive:
                self.assertIsNone(archive.testzip())
                if chat:
                    self.assertIn("SKILL.md", archive.namelist())
                    self.assertFalse(any(x.startswith("web/") or x.endswith((".cmd", "workbench.py"))
                                         for x in archive.namelist()))
                archive.extractall(dest)
            script = (dest if chat else dest / "commercegeo") / "scripts/merchant.py"
            args = [sys.executable, "-B", "-S", "-X", "utf8", script]
            if not chat:
                subprocess.check_call([*args, "--template", case], cwd=dest)
            outputs.append(json.loads(subprocess.check_output(
                [*args, case, "--format", "json"], cwd=dest, encoding="utf-8")))
            actions = dest / "actions.xlsx"
            compare_args = [*args, case, "--before", case, "--compare-skus", "RC-20", "RC-12",
                            "--worklist", actions, "--format", "json"]
            result = json.loads(subprocess.check_output(compare_args, cwd=dest, encoding="utf-8"))
            self.assertTrue(result["comparison"]["notes"])
            self.assertEqual(result["rivals"]["target"], "RC-20")
            with ZipFile(actions) as workbook:
                self.assertIn("xl/worksheets/sheet3.xml", workbook.namelist())
            saved = actions.read_bytes()
            self.assertEqual(subprocess.run(compare_args, cwd=dest, capture_output=True).returncode, 2)
            self.assertEqual(actions.read_bytes(), saved)
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[0]["verdict"], "block")
        self.assertEqual(outputs[0]["warnings"], [])
        self.assertEqual({s["kind"] for s in outputs[0]["report"]["suggestions"]},
                         {"wrong_landing", "missing_required"})

    def test_missing_file_does_not_create_archive(self):
        (self.skill / "assets/earbuds.json").unlink()
        with self.assertRaisesRegex(ValueError, "earbuds.json"):
            package(self.skill, self.out)
        self.assertFalse(self.out.exists())

    def test_unsafe_destination_and_overwrite(self):
        for path in (self.out.with_suffix(".txt"), self.base / "runs/../outside.zip"):
            with self.assertRaises(ValueError):
                package(self.skill, path)
        self.out.parent.mkdir()
        self.out.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            package(self.skill, self.out)
        self.assertEqual(self.out.read_bytes(), b"keep")

    def test_linked_directory_is_refused(self):
        linked = self.skill / "assets"
        target = linked.rename(self.base / "outside")
        if os.name == "nt":
            # Directory junctions work without Windows symlink privileges.
            import _winapi
            _winapi.CreateJunction(str(target), str(linked))
        else:
            linked.symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            package(self.skill, self.out)
        with self.assertRaisesRegex(ValueError, "other.zip"):
            package(self.skill, linked / "other.zip")

    def test_extracted_cli_matches_source(self):
        def run(*args):
            return subprocess.check_output(
                [sys.executable, "-B", "-X", "utf8", *args], cwd=self.base, encoding="utf-8"
            )

        def laptop(skill):
            return json.loads(run(skill / "scripts/audit.py", skill / "assets/laptop.json",
                                  "--format", "json"))

        output = run(ROOT / "scripts/package_skill.py", "--out", self.out)
        self.assertIn(hashlib.sha256(self.out.read_bytes()).hexdigest(), output)
        with ZipFile(self.out) as archive:
            archive.extractall(self.base)
        result = laptop(self.base / "commercegeo")
        self.assertEqual(result["eligible"], ["L07-D"])
        self.assertEqual(result, laptop(ROOT / "skills/commercegeo"))
        skill = self.base / "commercegeo"
        sample = json.loads(run(skill / "scripts/audit.py", skill / "assets/variants.json",
                                "--format", "json"))
        self.assertEqual(sample["expected"], "no_match")
        self.assertEqual([r["needs_review"] for r in sample["results"]], [True, False])


if __name__ == "__main__":
    unittest.main()
