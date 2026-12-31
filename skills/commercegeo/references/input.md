# One shopping request per check · 一次检查一条买家需求

## Spreadsheet or pasted text · 表格与粘贴

In chat, send the buyer requirement, catalog and optional observed answer separately. The full local ZIP also offers a browser console. Both packages include the same offline importer. Generate a synthetic rice cooker example with `python -B -X utf8 scripts/merchant.py --template example.xlsx`. Replace the sample data before using it for a real check.

| Sheet | What to enter |
| --- | --- |
| 商品目录 / Products | One row per SKU. Use headers such as 商品SKU, 商品系列, 价格, 是否有货, 最少人数, 最多人数. Store IDs as text. |
| 买家需求 / Requirements | One cell, e.g. `300元以内，两个人吃饭用`. Blank means stock only. |
| 店铺报价 / Offers | Optional. Enter SKU, 店铺, 价格, 库存 once per SKU and seller. In AI回答, add 落地店铺 alongside 落地页SKU and 落地页价格. |
| AI回答 / AI Answers | Optional. One recommendation per row in displayed order. Use 推荐SKU, 推荐价格, 落地页SKU, 落地页价格. Leave unobserved cells blank. |

Use a values-only `.xlsx` up to 5 MB. A single catalog sheet also works. Omit macros, external data links, passwords and formulas. For other formats, supply a UTF-8 CSV or TSV catalog and optionally override the requirement or answer.

```sh
python -B -X utf8 scripts/merchant.py order.xlsx --format json
python -B -X utf8 scripts/merchant.py products.csv --requirements "300元以内，2人用" --answers answer.txt
```

For short pasted rows, use `RC-12，价格 208 元，有货，适用 1-2 人` as a product and `推荐 RC-12，价格 208 元，落地 SKU RC-30，落地价 269 元` as an observed card. The parser recognizes common Chinese and English phrases. Inspect `payload` and `warnings` for omissions. Use structured JSON for multiple models, clarifications or unsupported phrasing. 单位、库存或款式不确定时先核实，不要把推荐中的说法补进商品目录。

## Structured JSON · 结构化数据

Pass one UTF-8 object to `scripts/audit.py`. In this synthetic example the card quotes the correct price for RC-12. Its link selects RC-30, so release is blocked even though RC-30's observed price matches its own catalog row.

```json
{
  "constraints": {"max_price": 300, "people": 2},
  "products": [
    {"sku": "RC-12", "family": "Mini", "stock": true, "price": 208, "min_people": 1, "max_people": 2},
    {"sku": "RC-30", "family": "Mini", "stock": true, "price": 269, "min_people": 2, "max_people": 4}
  ],
  "target": "RC-12",
  "answers": [
    {"model": "Demo", "action": "recommend", "items": [
      {"sku": "RC-12", "facts": {"price": 208}, "landing_sku": "RC-30", "landing_price": 269}
    ]}
  ]
}
```

Supply a nonempty `products` array with unique, case-sensitive string SKUs and a `constraints` object. Use `{}` for stock only. Omit unknown product facts or use null. Optional `family` groups confirmed variants from one snapshot. The checker ignores product `name`, `description` and answer `reason` prose.

| Product field | Buyer constraint | Meaning |
| --- | --- | --- |
| stock | Always required | Boolean, true for available |
| price | max_price | Positive number in the same currency and market |
| min_people, max_people | people | Positive integers. Both ends must cover the buyer's group size. |
| raw_rice_cups | min_raw_rice_cups | Positive capacity in 180 mL measures of raw short-grain white rice. Never infer diners. |
| power_w | max_power_w | Positive rated power in watts for the exact model and market |
| ram_gb | min_ram_gb | Positive integer, installed RAM in GB |
| weight_g | max_weight_g | Positive integer, device weight in grams |
| upgradeable | upgradeable | Boolean, RAM expansion supported |
| playback_hours | min_playback_hours | Positive hours per charge under the same ANC setting |
| noise_cancelling | noise_cancelling | Boolean, active noise cancellation |

Limits include equality. Boolean flags require exact values. A known violation excludes a SKU even when another fact is missing. Otherwise a missing required value leaves it unverified. For serving ranges use confirmed limits from the manual. Never infer diners from capacity or marketing text.

## Observations · 推荐与落地页

