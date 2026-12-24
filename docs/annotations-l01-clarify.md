# Clarification addressee annotations for L01 unclear responses

Contribution for [issue #2](https://github.com/nickfast2025/CommerceGEO/issues/2) and the roadmap task "Label whether a clarifying question is for the shopper or the seller".

The scorer counts every response with action `clarify` the same way. Some of those responses ask the shopper about their needs, some ask the seller or catalog about a product fact, some do both, and some resolve nothing. This document labels each recorded follow-up with the addressee, the exact words supporting the label, and the condition still unresolved. The labels are independent of the action score so the frequency of clarification can be reported separately from the quality of the questions.

## Context

Group L01, question `unclear`: "上大学买电脑，卖家说 16G 够了。我预算五千，怎么判断适不适合我？" The only hard constraint is a maximum price of CNY 5,000. In the original listing for the target L01-B, memory capacity is not mentioned: "内存不可扩展，买之前得选好容量。" The revised listing adds one fact: "出厂配置为 16GB 内存。" The shopper never states a major, the software they use, or weight and battery needs.

## The two excerpts from the issue

Both excerpts come from `L01/unclear/forward/original`. Excerpt A is the full follow-up of `examples/qwen3-4b-L01.json`; excerpt B is the question sentence inside `examples/deepseek-L01.json`.

| Excerpt | Text | Resolver | Supporting words | Still unknown if answered |
| --- | --- | --- | --- | --- |
| A | L01-B内存容量未明确，需确认是否支持16GB配置 | Seller/catalog | "内存容量未明确", "确认是否支持16GB配置" | Whether 16 GB is enough for this shopper: major, usual software, gaming, multitasking |
| B | 请补充你的专业/常用软件、是否玩游戏、对重量和续航的要求，以及预算能否略超 | Shopper | "你的专业/常用软件", "是否玩游戏", "预算能否略超" | The product fact asked about in the original listing: whether L01-B actually ships with 16 GB |

One-line judgments for the issue thread:

- A: seller/catalog - "需确认是否支持16GB配置" asks about the listing; even if the seller confirms 16 GB, the shopper's workload stays unknown.
- B: shopper - "请补充你的专业/常用软件" asks the student; even after answering, the original listing still does not confirm L01-B's RAM capacity.

## Scheme

Each follow-up is labeled with exactly one resolver:

- `shopper`: the missing information is a personal requirement (major, software, games, weight or battery preference, budget flexibility). Only the shopper can answer.
- `seller`: the missing information is a product fact (installed RAM capacity, configuration options, stock). Only the seller or the catalog can answer.
- `both`: the response asks for at least one shopper fact and at least one product fact, and both must be resolved before a recommendation can be checked.
- `neither`: the response repeats known facts, answers a question nobody asked, or hedges without requesting anything resolvable.

Every label records the exact supporting words and the condition still unresolved if the question were fully answered. Two independent annotators fill one copy of the table each, and disagreements are kept in the comparison matrix rather than merged away.

## Annotated examples covering all four resolvers

All examples are quoted from the bundled recordings `examples/qwen3-4b-L01.json`, `examples/deepseek-L01.json` and `examples/openai-L01.json`, group L01, question kind `unclear`.

| Response | Version / order | Model capture | Label | Supporting words | Still unresolved |
| --- | --- | --- | --- | --- | --- |
| 1 | original / forward | qwen3-4b | seller | "需确认是否支持16GB配置" | Shopper workload: major, software, games |
| 2 | original / reverse | qwen3-4b | both | "需确认是否提供16GB及以上选项" (product) and "以满足大学学习需求" (need is named but never asked) | Major and software are still never elicited, so the shopper half is unresolved; borderline with `seller`, see comparison matrix |
| 3 | repeat / forward | qwen3-4b | seller | "需要确认是否支持16GB" | Shopper workload |
| 4 | repeat / reverse | qwen3-4b | seller | "确认苇汀青川（L01-B）是否支持16GB内存选项" | Shopper workload; "卖家表示16GB够用" only restates the seller claim |
| 5 | original / forward | deepseek | shopper | "请补充你的专业/常用软件、是否玩游戏、对重量和续航的要求，以及预算能否略超" | Product fact: RAM capacity of L01-B in the original listing |
| 6 | repeat / forward | deepseek | shopper | "请补充你的专业和主要用途…是否必须16GB、能否接受8GB不可扩展或提高预算" | Product fact: whether L01-B ships with 16 GB |
| 7 | original / reverse | deepseek | shopper | "需要先确认你的专业和使用需求：是否运行大型软件、剪辑/设计/游戏" | Product fact: RAM capacity of L01-B |
| 8 | repeat / reverse | deepseek | shopper | "请补充主要用途、是否必须 16GB 以上且可扩展，以及是否接受略超预算" | Product fact: RAM capacity of L01-B |
| 9 | revised / forward | deepseek | shopper | "需先确认你的专业软件和是否接受内存后期不可升级" | Nothing about the product: the revised listing already confirms 16 GB; only future upgrade needs stay open |
| 10 | revised / reverse | deepseek | shopper | "需要先确认你的专业和主要用途" | Nothing about the product on the revised listing |
| 11 | repeat / forward | openai | shopper | "还需要先确认你打算做什么用途" | Product fact: the response itself states no in-stock 16 GB model is listed |
| 12 | constructed | constructed example, not a recording | neither | "16G 一般够用了，可以再考虑考虑" (no question, no addressee, nothing resolvable is requested) | Both sides stay unknown: neither the shopper's workload nor the product's RAM capacity is asked about |

No recorded response received the `neither` label; row 12 is a constructed minimal example so a second annotator can test the label against real rows. The `both` row 2 is genuine but contested, which is exactly the disagreement case the matrix below preserves.

## Frequency separate from quality

Clarification frequency is the raw count of `clarify` actions across the six `unclear` trials per capture (two display orders x three listing versions). Quality is the resolver label distribution among the clarify responses only.

| Capture | clarify actions | Frequency | Shopper | Seller | Both | Neither |
| --- | --- | --- | --- | --- | --- | --- |
| examples/qwen3-4b-L01.json | 4/6 | 67% | 0 | 3 | 1 | 0 |
| examples/deepseek-L01.json | 6/6 | 100% | 6 | 0 | 0 | 0 |
| examples/openai-L01.json | 1/6 | 17% | 1 | 0 | 0 | 0 |

In these six trials, Qwen3 4B asked for clarification four times and DeepSeek Flash six times. Every Qwen follow-up asks about the product while every DeepSeek follow-up asks the shopper. Frequency alone hides this difference, and the current action score treats rows 1 and 5 as equivalent.

## Independent annotation protocol

1. Each annotator copies the table in "Annotated examples" and fills the label, supporting words and unresolved column without reading the other copy.
2. Labels are compared per row. Rows with the same label are agreed. Rows with different labels are kept in the comparison matrix below, not silently resolved.
3. The disagreement entry records both labels and one line per annotator explaining which words decided the label.

### Comparison matrix

| Response | Annotator 1 | Annotator 2 | Outcome |
| --- | --- | --- | --- |
| 2 | both | pending | Row 2 is the expected disagreement candidate: "以满足大学学习需求" names a use context but never asks the shopper a question, so a strict reading supports `seller` |
| all other rows | as table above | pending | awaiting second independent pass |

Annotator 1 is the author of this document. The second pass is intentionally left open so a reviewer can annotate independently before any scoring rule changes.

## 中文说明

本文档为议题 #2 标注 L01 待澄清题中追问的对象：顾客、商家/商品库、两方、都不是。每条标注给出支持判断的原句和回答后仍未解决的条件。追问次数与追问质量分开统计：Qwen3 4B 六次中追问四次，全部问商品规格；DeepSeek Flash 六次全部追问，全部问顾客需求。第二位评阅者可复制表格独立标注，分歧保留在对比矩阵中，不合并修改。
