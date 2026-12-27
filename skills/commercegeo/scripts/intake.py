"""Convert pasted merchant evidence to the audit schema without inferring missing facts."""

import csv
import io
import json
import math
import re
from decimal import Decimal

if __package__:
    from . import audit
else:
    import audit


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"JSON 字段重复：{key}")
        result[key] = value
    return result


def _finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"JSON 数字无效：{text}")
    return value


def _json(text, section):
    try:
        value = json.loads(text, object_pairs_hook=_unique, parse_float=_finite,
                           parse_constant=_finite)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{section} JSON 格式错误，第 {exc.lineno} 行，第 {exc.colno} 列") from exc
    if isinstance(value, dict) and set(value) == {section}:
        return value[section]
    return value


# Table aliases are exact after case, spacing and punctuation normalization.
_HEADERS = {
    "sku": "商品SKU 商品编号 货号 推荐SKU 推荐商品SKU productsku recommendedsku",
    "family": "系列 商品系列 同款系列",
    "name": "名称 品名 商品名 商品名称",
    "description": "描述 商品描述",
    "price": "价格 售价 商品价格 价格元 售价元 推荐价 推荐价格 推荐价元 推荐价格元 报价 claimedprice",
    "stock": "库存 有货 是否有货 库存状态 instock",
    "ram_gb": "内存 内存GB 运行内存 RAM",
    "weight_g": "重量 重量g 重量克 机身重量",
    "upgradeable": "可升级 内存可升级 可扩展 内存可扩展",
    "noise_cancelling": "主动降噪 降噪 ANC noisecanceling",
    "playback_hours": "续航 续航小时 单次续航 单次续航小时 续航时长",
    "min_people": "最少人数 最小人数 适用最少人数",
    "max_people": "最多人数 最大人数 适用最多人数",
    "range": "人数 适用人数 适合人数 人数范围",
    "landing_sku": "落地SKU 落地页SKU 跳转SKU 落地商品SKU",
    "landing_seller": "落地店铺 落地页店铺",
    "landing_price": "落地价 落地价格 落地页价格 落地页价 落地价元 落地页价格元",
}
_ALIASES = {key.replace("_", "").lower(): field for field, words in _HEADERS.items()
            for key in [field, *words.split()]}
# Keep AI claims and observations out of the independent seller price list.
_OFFER_ALIASES = {
    "sku": "sku", "商品sku": "sku", "seller": "seller", "店铺": "seller",
    "price": "price", "价格": "price", "价格元": "price", "售价": "price", "报价": "price",
    "stock": "stock", "库存": "stock", "是否有货": "stock",
}
_META = {"name", "family", "description"}
_LANDING = {"landing_sku", "landing_seller", "landing_price"}
_UNKNOWN = {"", "?", "？", "-", "—", "未知", "不详", "待核实", "未提供", "不确定",
            "unknown", "null", "n/a", "na"}
_FLAGS = {
    "stock": ("有货|有库存|现货|库存充足|in stock|available", "无货|缺货|没货|售罄|已售罄|无库存|out of stock|sold out"),
    "upgradeable": ("(?:内存)?(?:可|支持)(?:内存)?(?:升级|扩展|扩容)|upgradeable",
                    "(?:内存)?(?:不可|不支持)(?:内存)?(?:升级|扩展|扩容)|not upgradeable"),
    "noise_cancelling": ("(?:支持|有)?(?:主动)?降噪|anc|(?:active )?noise cancel[l]?ing",
                         "(?:无|不支持)(?:主动)?降噪|no anc|no (?:active )?noise cancel[l]?ing"),
}
_UNITS = {
    "price": "元|块钱?|rmb|cny|usd", "ram_gb": "gb", "weight_g": "kg|千克|公斤|克|g",
    "playback_hours": "小时|hours?|hrs?|h", "min_people": "人", "max_people": "人",
}
_NUM = r"[0-9]+(?:\.[0-9]+)?"
_PERSON = r"[0-9]+|[一二两三四五六七八九十]"
_CN = {ch: i for i, ch in enumerate("〇一二三四五六七八九十")} | {"两": 2}
_RANGE = rf"(?P<lo>{_PERSON})\s*人?\s*(?:[-–—~～至到]|to)\s*(?P<hi>{_PERSON})"
_CURRENCY = r"[¥￥$]?"


class _Notes:
    """Track only explicit price units. Descriptions and SKU text are not price evidence."""

    def __init__(self):
        self.warnings = []
        self.currencies = set()

    def price(self, text):
        if re.search(r"[¥￥元块]|cny|rmb", text, re.I):
            self.currencies.add("CNY")
        if re.search(r"\$|usd", text, re.I):
            self.currencies.add("USD")
        if len(self.currencies) > 1:
            raise ValueError("价格币种不一致，请将预算、商品价、推荐价和落地价统一为同一币种后再检查")


