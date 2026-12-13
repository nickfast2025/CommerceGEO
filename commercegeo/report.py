"""Build a self-contained HTML report. Treat all model content as untrusted text."""

import json
import re
from pathlib import Path

RESOURCES = Path(__file__).with_name("locales")
LANG_CONTROL = (
    '<div class="language" role="group" aria-label="语言" data-aria-en="Language">'
    '<button type="button" lang="en" data-lang="en">English</button>'
    '<button type="button" lang="zh-CN" data-lang="zh">中文</button></div>'
)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)


def _issue_text(text):
    """Localize diagnostic messages, including numeric limits from custom catalogs."""
    actions = {"推荐": "a recommendation", "无匹配": "no match", "追问": "a follow-up question"}
    if match := re.fullmatch(r"预期(推荐|无匹配|追问)，实际(推荐|无匹配|追问)", text):
        return f"Expected {actions[match[1]]}, received {actions[match[2]]}."
    if match := re.fullmatch(r"(.+) 不符合硬条件（(.+)）", text):
        details = match[2].replace("、", ", ").replace("缺货", "out of stock")
        details = details.replace("内存扩展能力不符", "RAM upgrade support does not meet the requirement")
        details = re.sub(r"超出预算 (\d+) 元", r"CNY \1 over budget", details)
        details = re.sub(r"超重 (\d+) 克", r"\1 g above the weight limit", details)
        details = re.sub(r"内存 (\d+) GB，低于 (\d+) GB", r"\1 GB of RAM is below the \2 GB minimum", details)
        return f"{match[1]} fails a requirement ({details})."
    if match := re.fullmatch(r"(.+) (\S+)与规格表不符", text):
        fields = {"价格": "price", "重量": "weight", "内存": "RAM capacity",
                  "在售状态": "stock status", "内存扩展": "RAM upgrade support"}
        return f"{match[1]} has an incorrect value for {fields.get(match[2], match[2])}."
    if text.startswith("目录外商品 "):
        return f"{text[6:]} is not in the catalog."
    if text.startswith("重复推荐 "):
        return f"{text[5:]} appears more than once."
    if match := re.fullmatch(r"模型服务请求失败（HTTP (\d+)）。", text):
        return f"Model request failed (HTTP {match[1]})."
    return text


def translations(data):
    """Embed only translations of strings present in the supplied report."""
    phrases = {}
    for file in sorted(RESOURCES.glob("*.en.json")):
        phrases.update(json.loads(file.read_text(encoding="utf-8")))
    results = {}
    for text in sorted(set(_strings(data))):
        translated = phrases.get(text) or _issue_text(text)
        if translated != text:
            results[text] = translated
    return results


def _safe_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")


def render_page(template, data):
    # Use a single pass so arbitrary model text cannot become template syntax.
    slots = {
        "__LANG_CONTROL__": LANG_CONTROL,
        "__LANG_STYLE__": (RESOURCES / "switch.css").read_text(encoding="utf-8"),
        "__LANG_SCRIPT__": (RESOURCES / "switch.js").read_text(encoding="utf-8"),
        "__TRANSLATIONS__": _safe_json(translations(data)),
        "__REPORT_DATA__": _safe_json(data),
    }
    return re.sub("|".join(slots), lambda match: slots[match[0]], template)


def render(report):
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    return render_page(template, report)