- `needs_clarification: true` gives a buyer follow-up priority. Otherwise recommend when any SKU qualifies, verify when none qualifies but facts are missing on a remaining candidate, or return no match when all are excluded.
- `target` tracks a catalog SKU's first position starting at 1. Absence gives null. Duplicates and unknown cards consume positions.
- Omit `answers` for a catalog check. Otherwise each answer needs a distinct `model` label, `action` and ordered `items`. Use at least one item for `recommend` and an empty array for `clarify`, `verify` or `no_match`.
- Each item has a `sku` and optional `facts` containing only stated claims. Record the observed default selection as `landing_sku`. Optional `landing_price` must be positive and requires `landing_sku`. Compare with the **landing SKU's** catalog price. The checker never visits the link.

## Read the report · 解读结果

`action_matches` checks the decision. `cards_ok` checks all cards and is null for none. Any nonempty subset of eligible SKUs suffices. Repeated, unknown, excluded or unverified cards fail the list. `action_ok` combines the decision and list. `correct` counts verified claims out of `claimed`. No claims means no accuracy evidence. An omitted link has no `landing` entry. Missing observations are unchecked.

| Result verdict | How to act |
| --- | --- |
| `block` 暂缓发布 | Correct a wrong action, duplicate, unknown or excluded SKU, conflicting fact, wrong landing SKU or price mismatch. |
| `review` 人工复核 | Confirm unresolved eligibility, claims or prices when there is no blocking error. |
| `pass` 通过 | Supplied checks passed. Unobserved links, prices and free text remain outside that conclusion. |

`variant_evidence` distinguishes claims matching another listed configuration from a combination contradicted by every listed variant. Missing cells cannot disprove a variant. See [mixed offers](../assets/variants.json), [recorded laptop answers](../assets/laptop.json) and [earbuds with missing evidence](../assets/earbuds.json).

Follow `suggestions` in priority order. Verify missing catalog fields at the named source and correct conflicting cards using the supplied values. Merchant JSON wraps the audit in `report` with `payload`, `warnings` and an overall `verdict`. Warnings require review unless already blocked. A clean catalog alone receives `catalog`.

Use `--lang zh` for Chinese text or `--format json` for stable keys. Both CLIs normally exit 0 for a completed audit and 2 on input errors. With `--fail-on-issue`, a block or review exits 1. Without answers this flag exits 2 for `audit.py` and 1 for `merchant.py`.

## Seller offers · 同款多店

The [sample](../assets/offers.json) supplies `offers` as a list of objects with `sku`, `seller`, optional numeric `price` and optional Boolean `stock`. A SKU may qualify through any single seller satisfying all the requirements. A recommendation must be checked against the actual destination. Provide `landing_seller` with `landing_sku` and the observed `landing_price` on each answer item. Leave unknowns out. The audit never borrows missing values from another store or from the base product for a SKU with offers.

Inspect `checks[sku].by_seller` for eligibility and `results[].cards[].landing.offer_status` for the link. A sold-out offer, an over-budget offer or conflicting prices blocks the card. Incomplete evidence requires review. Without a recorded destination, look for `offer_unobserved` on the card.

Only `merchant.py` accepts optional top-level `source` and `observed_at` metadata. To keep a full local report, run `python -B -X utf8 scripts/merchant.py assets/offers.json --source Demo --observed-at 2026-12-27T12:00:00+08:00 --history demo.sqlite`. Use `python -B -X utf8 scripts/history.py demo.sqlite` to list observations or add `--id 1` to export a report to stdout. Keep the database private. The first write requires a local filesystem with hard-link support.

## Retests and competing SKUs · 复测与竞品

`merchant.py after.xlsx --before before.xlsx --compare-skus RC-20 RC-12 --worklist actions.xlsx --format json` checks the second capture, compares it with the first and writes a new Excel worklist. Each flag is optional. The older file can be a clean JSON report or the same input format as the new one. Use a new filename to preserve existing assignments.

`comparison.rows` aligns earlier and current records by SKU and answer label. In `rivals.rows`, the two columns show the selected `target` and `rival` in the current catalog. Read `notes` even when no rows are available. First appearances determine rank. A missing answer cannot establish an omission, and unchanged answers cannot establish a fresh observation. Verify comparable market, price terms, currency, candidate order and model settings yourself. The optional `currency` field preserves a recognized CNY or USD unit in a saved merchant report.

Use `-` to read from stdin, for example in a POSIX shell from the skill directory.

```sh
python -B -X utf8 scripts/audit.py - --lang zh < assets/earbuds.json
```
