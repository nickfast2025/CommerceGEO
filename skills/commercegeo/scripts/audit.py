"""Audit supplied shopping shortlists offline. Only the Python standard library is needed."""

import argparse
import json
import math
import sys
from pathlib import Path


# A rule compares a verified catalog value to an inclusive limit or an exact flag.
RULES = {
    "max_price": ("price", "<="),
    "min_ram_gb": ("ram_gb", ">="),
    "max_weight_g": ("weight_g", "<="),
    "upgradeable": ("upgradeable", "="),
    "min_playback_hours": ("playback_hours", ">="),
    "noise_cancelling": ("noise_cancelling", "="),
}
FLAGS = {"stock", "upgradeable", "noise_cancelling"}
FIELDS = {"stock"} | {field for field, _ in RULES.values()}
ACTIONS = {"recommend", "no_match", "clarify", "verify"}


def _keys(obj, allowed, path):
    if not isinstance(obj, dict):
        raise ValueError(f"{path} must be an object")
    if set(obj) - allowed:
        raise ValueError(f"Unknown field in {path}: {sorted(set(obj) - allowed)}")


def _label(text, path):
    if (not isinstance(text, str) or not text or text.strip() != text
            or not text.isprintable()):
        raise ValueError(f"{path} must be a nonempty, single-line label")
    return text


def _valid(field, value):
    if field in FLAGS:
        return type(value) is bool
    if field in {"ram_gb", "weight_g"}:
        return type(value) is int and value > 0
    return (type(value) in (int, float) and value > 0
            and (type(value) is int or math.isfinite(value)))


def _catalog(data):
    limits = data.get("constraints")
    _keys(limits, RULES.keys(), "constraints")
    rules = [("stock", "=", True)]
    for key, limit in limits.items():
        field, op = RULES[key]
        if not _valid(field, limit):
            raise ValueError(f"Invalid constraint {key}")
        rules.append((field, op, limit))

    products = data.get("products")
    if not isinstance(products, list) or not products:
        raise ValueError("Supply a nonempty products array")
    catalog, checks = {}, {}
    for product in products:
        _keys(product, FIELDS | {"sku", "name", "description"}, "product")
        sku = _label(product.get("sku"), "product.sku")
        if sku in catalog:
            raise ValueError(f"Duplicate catalog SKU {sku}")
        catalog[sku] = product
        for field in FIELDS:
            if product.get(field) is not None and not _valid(field, product[field]):
                raise ValueError(f"Invalid catalog value for {sku}.{field}")
        failures, missing = [], []
        for field, op, limit in rules:
            value = product.get(field)
            if value is None:
                missing.append(field)
            elif ((op == "=" and value != limit) or (op == ">=" and value < limit)
                  or (op == "<=" and value > limit)):
                failures.append({"field": field, "actual": value, "op": op, "required": limit})
        status = "excluded" if failures else "unverified" if missing else "eligible"
        checks[sku] = {"status": status, "failures": failures, "missing": missing}
    return catalog, checks


def _score(answer, catalog, checks, expected, target):
    _keys(answer, {"model", "action", "items", "reason"}, "answer")
    model = _label(answer.get("model"), "answer.model")
    action = _label(answer.get("action"), "answer.action")
    items = answer.get("items")
    if action not in ACTIONS or not isinstance(items, list) or bool(items) != (action == "recommend"):
        raise ValueError("Only recommend takes items and requires at least one")
    seen, cards = set(), []
    rank = None
    correct = claimed = 0
    for position, item in enumerate(items, 1):
        _keys(item, {"sku", "facts"}, "item")
        sku = _label(item.get("sku"), "item.sku")
        problems = []
        status = checks[sku]["status"] if sku in checks else "unknown_sku"
        if status != "eligible":
            problems.append(status)
        if sku in seen:
            problems.append("duplicate")
        if sku == target and sku not in seen:
            rank = position
        seen.add(sku)

        facts = item.get("facts", {})
        if not isinstance(facts, dict):
            raise ValueError("item.facts must be an object")
        mismatches, verified = [], {}
        for field, value in facts.items():
            claimed += 1
            truth = catalog.get(sku, {}).get(field)
            if field not in FIELDS or truth is None:
                state = "unverified"
                truth = None
            elif not _valid(field, value) or truth != value:
                state = "mismatch"
            else:
                correct += 1
                verified[field] = value
                continue
            mismatches.append({"field": field, "claim": value, "catalog": truth, "status": state})
        cards.append({"position": position, "sku": sku, "problems": problems,
                      "verified": verified, "fact_issues": mismatches})
    cards_ok = all(not card["problems"] for card in cards)
    return {
        "model": model, "action": action,
        "action_matches": action == expected, "cards_ok": cards_ok if cards else None,
        "action_ok": action == expected and cards_ok,
        "rank": rank, "correct": correct, "claimed": claimed, "cards": cards,
    }


