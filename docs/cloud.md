# Reproduce the four-model L01 shopping pilot

[中文说明](#小规模对比) · [Four-model report](../examples/pilot.html) · [Pilot analysis](pilot.md)

## Replay the saved responses offline

The pilot combines two cloud API captures with two local Qwen models on the same four fictional laptops. To regenerate the bilingual report from the repository root, use Python 3.11 or later. This command scores saved answers and makes no API requests.

```sh
python -B -X utf8 -m commercegeo report examples/openai-L01.json examples/deepseek-L01.json examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out examples/pilot.html
```

| Cloud model | Task slots | Valid responses | Capture notes |
| --- | ---: | ---: | --- |
| `gpt-5.4-mini-2026-03-17` | 18 | 16 | Four connection failures were retried. Two responses chose `recommend` with an empty list of items, which the schema marks invalid. |
| `deepseek-flash` | 18 | 18 | All 18 final responses met the output format. |

Each model had three questions, two candidate orders and three listing versions. Scoring requires a complete set of six valid answers per question across every model. The shared comparison therefore excludes the conflict question for all four models. The fit and ambiguity questions in both orders yield four observations per version and model.

With revised copy, GPT and DeepSeek both selected L01-B for the fit question in both orders. With the shopper's needs unspecified, DeepSeek asked a follow-up in both orders and GPT recommended products in both. The two observations per question show how these models behaved in this case. The public E-GEO reanalysis uses archived FAQ rankings and reports its own denominators. [Pilot analysis](pilot.md) · [E-GEO ranking aggregates](../examples/external_rankings.json)

## Collect your own L01 sample

New API calls require model access and may incur charges. Set the two environment variables named below using your usual local secret manager. Pass only the variable name to `--key-env`. If a key has been exposed, revoke it and create a replacement. The model receives the instructions, the question and the public product cards, so review custom inputs before collection. Confirm current access and prices with each provider. The OpenAI model ID pins a snapshot. The DeepSeek alias may change serving versions.

```sh
python -B -X utf8 -m commercegeo validate --groups L01
python -B -X utf8 -m commercegeo run --base-url https://api.openai.com/v1 --model gpt-5.4-mini-2026-03-17 --key-env OPENAI_API_KEY --only-groups L01 --seed 42 --timeout 180 --out runs/openai-pilot.json
python -B -X utf8 -m commercegeo run --base-url https://api.deepseek.com/chat/completions --model deepseek-flash --key-env DEEPSEEK_API_KEY --only-groups L01 --seed 42 --timeout 180 --out runs/deepseek-pilot.json
python -B -X utf8 -m commercegeo report runs/openai-pilot.json runs/deepseek-pilot.json examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out runs/pilot-comparison.html
```

- **Extend a capture.** `--only-groups L01` schedules the pilot against the full catalog manifest. Remove that flag and retain the same output path and settings to continue. After all 18 L01 slots have been captured, a full pass adds 162 slots per provider. Using `--groups L01` on `run` creates a smaller manifest. On `report` it selects an existing common subset.
- **Handle failures.** Authentication, quota and rate-limit errors save progress and stop collection. Check the cause. Use `--retry-errors` only for recorded request or parsing failures you intend to retry. A returned JSON object with an invalid answer structure remains available to review.
- **Review what you share.** Optional `measurement` fields include the model name returned by the service, finish reason and token counts when supplied. Use the provider's billing record for actual charges. Keep personal captures in `runs/` and inspect all embedded records before sharing reports or databases.

## 小规模对比

L01 实测包含两份云端 API 记录和两份本地 Qwen 记录。仓库根目录运行本页第一条 `report` 命令即可离线重建四模型报告。原有[双本地模型报告](../examples/comparison.html)继续保留。

两家云端各有相同的 18 个题位，即 3 道题 × 2 种候选顺序 × 3 个文案版本。OpenAI 仅对 4 个连接失败的位置进行了重试，另有两份回答选择 `recommend` 却给出空商品数组，最终有效 16/18。DeepSeek 有效 18/18。由于冲突题未满足全体配对条件，四个模型都排除该题。每个模型每版保留适配与待澄清两道题的正反顺序，共 4 个观察。

文案修订后，两家在适配题的两种顺序都选择 L01-B。对于同一位没说明使用场景的顾客，DeepSeek 两次追问，GPT 两次直接推荐商品。这个结果仅用于复核单组行为。E-GEO 公开 FAQ 排名的复算使用另一套归档数据和分母。[试跑解读](pilot.md)

要自行采集，使用第二段命令。事先在本机设置 `OPENAI_API_KEY` 和 `DEEPSEEK_API_KEY`，确认模型访问权限和计费，先用随附的虚构商品。机器会向服务商发送题目和商品卡，DeepSeek 的模型别名可能随时间更新。`--only-groups L01` 保留完整题库，可沿用配置继续剩余 162 个题位。认证、余额或限流错误会保存进度并停止。检查原因后再按需使用 `--retry-errors` 重试失败请求。服务返回的模型名、结束原因和用量可见于记录的 `measurement` 字段，费用以服务商账单为准。私有采集放在 `runs/`，分享前核对回答和导出内容。
