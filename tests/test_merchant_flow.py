"""Exercise the browser's exact transport and check that Excel, CLI and paste agree."""

import http.client
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from zipfile import ZipFile

from skills.commercegeo.scripts import merchant, workbench


class MerchantFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = workbench.ThreadingHTTPServer(("127.0.0.1", 0), workbench.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(3)

    def call(self, path, data=None, status=200, **headers):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            if isinstance(data, dict):
                data = json.dumps(data, ensure_ascii=False).encode()
            conn.request("GET" if data is None else "POST", path, data,
                         {"X-CommerceGEO": "local", **headers})
            reply = conn.getresponse()
            body = reply.read()
            self.assertEqual(reply.status, status, body[:250])
            self.assertEqual(reply.getheader("Cache-Control"), "no-store")
            if reply.getheader("Content-Type") == "application/json":
                return json.loads(body)
            return body
        finally:
            conn.close()

    def test_excel_to_review_to_corrected_recommendation(self):
        xlsx = self.call("/template.xlsx")
        fields = self.call("/import/xlsx", xlsx)
        result = self.call("/check", fields)
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["verdict"], "block")
        self.assertEqual(result["report"]["checks"]["RC-20"]["status"], "unverified")
        self.assertEqual(result["report"]["eligible"], ["RC-12", "RC-30"])
        first = result["report"]["results"][0]["cards"][0]
        self.assertFalse(first["landing"]["matches"])
        self.assertEqual(first["landing"]["price_status"], "match")
        fields["answers"] = "推荐 RC-12，208元，落地 SKU RC-12，落地价 208 元\nRC-20，239元"
        self.assertEqual(self.call("/check", fields)["verdict"], "review")
        fields["answers"] = fields["answers"].splitlines()[0]
        corrected = self.call("/check", fields)
        self.assertEqual(corrected["verdict"], "pass")
        self.assertEqual(corrected["report"]["suggestions"][0]["sku"], "RC-20")
        fields["answers"] = ""
        self.assertEqual(self.call("/check", fields)["verdict"], "catalog")

    def test_switch_store_and_reimport_comparison(self):
        before = self.call("/sample/offers")
        result = self.call("/review", {"current": before})
        self.assertEqual(result["verdict"], "block")
        link = result["report"]["results"][0]["cards"][0]["landing"]
        self.assertTrue(link["matches"])
        self.assertEqual((link["seller"], link["offer_status"]), ("B", "price_mismatch"))
        after = dict(before, answers="推荐 RC-12，价格 208 元，落地 SKU RC-12，落地店铺 A，落地价 208 元")
        baseline = self.call("/import/json", result)
        # Free text is labelled AI. Do not attribute its answer to Demo.
        first = self.call("/review", {"current": after, "baseline": baseline})
        self.assertEqual(first["comparison"]["rows"], [])
        self.assertEqual(first["verdict"], "pass")
        answers = json.loads(before["answers"])
        answers[0]["items"][0].update(landing_seller="A", landing_price=208)
        after["answers"] = json.dumps(answers)
        review = self.call("/review", {"current": after, "baseline": baseline})
        self.assertEqual(review["verdict"], "pass")
        self.assertEqual(review["payload"]["offers"], result["payload"]["offers"])
        self.assertIn(("B", "A"), [(r["before"], r["after"]) for r in review["comparison"]["rows"]])

    def test_edited_json_and_report_round_trip(self):
        for name in ("earbuds", "variants", "laptop"):
            fields = self.call("/sample/" + name)
            report = self.call("/check", fields)
            again = self.call("/check", self.call("/import/json", report))
            self.assertEqual(again, report)
            self.assertEqual(report["report"], merchant.audit.audit(report["payload"]))
        sample = {"products": "A 208元 有货 1-2人", "answers": "A 208元",
                  "requirements": "300元以内，必须不粘锅"}
        result = self.call("/check", sample)
        self.assertTrue(result["warnings"])
        self.assertEqual(result["verdict"], "review")
        self.assertEqual(result["report"]["results"][0]["verdict"], "review")
        self.call("/import/json", result, 400)

    def test_retest_and_worklist_export_from_editor(self):
        original = self.call("/import/xlsx", self.call("/template.xlsx"))
        fixed = dict(original,
                     products=original["products"].rstrip() + "\t1\t3",
                     answers=original["answers"].replace("RC-30", "RC-12").replace("269", "208"))
        data = {"current": fixed, "baseline": original, "pair": ["RC-20", "RC-12"]}
        result = self.call("/review", data)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["rivals"]["target"], "RC-20")
        self.assertEqual(result["rivals"]["rival"], "RC-12")
        self.assertIn(("269", "208"), [(r["before"], r["after"]) for r in result["comparison"]["rows"]])
        with ZipFile(io.BytesIO(self.call("/rectification.xlsx", data))) as archive:
            manifest = archive.read("xl/workbook.xml").decode()
            for title in ("整改清单", "前后对比", "竞品对比"):
                self.assertIn(title, manifest)
        self.call("/review", {**data, "pair": ["RC-20", "RC-20"]}, 400)
        self.call("/rectification.xlsx", {**data, "pair": [None, "RC-12"]}, 400)
        self.call("/rectification.xlsx", {**data, "report": {"verdict": "pass"}}, 400)
        self.call("/review", data, 403, **{"X-CommerceGEO": ""})

    def test_reimport_cannot_hide_a_difference_in_observed_currency(self):
        old = self.call("/review", {"current": {"products": "A 208元 有货"}})
        self.assertEqual(old["currency"], "CNY")
        saved = self.call("/import/json", old)
        data = {"current": {"products": "A 208USD 有货"}, "baseline": saved}
        result = self.call("/review", data)
        self.assertEqual(result["currency"], "USD")
        self.assertEqual(result["comparison"]["rows"], [])
        self.assertIn("币种", result["comparison"]["notes"][0])
        self.call("/review", {"current": dict(saved, answers="推荐 A 208USD")}, 400)

    def test_local_only_and_malformed_input(self):
        self.assertIn("CommerceGEO".encode(), self.call("/"))
        for file in ("/style.css", "/app.js", "/mark.svg"):
            self.assertTrue(self.call(file))
        self.call("/", status=403, Host="invalid.invalid")
        self.call("/check", {}, 403, Origin="https://other.invalid")
        self.call("/check", {}, 403, **{"X-CommerceGEO": ""})
        self.call("/import/xlsx", b"incorrect file", 400)
        self.call("/import/json", b'{"products":[],"constraints":{}}', 400)
        self.call("/check", {"products": 1234}, 400)
        self.call("/check", {"products": "A 有货\nA 有货"}, 400)
        self.call("/check", {"products": "A 有货", "requirements": "300元以内",
                             "answers": "推荐 A 200USD"}, 400)
        self.call("/import/csv", b"\xff\xfa", 400)

    def test_cli_partial_input_requires_review(self):
        with tempfile.TemporaryDirectory() as temp:
            products = Path(temp) / "data.csv"
            products.write_text("SKU,price,stock\nA,300,true", encoding="utf-8")
            answers = Path(temp) / "answer.txt"
            answers.write_text("推荐 A 300元", encoding="utf-8")
            cmd = [sys.executable, "-B", "-X", "utf8", merchant.__file__, products,
                   "--answers", answers, "--fail-on-issue", "--requirements"]
            for phrase, expected in [("300元以内，蓝色", 1), ("300元以内", 0), ("299元以内", 1)]:
                proc = subprocess.run([*cmd, phrase], capture_output=True, encoding="utf-8",
                                      env={**os.environ, "PYTHONIOENCODING": "gbk"})
                self.assertEqual(proc.returncode, expected, proc.stderr)
                if "蓝色" in phrase:
                    self.assertIn("人工复核", proc.stdout)
                    self.assertNotIn("需要复核  否", proc.stdout)


if __name__ == "__main__":
    unittest.main()
