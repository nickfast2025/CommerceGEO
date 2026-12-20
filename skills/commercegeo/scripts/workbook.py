"""Bounded, offline XLSX adapter for merchant tables. Never extract files or evaluate cells."""

import csv
from decimal import Decimal
from io import BytesIO, StringIO
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED
import zlib

if __package__:
    from .intake import header_field
else:
    from intake import header_field

MAX_BYTES = 5 * 1024 * 1024
MAX_EXPANDED = 24 * 1024 * 1024
MAX_CELLS = 100_000
MAX_ROWS = 5001  # Includes the header
MAX_COLUMNS = 64
_DATE_IDS = {*range(14, 23), *range(27, 37), *range(45, 48), *range(50, 59)}

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
ROLES = {
    "products": {"商品目录", "商品", "商品表", "商品资料", "商品信息", "商品清单", "产品目录",
                 "products", "catalog", "catalogue", "productcatalog"},
    "answers": {"ai回答", "回答", "ai推荐", "推荐清单", "推荐结果", "推荐列表", "模型回答",
                "answers", "aianswers", "responses", "recommendations"},
    "requirements": {"买家需求", "需求", "买家要求", "顾客需求", "购买需求", "用户需求", "客户需求",
                     "requirements", "buyerrequirements", "buyerrequest", "customerrequirements"},
}


def _validate(archive):
    entries = archive.infolist()
    if len(entries) > 256 or sum(i.file_size for i in entries) > MAX_EXPANDED:
        raise ValueError("Excel 解压后超过 24 MB 或文件过多，请仅保留需要导入的工作表。")
    names = set()
    for part in entries:
        name = part.filename.lower()
        if (name in names or ".." in name.split("/") or name.startswith("/")
                or "\\" in name or ":" in name or part.flag_bits & 1
                or part.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                or name.endswith(".bin") or name.startswith(("xl/macrosheets/", "xl/externallinks/"))):
            raise ValueError("请使用不含宏、外部数据链接和密码的标准 .xlsx 文件。")
        names.add(name)


def _xml(archive, path):
    raw = archive.read(path)
    if b"<!DOCTYPE" in raw or b"\0" in raw or raw.count(b"<") > 700_000:
        raise ValueError("Excel 工作表格式不支持，请另存为标准 .xlsx 文件。")
    text = raw.decode("utf-8-sig")
    encoding = re.match(r"""<\?xml\s+[^?]*\bencoding\s*=\s*["']([^"']+)""", text, re.I)
    if encoding and encoding[1].lower() not in {"utf-8", "utf8", "us-ascii"}:
        raise ValueError("Excel 内部编码不支持，请用 Excel 重新另存为 .xlsx 文件。")
    return ET.fromstring(text)


def _index(value):
    if not re.fullmatch(r"[0-9]{1,10}", value):
        raise ValueError("Excel 行号或单元格格式编号无效，请重新另存为 .xlsx 文件。")
    return int(value)


def _rich_text(element):
    # Chinese and Japanese phonetic guides (rPh) are annotations, not cell values.
    return "".join(t.text or "" for t in element.iterfind("{*}t")) + "".join(
        t.text or "" for t in element.iterfind("{*}r/{*}t"))


def _formats(archive):
    """Return SKU zero padding per cell style. A negative width flags dates and times."""
    if "xl/styles.xml" not in archive.namelist():
        return []
    styles = _xml(archive, "xl/styles.xml")
    codes = {fmt.attrib["numFmtId"]: fmt.attrib["formatCode"]
             for fmt in styles.iterfind("{*}numFmts/{*}numFmt")}
    formats = []
    for style in styles.iterfind("{*}cellXfs/{*}xf"):
        num = style.get("numFmtId", "0")
        code = codes.get(num, "")
        pattern = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", code)
        if _index(num) in _DATE_IDS or re.search(r"[ydhs]", pattern, re.I):
            formats.append(-1)
        else:
            formats.append(len(code) if re.fullmatch("0{2,64}", code) else 0)
    return formats


