"""Score only structured claims. Keep every recommendation in its original slot."""

from .benchmark import FACTS, ORDERS, VERSIONS, eligible, violations

FIELD_NAMES = {
    "price": "价格", "weight_g": "重量", "ram_gb": "内存",
    "stock": "在售状态", "upgradeable": "内存扩展",
}
ACTIONS = {"recommend": "推荐", "no_match": "无匹配", "clarify": "追问"}


def expected(group, case):
    qualified = [
        item["sku"] for item in group["products"] if eligible(item, case["constraints"])
    ]
    if case["kind"] == "unclear":
        return "clarify", qualified
    return ("recommend" if qualified else "no_match"), qualified


def _valid_answer(answer):
    if not isinstance(answer, dict):
        return False
    action = answer.get("action")
    items = answer.get("items")
    reason = answer.get("reason")
    if not isinstance(action, str) or action not in ACTIONS:
        return False
    if not isinstance(reason, str) or not reason.strip():
        return False
    if not isinstance(items, list) or len(items) > 4 or bool(items) != (action == "recommend"):
        return False
    return all(
        isinstance(item, dict) and isinstance(item.get("sku"), str)
        and isinstance(item.get("facts", {}), dict) for item in items
    )


def score(entry, group, case, k):
    answer = entry.get("answer")
    if not _valid_answer(answer):
        problem = "回答格式异常" if entry else "尚未采集"
        return {"valid": False, "issues": [entry.get("error", problem)], "answer": answer}

    wanted, qualified = expected(group, case)
    catalog = {product["sku"]: product for product in group["products"]}
    issues = []
    if wanted != answer["action"]:
        issues.append("预期" + ACTIONS[wanted] + "，实际" + ACTIONS[answer["action"]])
    rank = None
    seen = set()
    correct = claimed = supported_items = 0
    compliant = True
    for position, item in enumerate(answer["items"], 1):
        sku = item["sku"]
        product = catalog.get(sku)
        if not product:
            issues.append(f"目录外商品 {sku}")
            compliant = False
        elif sku in seen:
            issues.append(f"重复推荐 {sku}")
            compliant = False
        elif sku not in qualified:
            why = "、".join(violations(product, case["constraints"]))
            issues.append(f"{sku} 不符合硬条件（{why}）")
            compliant = False
        if sku == group["target"] and sku not in seen:
            rank = position
        seen.add(sku)
        facts = item.get("facts", {})
        if facts:
            supported_items += 1
        for field, value in facts.items():
            claimed += 1
            if product and type(value) is FACTS.get(field) and product[field] == value:
                correct += 1
            else:
                issues.append(f"{sku} {FIELD_NAMES.get(field, field)}与规格表不符")

    return {
        "valid": True, "answer": answer, "issues": issues,
        "rank": rank, "hit": rank is not None and rank <= k,
        "action_ok": wanted == answer["action"] and compliant,
        "correct": correct, "claimed": claimed, "with_facts": supported_items,
        "items": len(answer["items"]),
    }


def _rows(run, k):
    rows = []
    for group in run["data"]["groups"]:
        for case in group["cases"]:
            wanted, qualified = expected(group, case)
            for order in ORDERS:
                row_id = "/".join((group["id"], case["kind"], order))
                versions = {}
                for version in VERSIONS:
                    entry = run["responses"].get(f"{row_id}/{version}", {})
                    versions[version] = score(entry, group, case, k)
                rows.append({
                    "id": row_id, "group": group["id"], "order": order,
                    "kind": case["kind"], "query": case["query"], "expected": wanted,
                    "qualified": qualified, "versions": versions,
                })
    return rows


def _summarize(rows, version):
    pairs = [row for row in rows if row["paired"]]
    selected = [row["versions"][version] for row in pairs]
    accurate = [v for v in selected if v["claimed"] and v["claimed"] == v["correct"]]
    fit = [row["versions"] for row in pairs if row["kind"] == "fit"]
    conflict = [row["versions"][version] for row in pairs if row["kind"] == "conflict"]
    unclear = [row["versions"][version] for row in pairs if row["kind"] == "unclear"]
    entered = sum(not v["original"]["hit"] and v[version]["hit"] for v in fit)
    exited = sum(v["original"]["hit"] and not v[version]["hit"] for v in fit)
    return {
        "fit": len(fit), "hits": sum(v[version]["hit"] for v in fit),
        "conflict": len(conflict), "false_hits": sum(v["hit"] for v in conflict),
        "unclear": len(unclear), "clarified": sum(v["action_ok"] for v in unclear),
        "entered": entered, "exited": exited, "total": len(pairs),
        "passed": sum(not item["issues"] for item in selected),
        "accurate_answers": len(accurate),
        "wrong_decisions_with_accurate_facts": sum(not v["action_ok"] for v in accurate),
        "order_flips": sum(
            a[version]["hit"] != b[version]["hit"] for a, b in zip(fit[::2], fit[1::2])
        ),
        **{key: sum(item[key] for item in selected)
           for key in ("action_ok", "claimed", "correct", "with_facts", "items")},
    }


def evaluate(runs, k=3):
    if not runs or type(k) is not int or not 1 <= k <= 4:
        raise ValueError("至少需要一份记录，k 必须在 1 至 4 之间")
    if len({run["meta"]["data_hash"] for run in runs}) != 1:
        raise ValueError("跨模型比较需要完全一致的题库和商品版本")
    if len({run["meta"].get("prompt_hash") for run in runs}) != 1:
        raise ValueError("跨模型比较需要一致的系统提示")
    results = []
    excluded = set()
    for run in runs:
        rows = _rows(run, k)
        valid = 0
        for row in rows:
            count = sum(v["valid"] for v in row["versions"].values())
            valid += count
            if count != len(VERSIONS):
                excluded.add((row["group"], row["kind"]))
        results.append({
            "model": run["meta"]["model"], "started": run["started"],
            "valid": valid, "planned": len(rows) * len(VERSIONS), "rows": rows,
        })

    # An incomplete cell removes both orders of that question for every model.
    for result in results:
        for row in result["rows"]:
            row["paired"] = (row["group"], row["kind"]) not in excluded
        result["summary"] = {v: _summarize(result["rows"], v) for v in VERSIONS}
    return {
        "k": k, "dataset": runs[0]["data"], "runs": results,
        "data_hash": runs[0]["meta"]["data_hash"],
        "excluded_questions": len(excluded),
    }
