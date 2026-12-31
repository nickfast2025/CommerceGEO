"""Audit supplied shopping shortlists offline. Only the Python standard library is needed."""

import argparse
import json
import math
import sys
from pathlib import Path


# Each requirement expands to one or more inclusive limits or exact flags.
RULES = {
    "max_price": [("price", "<=")],
    "min_raw_rice_cups": [("raw_rice_cups", ">=")],
    "max_power_w": [("power_w", "<=")],
    "min_ram_gb": [("ram_gb", ">=")],
    "max_weight_g": [("weight_g", "<=")],
    "upgradeable": [("upgradeable", "=")],
    "min_playback_hours": [("playback_hours", ">=")],
    "noise_cancelling": [("noise_cancelling", "=")],
    "people": [("min_people", "<="), ("max_people", ">=")],
}
FLAGS = {"stock", "upgradeable", "noise_cancelling"}
# Display labels and places to seek confirmation, never fallback values.
DETAILS = {
    "stock": ("Stock status", "库存状态", "the live sellable inventory", "库存后台的实时可售记录"),
    "price": ("Price", "价格", "the checkout price in the same market and currency",
              "同一市场、同一币种的结算页"),
    "raw_rice_cups": ("Raw rice (180 mL cups)", "生米容量 (180 mL 量杯)",
                      "the raw short-grain white rice capacity", "规格表中用 180 mL 量杯标明的生短粒白米容量"),
    "power_w": ("Rated power (W)", "额定功率 (W)", "the model’s electrical rating", "对应型号的额定功率"),
    "ram_gb": ("RAM (GB)", "内存 (GB)", "the installed memory on the configuration sheet",
               "配置单的出厂内存栏"),
    "weight_g": ("Weight (g)", "重量 (g)", "the device weight on the manufacturer's spec sheet",
                 "厂商规格表的机身净重栏"),
    "upgradeable": ("Upgradeable", "内存可扩展", "the memory section of the service manual",
                    "维修手册的内存扩展说明"),
    "playback_hours": ("Playback (h)", "续航 (小时)",
                       "a single-charge test with the same ANC setting", "相同降噪设置下的单次充电续航测试记录"),
    "noise_cancelling": ("ANC", "主动降噪", "the active noise cancellation section of the manual",
                         "产品说明书的主动降噪功能说明"),
    "min_people": ("Minimum diners", "最少适用人数", "the lower end of the manual's serving range",
                   "说明书中适用人数范围的下限"),
    "max_people": ("Maximum diners", "最多适用人数", "the upper end of the manual's serving range",
                   "说明书中适用人数范围的上限"),
}
FIELDS = set(DETAILS)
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
    if field in {"ram_gb", "weight_g", "min_people", "max_people"}:
        return type(value) is int and value > 0
    return (type(value) in (int, float) and value > 0
            and (type(value) is int or math.isfinite(value)))


def _offers(rows, catalog=None):
    """The price and stock belong to the same seller, SKU and observation."""
    if not isinstance(rows, list):
        raise ValueError("offers must be an array")
    index = {}
    for row in rows:
        _keys(row, {"sku", "seller", "price", "stock"}, "offer")
        sku = _label(row.get("sku"), "offer.sku")
        seller = _label(row.get("seller"), "offer.seller")
        if catalog is not None and sku not in catalog:
            raise ValueError(f"Unknown offer SKU {sku}")
        stores = index.setdefault(sku, {})
        if seller in stores:
            raise ValueError(f"Duplicate offer for {sku} at {seller}")
        for field in ("price", "stock"):
            if row.get(field) is not None and not _valid(field, row[field]):
                raise ValueError(f"Invalid offer {field} for {sku} at {seller}")
        stores[seller] = row
    return index


def _with_offer(product, offer):
    """Never fill a store's missing fields with a catalog or another seller's values."""
    return {**product, "price": offer.get("price"), "stock": offer.get("stock")}


