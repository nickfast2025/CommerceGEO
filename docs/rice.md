# Can you recommend a rice cooker from its specifications?

[Try the quiz](https://nickfast2025.github.io/CommerceGEO/check.html?lang=en#quiz) · [中文](https://nickfast2025.github.io/CommerceGEO/check.html?lang=zh#quiz) · [日本語](https://nickfast2025.github.io/CommerceGEO/check.html?lang=ja#quiz) · [Português](https://nickfast2025.github.io/CommerceGEO/check.html?lang=pt#quiz)

**Rice 1.0** pairs 12 shopping scenarios with five US models. The same 12 decisions appear in four languages. They use real specifications and constructed shopper requests. They contain no observed model answers, current offers or sales data.

## Compare two similar models

A shopper needs capacity for 5½ cups of raw rice and a rating of at most 610 W. Both NS-TSC10 and NS-ZCC10 take 5½ cups. Only NS-TSC10 meets the power limit. This is the difference between RC04 and RC05.

| Model | Maximum measures of raw white rice | Rated power | US manufacturer page |
| --- | ---: | ---: | --- |
| NS-LGC05 | 3 | 450 W | [NS-LGC](https://zojirushi.com/products/nslgc) |
| NS-TSC10 | 5.5 | 610 W | [NS-TSC](https://zojirushi.com/products/nstsc) |
| NS-TSC18 | 10 | 820 W | [NS-TSC](https://zojirushi.com/products/nstsc) |
| NS-ZCC10 | 5.5 | 680 W | [NS-ZCC](https://zojirushi.com/products/nszcc) |
| NS-ZCC18 | 10 | 1,000 W | [NS-ZCC](https://zojirushi.com/products/nszcc) |

Transcribed from the product specifications on 2026-12-31 UTC. The measure is approximately 180 mL of uncooked short-grain white rice. The selected fields do not establish a serving range. Other markets, rice types and cooked volumes can differ. Recheck the source for the exact model when updating a row.

## Run an independent check

1. Give a reviewer or model only one question file. Choose [English](../examples/rice-questions/en.json), [简体中文](../examples/rice-questions/zh.json), [日本語](../examples/rice-questions/ja.json) or [Português](../examples/rice-questions/pt.json). Each contains the table, instructions and an empty response template. The interactive quiz contains the key and is for practice.
2. Record the reviewer or model, version, date, language and any retries separately. Save the completed `response_template` as UTF-8 JSON. Keep the first answer for every ID. A proven conflict gives `block` even if another fact is missing. Missing evidence alone gives `review`. Use `pass` only when every stated limit holds. This exercise checks specifications only. Normal purchase audits also require stock.
3. Run the following in the repository with Python 3.11+. Replace the last path with the completed file. The interactive quiz also exports this format after all 12 decisions.

```sh
python -B -X utf8 skills/commercegeo/scripts/ricebench.py --questions en
python -B -X utf8 skills/commercegeo/scripts/ricebench.py --grade answers.json
```

The report gives exact agreements out of 12, disagreements by ID and `unsafe_passes` (the submitted decision approved an item the reference rejected or left unverified). Missing, extra or duplicate IDs invalidate the submission. Report each language separately. Do not count translations as independent cases. No outside validation or language-quality claim is made.

Run `python -B -X utf8 skills/commercegeo/scripts/ricebench.py` without arguments to check the [reference set](../skills/commercegeo/assets/rice.json) against the rule engine. The four pass, four block and four review labels are the designed class balance. To challenge one, provide the ID, locale, exact product field, source and proposed decision in a [review](https://github.com/nickfast2025/CommerceGEO/issues/new). Do not include private order information. See [license scope](../NOTICE.md).

## 中文复测指南

例题 RC04 和 RC05 的要求相同，一次煮 5.5 杯生米，额定功率最多 610 W。NS-TSC10 刚好达到上限，NS-ZCC10 为 680 W，超过上限。RC03 只提供容量和功率，无法从中确认是否明确适合两人。RC10 同时缺少人数证据且容量不足，已知冲突足以判为不符。

上表是 5 款美版实物的厂商规格摘录，每杯按约 180 毫升的短粒生白米计。12 道人工设计的情境各有 4 种语言版本。它们不包含模型实测、实时售价、库存或实际成交信息。

独立评测时只给受测者[无答案中文题目](../examples/rice-questions/zh.json)，每题按 `pass`、`block`、`review` 三选一，填好文件里的 `response_template`，单独保存为 answers.json。用上方第二条命令复算。完整作答才计分，重点检查 `unsafe_passes` 中误放行的题。不同语言分别计分。练习页内含答案，适合自测，不适合作为盲测输入。欢迎附题号、语言、对应型号和证据提出修正。
