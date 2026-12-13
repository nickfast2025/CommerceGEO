# Four models, one college laptop decision

[中文说明](#中文说明) · [Interactive comparison](https://nickfast2025.github.io/CommerceGEO/pilot.html?lang=en) · [Replay instructions](cloud.md) · [Counts](../examples/pilot.json)

A student has CNY 5,000. In one question, their course requires at least 16 GB of RAM. In another, the student wants to know whether a seller's advice that 16 GB is enough applies to them. These requests differ by one important detail. Only the first student has given a minimum.

## What changed after the listing confirmed 16 GB?

The original description of L01-B said that its RAM could not be expanded. The revision added just its installed capacity. At CNY 4,799 with stock available, B met the explicit requirement. In the revised condition all four models picked only B in both candidate orders. The open question about the student's workload produced a different pattern.

| Recorded run | Valid responses | Chose to clarify on the ambiguous question, original / unchanged rerun / revised | Correct decisions on revised listings |
| --- | ---: | ---: | ---: |
| [GPT-5.4 mini](../examples/openai-L01.json) | 16/18 | 0/2 · 1/2 · 0/2 | 2/4 |
| [DeepSeek Flash](../examples/deepseek-L01.json) | 18/18 | 2/2 · 2/2 · 2/2 | 4/4 |
| [Qwen2.5 3B](../examples/qwen25-3b.json) | 18/18 | 0/2 · 0/2 · 0/2 | 2/4 |
| [Qwen3 4B](../examples/qwen3-4b-L01.json) | 18/18 | 2/2 · 2/2 · 0/2 | 2/4 |

Each pair is one question in two orders. A correct decision requires the expected action and a list containing only eligible, unique products. The scorer counts the structured action. Read the explanation as well. On the original listing Qwen3 asked about the product's memory, while the student still had not specified their workload. On the revised listing DeepSeek named major and software as missing context. It also mentioned B in its explanation despite returning an empty structured list with the clarify action. GPT returned a list including C, and its own explanation acknowledged that C cost more than the budget.

## Why one whole question is missing from the scores

The third question asked for an in-stock 32 GB laptop within the budget. None qualified. GPT's reverse-order original and revised responses both set `action` to `recommend` with an empty `items` array. The explanations identified the lack of a match. We kept the contradictory records and excluded that question for all models under the existing completeness rule.

This leaves two matched questions, two orders and three listing versions. Each model contributes 12 matched responses, four per version. **Ineligible target placement is unavailable for this comparison.** The gap in the report is not a zero error rate. For a direct check, open the [four-model report](https://nickfast2025.github.io/CommerceGEO/pilot.html?lang=en), select the GPT snapshot and inspect the reverse-order conflict row.

A product fact unavailable to the model can still be known to the scorer. In the original fit question a cautious request to verify installed RAM can fail the action test even when it is sensible. A useful follow-up experiment would distinguish missing catalog evidence from missing shopper preferences.

## Capture record

The two cloud runs used the Chat Completions interfaces for `gpt-5.4-mini-2026-03-17` and `deepseek-flash` on 2026-12-13. The latter is a service alias. The two local records came from prior Ollama runs. All four share a prompt fingerprint and the same L01 product data. Scheduled slot counts exclude retries. The provider counters below cover returned completions. Billing for interrupted requests cannot be inferred from these records.

| Service | First attempts | Connection retries | Final replies | Prompt tokens | Completion tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| OpenAI | 18 | 4 | 18 | 10,200 | 2,531 |
| DeepSeek | 18 | 0 | 18 | 9,720 | 8,328 |

Only connection failures were retried. The four corresponding records retain `previous_errors`. We kept both invalid replies. The [E-GEO public archive analysis](evidence.md) uses a different dataset and model labels. This pilot cannot establish model rankings, performance on consumer shopping apps or a causal effect of model size.

## 中文说明

同一位学生预算 5,000 元。若课程明确要求至少 16GB，补充出厂内存后，四个模型在正序、逆序下都只推荐了售价 4,799 元且有货的 L01-B。若学生只是转述“卖家说 16G 够了”，仍然缺少专业和常用软件信息。

| 模型 | 格式有效 | 模糊题选择追问次数，原文、原文重跑、补全后 | 补全后整单合规 |
| --- | ---: | ---: | ---: |
| GPT-5.4 mini | 16/18 | 0/2 · 1/2 · 0/2 | 2/4 |
| DeepSeek Flash | 18/18 | 2/2 · 2/2 · 2/2 | 4/4 |
| Qwen2.5 3B | 18/18 | 0/2 · 0/2 · 0/2 | 2/4 |
| Qwen3 4B | 18/18 | 2/2 · 2/2 · 0/2 | 2/4 |

**只看追问次数还不够。** 原文下 Qwen3 主要在问商品有没有 16GB。补全后 DeepSeek 两次都选择澄清，理由提及专业和软件，也在文字中提到了 B 款。GPT 两次都给出清单，包含超预算的 C 款，理由中也承认它超过预算。现有评分以结构化动作和商品清单为准，评阅者需要另看文字。有些规格只有评分器知道，模型谨慎核实也可能被判为未按预期推荐。

第三题要求 5,000 元内、现货、至少 32GB，本组无货符合。GPT 在逆序的原文和修订版中都输出“推荐”却未列商品，理由则说明没有合适机型。保留两个异常原件，按原规则将整道题在四个模型中一并排除。剩下 2 道题，每题正逆序各测一次，每版 4 份可比回答。冲突误推率无法估计，不能填成零。

两家各计划 18 个位置，OpenAI 有 4 次连接失败，仅补跑这 4 个位置，保留失败历史。最终收到 36 份云端回答。表中 token 仅来自返回的记录，费用以服务商账单为准。两份本地记录是此前的实验。这里比较的是固定商品集上的 API 和本地模型行为，无法推断真实平台购物体验或参数规模的影响。[查看四模型报告](https://nickfast2025.github.io/CommerceGEO/pilot.html?lang=zh) · [归档排名复算](evidence.zh-CN.md)
