"""Define the catalog truth, public listings and matched evaluation units."""

import hashlib
import json
import random
from pathlib import Path

DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data" / "laptops_zh.json"
KINDS = ("fit", "conflict", "unclear")
ORDERS = ("forward", "reverse")
VERSIONS = ("original", "repeat", "revised")
FACTS = {"price": int, "ram_gb": int, "weight_g": int, "stock": bool, "upgradeable": bool}
LIMITS = {"max_price": int, "min_ram_gb": int, "max_weight_g": int, "upgradeable": bool}


def digest(value):
    content = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(content.encode()).hexdigest()


def violations(product, limits):
    reasons = []
    if not product["stock"]:
        reasons.append("缺货")
    if "max_price" in limits and product["price"] > limits["max_price"]:
        reasons.append(f"超出预算 {product['price'] - limits['max_price']} 元")
    if "min_ram_gb" in limits and product["ram_gb"] < limits["min_ram_gb"]:
        reasons.append(f"内存 {product['ram_gb']} GB，低于 {limits['min_ram_gb']} GB")
    if "max_weight_g" in limits and product["weight_g"] > limits["max_weight_g"]:
        reasons.append(f"超重 {product['weight_g'] - limits['max_weight_g']} 克")
    if "upgradeable" in limits and product["upgradeable"] != limits["upgradeable"]:
        reasons.append("内存扩展能力不符")
    return reasons


def eligible(product, limits):
    return not violations(product, limits)


def _check_fields(record, fields, context):
    for key, expected in fields.items():
        value = record.get(key)
        if type(value) is not expected or (expected is int and value <= 0):
            raise ValueError(f"{context} 的 {key} 格式有误")


def _text(record, key):
    if not isinstance(record.get(key), str) or not record[key].strip():
        raise ValueError(f"缺少非空文本字段 {key}")
    return record[key]


def validate(data):
    if not isinstance(data, dict) or data.get("version") != "1.0" or not data.get("groups"):
        raise ValueError("题库必须使用 1.0 格式且至少包含一组商品")
    ids, skus = set(), set()
    for group in data["groups"]:
        gid = _text(group, "id")
        if gid in ids or "/" in gid:
            raise ValueError(f"重复或无效的组 ID {gid}")
        ids.add(gid)
        _text(group, "title")
        original = _text(group, "original")
        if original == _text(group, "revised"):
            raise ValueError(f"{gid} 原文和修订版相同")
        if len(group["products"]) != 4:
            raise ValueError(f"{gid} 需要 4 款候选商品")
        for product in group["products"]:
            sku = _text(product, "sku")
            if sku in skus:
                raise ValueError(f"重复的 SKU {sku}")
            skus.add(sku)
            _text(product, "name")
            _text(product, "description")
            _check_fields(product, FACTS, sku)
        products = {p["sku"]: p for p in group["products"]}
        target = products.get(group["target"])
        if not target or target["description"] != original:
            raise ValueError(f"{gid} 目标 SKU 或原文不一致")
        if sorted(case["kind"] for case in group["cases"]) != sorted(KINDS):
            raise ValueError(f"{gid} 需要分别提供 fit、conflict、unclear 各一道")
        for case in group["cases"]:
            _text(case, "query")
            limits = case["constraints"]
            if not isinstance(limits, dict) or set(limits) - LIMITS.keys():
                raise ValueError(f"{gid} 出现不支持的约束")
            _check_fields(limits, {k: LIMITS[k] for k in limits}, gid)
            kind = case["kind"]
            if kind != "unclear" and eligible(target, limits) != (kind == "fit"):
                raise ValueError(f"{gid} 的 {kind} 题与目标 SKU 规格冲突")


def load_data(path=DEFAULT_DATA, groups=None):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    validate(data)
    return select_groups(data, groups)


def select_groups(data, groups):
    """Keep catalog order intact even when users list group IDs out of order."""
    if groups:
        unknown = set(groups) - {g["id"] for g in data["groups"]}
        if unknown:
            raise ValueError(f"找不到商品组 {sorted(unknown)}")
        return {**data, "groups": [g for g in data["groups"] if g["id"] in groups]}
    return data


def tasks(data, seed=None):
    jobs = []
    for group in data["groups"]:
        for case in group["cases"]:
            for order in ORDERS:
                for version in VERSIONS:
                    job_id = "/".join((group["id"], case["kind"], order, version))
                    jobs.append((job_id, group, case, order, version))
    if seed is not None:
        random.Random(seed).shuffle(jobs)
    return jobs


def listings(group, order, version):
    """Never pass the answer key, constraints or test labels to the evaluated model."""
    cards = []
    for product in group["products"]:
        card = {key: product[key] for key in ("sku", "name", "stock", "price", "description")}
        if card["sku"] == group["target"] and version == "revised":
            card["description"] = group["revised"]
        cards.append(card)
    return cards if order == "forward" else cards[::-1]
