"""Replay every public full-run slot against the standalone audit skill."""

import sys
import unittest
from operator import itemgetter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from commercegeo.benchmark import tasks
from commercegeo.runner import read_run
from commercegeo.scoring import expected, score
from skills.commercegeo.scripts.audit import audit


class SkillReplayTests(unittest.TestCase):
    def test_recorded_answers_match_benchmark(self):
        files = ("openai-full.json", "deepseek-full.json", "qwen25-3b.json")
        runs = [read_run(ROOT / "examples" / name) for name in files]
        metrics = itemgetter("action_ok", "rank", "correct", "claimed")
        scored = invalid = 0
        for job, group, case, _, _ in tasks(runs[0]["data"]):
            answers, reference = [], []
            for run in runs:
                entry = run["responses"][job]
                result = score(entry, group, case, k=3)
                if not result["valid"]:
                    invalid += 1
                    continue
                answers.append({"model": run["meta"]["model"], **entry["answer"]})
                reference.append(metrics(result))

            with self.subTest(job=job):
                wanted, eligible = expected(group, case)
                report = audit({
                    "products": group["products"], "constraints": case["constraints"],
                    "target": group["target"], "needs_clarification": case["kind"] == "unclear",
                    "answers": answers,
                })
                self.assertEqual((report["expected"], report["eligible"]), (wanted, eligible))
                self.assertEqual([metrics(row) for row in report["results"]], reference)
                scored += len(report["results"])
        self.assertEqual((scored, invalid), (531, 9))


if __name__ == "__main__":
    unittest.main()