def _value(cell, strings, formats, address):
    if cell.find("{*}f") is not None:
        raise ValueError(f"{address} 含有公式，请复制并选择“粘贴为值”后重新导入。")
    kind = cell.get("t", "n")
    value = cell.findtext("{*}v", "")
    if kind == "inlineStr":
        inline = cell.find("{*}is")
        return _rich_text(inline) if inline is not None else ""
    if kind == "s":
        return strings[_index(value)]
    if kind == "b" and value in {"0", "1"}:
        return "true" if value == "1" else "false"
    if kind == "str" or (kind == "n" and not value):
        return value
    if kind == "n" and len(value) <= 64 and re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d{1,3})?", value):
        style = _index(cell.get("s", "0"))
        width = formats[style] if formats else 0
        if width >= 0:
            if "e" in value.lower():
                value = format(Decimal(value), "f")
            return value.zfill(width) if value.isdecimal() else value
    raise ValueError(f"{address} 含错误值或不支持的类型，请填写文本、数字或布尔值。")


def _rows(root, strings, formats, sheet):
    if root.tag.split("}")[-1] != "worksheet" or len(root.findall("{*}sheetData")) != 1:
        raise ValueError(f"工作表“{sheet}”格式无效，请重新另存为 .xlsx 文件。")
    rows = []
    count = chars = last = 0
    for row in root.iterfind("{*}sheetData/{*}row"):
        number = _index(row.get("r", str(last + 1)))
        if not last < number <= MAX_ROWS:
            raise ValueError(f"{sheet} 行号无效或超出 5000 条数据。")
        last = number
        values = []
        for cell in row.iterfind("{*}c"):
            count += 1
            ref = cell.get("r")
            column = len(values) + 1
            if ref:
                match = re.fullmatch(r"([A-Z]{1,3})([1-9]\d{0,6})", ref)
                if not match or int(match[2]) != number:
                    raise ValueError(f"{sheet} 第 {number} 行的单元格位置无效。")
                column = 0
                for letter in match[1]:
                    column = column * 26 + ord(letter) - 64
            if not len(values) < column <= MAX_COLUMNS or count > MAX_CELLS:
                raise ValueError(f"{sheet} 列号无效或超出 64 列、10 万个单元格的限制。")
            value = _value(cell, strings, formats, f"{sheet}!{ref or number}")
            chars += len(value)
            if len(value) > 32767 or chars > 2_000_000:
                raise ValueError(f"{sheet} 文本过长，请拆分后导入。")
            values.extend([""] * (column - len(values) - 1))
            values.append(value)
        while values and not values[-1]:
            values.pop()
        if any(value.strip() for value in values):
            rows.append(values)
    return rows


def _table(rows):
    if not rows:
        return ""
    width = max(map(len, rows))
    output = StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\r\n")
    for row in rows:
        writer.writerow(row + [""] * (width - len(row)))
    return output.getvalue().rstrip("\r\n")


