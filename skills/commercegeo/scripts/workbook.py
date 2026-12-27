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
    from .audit import DETAILS
    from .intake import header_field, offer_headers
else:
    from audit import DETAILS
    from intake import header_field, offer_headers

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
    "offers": {"店铺报价", "offers"},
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
    result = dict.fromkeys(("products", "answers", "requirements"), "")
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
                raise ValueError(f"无法识别非空工作表“{name}”。请将它改名为“商品目录”、“店铺报价”、“AI回答”或"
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
        elif role == "offers":
            if rows:
                offer_headers(rows[0])
            result[role] = _table(rows) if len(rows) > 1 else ""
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
    """Return TSV tables and the buyer's text. Include offers only when supplied."""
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
    return _package(_styles(), [(name, _worksheet(rows)) for name, rows in _EXAMPLE.items()])


def _package(styles, sheets):
    """Pack the template and worklists using the same deterministic OOXML container."""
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
    remaining = MAX_EXPANDED
    with ZipFile(out, "w") as archive:
        def put(path, xml):
            nonlocal remaining
            raw = xml.encode("utf-8")
            remaining -= len(raw)
            if remaining < 0:
                raise ValueError("Excel 内容超过 24 MB，请分批导出。")
            archive.writestr(ZipInfo(path), raw, compress_type=ZIP_DEFLATED)

        put("_rels/.rels", f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" '
            f'Type="{DOC}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        put("xl/styles.xml", styles)
        for i, (name, contents) in enumerate(sheets, 1):
            target = f"worksheets/sheet{i}.xml"
            put("xl/" + target, contents)
            types.append(f'<Override PartName="/xl/{target}" ContentType="{mime}.worksheet+xml"/>')
            rels.append(f'<Relationship Id="rId{i}" Type="{DOC}/worksheet" Target="{target}"/>')
            book.append(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>')
        put("[Content_Types].xml", "".join(types) + "</Types>")
        put("xl/_rels/workbook.xml.rels", "".join(rels) + "</Relationships>")
        put("xl/workbook.xml", "".join(book) + '</sheets><calcPr calcMode="autoNoTable" '
            'iterate="1" iterateCount="100" iterateDelta="0.001"/></workbook>')
    if out.tell() > MAX_BYTES:
        raise ValueError("Excel 文件超过 5 MB，请分批导出。")
    return out.getvalue()


# A worklist is an output document. Keep its human labels out of the import schema.
_ISSUES = {
    "missing_required": "缺少商品参数", "constraint_failure": "不符合需求",
    "unknown_sku": "目录外商品", "duplicate": "重复推荐", "clarify": "需求不明确",
    "mixed_variants": "混用同系列规格", "other_variant": "引用其他款参数",
    "incorrect_claim": "推荐参数错误", "unverified_claim": "推荐缺少依据",
    "wrong_landing": "链接选错规格", "price_mismatch": "页面价不一致",
    "unverified_price": "缺少落地款价格", "action": "回答方式不符",
    "offer_unverified": "店铺报价待核实", "offer_sold_out": "落地店铺无货",
    "offer_price_mismatch": "店铺价格不一致", "offer_over_budget": "落地店铺超出预算",
}
_FIELDS = {key: labels[1] for key, labels in DETAILS.items()}
_FIELDS.update(people="适用人数", sku="商品编号", family="商品系列", action="回答方式",
               landing_sku="默认规格", landing_price="详情页价格", landing_seller="落地店铺")
_ACTIONS = {"clarify": "追问买家", "verify": "核实商品资料", "no_match": "告知没有匹配款",
            "recommend": "推荐符合要求的商品"}
_VERDICTS = {"pass": "已检查项通过", "review": "需要核实", "block": "需要修正", "catalog": "仅检查目录"}


def _tasks(result):
    report = result["report"]
    for warning in result["warnings"]:
        yield ("高", "", "输入待核实", "未参与检查", warning, "请核实原文，补全结构化资料后重新检查。")
    cards = {}
    for answer in report["results"]:
        model = answer["model"]
        if not answer["action_matches"]:
            yield ("高", "", "回答方式不符", "回答方式", f'{model} · {_ACTIONS[answer["action"]]}',
                   f'请先{_ACTIONS[report["expected"]]}，再核对回答。')
        for card in answer["cards"]:
            cards[model, card["position"]] = card
    for item in report["suggestions"]:
        field, kind = item["field"], item["kind"]
        evidence = "商品目录" if kind != "missing_required" else "目录中缺少该项"
        if "position" in item:
            model, position = item["model"], item["position"]
            evidence = f"{model} · 第 {position} 张卡"
            if kind in {"wrong_landing", "unverified_price", "price_mismatch"}:
                link = cards[model, position]["landing"]
                evidence += f'\n默认选中 {link["sku"]}'
                if link["observed_price"] is not None:
                    evidence += f' · 页面价 {link["observed_price"]}'
            elif kind.startswith("offer_"):
                link = cards[model, position].get("landing", {})
                seller = item.get("seller") or link.get("seller") or "未记录"
                evidence += f'\n落地店铺 {seller} · SKU {link.get("sku") or "未记录"}'
                evidence += f'\n页面价 {link.get("observed_price") or "未记录"}'
                if link.get("offer_price") is not None:
                    evidence += f' · 店铺报价 {link["offer_price"]}'
                if link.get("quoted_price") is not None:
                    evidence += f'\n推荐价 {link["quoted_price"]}'
        priority = {"high": "高", "medium": "中", "low": "低"}[item["priority"]]
        yield (priority, item["sku"], _ISSUES.get(kind, kind), _FIELDS.get(field, field),
               evidence, item["zh"])


def _worklist_styles():
    # Format 49 is text. It preserves the leading zeros of SKUs and manually added IDs.
    colors = ("123D39", "087661", "F2F7F6", "FDF3DC", "FDE3DA")
    fills = "".join(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{c}"/>'
                    '</patternFill></fill>' for c in colors)
    formats = [(0, 0, "left"), (1, 2, "left"), (1, 3, "center"),
               (0, 4, "left"), (0, 5, "left"), (0, 6, "center")]
    xfs = "".join(
        f'<xf fontId="{font}" fillId="{fill}" borderId="0" numFmtId="49" xfId="0" '
        'applyFont="1" applyFill="1" applyAlignment="1" applyNumberFormat="1">'
        f'<alignment vertical="center" horizontal="{align}" wrapText="1"/></xf>'
        for font, fill, align in formats)
    return f"""<styleSheet xmlns="{MAIN}">
<fonts count="2">
  <font><sz val="10"/><color rgb="FF203F42"/><name val="Microsoft YaHei"/></font>
  <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Microsoft YaHei"/></font>
</fonts>
<fills count="{2 + len(colors)}"><fill><patternFill patternType="none"/></fill>
  <fill><patternFill patternType="gray125"/></fill>{fills}</fills>
<borders count="1"><border/></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="{len(formats)}">{xfs}</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def _worklist_sheet(title, headings, widths, rows, *, editable=False):
    last = chr(64 + len(headings))
    parts = [f'<worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0" showGridLines="0">',
             '<pane ySplit="2" topLeftCell="A3" activePane="bottomLeft" state="frozen"/>',
             '</sheetView></sheetViews><cols>']
    for i, width in enumerate(widths, 1):
        parts.append(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>')
    parts.append("</cols><sheetData>")
    chars = 0

    def row(number, values, styles):
        nonlocal chars
        if number > MAX_ROWS + 1:
            raise ValueError("工作表超过 5000 条记录，请分批导出。")
        height = 32 if number < 3 else 64
        parts.append(f'<row r="{number}" ht="{height}" customHeight="1">')
        for col, (raw, style) in enumerate(zip(values, styles, strict=True)):
            # Write only explicit text cells, even for model output starting with =, +, - or @.
            value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "�", str(raw))
            chars += len(value)
            if chars > 2_000_000 or len(value.encode("utf-16-le")) > 65534:
                raise ValueError("Excel 单元格或工作表文本过长，请缩短内容或分批导出。")
            address = f"{chr(65 + col)}{number}"
            parts.append(f'<c r="{address}" s="{style}" t="inlineStr"><is>'
                         f'<t xml:space="preserve">{escape(value)}</t></is></c>')
        parts.append("</row>")

    row(1, [title], [1])
    row(2, headings, [2] * len(headings))
    number = 2
    for number, values in enumerate(rows, 3):
        styles = [0 if number % 2 else 3] * len(headings)
        if editable:
            if values[0] == "高":
                styles[0] = 5
            values = (*values, "", "待处理", "")
            styles[-3:] = [4, 4, 4]
        row(number, values, styles)
    parts.append(f'</sheetData><autoFilter ref="A2:{last}{number}"/>'
                 f'<mergeCells count="1"><mergeCell ref="A1:{last}1"/></mergeCells>')
    if editable and number > 2:
        parts.append(f'<dataValidations count="1"><dataValidation type="list" '
                     f'showErrorMessage="1" sqref="H3:H{number}">'
                     '<formula1>"待处理,处理中,待复测,复测通过,复测未通过,暂缓"</formula1>'
                     '</dataValidation></dataValidations>')
    parts.append("</worksheet>")
    return "".join(parts)


def rectification(result: dict, comparison: dict | None = None) -> bytes:
    """Export an offline action list and, if available, the observed comparison."""
    report = result["report"]
    status = _VERDICTS[result["verdict"]]
    count = (len(result["warnings"]) + len(report["suggestions"])
             + sum(not r["action_matches"] for r in report["results"]))
    summary = f"{count} 项待处理 · 请在浅黄色列登记处理人和复测结果" if count else "暂无整改项"
    title = f"CommerceGEO    商品整改清单    /    {status}    /    {summary}"
    sheet = _worklist_sheet(
        title, ["优先级", "SKU", "问题", "字段", "检查依据", "建议操作", "负责人", "复测状态", "复测记录"],
        [12, 19, 20, 19, 32, 55, 14, 17, 32], _tasks(result), editable=True)
    sheets = [("整改清单", sheet)]
    if comparison is None:
        comparison = result.get("comparison")

    def add_comparison(name, data, left_label, right_label):
        def changes():
            for note in data.get("notes", []):
                yield ("", "对比提示", note, "")
            for item in data["rows"]:
                yield tuple(item[key] for key in ("sku", "field", "before", "after"))

        subtitle = "请按相同条件复核数据，无法推断排名变化的原因" if data["rows"] else "暂无可对比记录"
        sheets.append((name, _worklist_sheet(
            f"CommerceGEO    {name}    /    {subtitle}", ["SKU", "对比项", left_label, right_label],
            [21, 31, 46, 46], changes())))

    if comparison is not None:
        add_comparison("前后对比", comparison, "修改前", "修改后")
    rivals = result.get("rivals")
    if rivals and rivals.get("target") and rivals.get("rival"):
        add_comparison("竞品对比", rivals, f'本款 · {rivals["target"]}', f'竞品 · {rivals["rival"]}')
    return _package(_worklist_styles(), sheets)
