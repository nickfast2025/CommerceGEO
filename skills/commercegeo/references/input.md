# One shopping request per file

Use a UTF-8 JSON object. Start with [the laptop recording](../assets/laptop.json) or [the synthetic earbuds](../assets/earbuds.json). A catalog-only check can be as short as

```json
{
  "constraints": {"max_price": 9000, "min_ram_gb": 32},
  "products": [
    {"sku": "A", "price": 8499, "ram_gb": 24, "stock": true},
    {"sku": "B", "price": 8799, "ram_gb": 32, "stock": true}
  ]
}
```

## Evidence

Supply a nonempty `products` array with unique, case-sensitive string SKUs and one `constraints` object. Use `{}` for a stock-only check. Omit unknown facts or use null. Never treat missing stock as available. The checker ignores optional product `name`, `description` and answer `reason` prose.

| Product field | Buyer constraint | Meaning |
| --- | --- | --- |
| stock | Always required | Boolean, true for available |
| price | max_price | Positive number in one currency across the file |
| ram_gb | min_ram_gb | Positive integer, installed RAM in GB |
| weight_g | max_weight_g | Positive integer, device weight in grams |
| upgradeable | upgradeable | Boolean, RAM expansion supported |
| playback_hours | min_playback_hours | Positive number, hours per charge under the same conditions |
| noise_cancelling | noise_cancelling | Boolean, active noise cancellation |

All thresholds include equality. Boolean constraints require the exact value. Compare earbud playback with the same noise cancellation setting. Do not mix case-assisted playback with a single charge.

## Optional observations

- `needs_clarification` is a boolean, default false. True gives a shopper follow-up priority over recommendations. Eligibility still reflects the known requirements only.
- `target` selects a catalog SKU to track. Use the same target for every answer. Rank starts at 1, and a missing rank is null. Duplicates and unknown cards consume positions.
- `answers` holds observed responses to this exact request. Each requires a distinct `model` label, an `action` and an ordered `items` array. Use a run suffix for repeated observations of a model. Each item contains a `sku` and optional `facts` object containing only claims the answer actually made.
- A `recommend` action requires at least one card. The other actions require an empty array. Use `clarify` for a buyer question, `verify` for unresolved product facts when no match is confirmed, and `no_match` when all candidates are ruled out. Keep malformed responses separate from measurable decisions.

## Reading the report

A known violation rules a product out even if another fact is missing. A product missing required evidence without a known violation is unverified. A confirmed match allows recommendation of that product even when another is unverified.

`action_matches` checks the decision alone. `cards_ok` checks every card and is null if none were displayed. `action_ok` combines both checks for compatibility with the benchmark. A nonempty subset of eligible products suffices. A repeated, unknown, excluded or unverified card fails the whole list.

Fact checks are independent. `correct` counts verified structured claims, `claimed` includes unverified and incorrect claims. A value with no known catalog reference stays unverified. Free text and follow-up quality require separate review.

Run with `--lang zh` for Chinese text or `--format json` for stable field names. The program prints to stdout. A completed check exits 0 even if a recommendation fails. Input errors exit 2.

Use `-` to read from stdin, for example in a POSIX shell from the skill directory.

```sh
python -B -X utf8 scripts/audit.py - --lang zh < assets/earbuds.json
```