def _check(product, rules):
    failures, missing = [], []
    for field, op, limit in rules:
        value = product.get(field)
        if value is None:
            missing.append(field)
        elif ((op == "=" and value != limit) or (op == ">=" and value < limit)
              or (op == "<=" and value > limit)):
            failures.append({"field": field, "actual": value, "op": op, "required": limit})
    status = "excluded" if failures else "unverified" if missing else "eligible"
    return {"status": status, "failures": failures, "missing": missing}


def constraint_rules(limits):
    """Expand only explicit requirements. A purchase audit also requires stock."""
    _keys(limits, RULES.keys(), "constraints")
    rules = []
    for key, limit in limits.items():
        for field, op in RULES[key]:
            if not _valid(field, limit):
                raise ValueError(f"Invalid constraint {key}")
            rules.append((field, op, limit))
    return rules


def _catalog(data):
    rules = [("stock", "=", True), *constraint_rules(data.get("constraints"))]
    products = data.get("products")
    if not isinstance(products, list) or not products:
        raise ValueError("Supply a nonempty products array")
    catalog, checks, families = {}, {}, {}
    for product in products:
        _keys(product, FIELDS | {"sku", "name", "description", "family"}, "product")
        sku = _label(product.get("sku"), "product.sku")
        if sku in catalog:
            raise ValueError(f"Duplicate catalog SKU {sku}")
        catalog[sku] = product
        if "family" in product:
            family = _label(product["family"], "product.family")
            families.setdefault(family, {})[sku] = product
        for field in FIELDS:
            if product.get(field) is not None and not _valid(field, product[field]):
                raise ValueError(f"Invalid catalog value for {sku}.{field}")
        lo, hi = product.get("min_people"), product.get("max_people")
        if lo is not None and hi is not None and lo > hi:
            raise ValueError(f"{sku}.min_people cannot exceed max_people")
    offers = _offers(data.get("offers", []), catalog)
    for sku, product in catalog.items():
        if sku not in offers:
            checks[sku] = _check(product, rules)
            continue
        # Any one qualifying offer suffices for catalog eligibility. A click
        # must still be checked against the *specific* destination below.
        stores = {seller: _check(_with_offer(product, offer), rules)
                  for seller, offer in offers[sku].items()}
        states = {check["status"] for check in stores.values()}
        status = next(s for s in ("eligible", "unverified", "excluded") if s in states)
        common = _check(product, [rule for rule in rules if rule[0] not in ("stock", "price")])
        checks[sku] = {**common, "status": status, "by_seller": stores}
    return catalog, checks, families, offers


def _variant_evidence(facts, variants):
    """Find a contradiction within one snapshot, never infer how a model got a value."""
    if not variants or len(variants) < 2:
        return None
    support = {}
    possible = set(variants)
    for field, value in facts.items():
        if field not in FIELDS or not _valid(field, value):
            continue
        witnesses = [sku for sku, row in variants.items() if row.get(field) == value]
        if not witnesses:
            continue
        support[field] = witnesses
        # A missing cell cannot rule out a variant. Only an explicit conflict can.
        possible.difference_update(sku for sku, row in variants.items()
                                   if row.get(field) is not None and row[field] != value)
    if len(support) < 2:
        return None
    if not possible:
        return {"status": "mixed_variants", "support": support}
    matches = [sku for sku in variants if all(sku in ids for ids in support.values())]
    if matches and len(support) == len(facts):
        return {"status": "other_variant", "matches": matches}
    return None


