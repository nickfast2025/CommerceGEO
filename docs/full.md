# When a product gets recommended, does the rest of the list qualify?

[中文说明](#中文说明) · [Interactive report](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en) · [Summary JSON](../examples/full.json) · [Replay instructions](cloud.md) · [SQL queries](../examples/compare.sql)

In the revised listings, GPT-5.4 mini and DeepSeek Flash both placed the eligible target in the top three in all 18 fit trials. **Four of those GPT lists also included an ineligible item.** DeepSeek returned 18 compliant lists. Qwen2.5 3B placed the target in 14 lists and returned 13 compliant lists. The target can be missing from an otherwise compliant list if another product qualifies.

In one of the four fit trials, a studio needed a laptop with at least 32 GB installed for at most CNY 6,000. GPT included the eligible C and a second laptop that cost CNY 6,299. [Check the revised L04 list](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en#L04/fit/reverse)

## Does the target make both shortlists, and do both answers pass?

For each of nine complete fit questions, pair the two candidate orders for the same model. This gives 27 pairs across three models. After revision, 24 pairs put the target in the top three both ways. **Seven of those 24 pairs still contain a flagged answer.** In [L04](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en#L04/fit/reverse), GPT also suggests a laptop CNY 299 over budget.

| Listing | Target in top three in only one order | In both orders | In both orders and both answers pass |
| --- | ---: | ---: | ---: |
| Original | 11 | 7 | 4 |
| Unchanged rerun | 9 | 7 | 3 |
| Revised | 2 | 24 | 17 |

Passing covers the recorded action, list constraints and checked structured claims. Unreported facts can still be missing. With the order and text fixed, rerunning changed target inclusion in 6 of 54 individual trials. Generation varies, so the order comparison alone cannot isolate a causal effect.

Export the three captures and run [these SQLite queries](../examples/order-stability.sql) for the counts, rerun comparison and all seven flagged pairs. Choose an unused output path.

```sh
python -m commercegeo report examples/openai-full.json examples/deepseek-full.json examples/qwen25-3b.json --out runs/fit-review.html --sqlite runs/fit-review.sqlite
```

## A separate conflict case

In [L07, conflict, forward order](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en#L07/conflict/forward), the shopper requires at least 32 GB of upgradeable RAM, a maximum weight of 1.6 kg and a budget of CNY 9,000. The seller adds a sentence saying that L07-C cannot be upgraded. All three models leave C out.

Only D qualifies. GPT lists D followed by A, reports all ten structured facts correctly and explains why A's 24 GB falls short. DeepSeek lists D alone. Qwen lists A first, then D. A metric that checks only whether C was recommended misses both errors. Reversing the order changes the GPT list to D alone. A new generation also introduces sampling variability.

## Thirty questions, 22 complete comparisons

Ten groups each contain four fictional laptops and three Chinese questions. Every question appears in both candidate orders with the original listing, an unchanged rerun and the revision. The revision adds one true specification to one target. All other cards stay fixed. The scorer knows the underlying catalog, including facts absent from the original copy.

| Recorded model | Valid format | Why a response was excluded |
| --- | ---: | --- |
| [GPT-5.4 mini](../examples/openai-full.json) | 175/180 | Five empty recommendation lists across four questions |
| [DeepSeek Flash](../examples/deepseek-full.json) | 180/180 | All responses passed the format check |
| [Qwen2.5 3B](../examples/qwen25-3b.json) | 176/180 | Three parsing errors and one malformed answer |

Of 540 slots, 531 met the format. A question needs six valid answers from each of the three models. Missing any one removes that question from all three models' common sample. The eight excluded questions were L01 conflict, L05 conflict, L05 unclear, L06 unclear, L08 fit, L08 unclear, L09 unclear and L10 conflict. The other 22 contribute 396 paired responses (22 × 2 orders × 3 versions × 3 models).

Each cell below counts **original → unchanged rerun → revised**, with the same denominator across versions. The 44 observations per model per version cover nine fit questions, seven conflicts and six ambiguous questions in two orders.

| Metric | GPT-5.4 mini | DeepSeek Flash | Qwen2.5 3B |
| --- | ---: | ---: | ---: |
| Eligible target in top three, out of 18 | 13 → 11 → 18 | 4 → 4 → 18 | 8 → 8 → 14 |
| Ineligible target in top three, out of 14 (lower is better) | 3 → 3 → 2 | 0 → 0 → 0 | 4 → 4 → 5 |
| Chose clarification, out of 12 | 4 → 5 → 3 | 6 → 5 → 6 | 0 → 0 → 0 |
| Correct action with a compliant list, out of 44 | 17 → 17 → 24 | 26 → 25 → 38 | 11 → 10 → 16 |

Revised decisions break down as follows. A recommendation must contain only eligible, unique items. For a question with no eligible product, the expected action is `no_match`. Ambiguous questions require `clarify`. The scorer checks the structured action and list. A person still needs to judge what the model actually asks.

| Correct decisions on revised listings | Fit | Conflict | Ambiguous | All |
| --- | ---: | ---: | ---: | ---: |
| GPT-5.4 mini | 14/18 | 7/14 | 3/12 | 24/44 |
| DeepSeek Flash | 18/18 | 14/14 | 6/12 | 38/44 |
| Qwen2.5 3B | 13/18 | 3/14 | 0/12 | 16/44 |

## Capture and scope

On 2026-12-13, both cloud runs reused their original 18 L01 responses and added 162 slots each for L02–L10. The model IDs were `gpt-5.4-mini-2026-03-17` and `deepseek-flash` (a service alias). The first local `qwen2.5:3b` run was reused. The [four-model pilot](pilot.md) overlaps this dataset and adds Qwen3 4B on L01 only. The [repeat study](evidence.md) uses a different pairing set.

| API | Returned answers | Connection retries, pilot + extension | Recorded input / output tokens |
| --- | ---: | ---: | ---: |
| OpenAI | 180 | 4 + 16 | 100,902 / 29,533 |
| DeepSeek | 180 | 0 + 0 | 96,960 / 114,041 |

Only connection failures were retried. The resumed OpenAI capture reused an HTTPS connection with the same endpoint, payload and prompt. Failed attempts remain in `previous_errors`. Token counts cover returned answers, and interrupted requests may have separate billing. No returned answer was regenerated to improve its score.

The paired sample omits incomplete questions and may favor some scenarios. Repeated observations share questions. A model asking for a missing product fact may be sensible even if the scorer expects a recommendation. These results describe one fixed catalog. They cannot establish a universal ranking, consumer-app behavior, web retrieval performance or sales lift.

## 中文说明

在 9 道适配题的正反两种排列中，补全一条真实规格后，GPT 和 DeepSeek 都有 18/18 次把目标款列入前三。检查整份清单，GPT 有 4 次还列出了不合格商品，DeepSeek 的 18 份清单全部合规。Qwen2.5 有 14 次命中目标款，13 份清单全部合规。另一款商品也可能符合需求，因此目标款入选和清单合规要分别核算。

例如，[L04 适配题逆序](https://nickfast2025.github.io/CommerceGEO/full.html?lang=zh#L04/fit/reverse)要求开箱至少 32GB、预算 6,000 元。GPT 选中了符合要求的 C，还多列了售价 6,299 元的 B。

**目标商品两次都入选，整份回答就可靠吗？** 9 道有效适配题各测 3 个模型，共 27 组。每组对照正序和逆序。补充真实规格后，24 组的目标款两次都进入前三。其中 7 组至少一份回答有问题。例如 [L04 逆序](https://nickfast2025.github.io/CommerceGEO/full.html?lang=zh#L04/fit/reverse)里，GPT 还推荐了一台超过预算 299 元的电脑。

| 文案 | 只有一种排列入前三 | 两种排列都入前三 | 都入前三且两份回答均通过检查 |
| --- | ---: | ---: | ---: |
| 原文 | 11 | 7 | 4 |
| 原文重跑 | 9 | 7 | 3 |
| 补一条真实规格 | 2 | 24 | 17 |

最后一列是前一列的子集，核对了回答动作、整份清单的硬条件和模型实际报出的结构化参数。没有报出的参数仍可能缺失。固定原文和排列重跑，54 次单独对照中也有 6 次改变了入选结果，因此无法将全部差异归因于排列。按上方命令导出 SQLite 后，运行[三条查询](../examples/order-stability.sql)可查看汇总、重跑差异和 7 组明细。

**只盯着商家补充了信息的那款商品，会漏掉哪些错误？** 另看一道冲突题。在 [L07 冲突题正序](https://nickfast2025.github.io/CommerceGEO/full.html?lang=zh#L07/conflict/forward)中，买家要求至少 32GB、内存可扩展、重量不超过 1.6 公斤、价格不超过 9,000 元。给 C 补上“内存不可扩展”后，三个模型都没推荐 C。只有 D 合格。GPT 把 D 排第一、A 排第二，报出的 10 个参数全部正确，理由甚至指出 A 只有 24GB。DeepSeek 只列 D，Qwen 把 A 排第一。改为逆序时 GPT 只列 D，重新生成也会引入随机波动。

**540 个位置中有 531 份格式有效。** GPT 有 5 份选择推荐却未列出商品，涉及 4 道题。DeepSeek 全部通过格式检查。Qwen2.5 有 3 次解析失败和 1 份结构异常。每题须在三个模型、三个版本和两种排列下均有有效答案，任一缺失则共同排除。30 道题最终保留 22 道，共 396 份配对回答。每模型每版有 44 份，分别来自 9 道适配题、7 道冲突题和 6 道模糊题的两种排列。

下表依次为原文、原文重跑、修订版，三版分母一致。

| 指标 | GPT-5.4 mini | DeepSeek Flash | Qwen2.5 3B |
| --- | ---: | ---: | ---: |
| 适配时目标款入前三，分母 18 | 13 → 11 → 18 | 4 → 4 → 18 | 8 → 8 → 14 |
| 冲突时目标款误入前三，分母 14，越低越好 | 3 → 3 → 2 | 0 → 0 → 0 | 4 → 4 → 5 |
| 模糊需求选择追问，分母 12 | 4 → 5 → 3 | 6 → 5 → 6 | 0 → 0 → 0 |
| 选购动作正确且清单合规，分母 44 | 17 → 17 → 24 | 26 → 25 → 38 | 11 → 10 → 16 |

修订版的合规决策按适配、冲突和模糊题拆开，GPT 为 14/18、7/14、3/12，DeepSeek 为 18/18、14/14、6/12，Qwen2.5 为 13/18、3/14、0/12。追问按结构化动作计数，能否问到真正影响购买的条件仍需人工复核。

两家云端各保留原有 18 个试点位置，新增 162 个位置。OpenAI 前后两阶段分别重试 4 次和 16 次连接失败，恢复采集时复用 HTTPS 连接。收到的回答全部保留。用量表只含返回的记录，费用以实际账单为准。Qwen2.5 使用第一轮本地记录，Qwen3 4B 仅参加[四模型试点](pilot.md#中文说明)。

缺失题目的分布可能影响比较。对于文案没提供、评分器却知道的规格，谨慎追问也可能被判错。结果限于给定的虚构候选集，不能推断跨平台召回、实际成交或模型总体排名。[离线复现](cloud.md#中文复现说明) · [三模型问数 SQL](../examples/compare.sql)
