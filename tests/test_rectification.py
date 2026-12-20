"""Check the offline Excel handoff, including intentionally incomplete evidence."""

from io import BytesIO
import unittest
from zipfile import ZipFile

from skills.commercegeo.scripts import merchant, workbook


def _sheet(data, index=1):
    with ZipFile(BytesIO(data)) as archive:
        workbook._validate(archive)
        sheet = workbook._xml(archive, f"xl/worksheets/sheet{index}.xml")
        rows = workbook._rows(sheet, [], workbook._formats(archive), "导出")
        return sheet, rows


class RectificationTests(unittest.TestCase):
    def test_cooker_handoff_and_owner_fields(self):
        current = merchant.check(workbook.read_workbook(workbook.template()))
        data = workbook.rectification(current)
        self.assertEqual(data, workbook.rectification(current))
        sheet, rows = _sheet(data)
        self.assertIn("需要修正", rows[0][0])
        self.assertIn("2 项待处理", rows[0][0])
        self.assertEqual(rows[1][-3:], ["负责人", "复测状态", "复测记录"])
        by_sku = {row[1]: row for row in rows[2:]}
        self.assertEqual(by_sku["RC-20"][:4], ["高", "RC-20", "缺少商品参数", "适用人数"])
        self.assertIn("说明书", by_sku["RC-20"][5])
        self.assertIn("RC-30", by_sku["RC-12"][4])
        self.assertIn("269", by_sku["RC-12"][4])
        self.assertEqual(by_sku["RC-12"][6:8], ["", "待处理"])
        self.assertEqual(sheet.find(".//{*}pane").get("state"), "frozen")
        self.assertEqual(sheet.find("{*}autoFilter").get("ref"), "A2:I4")
        self.assertEqual(sheet.find(".//{*}dataValidation").get("sqref"), "H3:H4")
        self.assertIn("复测未通过", sheet.findtext(".//{*}formula1"))

    def test_correct_cards_and_catalog_never_get_invented_tasks(self):
        for answer, status in [("", "仅检查目录"), ("007 208元", "已检查项通过")]:
            result = merchant.check({"products": "007 208元 有货", "answers": answer})
            sheet, rows = _sheet(workbook.rectification(result))
            self.assertEqual(len(rows), 2)
            self.assertIn(status, rows[0][0])
            self.assertIn("暂无整改项", rows[0][0])
            self.assertIsNone(sheet.find("{*}dataValidations"))

    def test_warning_only_keeps_review_and_notes_without_rows(self):
        current = {"products": "S 208元 有货", "requirements": "300元以内，蓝色", "answers": "S 208元"}
        result = merchant.review({"current": current, "baseline": current})
        self.assertFalse(result["report"]["suggestions"])
        self.assertTrue(result["warnings"])
        self.assertFalse(result["comparison"]["rows"])
        data = workbook.rectification(result)
        _, rows = _sheet(data)
        self.assertIn("需要核实", rows[0][0])
        self.assertIn("蓝色", rows[2][4])
        _, changes = _sheet(data, 2)
        self.assertIn("有输入未识别", changes[2][2])

    def test_wrong_action_without_cards_requires_correction(self):
        result = merchant.check({"products": "S 208元 有货",
                                 "answers": '[{"model":"M","action":"no_match","items":[]}]'})
        _, rows = _sheet(workbook.rectification(result))
        self.assertIn("回答方式不符", rows[2])
        self.assertIn("推荐符合要求", rows[2][5])

    def test_comparison_is_literal_text_and_controls_do_not_corrupt_xml(self):
        result = merchant.check({"products": '[{"sku":"=1+2"}]'})
        changes = {"rows": [{"sku": "007", "field": "+买家需求", "before": "-1",
                             "after": '@A1 & <b>\x00\ud800'}], "notes": ["请确认币种"]}
        data = workbook.rectification(result, changes)
        for i in [1, 2]:
            sheet, rows = _sheet(data, i)
            self.assertIsNone(sheet.find(".//{*}f"))
            self.assertTrue(all(cell.get("t") == "inlineStr" for cell in sheet.iterfind(".//{*}c")))
            if i == 1:
                self.assertEqual(rows[2][1], "=1+2")
            else:
                self.assertIn("请确认币种", rows[2])
                self.assertEqual(rows[3], ["007", "+买家需求", "-1", "@A1 & <b>��"])

    def test_rival_and_history_keep_distinct_column_labels(self):
        fields = workbook.read_workbook(workbook.template())
        result = merchant.check(fields)
        rival = merchant.compare.rivals(result, "RC-20", "RC-12")
        result["rivals"] = dict(rival, target="RC-20", rival="RC-12")
        data = workbook.rectification(result, merchant.compare.changes(result, result))
        self.assertEqual(_sheet(data, 2)[1][1][-2:], ["修改前", "修改后"])
        rows = _sheet(data, 3)[1]
        self.assertEqual(rows[1][-2:], ["本款 · RC-20", "竞品 · RC-12"])
        self.assertIn(["两款", "已知条件", "待核实", "符合条件"], rows)
        self.assertTrue(any("说明书" in row[2] for row in rows[2:]))

    def test_oversized_output_is_rejected_instead_of_truncated(self):
        result = merchant.check({"products": "S 208元 有货"})
        for warnings in [["😀" * 16384], ["超限"] * 5001]:
            with self.assertRaisesRegex(ValueError, "导出"):
                workbook.rectification({**result, "warnings": warnings})