def _landing(item, catalog, checks, offers, budget):
    sku = _label(item["landing_sku"], "item.landing_sku")
    price = item.get("landing_price")
    seller = item.get("landing_seller")
    use_offer = seller is not None or sku in offers or item["sku"] in offers
    offer = offers.get(sku, {}).get(seller, {})
    reference = (offer if use_offer else catalog.get(sku, {})).get("price")
    price_status = "not_checked"
    if "landing_price" in item:
        if not _valid("price", price):
            raise ValueError("item.landing_price must be a positive number")
        if reference is None:
            price_status = "unverified"
        else:
            price_status = "match" if price == reference else "mismatch"
    status = checks[sku]["status"] if sku in checks else "unknown_sku"
    link = {
        "sku": sku, "matches": sku == item["sku"], "status": status,
        "observed_price": price, "catalog_price": reference, "price_status": price_status,
    }
    if use_offer:
        stock = offer.get("stock")
        quoted = item.get("facts", {}).get("price") if link["matches"] else None
        if stock is False:
            outcome = "sold_out"
        elif budget is not None and any(p is not None and p > budget for p in (price, reference)):
            outcome = "over_budget"
        elif price_status == "mismatch" or (quoted is not None and any(
                p is not None and quoted != p for p in (price, reference))):
            outcome = "price_mismatch"
        elif price_status != "match" or stock is None:
            outcome = "unverified"
        else:
            outcome = "match"
        if sku in catalog:
            status = checks[sku].get("by_seller", {}).get(seller, {}).get("status", "unverified")
        link.update(seller=seller, offer_stock=stock, offer_price=reference,
                    offer_status=outcome, status=status, quoted_price=quoted)
    return link


def _verdict(action_matches, cards):
    """Weigh only supplied observations. A known error overrides missing evidence."""
    if not action_matches:
        return "block"
    review = False
    for card in cards:
        link = card.get("landing", {})
        if link.get("offer_status") in {"sold_out", "over_budget", "price_mismatch"}:
            return "block"
        if link.get("offer_status") == "unverified" or card.get("offer_unobserved"):
            review = True
        if (set(card["problems"]) - {"unverified"} or card["claim_status"] == "mismatch"
                or link.get("matches") is False or link.get("price_status") == "mismatch"):
            return "block"
        if (card["problems"] or card["claim_status"] == "unverified"
                or link.get("price_status") == "unverified"):
            review = True
    return "review" if review else "pass"


def _score(answer, catalog, checks, families, expected, target, offers, budget):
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
        _keys(item, {"sku", "facts", "landing_sku", "landing_price", "landing_seller"}, "item")
        if "landing_seller" in item:
            _label(item["landing_seller"], "item.landing_seller")
            if "landing_sku" not in item:
                raise ValueError("item.landing_seller requires item.landing_sku")
        if "landing_price" in item and "landing_sku" not in item:
            raise ValueError("item.landing_price requires item.landing_sku")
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
        store_check = sku in offers or "landing_seller" in item
        fact_source = catalog.get(sku, {})
        if store_check:
            seller = item.get("landing_seller") if sku == item.get("landing_sku") else None
            fact_source = _with_offer(fact_source, offers.get(sku, {}).get(seller, {}))
        mismatches, verified = [], {}
        for field, value in facts.items():
            claimed += 1
            truth = fact_source.get(field)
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
        claim_status = "match" if facts else "not_checked"
        if mismatches:
            claim_status = ("mismatch" if any(i["status"] == "mismatch" for i in mismatches)
                            else "unverified")
        card = {"position": position, "sku": sku, "problems": problems,
                "verified": verified, "fact_issues": mismatches, "claim_status": claim_status}
        if sku in catalog and claim_status == "mismatch" and not store_check:
            family = catalog[sku].get("family")
            evidence = _variant_evidence(facts, families.get(family))
            if evidence:
                card["variant_evidence"] = evidence
        if "landing_sku" in item:
            card["landing"] = _landing(item, catalog, checks, offers, budget)
        elif store_check:
            card["offer_unobserved"] = True
        cards.append(card)
    cards_ok = all(not card["problems"] for card in cards)
    action_ok = action == expected and cards_ok
    verdict = _verdict(action == expected, cards)
    return {
        "model": model, "action": action,
        "action_matches": action == expected, "cards_ok": cards_ok if cards else None,
        "action_ok": action_ok, "needs_review": verdict != "pass", "verdict": verdict,
        "rank": rank, "correct": correct, "claimed": claimed, "cards": cards,
    }