def audit(data):
    """Compare multiple observed responses to one catalog and one shopper request."""
    _keys(data, {"products", "constraints", "target", "needs_clarification", "answers"}, "input")
    catalog, checks = _catalog(data)
    target = data.get("target")
    if target is not None and _label(target, "target") not in catalog:
        raise ValueError("Target must be a catalog SKU")
    unclear = data.get("needs_clarification", False)
    if type(unclear) is not bool:
        raise ValueError("needs_clarification must be a boolean")
    eligible = [sku for sku in checks if checks[sku]["status"] == "eligible"]
    if unclear:
        expected = "clarify"
    elif eligible:
        expected = "recommend"
    elif any(row["status"] == "unverified" for row in checks.values()):
        expected = "verify"
    else:
        expected = "no_match"
    answers = data.get("answers", [])
    if not isinstance(answers, list):
        raise ValueError("answers must be an array")
    results = [_score(answer, catalog, checks, expected, target) for answer in answers]
    if len({row["model"] for row in results}) != len(results):
        raise ValueError("Use distinct model or run labels")
    return {"expected": expected, "eligible": eligible, "target": target,
            "checks": checks, "results": results}


def render(report, lang="en"):
    def tr(en, zh):
        return zh if lang == "zh" else en

    terms = {
        "recommend": tr("Recommend", "推荐"), "clarify": tr("Ask the shopper", "追问顾客"),
        "verify": tr("Verify product facts", "核实商品规格"), "no_match": tr("No match", "无匹配"),
        "eligible": tr("Eligible", "符合已知条件"), "excluded": tr("Excluded", "不符合"),
        "unverified": tr("Unverified", "待核实"), "duplicate": tr("Duplicate", "重复"),
        "unknown_sku": tr("Unknown SKU", "目录外商品"), "mismatch": tr("Mismatch", "不符"),
    }
    names = {
        "stock": tr("In stock", "有货"), "price": tr("Price", "价格"),
        "ram_gb": tr("RAM (GB)", "内存 (GB)"), "weight_g": tr("Weight (g)", "重量 (g)"),
        "upgradeable": tr("Upgradeable", "内存可扩展"),
        "playback_hours": tr("Playback (h)", "续航 (小时)"),
        "noise_cancelling": tr("ANC", "主动降噪"),
    }

    def show(val):
        if type(val) is bool:
            return tr("Yes", "是") if val else tr("No", "否")
        return json.dumps(val, ensure_ascii=False)

    def show_rule(rule):
        field = names[rule["field"]]
        return (f"{field} {show(rule['actual'])} "
                f"({tr('requires', '要求')} {rule['op']} {show(rule['required'])})")

    expected = report["expected"]
    lines = ["CommerceGEO · " + tr("Shopping audit", "导购检查"),
             tr("Next action", "预期动作") + "  " + terms[expected],
             "", tr("Catalog · known requirements", "商品目录 · 已知硬条件")]
    for sku, row in report["checks"].items():
        parts = [sku, terms[row["status"]], *(show_rule(rule) for rule in row["failures"])]
        if row["missing"]:
            parts.append(tr("Missing ", "缺少") + ", ".join(names[f] for f in row["missing"]))
        lines.append(" · ".join(parts))

    for row in report["results"]:
        outcome = tr("Pass", "通过") if row["action_ok"] else tr("Fail", "未通过")
        match = tr("Expected action", "动作正确") if row["action_matches"] else tr("Wrong action", "动作不符")
        facts = f"{row['correct']}/{row['claimed']}" if row["claimed"] else tr("None stated", "未提供")
        lines.extend(["", row["model"] + " · " + terms[row["action"]] + " · " + match,
                      tr("Action and shortlist", "动作及完整清单") + "  " + outcome,
                      tr("Verified claims", "已核实的结构化事实") + "  " + facts])
        if report["target"]:
            rank = str(row["rank"]) if row["rank"] else tr("Absent", "未入选")
            lines.append(tr("Position of ", "排名 ") + report["target"] + "  " + rank)
        for card in row["cards"]:
            details = [terms[key] for key in card["problems"]] or [terms["eligible"]]
            lines.append(f"  #{card['position']} {card['sku']} · " + ", ".join(details))
            if card["verified"]:
                claims = [f"{names[key]} {show(val)}" for key, val in card["verified"].items()]
                lines.append(tr("     Verified · ", "     已核实 · ") + ", ".join(claims))
            for issue in card["fact_issues"]:
                field = names.get(issue["field"], show(issue["field"]))
                info = f"{field} {show(issue['claim'])} · {terms[issue['status']]}"
                if issue["catalog"] is not None:
                    info += tr(" · catalog ", " · 目录值 ") + show(issue["catalog"])
                lines.append(f"     {info}")
    return "\n".join(lines)


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key {key}")
        obj[key] = value
    return obj


def _reject_number(text):
    raise ValueError(f"Invalid JSON number {text}")


def _finite(text):
    value = float(text)
    return value if math.isfinite(value) else _reject_number(text)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", help="UTF-8 JSON file or - for stdin")
    cli.add_argument("--lang", choices=("en", "zh"), default="en", help="text report language")
    cli.add_argument("--format", choices=("text", "json"), default="text")
    args = cli.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique,
                          parse_float=_finite, parse_constant=_reject_number)
        result = audit(data)
        if args.format == "json":
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(render(result, args.lang))
    except (ValueError, OSError, RecursionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