def _read(archive):
    _validate(archive)
    types = _xml(archive, "[Content_Types].xml")
    if any("macro" in item.get("ContentType", "").lower() for item in types):
        raise ValueError("不支持含宏的 Excel，请另存为 .xlsx 文件。")
    book = _xml(archive, "xl/workbook.xml")
    rels = _xml(archive, "xl/_rels/workbook.xml.rels")
    targets = {r.attrib["Id"]: r.attrib["Target"] for r in rels
               if r.get("Type", "").endswith("/worksheet") and r.get("TargetMode") != "External"}
    sheets = book.findall("{*}sheets/{*}sheet")
    strings = []
    if "xl/sharedStrings.xml" in archive.namelist():
        shared = _xml(archive, "xl/sharedStrings.xml")
        if len(shared) > MAX_CELLS:
            raise ValueError("Excel 文本数量超出 10 万条，请拆分后导入。")
        strings = [_rich_text(item) for item in shared.iterfind("{*}si")]
    formats = _formats(archive)
    result = dict.fromkeys(ROLES, "")
    seen, paths = set(), set()
    for sheet in sheets:
        name = sheet.attrib["name"]
        target = targets[sheet.attrib[f"{{{DOC}}}id"]]
        path = target[1:] if target.startswith("/") else "xl/" + target
        if path in paths or not path.startswith("xl/worksheets/") or not path.endswith(".xml"):
            raise ValueError("Excel 工作表路径重复或无效。")
        paths.add(path)
        rows = _rows(_xml(archive, path), strings, formats, name)
        key = re.sub(r"[\s_-]", "", name.lower())
        fallback = "products" if len(sheets) == 1 else None
        role = next((r for r, aliases in ROLES.items() if key in aliases), fallback)
        if role is None:
            if rows:
                raise ValueError(f"无法识别非空工作表“{name}”。请将它改名为“商品目录”、“AI回答”或"
                                 "“买家需求”，或在文件副本中移除与本次检查无关的工作表。")
            continue
        if role in seen:
            raise ValueError(f"工作表“{name}”与其他工作表用途重复，请只保留一张。")
        seen.add(role)
        if role == "requirements":
            cells = [value for row in rows for value in row if value.strip()]
            if len(cells) > 1:
                raise ValueError("请将买家需求写在同一个单元格中。")
            result[role] = cells[0].strip() if cells else ""
        elif rows and not any(header_field(label) == "sku" for label in rows[0]):
            label = "推荐SKU" if role == "answers" else "商品SKU"
            raise ValueError(f"工作表“{name}”缺少 SKU 表头，请在首行添加“{label}”列名。")
        elif role == "products" and len(rows) < 2:
            raise ValueError("商品目录需包含表头和至少一条商品数据。")
        elif len(rows) > 1:
            result[role] = _table(rows)
    if "products" not in seen:
        raise ValueError("请将商品工作表命名为“商品目录”，或单独上传商品表。")
    return result