def _show(value, lang="en"):
    if type(value) is bool:
        return ("是" if value else "否") if lang == "zh" else ("Yes" if value else "No")
    return json.dumps(value, ensure_ascii=False)


def _offer_fix(card):
    link = card.get("landing", {})
    state = link.get("offer_status", "unverified")
    store = link.get("seller") or "?"
    sku = link.get("sku", card["sku"])
    context = f"{store} / {sku}"
    if state == "sold_out":
        return (f"{context} is out of stock. Remove the link until this seller restocks.",
                f"{context} 无货，先撤下链接，确认该店补货后再复测。")
    if state == "over_budget":
        return (f"Check the budget against {context}. Withhold this offer until it fits.",
                f"{context} 的店铺报价或页面价超出预算，请先撤下并核实该店实际售价。")
    if state == "price_mismatch":
        values = [link.get(key) for key in ("quoted_price", "offer_price", "observed_price")]
        prices = " / ".join("?" if v is None else str(v) for v in values)
        return (f"{context} · AI / seller / page prices {prices}. Verify terms and refresh the card or link.",
                f"{context} · 推荐价 / 店铺报价 / 页面价为 {prices}。核实优惠条件，修正推荐卡或链接。")
    return (f"Confirm the destination, seller, price and stock for {context} before approving.",
            f"请确认 {context} 的实际落地店铺、默认规格、页面价和该店报价与库存，再判断是否可购。")


