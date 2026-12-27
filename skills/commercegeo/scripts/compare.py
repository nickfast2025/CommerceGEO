"""Compare checked catalog snapshots and captured answers without inferring causes."""

if __package__:
    from .audit import DETAILS, RULES, _show
    from .history import validate_time
else:
    from audit import DETAILS, RULES, _show
    from history import validate_time


STATUS = {"eligible": "符合条件", "excluded": "不符合", "unverified": "待核实"}
ACTION = {"recommend": "列出商品", "clarify": "追问买家", "verify": "核实资料", "no_match": "无匹配"}
VERDICT = {"pass": "已检查项通过", "review": "需要核实", "block": "需要修正"}
MATCH = {"match": "一致", "mismatch": "不一致", "unverified": "待核实"}


def _row(sku, field, left, right):
    return {"sku": sku, "field": field, "before": left, "after": right}


def _value(field, value):
    if value is None:
        return "缺资料"
    if field == "stock":
        return "有货" if value else "无货"
    if type(value) is bool:
        return "是" if value else "否"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _servings(product):
    lo, hi = product.get("min_people"), product.get("max_people")
    if lo is None and hi is None:
        return "缺资料"
    if lo is None:
        return f"最多 {hi} 人，下限待核实"
    if hi is None:
        return f"最少 {lo} 人，上限待核实"
    return f"{lo}–{hi} 人" if lo != hi else f"{lo} 人"


def _catalog_rows(sku, a, b, a_check, b_check, constraints, *, only_changes):
    """Show each actual fact once, next to its required limit if applicable."""
    limits = {"stock": "需有货"}
    for key, value in constraints.items():
        for field, op in RULES[key]:
            if op == "=":
                limits[field] = "需支持" if value else "要求不支持"
            else:
                sign = {"<=": "≤", ">=": "≥"}[op]
                limits[field] = f"{sign} {_value(field, value)}"

    if not only_changes or a_check["status"] != b_check["status"]:
        yield _row(sku, "已知条件", STATUS[a_check["status"]], STATUS[b_check["status"]])
    for field, (_, name, _, _) in DETAILS.items():
        if field == "max_people":
            continue
        if field == "min_people":
            name = "适用人数"
            rule = f"需 {constraints['people']} 人" if "people" in constraints else ""
            left, right = _servings(a), _servings(b)
        else:
            rule = limits.get(field, "")
            left, right = _value(field, a.get(field)), _value(field, b.get(field))
        if left == right and (only_changes or (not rule and left == "缺资料")):
            continue
        yield _row(sku, f"{name}（{rule}）" if rule else name, left, right)


def _positions(answer):
    # Never renumber the list after excluding invalid cards or duplicates.
    first = {}
    for card in answer["cards"]:
        first.setdefault(card["sku"], card)
    return first


def _observations(answer, card):
    if not card:
        return {"首次排名": "未入选" if answer["action"] == "recommend" else "未列清单"}
    link = card.get("landing", {})
    values = {"首次排名": f"第 {card['position']} 名"}
    if card["claim_status"] != "not_checked":
        store = "offer_status" in link or card.get("offer_unobserved")
        values["推荐参数核验" if store else "推荐参数与目录"] = MATCH[card["claim_status"]]
    if "price" in card["verified"]:
        values["推荐价"] = _value("price", card["verified"]["price"])
    for issue in card["fact_issues"]:
        if issue["field"] == "price":
            values["推荐价"] = _show(issue["claim"], "zh")
    if link:
        values["落地 SKU"] = link["sku"]
        values["跳转规格"] = "一致" if link["matches"] else "跳错款"
        if "offer_status" in link:
            values["落地店铺"] = link["seller"] or "未采集"
            values["店铺报价"] = _value("price", link["offer_price"])
            values["店铺库存"] = _value("stock", link["offer_stock"])
            values["店铺核验"] = {"match": "一致", "sold_out": "无货", "over_budget": "超预算",
                                  "price_mismatch": "报价不一致", "unverified": "待核实"}[link["offer_status"]]
        if link["observed_price"] is not None:
            values["落地价"] = _value("price", link["observed_price"])
            label = "落地价与店铺报价" if "offer_status" in link else "落地价与落地款目录价"
            values[label] = MATCH[link["price_status"]]
    return values


def _answer_rows(sku, model, left, right, *, only_changes):
    def missing(values):
        rank = values["首次排名"]
        return rank if rank in ("未入选", "未列清单") else "未采集"

    for field in dict.fromkeys([*left, *right]):
        a, b = left.get(field, missing(left)), right.get(field, missing(right))
        if not only_changes or field == "首次排名" or a != b:
            yield _row(sku, f"{model} · {field}", a, b)


def _products(result):
    # SKU-level prices have no single meaning across multiple sellers.
    offered = {o["sku"] for o in result["payload"].get("offers", [])}
    return {p["sku"]: (dict(p, price=None, stock=None) if p["sku"] in offered else p)
            for p in result["payload"]["products"]}


def _offer_changes(before, after):
    old, new = ({(o["sku"], o["seller"]): o for o in payload.get("offers", [])}
                for payload in (before, after))
    for key in dict.fromkeys([*old, *new]):
        sku, seller = key
        for field, name in (("price", "报价"), ("stock", "库存")):
            a, b = (_value(field, snapshot[key].get(field)) if key in snapshot else "未采集"
                    for snapshot in (old, new))
            if a != b:
                yield _row(sku, f"{seller} · {name}", a, b)


def _skip(message):
    return {"rows": [], "notes": [message]}