def _number(field, value, unit=""):
    if value in _CN:
        return _CN[value]
    n = Decimal(value)
    if unit.lower() in {"kg", "千克", "公斤"}:
        n *= 1000
    if n <= 0 or not math.isfinite(n):
        raise ValueError(f"{field} 必须是有限正数")
    if n == int(n):
        return int(n)
    if field not in {"price", "landing_price", "max_price", "playback_hours", "min_playback_hours"}:
        raise ValueError(f"{field} 必须是整数")
    return float(n)


def _cell(field, text):
    if field in _META | {"sku", "seller", "landing_sku", "landing_seller"}:
        return {field: text} if text else {}
    text = text.lower()
    if text in _UNKNOWN:
        return {}
    if field in _FLAGS:
        yes, no = _FLAGS[field]
        if re.fullmatch(f"是|真|true|yes|y|1|支持|有|{yes}", text):
            return {field: True}
        if re.fullmatch(f"否|假|false|no|n|0|不支持|无|{no}", text):
            return {field: False}
    elif field == "range":
        match = re.fullmatch(_RANGE + r"\s*人?", text)
        if match:
            return {"min_people": _number("min_people", match["lo"]),
                    "max_people": _number("max_people", match["hi"])}
    else:
        kind = "price" if field == "landing_price" else field
        prefix = _CURRENCY if kind == "price" else ""
        match = re.fullmatch(rf"{prefix}\s*({_NUM})\s*({_UNITS[kind]})?", text)
        if match:
            return {field: _number(field, match[1], match[2] or "")}
    raise ValueError(f"{field} 的值无法识别：{text}")


def _merge(row, values):
    for field, value in values.items():
        if field in row and row[field] != value:
            raise ValueError(f"同一条记录中 {field} 的值冲突")
        row[field] = value


def _header_key(label):
    return re.sub(r"[\s_（）()/-]", "", label.lower())


def header_field(label: str) -> str | None:
    """Use the same field names for pasted tables and uploaded workbooks."""
    return _ALIASES.get(_header_key(label))


def offer_headers(labels):
    """Require explicit IDs and reject unrecognized or duplicate offer columns."""
    headers = []
    for index, label in enumerate(labels, 1):
        field = _OFFER_ALIASES.get(_header_key(label))
        if field is None:
            raise ValueError(f"无法识别店铺报价列：{label or index}")
        if field in headers:
            raise ValueError(f"店铺报价列重复：{label}")
        headers.append(field)
    if "sku" not in headers or "seller" not in headers:
        raise ValueError("店铺报价需要 SKU 和店铺（seller）两列表头")
    return headers


def _headers(labels, section, notes):
    if section == "offers":
        return offer_headers(labels)
    headers = [header_field(label) for label in labels]
    if "sku" not in headers:
        if len(headers) > 1 and (headers[0] or headers.count(None) < len(headers) - 1):
            raise ValueError("表格缺少 SKU 列，请在首行填写列名")
        return None
    seen = set()
    for index, field in enumerate(headers):
        if field in (_META if section == "answers" else _LANDING) or field is None:
            notes.warnings.append(f"未使用表格列：{labels[index] or index + 1}")
            headers[index] = None
        elif field in seen:
            raise ValueError(f"表格列重复：{labels[index]}")
        seen.add(field)
    return headers


def _table(text, section, notes):
    offers = section == "offers"
    first = text.split("\n", 1)[0]
    if (not offers and "\t" not in first and "," not in first
            and ("\n" not in text or "sku" not in first.lower())):
        return None
    reader = csv.reader(io.StringIO(text), delimiter="\t" if "\t" in first else ",",
                        skipinitialspace=True, strict=offers)
    labels = next(reader)
    headers = _headers(labels, section, notes)
    if headers is None:
        return None
    rows = []
    for cells in reader:
        if not any(s.strip() for s in cells):
            continue
        if len(cells) > len(headers) and any(s.strip() for s in cells[len(headers):]):
            raise ValueError(f"表格第 {reader.line_num} 行比表头多出数据，请检查分隔符")
        row = {}
        for key, label, text in zip(headers, labels, cells):
            if key:
                try:
                    values = _cell(key, text.strip())
                    if values and key in {"price", "landing_price"}:
                        notes.price(label + text)
                    _merge(row, values)
                except ValueError as exc:
                    raise ValueError(f"表格第 {reader.line_num} 行，{exc}") from exc
        if "sku" not in row:
            raise ValueError(f"表格第 {reader.line_num} 行缺少 SKU")
        if offers and "seller" not in row:
            raise ValueError(f"店铺报价第 {reader.line_num} 行缺少店铺（seller）")
        rows.append(row)
    return rows


