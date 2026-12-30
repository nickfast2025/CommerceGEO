"""Replay the experimental seller checks with python -m scripts.seller_replay."""

import json
from copy import deepcopy
from pathlib import Path

from skills.commercegeo.scripts.audit import audit

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "examples" / "offer-evidence"

EXAMPLE = ROOT / "skills/commercegeo/assets/offers.json"
# All data is synthetic. Response keys resolve only within their own snapshot.
# identity is our crosswalk provided by the test operator, not a UCP field.
CATALOG = {"default": "s2", "variant": "s1",
           "sellers": {"s1": "merchant-A", "s2": "merchant-B"}}


def identity(snapshot):
    # An explicit override must never fall back to the default if unresolved.
    key = snapshot.get("variant", snapshot.get("default"))
    return snapshot["sellers"].get(key) if key else None


def decide(base, selected, actual, locked):
    if base != "pass":
        return base
    if not locked:
        return "pass"
    if not selected or not actual:
        return "review"
    return "pass" if selected == actual else "block"


def score(example, case):
    doc = deepcopy(example)
    snap = case["observed"]
    sku = case.get("sku", "RC-12")
    seller = snap.get("variant", snap.get("default"))
    price = case.get("price", 208)
    if sku != "RC-12":
        doc["products"].append(dict(doc["products"][0], sku=sku))
    # A local offer record can exist even if its identity across stages is unknown.
    doc["offers"] = [{"seller": seller, "sku": sku, "price": price, "stock": case.get("stock", True)}]
    # Keep an independent in-stock offer, so the SKU itself remains eligible.
    doc["offers"].append({"seller": "other", "sku": "RC-12", "price": 208, "stock": True})
    doc["answers"][0]["items"][0].update(landing_sku=sku, landing_seller=seller, landing_price=price)
    row = audit(doc)["results"][0]
    link = row["cards"][0]["landing"]
    source, destination = identity(CATALOG), identity(snap)
    result = {
        "id": case["id"], "from": source, "to": destination, "key": seller, "sku": sku,
        "price": price, "stock": case.get("stock", True), "base": row["verdict"],
        "offer": link["offer_status"], "sku_ok": link["matches"],
        "locked": decide(row["verdict"], source, destination, True),
        "any": decide(row["verdict"], source, destination, False),
    }
    measured = [result[k] for k in ("base", "locked", "any")]
    if measured != case["expected"]:
        raise AssertionError((case["id"], measured, case["expected"]))
    return result


def replay():
    """Recheck each expected baseline, seller-specific and unrestricted verdict."""
    sample = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    cases = json.loads((HERE / "sellers.json").read_text(encoding="utf-8"))
    results = [score(sample, case) for case in cases]
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate case ID")
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), ensure_ascii=False, indent=2))
