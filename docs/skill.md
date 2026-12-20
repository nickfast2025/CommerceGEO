# CommerceGEO Agent Skill · v0.2.0

The [merchant workbench preview](merchant.md#english) in the source tree adds Excel intake, SKU-specific suggestions and landing checks. This page documents the published v0.2.0 release.

[简体中文](skill.zh-CN.md) · [Download the standalone ZIP](https://github.com/nickfast2025/CommerceGEO/releases/download/v0.2.0/commercegeo-skill-v0.2.0.zip) · [Source](../skills/commercegeo/SKILL.md) · [Benchmark](../README.md)

A laptop can appear second even when the answer correctly states that it has too little RAM. Give CommerceGEO a catalog, a buyer's requirements and an ordered answer. It checks which cards to keep, which claims to correct and which facts the seller still needs to confirm.

## Try a real answer in one minute

Extract the ZIP. Open a terminal in the folder containing `SKILL.md`. Run with Python 3.11 or later. On macOS or Linux, use `python3` if needed.

```sh
python -B -X utf8 scripts/audit.py assets/laptop.json
python -B -X utf8 scripts/audit.py assets/earbuds.json --lang zh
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

Copy the entire extracted `commercegeo` folder to **one** location for your client. The folder should contain `SKILL.md` directly. From a source checkout, copy [skills/commercegeo](../skills/commercegeo), which is separate from the benchmark's Python package.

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

## Reproduce the release checks

From the repository root, run

```sh
python -B -X utf8 -m unittest tests.test_skill tests.test_skill_package tests.test_skill_replay -v
python -B -X utf8 scripts/package_skill.py --out runs/commercegeo-skill-v0.2.0.zip
```

The replay compares eligibility, expected action, whole-list decisions, rank and claim counts against the original scorer for **531 valid answers** from 540 recorded slots. Nine invalid responses are counted separately. The original paired comparison still uses 22 complete questions. The six-file ZIP includes no recorded run archive or local settings.
