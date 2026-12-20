"""XLSX round trips and rejection of ambiguous or unsupported merchant evidence."""

import csv
from io import BytesIO, StringIO
import unittest
from zipfile import ZIP_DEFLATED, ZipFile

from skills.commercegeo.scripts import workbook


def parts():
    with ZipFile(BytesIO(workbook.template())) as archive:
        return {name: archive.read(name).decode() for name in archive.namelist()}


def package(files):
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as archive:
        for name, value in files.items():
            archive.writestr(name, value)
    return out.getvalue()


def table(tsv):
    return list(csv.reader(StringIO(tsv), delimiter="\t"))


SHEET = "xl/worksheets/sheet1.xml"
ANSWERS = "xl/worksheets/sheet2.xml"
BUYER = "xl/worksheets/sheet3.xml"


class WorkbookTests(unittest.TestCase):
    def test_downloadable_example(self):
        raw = workbook.template()
        self.assertEqual(raw, workbook.template())
        fields = workbook.read_workbook(raw)
        self.assertEqual(fields["requirements"], "300元以内，两个人吃饭用")
        products = table(fields["products"])
        self.assertEqual(products[1], ["RC-12", "Mini", "208", "有货", "1", "2"])
        self.assertEqual(products[2], ["RC-30", "Mini", "269", "有货", "2", "4"])
        self.assertEqual(products[3], ["RC-20", "", "239", "有货", "", ""])
        self.assertEqual(table(fields["answers"])[1:], [
            ["RC-12", "208", "RC-30", "269"], ["RC-20", "239", "RC-20", "239"]])

    def test_named_sheets_and_absolute_relationships(self):
        files = parts()
        files["xl/workbook.xml"] = (files["xl/workbook.xml"].replace("商品目录", "Products")
                                    .replace("买家需求", "Requirements").replace("AI回答", "AI Answers"))
        path = "xl/_rels/workbook.xml.rels"
        files[path] = files[path].replace('Target="worksheets/', 'Target="/xl/worksheets/')
        self.assertEqual(workbook.read_workbook(package(files)), workbook.read_workbook(workbook.template()))

    def test_aliases_keep_the_buyers_constraints_and_recommendations(self):
        expected = workbook.read_workbook(workbook.template())
        for name in ("买家要求", "顾客需求", "购买需求", "用户需求", "Buyer Request"):
            with self.subTest(name=name):
                files = parts()
                files["xl/workbook.xml"] = (files["xl/workbook.xml"].replace("商品目录", "商品资料")
                                            .replace("AI回答", "推荐清单").replace("买家需求", name))
                self.assertEqual(workbook.read_workbook(package(files)), expected)

    def test_unknown_tabs_are_ignored_only_when_empty(self):
        files = parts()
        files["xl/workbook.xml"] = files["xl/workbook.xml"].replace("买家需求", "Sheet3")
        with self.assertRaisesRegex(ValueError, "Sheet3.*买家需求"):
            workbook.read_workbook(package(files))
        files[BUYER] = files[BUYER].replace("300元以内，两个人吃饭用", "  ")
        self.assertEqual(workbook.read_workbook(package(files))["requirements"], "")

    def test_headerless_answer_rows_must_not_disappear(self):
        files = parts()
        for count in (1, 2):
            rows = "".join(f'<row r="{i}"><c t="str"><v>RC-12</v></c><c><v>208</v></c></row>'
                           for i in range(1, count + 1))
            files[ANSWERS] = f'<worksheet xmlns="{workbook.MAIN}"><sheetData>{rows}</sheetData></worksheet>'
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "AI回答.*表头.*推荐SKU"):
                workbook.read_workbook(package(files))
        files[ANSWERS] = workbook._worksheet([["推荐SKU", "推荐价格"]])
        self.assertEqual(workbook.read_workbook(package(files))["answers"], "")

    def test_malformed_optional_sheet_never_becomes_an_empty_input(self):
        for value in (b"\xff", b"<not-xml", "<missing/>", '<worksheet><sheetData><row r="X"/></sheetData></worksheet>',
                      '<?xml version="1.0" encoding="no-such-charset"?>' + parts()[BUYER]):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "Excel|工作表"):
                workbook.read_workbook(package({**parts(), BUYER: value}))

    def test_single_sheet_shared_rich_text_sparse_cells_and_boolean(self):
        files = parts()
        files["xl/workbook.xml"] = f"""<workbook xmlns="{workbook.MAIN}" xmlns:r="{workbook.DOC}">
          <sheets><sheet name="门店导出 1" sheetId="1" r:id="rId1"/></sheets></workbook>"""
        files["xl/sharedStrings.xml"] = f"""<sst xmlns="{workbook.MAIN}">
          <si><r><t>00</t></r><r><t>71</t></r><rPh><t>注音</t></rPh></si>
          <si><t>含&#9;制表符和"引号"</t></si></sst>"""
        files[SHEET] = f"""<worksheet xmlns="{workbook.MAIN}"><sheetData>
          <row r="1"><c t="str"><v>SKU</v></c><c t="str"><v>名称</v></c>
          <c t="str"><v>价格</v></c><c t="str"><v>库存</v></c></row>
          <row r="2"><c r="A2" t="s"><v>0</v></c><c r="B2" t="s"><v>1</v></c>
          <c r="D2" t="b"><v>0</v></c></row>
          <row r="4"><c r="A4" s="3"><v>5</v></c><c r="C4"><v>1.99</v></c>
          <c r="D4" t="b"><v>1</v></c></row></sheetData></worksheet>"""
        files["xl/styles.xml"] = files["xl/styles.xml"].replace("&quot;¥&quot;#,##0.00", "00000")
        result = workbook.read_workbook(package(files))
        self.assertEqual(result["answers"], "")
        self.assertEqual(result["requirements"], "")
        self.assertEqual(table(result["products"])[1:], [
            ["0071", '含\t制表符和"引号"', "", "false"], ["00005", "", "1.99", "true"]])

    def test_untrusted_and_unsupported_workbooks(self):
        for data in (b"not xlsx", workbook.template()[:-30], b"PK\x03\x04" + bytes(workbook.MAX_BYTES)):
            with self.assertRaises(ValueError):
                workbook.read_workbook(data)
        for name in ("../other.xml", "xl/vbaProject.bin", "xl/externalLinks/externalLink1.xml"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                workbook.read_workbook(package({**parts(), name: ""}))
        with self.assertRaisesRegex(ValueError, "解压"):
            workbook.read_workbook(package({**parts(), "unused": bytes(workbook.MAX_EXPANDED)}))

    def test_bad_cells_are_never_treated_as_missing_data(self):
        for old, replacement in (
            ("<v>208</v>", "<f>1+2</f><v>208</v>"),
            ('s="3"><v>208', 't="e"><v>#REF!'),
            ('s="3"><v>208', 't="s"><v>999'),
            ('s="3"><v>208', 't="b"><v>2'),
            ('r="B2"', 'r="A2"'), ('r="B2"', 'r="ZZ2"'),
            ('<row r="4">', '<row r="5002">'),
            ('<worksheet ', '<!DOCTYPE worksheet><worksheet '),
        ):
            with self.subTest(replacement=replacement):
                files = parts()
                self.assertIn(old, files[SHEET])
                files[SHEET] = files[SHEET].replace(old, replacement)
                with self.assertRaises(ValueError):
                    workbook.read_workbook(package(files))

    def test_extra_buyer_cell_cannot_be_ignored(self):
        files = parts()
        path = "xl/worksheets/sheet3.xml"
        files[path] = files[path].replace("</row>", '<c r="B1" t="str"><v>有货</v></c></row>')
        with self.assertRaisesRegex(ValueError, "需求"):
            workbook.read_workbook(package(files))