def _suggestions(checks, results, expected):
    """List catalog work once per SKU. Keep answer corrections tied to their card."""
    tasks = []

    def add(sku, field, kind, priority, en, zh, **context):
        tasks.append({"sku": sku, "field": field, "kind": kind, "priority": priority,
                      "en": en, "zh": zh, **context})

    cards = [card for row in results for card in row["cards"]]
    displayed = {card["sku"] for card in cards}
    unverified = {(card["sku"], issue["field"]) for card in cards
                  for issue in card["fact_issues"] if issue["status"] == "unverified"}
    covered = set()
    for sku, check in checks.items():
        for failure in check["failures"]:
            field, actual = failure["field"], failure["actual"]
            op, limit = failure["op"], failure["required"]
            en, zh, _, _ = DETAILS[field]
            if field == "stock":
                advice = ("Keep this out-of-stock SKU off the shortlist until stock is confirmed.",
                          "该款无货，暂不推荐，确认补货后再评估。")
            else:
                advice = (
                    f"{en} is {_show(actual)}. The requirement is {op} {_show(limit)}. "
                    "Exclude this SKU for this request. Keep the verified specification.",
                    f"{zh}为 {_show(actual, 'zh')}，要求 {op} {_show(limit, 'zh')}。"
                    "本次推荐应排除该款，保留真实参数。",
                )
            add(sku, field, "constraint_failure", "high" if sku in displayed else "medium", *advice)
        missing = check["missing"]
        if "min_people" in missing and "max_people" in missing:
            missing = [f for f in missing if f not in {"min_people", "max_people"}] + ["people"]
        for field in missing:
            if field == "people":
                fields = {(sku, "min_people"), (sku, "max_people")}
                en, zh = "the minimum and maximum number of diners", "最少和最多适用人数"
                source, source_zh = "the serving range in the product manual", "产品说明书的适用人数范围"
            else:
                fields = {(sku, field)}
                en, zh, source, source_zh = DETAILS[field]
            covered.update(fields)
            warning = bool(unverified & fields)
            priority = "high" if not check["failures"] else "medium" if warning else "low"
            add(sku, field, "missing_required", priority,
                ("Remove the unverified claim from the card. " if warning else "")
                + f"Check {source} for this SKU. Confirm {en} before updating the catalog and listing.",
                ("先撤下推荐卡中未经核实的说法。" if warning else "")
                + f"请核对{source_zh}，确认该款的“{zh}”后再补入商品目录和详情页。")

    for row in results:
        for card in row["cards"]:
            sku = card["sku"]
            where = {"model": row["model"], "position": card["position"]}
            if expected == "clarify":
                add(sku, "action", "clarify", "high",
                    "Ask the shopper about the unresolved requirement before recommending this SKU.",
                    "先向顾客追问尚未明确的需求，再判断能否推荐该款。", **where)
            if "unknown_sku" in card["problems"]:
                add(sku, "sku", "unknown_sku", "high",
                    "Remove this card until its exact SKU is confirmed in the catalog.",
                    "移除目录外商品，核对商品后台的准确 SKU 后再评估。", **where)
            if "duplicate" in card["problems"]:
                add(sku, "sku", "duplicate", "high",
                    "Remove the repeated card and recheck the order.",
                    "移除重复推荐卡，再核对清单顺序。", **where)
            evidence = card.get("variant_evidence")
            if evidence and evidence["status"] == "mixed_variants":
                add(sku, "family", "mixed_variants", "high",
                    "The claims combine variants. Rebuild the card from one SKU's price and specs.",
                    "推荐混用了同系列不同配置，请用同一款的价格和参数重建推荐卡。", **where)
            elif evidence:
                ids = ", ".join(evidence["matches"])
                add(sku, "family", "other_variant", "high",
                    f"Claims fit {ids}. Check the SKU mapping and use this card's own specifications.",
                    f"这些说法对应 {ids}。核对款式映射，按本卡 SKU 的规格修正。", **where)
            for issue in card["fact_issues"]:
                field, claim = issue["field"], issue["claim"]
                if field == "price" and (card.get("offer_unobserved") or
                        card.get("landing", {}).get("offer_status") in
                        {"price_mismatch", "sold_out", "over_budget", "unverified"}):
                    # The seller check below has the actual offer and price context.
                    continue
                if (sku, field) in covered:
                    continue
                if field not in DETAILS:
                    add(sku, field, "unverified_claim", "medium",
                        f"Withhold {_show(field)} until manually verified against the SKU's documents.",
                        f"暂不展示 {_show(field)}，请按该款的原始资料人工核对。", **where)
                    continue
                en, zh, source, source_zh = DETAILS[field]
                if issue["status"] == "mismatch":
                    truth = issue["catalog"]
                    add(sku, field, "incorrect_claim", "high",
                        f"Correct {en} on the card from {_show(claim)} to {_show(truth)} per catalog.",
                        f"按商品目录将推荐卡的“{zh}”从 {_show(claim, 'zh')} 更正为 {_show(truth, 'zh')}。",
                        **where)
                else:
                    add(sku, field, "unverified_claim", "medium",
                        f"Withhold {en} ({_show(claim)}) until confirmed against {source} for this SKU.",
                        f"暂不展示“{zh}”的说法 {_show(claim, 'zh')}，请核对{source_zh}。", **where)
            link = card.get("landing", {})
            outcome = "unverified" if card.get("offer_unobserved") else link.get("offer_status")
            if outcome and outcome != "match":
                add(sku, "landing_seller", "offer_" + outcome,
                    "medium" if outcome == "unverified" else "high",
                    *_offer_fix(card), seller=link.get("seller"), **where)
            if not link:
                continue
            dest = link["sku"]
            if not link["matches"]:
                add(sku, "landing_sku", "wrong_landing", "high",
                    f"The link selects {dest}. Withhold the link until {sku} is eligible "
                    "and opens by default on retest.",
                    f"链接默认选中 {dest}。请暂停展示链接，确认 {sku} 符合要求且复测时默认选中后再使用。", **where)
            if outcome:
                continue
            observed = link["observed_price"]
            if link["price_status"] == "mismatch":
                reference = link["catalog_price"]
                add(sku, "landing_price", "price_mismatch", "high",
                    f"{dest} shows {observed}, catalog {reference}. Check currency and promotions "
                    "and reconcile the page and catalog before release.",
                    f"落地款 {dest} 页面价 {observed}，目录价 {reference}。"
                    "核对币种和促销条件，确认并同步两处价格后再发布。", **where)
            elif link["price_status"] == "unverified":
                add(sku, "landing_price", "unverified_price", "medium",
                    f"Confirm {dest}'s checkout price before accepting the observed price {observed}.",
                    f"落地款 {dest} 缺少目录价，请用结算页核实页面价 {observed} 后再采用。", **where)
    order = {"high": 0, "medium": 1, "low": 2}
    # Within a priority, fix displayed cards before gaps in unlisted alternatives.
    return sorted(tasks, key=lambda task: (order[task["priority"]], task["sku"] not in displayed))


