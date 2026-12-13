import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.external_rankings import JUDGES, analyze, position


def order(rank, target=2):
    items = [n for n in range(1, 11) if n != target]
    items.insert(rank - 1, target)
    return str({"ranking": items})


def row(qid, before, after, rewrite="private fixture text", target=2):
    return (qid, target - 1, rewrite, order(before, target), order(after, target))


class ExternalRankingsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, judge, rows):
        path = self.root / judge / "test_results.csv"
        path.parent.mkdir(exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("query_id", "rand_idx", "optimized_product",
                             "initial_ranking", "optimized_ranking"))
            writer.writerows(rows)
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def test_exact_matches_original_slots_and_opposite_crossings(self):
        one, two = JUDGES
        left = [row("enter", 4, 1), row("exit", 3, 5), row("oppose", 5, 2),
                row("stay", 8, 6), row("space", 2, 1, "v "), row("target", 5, 2)]
        right = [row("enter", 4, 3), row("exit", 1, 4), row("oppose", 2, 4),
                 row("stay", 9, 6), row("space", 2, 1, "v"), row("target", 5, 2, target=3)]
        fingerprint = self.write(one, left + [row("left_only", 1, 2), row("empty", 1, 2, "  ")])
        self.write(two, reversed(right))
        report = analyze(self.root)
        self.assertEqual(report["inputs"][one], {"rows": 8, "valid_rows": 7, "sha256": fingerprint})
        self.assertEqual(report["common_queries"], 4)
        self.assertEqual(report["target_or_rewrite_mismatches"], 2)
        self.assertEqual(set(report["top_k"]), {"1", "3", "5"})
        top3 = report["top_k"]["3"]
        self.assertEqual(top3["judges"][one], {
            "before": 1, "after": 2, "entered": 2, "exited": 1, "net_pp": 25,
        })
        self.assertEqual(top3["judges"][two], {
            "before": 2, "after": 1, "entered": 1, "exited": 2, "net_pp": -25,
        })
        self.assertEqual((top3["both_entered"], top3["both_exited"], top3["opposite_transitions"]),
                         (1, 1, 1))
        for private in ("private fixture text", "left_only", str(self.root)):
            self.assertNotIn(private, json.dumps(report))

    def test_invalid_rankings_and_absence_of_comparable_queries(self):
        for cell in ("", "[]", "{}", str({"ranking": [1, 2]}),
                     str({"ranking": [True, *range(2, 11)]}), str({"ranking": [2, *range(2, 11)]})):
            self.assertIsNone(position(cell, 2))
        one, two = JUDGES
        first = row("one", 1, 3)
        self.write(one, [first])
        self.write(two, [(*first[:4], ""), row("other", 1, 3)])
        with self.assertRaisesRegex(ValueError, "No valid paired"):
            analyze(self.root)
        self.write(two, [first, first])
        with self.assertRaisesRegex(ValueError, "query_id"):
            analyze(self.root)
