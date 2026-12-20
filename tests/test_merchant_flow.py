"""Exercise the browser's exact transport and check that Excel, CLI and paste agree."""

import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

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
