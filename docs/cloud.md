# Reproduce the cloud comparisons · 云端对比复现

## Three models on 30 questions

The main experiment compares GPT-5.4 mini, DeepSeek Flash and the first Qwen2.5 3B run on ten groups of fictional laptops. Each group has one fit question, one conflict question and one question that calls for clarification. Three listing versions and two candidate orders give 180 slots per model and 540 across the three models.

Each cloud run kept its original 18 L01 slots and added 162 across L02–L10. The `*-L01.json` files preserve the pilot snapshots, so the L01 answers occur in both reports. Format validity and the common sample are reported separately from slot coverage. A question enters the shared comparison when all three models have a valid answer for every version and order. The report gives the denominator for each metric. [Main report](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en) · [Main analysis](full.md)

From the repository root, replay the captures offline with Python 3.11 or later. This command scores saved answers locally.

```sh
python -B -X utf8 -m commercegeo report examples/openai-full.json examples/deepseek-full.json examples/qwen25-3b.json --out examples/full.html
```

## Four-model L01 pilot

The pilot adds Qwen3 4B and covers only L01. The model set changes which questions meet the pairing rule. Rebuild this report independently.

```sh
python -B -X utf8 -m commercegeo report examples/openai-L01.json examples/deepseek-L01.json examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out examples/pilot.html
```

| Cloud model | L01 slots | Valid answers | Capture notes |
| --- | ---: | ---: | --- |
| `gpt-5.4-mini-2026-03-17` | 18 | 16 | Four connection failures were retried individually. Two answers chose `recommend` with an empty item list. |
| `deepseek-flash` | 18 | 18 | All final responses met the required answer format. |

Common pairing excluded the conflict question across the four pilot models. The fit and clarification questions survived in both orders, giving four observations per version and model. With revised copy, both cloud models chose L01-B for the fit question in both orders. When the shopper's needs were unspecified, DeepSeek asked a follow-up twice and GPT recommended products twice. This case describes one group. The E-GEO reanalysis uses archived FAQ rankings with its own query counts. [Pilot analysis](pilot.md) · [E-GEO aggregates](../examples/external_rankings.json)

## Collect a fresh sample

Set the two environment variables named below through your local secret manager. Check provider access and pricing. API calls send the instructions, question and product cards to the provider. The OpenAI model ID pins a snapshot. The DeepSeek alias can change over time.

```sh
python -B -X utf8 -m commercegeo validate --groups L01
python -B -X utf8 -m commercegeo run --base-url https://api.openai.com/v1 --model gpt-5.4-mini-2026-03-17 --key-env OPENAI_API_KEY --only-groups L01 --seed 42 --timeout 180 --out runs/openai.json
python -B -X utf8 -m commercegeo run --base-url https://api.deepseek.com/chat/completions --model deepseek-flash --key-env DEEPSEEK_API_KEY --only-groups L01 --seed 42 --timeout 180 --out runs/deepseek.json
python -B -X utf8 -m commercegeo report runs/openai.json runs/deepseek.json examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out runs/pilot.html
```

To extend your captures to 30 questions, rerun the two `run` commands with `--only-groups L01` removed. Keep the same settings and output paths. After a complete L01 collection this adds 162 slots per provider. Using `--groups L01` on `run` creates a smaller manifest, while the same option on `report` selects saved answers for comparison. Score the extended runs with the first local Qwen2.5 3B recording.

```sh
python -B -X utf8 -m commercegeo report runs/openai.json runs/deepseek.json examples/qwen25-3b.json --out runs/full.html
```

Authentication, quota and rate-limit errors save progress and stop collection. Check the cause before using `--retry-errors` for recorded request or parsing failures. Returned JSON with an invalid answer structure remains in the capture for inspection. Optional `measurement` fields hold the reported model, finish reason and token counts when available. Use provider billing records for charges. Keep personal runs in `runs/` and review exports before sharing. If a key is exposed, revoke and replace it.

## 中文复现说明

**三模型主实验。** GPT-5.4 mini、DeepSeek Flash 和第一轮 Qwen2.5 3B 回答同一套 30 道中文导购题。每组各一题适配、冲突和待澄清，按三种文案版本、两种候选顺序运行。每模型 180 个题位，合计 540 个。两家云端各复用 L01 原有的 18 个题位，再追加 L02–L10 的 162 个题位。L01 快照与全量记录共享同一批 L01 回答。题位总数、格式有效数及跨模型共同配对分母分别列示。每道题须在三个模型的所有版本和顺序上均有效，才纳入共同比较。仓库根目录执行第一段命令，即可从随附记录离线复评。[三模型报告](https://nickfast2025.github.io/CommerceGEO/full.html?lang=zh) · [主实验解读](full.md)

**L01 四模型试点。** 第二段命令加入 Qwen3 4B，单独重建试点。两家云端各覆盖 18 个题位。OpenAI 定向重试 4 个连接失败的题位，另有两份回答选择 `recommend` 却返回空商品列表，最终 16/18 有效。DeepSeek 为 18/18。四模型共同配对排除冲突题，每模型在每个版本留下适配、待澄清两道题的正反顺序，共 4 个观察。修订版中，两家在适配题的两种顺序都选 L01-B。待澄清题中，DeepSeek 两次追问，GPT 两次直接给出商品。这是一个商品组的行为案例。E-GEO 公开 FAQ 排名另行复算，使用独立的查询分母。[试点解读](pilot.md) · [双本地模型报告](https://nickfast2025.github.io/CommerceGEO/comparison.html?lang=zh)

**自行采集。** 第三段命令先采 L01。请在本机设置 `OPENAI_API_KEY` 和 `DEEPSEEK_API_KEY`，确认模型访问权限和计费。接口会接收提示词、题目和商品卡。OpenAI 使用固定快照，DeepSeek 别名对应的服务版本可能变化。要扩展至全量，用相同配置和输出路径再次执行两条 `run` 命令，移除 `--only-groups L01`。初次 L01 已完成时，每家追加 162 个题位。最后一段命令生成自采三模型报告。`run --groups L01` 会创建较小的题库清单，而 `report --groups L01` 从已存记录中筛选题目。

认证、额度或限流错误会保存进度并停止，检查原因后按需用 `--retry-errors` 重试已记录的请求或解析失败。返回了 JSON 但答题结构无效的记录可单独检查。`measurement` 可含服务方返回的模型名、结束原因和用量，费用以服务商账单为准。私有采集存入 `runs/`，分享前检查导出内容。若密钥泄露，请撤销并更换。