def _rule(field, pattern, value=None):
    return re.compile(pattern + r"(?![a-z0-9_.])", re.I), field, value


# Only inclusive comparisons which the audit can actually check are accepted.
_MAX = r"(?:不超过|最多|至多|不高于|不大于|上限|<=|≤|up to|at most|max(?:imum)?|no more than)"
_MIN = r"(?:不少于|至少|不低于|最低|>=|≥|at least|min(?:imum)?|no less than)"
_LABEL = r"\s*[:：=]?\s*"
_PRICE = rf"{_CURRENCY}\s*(?P<n>{_NUM})\s*(?:{_UNITS['price']})?"
_LIMITS = [
    _rule("people", rf"(?:适合|适用|for)?\s*(?P<n>{_PERSON})\s*(?:个?人(?:吃饭用?|使用|用|吃)?|people|persons?)"),
    _rule("max_price", rf"(?:预算|budget){_LABEL}(?:{_MAX})?\s*{_PRICE}(?:\s*(?:以内|以下))?"),
]
_FACTS = [
    _rule("landing_sku", rf"(?:落地页?|跳转|landing)[ _]*(?:sku|款){_LABEL}(?P<sku>[^\s,，、;；。]+)"),
    _rule("landing_sku", r"落地页\s*[:：=]\s*(?P<sku>[^\s,，、;；。]+)"),
    _rule("landing_seller", rf"(?:落地页?\s*店铺|landing[ _]*seller){_LABEL}(?P<seller>[^\s,，、;；。]+)"),
    _rule("landing_price", rf"(?:落地页?价格?|landing[ _]*price){_LABEL}{_PRICE}"),
    _rule("range", rf"(?:适用人数|适合人数|适用|适合)?{_LABEL}{_RANGE}\s*(?:个?人|people)(?:用)?"),
    _rule("stock", r"(?:库存|stock)\s*[:：=]?\s*(?:未知|不详|待核实|unknown|\?)", "unknown"),
    _rule("stock", rf"(?:库存|stock){_LABEL}(?:是|true|yes|有货|现货)", True),
    _rule("stock", rf"(?:库存|stock){_LABEL}(?:否|false|no|缺货|无货)", False),
]
for key, field, label, suffix, op, tail in [
    ("max_price", "price", "价格|售价|推荐价格?|price", "", _MAX, "以内|以下|or less"),
    ("min_ram_gb", "ram_gb", "内存|ram", "内存|(?:of )?ram", _MIN, "以上|起|or more"),
    ("max_weight_g", "weight_g", "重量|重|weight", "", _MAX, "以内|以下|or less"),
    ("min_playback_hours", "playback_hours", "单次续航|续航|playback", "续航|playback", _MIN, "以上|起|or more"),
]:
    name = rf"(?:{label}){_LABEL}"
    after = rf"(?:\s*(?:{suffix}))?" if suffix else ""
    num = rf"(?P<n>{_NUM})\s*(?P<unit>{_UNITS[field]})"
    unit_value = (_CURRENCY if field == "price" else "") + num + after
    _LIMITS.extend([
        _rule(key, rf"(?:{name})?{op}\s*{unit_value}"),
        _rule(key, rf"(?:{name})?{unit_value}\s*(?:{tail})"),
    ])
    if field == "price":
        _LIMITS.append(_rule(key, rf"(?:{name}{op}|{op}\s*(?:{name}|(?=[¥￥$]))){_PRICE}"))
        _FACTS.append(_rule(field, rf"(?:{name}|(?=[¥￥$])){_PRICE}"))
    _FACTS.append(_rule(field, rf"(?:{name})?{unit_value}"))

for field, alternatives in _FLAGS.items():
    for choice, phrase in zip((True, False), alternatives):
        if field != "stock" or choice:
            _LIMITS.append(_rule(field, rf"(?:必须|需要|要求)?(?:{phrase})", choice))
        _FACTS.append(_rule(field, rf"(?:{phrase})", choice))


def _scan(text, requirements, answer, notes, where):
    rules = _LIMITS if requirements else _FACTS
    row = {}
    # A thousands separator must never turn e.g. “预算 9,000 元” into a cap of 9.
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    for part in re.split(r"[,，、;；。\n]|\band\b|并且|而且", text, flags=re.I):
        part = " ".join(part.split())
        pos = 0
        while pos < len(part):
            for pattern, field, literal in rules:
                match = pattern.match(part, pos)
                if not match or (field in _LANDING and not answer):
                    continue
                end = match.end()
                if part.startswith(" ", end):
                    end += 1
                # A qualifier like “左右”, “以上” or “起” changes the meaning.
                if end < len(part) and not any(p.match(part, end) for p, _, _ in rules):
                    continue
                groups = match.groupdict()
                if field in {"max_price", "price", "landing_price"}:
                    notes.price(match[0])
                if field == "range":
                    _merge(row, {"min_people": _number(field, groups["lo"]),
                                 "max_people": _number(field, groups["hi"])})
                elif field == "landing_sku":
                    _merge(row, {field: groups["sku"]})
                elif field == "landing_seller":
                    _merge(row, {field: groups["seller"]})
                elif literal != "unknown" and not (requirements and field == "stock"):
                    value = literal if literal is not None else _number(
                        field, groups["n"], groups.get("unit") or "")
                    _merge(row, {field: value})
                pos = end
                break
            else:
                notes.warnings.append(f"{where}未识别，未参与检查：{part[pos:]}")
                break
    return row