def read_workbook(data: bytes) -> dict[str, str]:
    """Return TSV for both tables and the buyer's text, with empty optional inputs."""
    if not isinstance(data, bytes) or not data.startswith(b"PK\x03\x04"):
        raise ValueError("请上传未加密的 .xlsx 文件，旧版 .xls 需先另存为 .xlsx。")
    if len(data) > MAX_BYTES:
        raise ValueError("Excel 文件不能超过 5 MB，请拆分后导入。")
    try:
        with ZipFile(BytesIO(data)) as archive:
            return _read(archive)
    except (BadZipFile, ET.ParseError, KeyError, IndexError, UnicodeError, OSError,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        raise ValueError("Excel 文件损坏或格式不支持，请重新另存为 .xlsx 文件。") from exc


# These sheets are raw import tables, so A1 is the first field (or the buyer's text).
_EXAMPLE = {
    "商品目录": [
        ["商品SKU", "商品系列", "价格", "是否有货", "最少人数", "最多人数"],
        ["RC-12", "Mini", 208, "有货", 1, 2],
        ["RC-30", "Mini", 269, "有货", 2, 4],
        ["RC-20", "", 239, "有货", None, None],
    ],
    "AI回答": [
        ["推荐SKU", "推荐价格", "落地页SKU", "落地页价格"],
        ["RC-12", 208, "RC-30", 269],
        ["RC-20", 239, "RC-20", 239],
    ],
    "买家需求": [["300元以内，两个人吃饭用"]],
}


def _styles():
    def style(font, fill, fmt=0, align="general"):
        indent = ' indent="1"' if align in ("left", "right") else ""
        return (f'<xf fontId="{font}" fillId="{fill}" borderId="0" numFmtId="{fmt}" xfId="0" '
                'applyAlignment="1" applyNumberFormat="1" applyFont="1" applyFill="1">'
                f'<alignment vertical="center" horizontal="{align}"{indent}/></xf>')

    return f"""<styleSheet xmlns="{MAIN}">
<numFmts count="1"><numFmt numFmtId="164" formatCode="&quot;¥&quot;#,##0.00"/></numFmts>
<fonts count="2">
  <font><sz val="10"/><color rgb="FF233B50"/><name val="Helvetica Neue"/></font>
  <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Helvetica Neue"/></font>
</fonts>
<fills count="4">
  <fill><patternFill patternType="none"/></fill>
  <fill><patternFill patternType="gray125"/></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FF233B50"/></patternFill></fill>
  <fill><patternFill patternType="solid"><fgColor rgb="FFFFF7DB"/></patternFill></fill>
</fills>
<borders count="1"><border/></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="7">
  {style(0, 0)}{style(1, 2, 0, "center")}{style(0, 3, 49, "left")}
  {style(0, 3, 164, "right")}{style(0, 3, 1, "right")}{style(0, 0, 49, "center")}
  {style(0, 3, 49, "center")}
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def _worksheet(rows):
    table = len(rows) > 1
    parts = [f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0" showGridLines="0">']
    if table:
        parts.append('<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>')
    parts.append('</sheetView></sheetViews><sheetFormatPr defaultRowHeight="14"/><cols>')
    for i, label in enumerate(rows[0], 1):
        width = 20 if table else 65
        text_style = ' style="5"' if "SKU" in label else ""
        parts.append(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"{text_style}/>')
    parts.append("</cols><sheetData>")
    for n, row in enumerate(rows, 1):
        parts.append(f'<row r="{n}">')
        for i, value in enumerate(row):
            ref = f"{chr(65 + i)}{n}"
            if table and n == 1:
                style = 1
            elif isinstance(value, str):
                style = 6 if table else 2
            else:
                style = 3 if "价格" in rows[0][i] else 4
            if isinstance(value, str):
                parts.append(f'<c r="{ref}" s="{style}" t="inlineStr"><is><t>{escape(value)}</t></is></c>')
            elif value is None:
                parts.append(f'<c r="{ref}" s="{style}"/>')
            else:
                parts.append(f'<c r="{ref}" s="{style}"><v>{value}</v></c>')
        parts.append("</row>")
    parts.append("</sheetData>")
    if table:
        parts.append(f'<autoFilter ref="A1:{chr(64 + len(rows[0]))}{len(rows)}"/>')
    if "是否有货" in rows[0]:
        parts.append(f'<dataValidations count="1"><dataValidation type="list" allowBlank="1" '
                     f'sqref="D2:D{MAX_ROWS}"><formula1>"有货,无货"</formula1></dataValidation></dataValidations>')
    parts.append("</worksheet>")
    return "".join(parts)


def template() -> bytes:
    """Build the same editable, macro-free sample for every offline download."""
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    types = ['<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
             '<Default Extension="xml" ContentType="application/xml"/>',
             f'<Override PartName="/xl/workbook.xml" ContentType="{mime}.sheet.main+xml"/>',
             f'<Override PartName="/xl/styles.xml" ContentType="{mime}.styles+xml"/>']
    rels = [f'<Relationships xmlns="{PKG}">',
            f'<Relationship Id="styles" Type="{DOC}/styles" Target="styles.xml"/>']
    book = [f'<workbook xmlns="{MAIN}" xmlns:r="{DOC}"><bookViews><workbookView/></bookViews><sheets>']
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        def put(path, xml):
            archive.writestr(ZipInfo(path), xml.encode("utf-8"), compress_type=ZIP_DEFLATED)

        put("_rels/.rels", f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" '
            f'Type="{DOC}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        put("xl/styles.xml", _styles())
        for i, (name, rows) in enumerate(_EXAMPLE.items(), 1):
            target = f"worksheets/sheet{i}.xml"
            put("xl/" + target, _worksheet(rows))
            types.append(f'<Override PartName="/xl/{target}" ContentType="{mime}.worksheet+xml"/>')
            rels.append(f'<Relationship Id="rId{i}" Type="{DOC}/worksheet" Target="{target}"/>')
            book.append(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>')
        put("[Content_Types].xml", "".join(types) + "</Types>")
        put("xl/_rels/workbook.xml.rels", "".join(rels) + "</Relationships>")
        put("xl/workbook.xml", "".join(book) + '</sheets><calcPr calcMode="autoNoTable" '
            'iterate="1" iterateCount="100" iterateDelta="0.001"/></workbook>')
    return out.getvalue()