def changes(baseline, current):
    """Match observed results by label and SKU, independent of a selected target."""
    before, after = baseline["payload"], current["payload"]
    if baseline["warnings"] or current["warnings"]:
        return _skip("有输入未识别，请先核实两个版本的警告，再比较。")
    if before.get("needs_clarification") or after.get("needs_clarification"):
        return _skip("买家需求仍需澄清，请确认后再比较。")
    if before["constraints"] != after["constraints"]:
        return _skip("两次买家条件不同，请在相同条件下重新检查。")
    if (baseline.get("currency") and current.get("currency")
            and baseline["currency"] != current["currency"]):
        return _skip("两次价格的币种不同，请统一币种后再比较。")

    if baseline.get("source") != current.get("source"):
        return _skip("采集来源不同或缺失，请使用相同渠道的记录复测。")
    start, end = baseline.get("observed_at"), current.get("observed_at")
    if (start or end) and (not start or not end or validate_time(start) >= validate_time(end)):
        return _skip("请核对两次采集时间。复测记录应晚于原始记录，且两次都应带时区。")

    a, b = _products(baseline), _products(current)
    reports = baseline["report"], current["report"]
    rows, notes = list(_offer_changes(before, after)), []
    for sku in dict.fromkeys([*a, *b]):
        if sku not in a or sku not in b:
            rows.append(_row(sku, "商品目录", "在目录中" if sku in a else "未收录",
                             "在目录中" if sku in b else "未收录"))
        else:
            rows.extend(_catalog_rows(sku, a[sku], b[sku], reports[0]["checks"][sku],
                                      reports[1]["checks"][sku], before["constraints"],
                                      only_changes=True))
    if not rows:
        notes.append("已检查的商品参数和适配结果没有变化。")

    old, new = ({r["model"]: r for r in report["results"]} for report in reports)
    if a.keys() != b.keys():
        notes.append("两次商品范围不同，仅列出目录差异，无法比较排名。")
    elif not old or not new:
        when = "两次均" if not old and not new else "修改前" if not old else "本次"
        notes.append(f"{when}未采集 AI 回答，仅比较商品资料。未采集不能算作未入选。")
    else:
        if list(a) != list(b):
            notes.append("目录顺序发生变化，复测时请保持候选顺序一致。")
        targets = [p["target"] for p in (before, after) if p.get("target")]
        for model in dict.fromkeys([*old, *new]):
            if model not in old or model not in new:
                when = "修改前" if model not in old else "本次"
                notes.append(f"{model} 在{when}未采集，无法比较该回答。")
                continue
            x, y = old[model], new[model]
            if x["action"] != y["action"]:
                rows.append(_row("整份回答", f"{model} · 回答方式",
                                 ACTION[x["action"]], ACTION[y["action"]]))
            if x["verdict"] != y["verdict"]:
                rows.append(_row("整份回答", f"{model} · 已提供证据的核验",
                                 VERDICT[x["verdict"]], VERDICT[y["verdict"]]))
            left, right = _positions(x), _positions(y)
            for sku in dict.fromkeys([*left, *right, *targets]):
                rows.extend(_answer_rows(sku, model, _observations(x, left.get(sku)),
                                         _observations(y, right.get(sku)), only_changes=True))
        old_answers, new_answers = ({r["model"]: r for r in p["answers"]} for p in (before, after))
        if old_answers == new_answers:
            notes.append("两次回答内容相同。若沿用旧回答，只能复核原清单，请重新采集后再评估推荐变化。")
        if any(r["after"] == "未采集" for r in rows):
            notes.append("本次缺少部分推荐或落地页记录，不能据此认定原问题已解决。")
        notes.append("排名和跳转按每款首次出现的卡片记录。请核实两次使用同一模型和问法，变化无法证明原因。")
    notes.append("比较价格前请确认币种、市场和促销条件一致。")
    return {"rows": rows, "notes": notes}


def rivals(result, target, rival):
    """Compare two explicitly chosen SKUs. The caller labels columns with their IDs."""
    products = _products(result)
    if target == rival or any(not isinstance(s, str) or s not in products for s in (target, rival)):
        raise ValueError("请选择目录中的两个不同 SKU。")
    if result["warnings"]:
        return _skip("有输入未识别，请先核实警告，再进行竞品对比。")
    if result["payload"].get("needs_clarification"):
        return _skip("请先向买家确认需求，再比较两款商品。")
    report = result["report"]
    checks = report["checks"]
    rows = list(_catalog_rows("两款", products[target], products[rival], checks[target],
                              checks[rival], result["payload"]["constraints"], only_changes=False))
    notes = []
    for answer in report["results"]:
        cards = _positions(answer)
        rows.extend(_answer_rows("两款", answer["model"], _observations(answer, cards.get(target)),
                                 _observations(answer, cards.get(rival)), only_changes=False))
    if not report["results"]:
        notes.append("未采集 AI 回答，只能比较商品资料，无法判断排名。")
    else:
        notes.append("排名和跳转只取各款首次出现的卡片。仅凭这些差异无法判断 AI 选择某款的原因。")
    for sku in (target, rival):
        for task in report["suggestions"]:
            if task["sku"] != sku:
                continue
            if task["kind"] in {"missing_required", "constraint_failure"}:
                notes.append(f"{sku} · {task['zh']}")
            elif task["kind"] in {"wrong_landing", "price_mismatch"} or task["kind"].startswith("offer_"):
                notes.append(f"{task['model']} · {sku} 第 {task['position']} 张卡 · {task['zh']}")
    if any("by_seller" in checks[sku] for sku in (target, rival)):
        notes.append("多店商品的价格与库存按具体落地店铺核对，未记录店铺时不能用其他店铺的报价替代。")
    if checks[target]["status"] == checks[rival]["status"] == "eligible":
        notes.append("两款均满足已知条件。请在同一问法下复测，并核对实际跳转的规格和价格。")
    return {"rows": rows, "notes": notes}
