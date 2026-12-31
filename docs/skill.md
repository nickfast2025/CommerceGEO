# CommerceGEO Agent Skill · v0.4.0

[Check offers without installing](https://nickfast2025.github.io/CommerceGEO/check.html?lang=en) · [12 real-model exercises and scoring](rice.md)

[简体中文](skill.zh-CN.md) · [Merchant guide](merchant.md#english) · [Source](../skills/commercegeo/SKILL.md) · [Benchmark](../README.md)

An AI card quotes 208 for a rice cooker. Its link opens the same model at 229. CommerceGEO checks the card against the buyer's requirements, the selected seller's offer and the page you observed. It tells you which claims to correct and what to verify before publishing.

## Install the GitHub release

Extract [commercegeo-skill-v0.4.0.zip](https://github.com/nickfast2025/CommerceGEO/releases/download/v0.4.0/commercegeo-skill-v0.4.0.zip) and open `commercegeo/`. This full package supports both local browser checks and agent chat. It contains `SKILL.md`, scripts and samples. The [older v0.2.0 ZIP](https://github.com/nickfast2025/CommerceGEO/releases/download/v0.2.0/commercegeo-skill-v0.2.0.zip) supports chat-based checks only.

Run commands from the directory containing `SKILL.md` with Python 3.11+ and its standard library. On macOS or Linux, use `python3` if needed. In chat, the agent needs access to Python and the bundled files. An [optional flat chat archive](#reproduce-the-release-checks) can be built from source.

## Check the same SKU at three stores

Run the [fictional seller example](../skills/commercegeo/assets/offers.json).

```sh
python -B -X utf8 scripts/audit.py assets/offers.json --lang en
```

RC-12 qualifies for two people on a budget of 300. Store A has it at 208, store B at 229 and store C is sold out at 208. **The card is blocked.** It quotes 208 but opens store B, whose page and offer both show 229. Verify promotions and correct the card or link before retesting.

In the full package, double-click `Start-CommerceGEO.cmd` on Windows or run `python -B -X utf8 scripts/workbench.py --open`. Choose **同款多店报价示例** and inspect **SKU 核对**. The local workbench, comparison labels and Excel worklist use Chinese. For an English audit of a workbook, run `python -B -X utf8 scripts/merchant.py order.xlsx --lang en`.

For your own data, keep one product per SKU. Add an optional `Offers` sheet with `sku`, `seller`, `price` and `stock`, one row per SKU and seller. In the answer, record the observed `landing_sku`, `landing_seller` and `landing_price`. Leave unknowns blank. A different store's price or inventory cannot verify this destination.

## Try a real answer in one minute

```sh
python -B -X utf8 scripts/audit.py assets/laptop.json
python -B -X utf8 scripts/audit.py assets/earbuds.json --lang en
```

The first example replays [one recorded decision](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en#L07/conflict/forward) on a fictional catalog. The buyer wants at least 32 GB installed, expandable RAM, at most 1.6 kg and a price up to CNY 9,000. Only L07-D qualifies. This example tracks the eligible product D. The listing experiment tracks C, whose description changed.

| Recorded answer | Cards in order | Verified claims | Whole list |
| --- | --- | --- | --- |
| GPT-5.4 mini | D, A | 10/10 | Fails on A, 24 GB |
| DeepSeek Flash | D | 5/5 | Pass |
| Qwen2.5 3B | A, D | None supplied | Fails on A, 24 GB |

The second example is synthetic. With active noise cancellation, a buyer needs eight hours per charge. Buds-A lasts six hours. Buds-B meets both limits exactly. Buds-C lacks a comparable battery measurement. Confirm that measurement with the seller before claiming nine hours.

## Change one requirement

What if the shopper accepts **24 GB**? Make a copy of `assets/laptop.json` called `try-24.json` next to `SKILL.md`. Change only `constraints.min_ram_gb` from `32` to `24`. Keep the products, their order and the recorded answers intact.

```sh
python -B -X utf8 scripts/audit.py try-24.json
```

L07-A and L07-D now qualify, so all three saved lists pass. GPT's verified facts stay at 10/10. You changed the acceptance rule and rescored the same answers. This exercise cannot tell you how a model would respond to a different question.

## Install in an agent

For a folder-based install, copy the full package's `commercegeo` folder to **one** location for your client. If using the flat chat archive, extract it into a folder named `commercegeo` first. Open that folder to verify `SKILL.md` is directly inside. From a source checkout, copy [skills/commercegeo](../skills/commercegeo), which is separate from the benchmark's Python package.

| Client | Destination relative to a project root | Try in chat |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `.agents/skills/commercegeo/` | `$commercegeo Run the laptop demo. Why does the second card fail?` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/commercegeo/` | `/commercegeo Check the earbud demo for unsupported claims.` |
| [Cursor editor](https://cursor.com/docs/context/skills) | `.cursor/skills/commercegeo/` | In Agent chat, type `/`, choose `commercegeo` and request the demo. |

Restart the client if discovery needs to refresh. These paths follow the client documentation. The automated tests run the extracted checker independently of client interfaces. The checker uses only the Python standard library and makes no network requests. Your agent's own model and data handling still depend on your client. For confidential inputs, run the checker locally with a redacted file.

## Bring your own data

> Check the recommendation B, C, C. Both products are in stock and have active noise cancellation. I need at least eight hours on a single charge with cancellation on, for at most CNY 500. B costs 500 and lasts eight hours. C costs 399 and advertises 28 hours including the case. The answer claims B costs 469 and C lasts nine hours on its own. Which claims can I publish?

B qualifies at CNY 500. Correct its price. C first appears second and repeats in third place. The case total cannot establish playback per charge. Verify C with the seller. If the buyer simply asks whether 16 GB is enough, first ask which applications they use together.

For a file-based check, edit a copy of [earbuds.json](../skills/commercegeo/assets/earbuds.json) and follow the [input fields and units](../skills/commercegeo/references/input.md). Leave out `answers` to filter a catalog alone. Use one request per file and separate model labels for observed lists. Set `needs_clarification` when a missing buyer preference blocks the choice.

```sh
python -B -X utf8 scripts/audit.py my-case.json --format json
```

The checker evaluates structured evidence. Manually review free text and requirements outside the supported fields. It does not query live stores, run a model, measure open-web rank or predict sales.

## Keep an offline history

The browser clears the current check and comparison on refresh. Use **报告 JSON** to keep a copy. To save the full input and report in a private local SQLite file, opt in with `--history`. Supply the actual source and capture time with a UTC offset. This example uses fictional data.

```sh
python -B -X utf8 scripts/merchant.py assets/offers.json --source Demo --observed-at 2026-12-27T12:00:00+08:00 --history demo.sqlite --lang en
python -B -X utf8 scripts/history.py demo.sqlite
python -B -X utf8 scripts/history.py demo.sqlite --id 1
```

Creating the database requires a local disk with hard-link support. The second command lists saved IDs. The third prints the report for ID 1 as JSON. Identical reports reuse the same ID. For a [retest](merchant.md#english), capture a later answer from the same source. A catalog edit alone cannot demonstrate a ranking change.

## Reproduce the release checks

From the repository root, run the tests and build the full GitHub package. The optional final command builds `commercegeo-agensi-v0.4.0.zip` locally for clients that expect `SKILL.md` at the ZIP root. Keep `scripts/`, `assets/` and `references/` beside it. This chat build omits the browser UI.

```sh
python -B -X utf8 -m unittest tests.test_skill tests.test_skill_package tests.test_skill_replay tests.test_offers tests.test_offer_input tests.test_merchant_history -v
python -B -X utf8 scripts/package_skill.py --out runs/commercegeo-skill-v0.4.0.zip
python -B -X utf8 scripts/package_skill.py --agensi --out runs/commercegeo-agensi-v0.4.0.zip
```

The replay compares eligibility, expected action, whole-list decisions, rank and claim counts against the original scorer for **531 valid answers** from 540 recorded slots. Nine invalid responses are counted separately. The original paired comparison still uses 22 complete questions. The packages exclude recorded run archives, local settings and observation databases.
