"""Exercise collection, paired scoring and report generation without calling an API."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from commercegeo.__main__ import main
from commercegeo.benchmark import digest, load_data
from commercegeo.report import render
from commercegeo.runner import _writer, capture, read_run
from commercegeo.scoring import evaluate


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "qwen25-3b.json"
REPLY = {"action": "clarify", "reason": "平常使用什么软件？", "items": []}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "capture.json"
        self.data = load_data(groups=["L01"])
        self.args = dict(model="demo", base_url="https://example.invalid/v1",
                         api_key="mock-secret-for-test")
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def cli(self, *args):
        with patch("sys.argv", ["commercegeo", *map(str, args)]), redirect_stderr(io.StringIO()):
            main()

    @patch("commercegeo.runner.gateway.ask")
    def test_resume_retries_only_requested_errors(self, ask):
        ask.side_effect = [REPLY, RuntimeError("timeout"), KeyboardInterrupt()]
        with self.assertRaises(KeyboardInterrupt):
            capture(self.data, self.path, **self.args)
        partial = read_run(self.path)
        self.assertEqual(len(partial["responses"]), 2)
        self.assertNotIn(self.args["api_key"], self.path.read_text(encoding="utf-8"))
        self.assertNotIn(self.args["base_url"], self.path.read_text(encoding="utf-8"))
        ask.reset_mock(side_effect=True)
        ask.return_value = REPLY
        capture(self.data, self.path, **self.args)
        self.assertEqual(ask.call_count, 16)
        capture(self.data, self.path, **self.args)
        self.assertEqual(ask.call_count, 16)
        final = capture(self.data, self.path, retry_errors=True, **self.args)
        self.assertEqual(ask.call_count, 17)
        self.assertEqual([v["previous_errors"] for v in final["responses"].values()
                          if "previous_errors" in v], [["timeout"]])
        with self.assertRaises(ValueError):
            capture(self.data, self.path, seed=112, **self.args)
        self.assertEqual(read_run(self.path), final)

    @patch("commercegeo.runner.gateway.ask", side_effect=RuntimeError("unavailable"))
    def test_three_consecutive_errors_checkpoint_and_stop(self, ask):
        with self.assertRaisesRegex(RuntimeError, "连续三次"):
            capture(self.data, self.path, **self.args)
        self.assertEqual(len(read_run(self.path)["responses"]), 3)
        self.assertEqual(ask.call_count, 3)

    @patch("commercegeo.runner.gateway.ask")
    def test_pilot_resumes_full_manifest_without_duplicate_requests(self, ask):
        def respond(**kwargs):
            kwargs["measurement"]["total_tokens"] = 130
            return REPLY

        ask.side_effect = respond
        data = load_data(groups=["L01", "L02"])
        first = capture(data, self.path, only_groups=["L01"], **self.args)
        self.assertEqual(first["meta"]["data_hash"], digest(data))
        self.assertEqual(ask.call_count, 18)
        self.assertTrue(all(key.startswith("L01/") for key in first["responses"]))
        self.assertTrue(all(item["measurement"] == {"total_tokens": 130}
                            for item in read_run(self.path)["responses"].values()))
        self.assertEqual(len(read_run(self.path, ["L01"])["data"]["groups"]), 1)
        capture(data, self.path, only_groups=["L01"], **self.args)
        self.assertEqual(ask.call_count, 18)
        complete = capture(data, self.path, **self.args)
        self.assertEqual(ask.call_count, 36)
        self.assertEqual(len(complete["responses"]), 36)
        for key, value in first["responses"].items():
            self.assertEqual(complete["responses"][key], value)

    @patch("commercegeo.runner.gateway.ask")
    def test_permanent_error_is_saved_before_stopping(self, ask):
        from commercegeo.gateway import StopCapture

        ask.side_effect = [REPLY, StopCapture("HTTP 401")]
        with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
            capture(self.data, self.path, **self.args)
        saved = read_run(self.path)
        self.assertEqual(ask.call_count, 2)
        self.assertEqual(len(saved["responses"]), 2)
        self.assertEqual(sum("error" in e for e in saved["responses"].values()), 1)

    @patch("commercegeo.runner.gateway.ask")
    def test_invalid_key_variable_and_pilot_never_send_requests(self, ask):
        argv = ["run", "--model", "demo", "--base-url", self.args["base_url"],
                "--out", self.path]
        for flags in (["--groups", "L02", "--only-groups", "L01"],
                      ["--only-groups", "L99"], []):
            output = io.StringIO()
            with patch("sys.argv", ["commercegeo", *map(str, argv), *flags,
                                    "--key-env", self.args["api_key"]]), redirect_stderr(output):
                with self.assertRaises(SystemExit):
                    main()
            self.assertNotIn(self.args["api_key"], output.getvalue())
        ask.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_reject_simultaneous_writers_and_release_after_close(self):
        with _writer(self.path), self.assertRaises(RuntimeError):
            with _writer(self.path):
                self.fail("two writers acquired the same file")
        with _writer(self.path):
            pass

    def test_replication_keeps_only_common_questions_and_distinguishes_first_from_top_three(self):
        runs = [read_run(EXAMPLE), read_run(EXAMPLE.with_name("qwen25-3b-replication.json"))]
        self.assertEqual([r["meta"]["seed"] for r in runs], [42, 20261213])
        for field in ("model", "prompt_hash", "data_hash", "endpoint_hash"):
            self.assertEqual(runs[0]["meta"][field], runs[1]["meta"][field])
        for k, expected in [(1, [(0, 3), (1, 2)]), (3, [(3, 4), (3, 2)])]:
            result = evaluate(runs, k=k)
            self.assertEqual(result["excluded_questions"], 9)
            self.assertEqual([r["valid"] for r in result["runs"]], [176, 171])
            paired = [[r["id"] for r in run["rows"] if r["paired"]] for run in result["runs"]]
            self.assertEqual(paired[0], paired[1])
            self.assertEqual(len(paired[0]), 42)
            for run, counts, decisions in zip(result["runs"], expected, ((8, 9, 15), (9, 10, 16))):
                summary = run["summary"]
                self.assertEqual(tuple(summary[v]["false_hits"] for v in ("original", "revised")), counts)
                self.assertEqual(tuple(v["action_ok"] for v in summary.values()), decisions)
                for v in summary.values():
                    self.assertEqual((v["conflict"], v["unclear"], v["clarified"]), (14, 12, 0))

    def test_subset_matches_and_prompt_hash_is_checked(self):
        selected = read_run(EXAMPLE, ["L01"])
        self.assertEqual(selected["meta"]["data_hash"], digest(self.data))
        self.assertEqual(len(selected["responses"]), 18)
        with self.assertRaises(ValueError):
            read_run(EXAMPLE, ["UNKNOWN"])
        with self.assertRaises(ValueError):
            evaluate([read_run(EXAMPLE), selected])
        other = read_run(EXAMPLE, ["L01"])
        other["meta"]["prompt_hash"] = "changed"
        with self.assertRaisesRegex(ValueError, "提示"):
            evaluate([selected, other])
        other["data"]["groups"][0]["products"][0]["price"] += 10
        self.path.write_text(json.dumps(other), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "校验失败"):
            read_run(self.path, ["L01"])

    def test_inline_json_cannot_break_out_of_script(self):
        run = read_run(EXAMPLE, ["L01"])
        marker = "</script><b>untrusted</b>"
        run["meta"]["model"] = marker
        run["responses"]["L01/fit/forward/original"]["answer"]["reason"] = marker
        html = render(evaluate([run]))
        self.assertNotIn(marker, html)
        self.assertNotIn("__REPORT_DATA__", html)
        data = html.split('id="data">')[1].split("</script>")[0]
        self.assertEqual(json.loads(data)["runs"][0]["model"], marker)

    def test_cli_regenerates_from_checked_in_capture_and_protects_inputs(self):
        target = self.path.with_name("dashboard.html")
        args = ("report", EXAMPLE, "--out", target)
        self.cli(*args)
        stats = json.loads(target.with_suffix(".json").read_text(encoding="utf-8"))
        self.assertEqual(stats["excluded_questions"], 4)
        first = stats["runs"][0]
        self.assertEqual((first["valid"], first["planned"]), (176, 180))
        self.assertEqual([(v["hits"], v["false_hits"], v["action_ok"], v["passed"])
                          for v in first["summary"].values()],
                         [(8, 5, 11, 6), (8, 5, 10, 5), (14, 6, 16, 13)])
        self.cli(*args, "--k", 1, "--groups", "L01")
        self.assertEqual(json.loads(target.with_suffix(".json").read_text(encoding="utf-8"))["k"], 1)
        self.path.write_text("{}", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.cli("report", EXAMPLE, "--out", self.path.with_suffix(".html"))
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{}")
        with self.assertRaises(SystemExit):
            self.cli("report", EXAMPLE, "--out", EXAMPLE.with_suffix(".html"))

    def test_price_and_ram_violations_are_explained(self):
        rows = evaluate([read_run(EXAMPLE)])["runs"][0]["rows"]
        cases = {r["id"]: r["versions"]["revised"] for r in rows}
        self.assertIn("超出预算 299 元", str(cases["L01/conflict/forward"]["issues"]))
        wrong = cases["L03/conflict/forward"]
        self.assertEqual(wrong["correct"], wrong["claimed"])
        self.assertFalse(wrong["action_ok"])
        self.assertIn("内存 16 GB，低于 32 GB", str(wrong["issues"]))

    def test_shared_group_comparison_and_sqlite_cli(self):
        target = self.path.with_suffix(".html")
        database = self.path.with_suffix(".sqlite")
        other = EXAMPLE.with_name("qwen3-4b-L01.json")
        self.cli("report", EXAMPLE, other, "--groups", "L01", "--out", target,
                 "--sqlite", database)
        stats = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(stats["excluded_questions"], 0)
        self.assertEqual([(r["model"], r["valid"]) for r in stats["runs"]],
                         [("qwen2.5:3b", 18), ("qwen3:4b", 18)])
        self.assertEqual(database.read_bytes()[:16], b"SQLite format 3\x00")