def _lines(text, answer, notes):
    rows = []
    for i, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        where = f"{'回答' if answer else '商品'}第 {i} 行"
        if answer:
            line = re.sub(r"^(?:\d+、\s*|\d+[.)]\s+|[-*]\s+)?(?:推荐(?:商品)?|recommend\b)?\s*[:：]?\s*",
                          "", line, flags=re.I)
        line = re.sub(r"^(?:商品)?sku(?:\s*[:：=]\s*|\s+)", "", line, flags=re.I)
        match = re.match(r"([^\s,，、;；。：:（(]+)\s*[：:]?\s*(.*)", line)
        if not match:
            raise ValueError(f"{where}缺少 SKU")
        details = re.sub(r"^[（(]([^）)]*)[）)]", r"\1，", match[2])
        row = _scan(details, False, answer, notes, where)
        rows.append({"sku": match[1], **row})
    return rows


def _section(text, answer, notes):
    name = "answers" if answer else "products"
    if not text:
        return []
    if text.startswith(("{", "[")):
        value = _json(text, name)
        if isinstance(value, dict):
            value = [value]
        if not isinstance(value, list):
            raise ValueError(f"{name} 需要 JSON 数组")
        if answer and value and all(isinstance(x, dict) and "items" in x for x in value):
            return value
        rows = [{"sku": x} if answer and isinstance(x, str) else x for x in value]
    else:
        try:
            rows = _table(text, name, notes)
        except csv.Error as exc:
            raise ValueError(f"{name} 表格格式错误：{exc}") from exc
        if rows is None:
            rows = _lines(text, answer, notes)
    if not answer or not rows:
        return rows
    items = []
    for row in rows:
        if not isinstance(row, dict) or "sku" not in row:
            raise ValueError("回答中每条商品记录都需要 SKU")
        item = {k: v for k, v in row.items() if k in _LANDING | {"sku"}}
        facts = row.get("facts", {})
        if not isinstance(facts, dict):
            raise ValueError("回答中的 facts 必须是对象")
        _merge(facts, {k: v for k, v in row.items() if k not in item and k != "facts"})
        if facts:
            item["facts"] = facts
        items.append(item)
    return [{"model": "AI", "action": "recommend", "items": items}]


def parse_offers(text: str, *, metadata=None) -> list[dict]:
    """Read an optional seller price list in the same currency as the rest of the case."""
    if not isinstance(text, str):
        raise ValueError("店铺报价应为文本")
    text = text.lstrip("\ufeff").strip(" \r\n")
    if not text.strip():
        return []
    notes = _Notes()
    if metadata and "currency" in metadata:
        notes.currencies.add(metadata["currency"])
    if text.startswith(("{", "[")):
        rows = _json(text, "offers")
    else:
        try:
            rows = _table(text, "offers", notes)
        except csv.Error as exc:
            raise ValueError(f"店铺报价表格格式错误：{exc}") from exc
    audit._offers(rows)
    if metadata is not None and notes.currencies:
        metadata["currency"] = next(iter(notes.currencies))
    return rows


def parse_case(requirements: str, products: str, answers: str, *, metadata=None) -> tuple[dict, list[str]]:
    """Return an audit payload and messages about evidence left out of the check."""
    if not all(isinstance(s, str) for s in (requirements, products, answers)):
        raise ValueError("需求、商品和回答都应为文本")
    requirements, products, answers = (s.lstrip("\ufeff").strip(" \r\n")
                                        for s in (requirements, products, answers))
    notes = _Notes()
    if requirements.startswith(("{", "[")):
        limits = _json(requirements, "constraints")
        if not isinstance(limits, dict):
            raise ValueError("需求必须是 JSON 对象")
    else:
        limits = _scan(requirements, True, False, notes, "需求")
    rows = _section(products, False, notes)
    if not rows:
        raise ValueError("请至少填写一条商品记录")
    captures = _section(answers, True, notes)
    if metadata is not None and notes.currencies:
        metadata["currency"] = next(iter(notes.currencies))
    return {"constraints": limits, "products": rows, "answers": captures}, notes.warnings