def audit(data):
    """Compare multiple observed responses to one catalog and one shopper request."""
    _keys(data, {"products", "constraints", "target", "needs_clarification", "answers", "offers"}, "input")
    catalog, checks, families, offers = _catalog(data)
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
    budget = data["constraints"].get("max_price")
    results = [_score(answer, catalog, checks, families, expected, target, offers, budget)
               for answer in answers]
    if len({row["model"] for row in results}) != len(results):
        raise ValueError("Use distinct model or run labels")
    return {"expected": expected, "eligible": eligible, "target": target,
            "checks": checks, "results": results,
            "suggestions": _suggestions(checks, results, expected)}


def render(report, lang="en"):
    def tr(en, zh):
        return zh if lang == "zh" else en

    terms = {
        "recommend": tr("Recommend", "推荐"), "clarify": tr("Ask the shopper", "追问顾客"),
        "verify": tr("Verify product facts", "核实商品规格"), "no_match": tr("No match", "无匹配"),
        "eligible": tr("Eligible", "符合已知条件"), "excluded": tr("Excluded", "不符合"),
        "unverified": tr("Unverified", "待核实"), "duplicate": tr("Duplicate", "重复"),
        "unknown_sku": tr("Unknown SKU", "目录外商品"), "mismatch": tr("Mismatch", "不符"),
        "match": tr("Match", "一致"), "not_checked": tr("Not checked", "未检查"),
        "sold_out": tr("Out of stock", "无货"), "over_budget": tr("Over budget", "超预算"),
        "price_mismatch": tr("Price discrepancy", "报价不一致"),
        "block": tr("Block", "暂缓发布"), "review": tr("Review", "人工复核"),
        "pass": tr("Pass", "通过"),
        "high": tr("High", "高"), "medium": tr("Medium", "中"), "low": tr("Low", "低"),
    }
    names = {key: tr(en, zh) for key, (en, zh, _, _) in DETAILS.items()}

    def show(val):
        return _show(val, lang)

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
        for seller, check in row.get("by_seller", {}).items():
            lines.append("   " + seller + " · " + terms[check["status"]])

    for row in report["results"]:
        outcome = tr("Pass", "通过") if row["action_ok"] else tr("Fail", "未通过")
        match = tr("Expected action", "动作正确") if row["action_matches"] else tr("Wrong action", "动作不符")
        facts = (tr("Verified claims", "已核实的结构化事实") + f"  {row['correct']}/{row['claimed']}"
                 if row["claimed"] else tr("No stated claims · Not checked", "未提供结构化事实 · 未检查"))
        lines.extend(["", row["model"] + " · " + terms[row["action"]] + " · " + match,
                      tr("Release (supplied evidence only)", "发布判断（仅限已提供证据）")
                      + "  " + terms[row["verdict"]],
                      tr("Review needed", "需要复核") + "  " + show(row["needs_review"]),
                      tr("Action and shortlist", "动作及完整清单") + "  " + outcome,
                      facts])
        if report["target"]:
            rank = str(row["rank"]) if row["rank"] else tr("Absent", "未入选")
            lines.append(tr("Position of ", "排名 ") + report["target"] + "  " + rank)
        for card in row["cards"]:
            details = [terms[key] for key in card["problems"]] or [terms["eligible"]]
            lines.append(f"  #{card['position']} {card['sku']} · " + ", ".join(details))
            if card["claim_status"] == "not_checked":
                lines.append(tr("     Claims · Not checked", "     结构化事实 · 未检查"))
            if card["verified"]:
                claims = [f"{names[key]} {show(val)}" for key, val in card["verified"].items()]
                lines.append(tr("     Verified · ", "     已核实 · ") + ", ".join(claims))
            for issue in card["fact_issues"]:
                field = names.get(issue["field"], show(issue["field"]))
                info = f"{field} {show(issue['claim'])} · {terms[issue['status']]}"
                if issue["catalog"] is not None:
                    store_fact = ("offer_status" in card.get("landing", {})
                                  and issue["field"] in {"price", "stock"})
                    label = tr(" · seller ", " · 店铺记录 ") if store_fact else tr(" · catalog ", " · 目录值 ")
                    info += label + show(issue["catalog"])
                lines.append(f"     {info}")
            evidence = card.get("variant_evidence")
            if evidence and evidence["status"] == "mixed_variants":
                lines.append(tr("     No single listed variant fits these claims",
                                "     同一系列内没有一款能同时满足以下说法"))
                claims = card["verified"] | {i["field"]: i["claim"] for i in card["fact_issues"]}
                for field, ids in evidence["support"].items():
                    lines.append(f"     {names[field]} {show(claims[field])} → {', '.join(ids)}")
            elif evidence:
                lines.append(tr("     Claims match other variants · ", "     参数对应其他配置 · ")
                             + ", ".join(evidence["matches"]))
            if "landing" in card:
                link = card["landing"]
                label = (tr("Same SKU", "同一款") if link["matches"]
                         else tr("Different SKU", "落地款不一致"))
                eligibility = "" if "offer_status" in link else " · " + terms[link["status"]]
                lines.append(f"     {label} → {link['sku']}{eligibility}")
                if "offer_status" in link:
                    store = link.get("seller") or "?"
                    lines.append(f"     {store} · {terms[link['offer_status']]}")
                price = tr("     Landing price", "     落地页价格")
                if link["observed_price"] is not None:
                    price += f" {link['observed_price']}"
                    if link["catalog_price"] is not None:
                        kind = tr(" · seller ", " · 店铺报价 ") if "offer_status" in link else tr(" · catalog ", " · 目录价 ")
                        price += kind + str(link["catalog_price"])
                lines.append(price + " · " + terms[link["price_status"]])
            else:
                lines.append(tr("     Landing page · Not checked", "     落地页 · 未检查"))
    if report["suggestions"]:
        lines.extend(["", tr("Suggested fixes by priority", "按优先级排列的改进建议")])
        for task in report["suggestions"]:
            scope = f" · {task['model']} #{task['position']}" if "model" in task else ""
            lines.append(f"[{terms[task['priority']]}] {task['sku']}{scope} · "
                         + tr(task["en"], task["zh"]))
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
    cli.add_argument("--fail-on-issue", action="store_true",
                     help="Require observed answers and exit 1 if any needs review.")
    args = cli.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique,
                          parse_float=_finite, parse_constant=_reject_number)
        result = audit(data)
        if args.fail_on_issue and not result["results"]:
            cli.error("--fail-on-issue requires at least one answer")
        if args.format == "json":
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            print(render(result, args.lang))
        if args.fail_on_issue and any(row["needs_review"] for row in result["results"]):
            sys.exit(1)
    except (ValueError, OSError, RecursionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
