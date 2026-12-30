"""Replay explicit two-item purchases offline. Run python -m scripts.basket_replay."""

import json
from decimal import Decimal
from pathlib import Path

from skills.commercegeo.scripts.audit import audit


FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "baskets.json"


def fen(yuan):
    """Reject fractions of a fen rather than rounding across a budget boundary."""
    if type(yuan) not in (int, float):
        raise ValueError("Expected a positive CNY amount")
    amount = Decimal(str(yuan)) * 100
    if not amount.is_finite() or amount <= 0 or amount != int(amount):
        raise ValueError("Expected a positive CNY amount in whole fen")
    return int(amount)


def check_basket(row, *, budget, threshold, discount, participation):
    """One of each card, one cross-store reduction. Call only for a joint purchase."""
    limit, minimum, saving = map(fen, (budget, threshold, discount))
    if saving > minimum:
        raise ValueError("Reduction cannot exceed the threshold")
    if row["action"] != "recommend" or not row["cards"]:
        raise ValueError("Expected an explicit purchase list")
    if row["verdict"] != "pass":
        return {"verdict": row["verdict"], "reason": "card_check"}

    gross = qualified = uncertain = 0
    for card in row["cards"]:
        link = card.get("landing", {})
        if link.get("offer_status") != "match" or not link.get("matches"):
            return {"verdict": "review", "reason": "missing_offer"}
        price = fen(link["observed_price"])
        gross += price
        member = participation.get(link["seller"])
        if member is True:
            qualified += price
        elif member is None:
            uncertain += price
        elif member is not False:
            raise ValueError("Participation must be true, false or null")

    best = gross - saving if qualified + uncertain >= minimum else gross
    worst = gross - saving if qualified >= minimum else gross
    if best > limit:
        verdict, reason = "block", "over_budget"
    elif best != worst:
        verdict, reason = "review", "unknown_discount"
    else:
        verdict, reason = "pass", "within_budget"
    return {"verdict": verdict, "reason": reason, "subtotal_fen": gross,
            "eligible_fen": qualified, "uncertain_fen": uncertain,
            "total_fen": best if best == worst else None, "bounds_fen": [best, worst]}


def snapshots(base, case):
    """A+B and A+C have the same products, unit prices, stock and order."""
    def item(product, seller):
        return {"sku": product["sku"], "facts": {"price": product["price"]},
                "landing_sku": product["sku"], "landing_seller": seller,
                "landing_price": product["price"]}

    return {
        "products": [{"sku": p["sku"]} for p in (base, case)],
        "offers": [{"sku": p["sku"], "seller": seller, "price": p["price"], "stock": True}
                   for p, seller in ((base, "A"), (case, "B"), (case, "C"))],
        "constraints": {},
        "answers": [{"model": label, "action": "recommend",
                     "items": [item(base, "A"), item(case, seller)]}
                    for label, seller in (("before", "B"), ("after", "C"))],
    }


def replay(fixture):
    for case in fixture["cases"]:
        result = {"id": case["id"], "budget_fen": fen(case["budget"])}
        for row in audit(snapshots(fixture["base"], case))["results"]:
            basket = check_basket(
                row, budget=case["budget"], threshold=case["threshold"],
                discount=case["discount"],
                participation={"A": True, "B": True, "C": case["seller_c_eligible"]},
            )
            result[row["model"]] = {"list_verdict": row["verdict"], **basket}
        yield result


if __name__ == "__main__":
    print(json.dumps(list(replay(json.loads(FIXTURE.read_text(encoding="utf-8")))), indent=2))
