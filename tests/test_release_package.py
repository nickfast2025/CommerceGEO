"""Exercise local release packaging without a checkout, staging or network access."""

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import package_release as release, package_skill


class ReleasePackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name).resolve() / "dist"
        self.files = {
            "commercegeo/__init__.py": b'__version__ = "0.3.0"\n',
            "LICENSE": b"MIT License", "NOTICE.md": b"Scope",
            "examples/l01-review.html": b"source only",
            **{f"examples/{k}": k.encode() for k in release.PAGES},
            **{f"skills/commercegeo/{k}": k.encode() for k in package_skill.FILES},
        }

    def build(self, out=None, mode="100644"):
        # Supply only the committed tree and its blobs. Local files must never enter a ZIP.
        tree, blobs = bytearray(), bytearray()
        for i, (name, data) in enumerate(self.files.items()):
            oid = f"{i:040x}"
            tree.extend(f"{mode} blob {oid}\t{name}\0".encode())
            blobs.extend(f"{oid} blob {len(data)}\n".encode() + data + b"\n")
        with patch.object(release.subprocess, "check_output", side_effect=[b"abc\n", bytes(tree), bytes(blobs)]):
            return release.build(out or self.out)

    def test_three_public_archives_match_committed_bytes_and_sorted_checksums(self):
        self.assertEqual(self.build(), ("v0.3.0", "abc"))
        source = "CommerceGEO-v0.3.0.zip"
        demo = "CommerceGEO-demo-en-zh-v0.3.0.zip"
        skill = "commercegeo-skill-v0.3.0.zip"
        self.assertEqual({p.name for p in self.out.iterdir()}, {source, demo, skill, "SHA256SUMS.txt"})
        with ZipFile(self.out / source) as archive:
            self.assertEqual({k: archive.read(k) for k in archive.namelist()},
                             {"CommerceGEO/" + k: v for k, v in self.files.items()})
        with ZipFile(self.out / demo) as archive:
            self.assertCountEqual(archive.namelist(), ["index.html", "full.html", "report.html",
                                                      "comparison.html", "pilot.html", "check.html",
                                                      "LICENSE", "NOTICE.md"])
            for name in archive.namelist():
                self.assertEqual(archive.read(name), self.files["examples/" + name if name.endswith(".html") else name])
        with ZipFile(self.out / skill) as archive:
            self.assertCountEqual(archive.namelist(), ["commercegeo/" + k for k in package_skill.FILES])
            self.assertEqual(archive.read("commercegeo/scripts/history.py"), b"scripts/history.py")
        sums = "".join(f"{hashlib.sha256((self.out / k).read_bytes()).hexdigest()}  {k}\n"
                       for k in sorted([source, demo, skill]))
        self.assertEqual((self.out / "SHA256SUMS.txt").read_bytes(), sums.encode("ascii"))

    def test_idempotent_rebuild_and_no_overwrite(self):
        self.build()
        self.build()
        other = self.out.parent / "other"
        self.build(other)
        for path in self.out.iterdir():
            self.assertEqual(path.read_bytes(), (other / path.name).read_bytes())
        self.files["examples/index.html"] = b"changed"
        with self.assertRaises(FileExistsError):
            self.build()
        for path in self.out.iterdir():
            self.assertEqual(path.read_bytes(), (other / path.name).read_bytes())

    def test_unsafe_tree_or_private_data_never_produces_output(self):
        for name, data in (("runs/local.txt", b""), (".env.local", b""), ("examples/private.db", b""),
                           ("orders.xlsx", b""), ("local.cmd", b""), ("private.sqlite-wal", b""),
                           ("../escape", b""), ("docs/note.md", b"sk-" + b"x" * 32)):
            with self.subTest(name=name), patch.dict(self.files, {name: data}), self.assertRaises(ValueError):
                self.build()
        with self.assertRaises(ValueError):
            self.build(mode="120000")
        self.assertFalse(self.out.exists())

    def test_unrelated_output_is_left_alone(self):
        self.out.mkdir()
        keep = self.out / "unrelated.txt"
        keep.write_bytes(b"local")
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual(list(self.out.iterdir()), [keep])
        self.assertEqual(keep.read_bytes(), b"local")


if __name__ == "__main__":
    unittest.main()
