# Run a small OpenAI and DeepSeek comparison

[中文说明](#小规模对比) · [Project overview](../README.md) · [Evidence and limitations](evidence.md)

These commands run a new experiment. The published [E-GEO counts](../examples/external_rankings.json) come from archived results. They do not predict the outcome of this pilot.

Start with group L01. Each provider receives three Chinese questions with four fictional products, two display orders and three listing versions. That makes **18 requests per provider**, 36 in total. The answers may incur API charges. One group is useful for checking integration and reading individual decisions. A model leaderboard would require much broader coverage.

### Before running

1. Use separate environment variables named `OPENAI_API_KEY` and `DEEPSEEK_API_KEY`. Set them locally using your usual secret manager. Supply only the variable name to `--key-env`. Keep keys out of terminal arguments, source files, issues and reports. Rotate any key exposed in chat or logs. [OpenAI key safety](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety)
2. Confirm access and pricing for [OpenAI GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) and [DeepSeek Flash](https://api-docs.deepseek.com/quick_start/pricing). The OpenAI command pins a snapshot. The [DeepSeek model name](https://api-docs.deepseek.com/) can refer to a newer serving version over time. The service may return an alias.
3. Run from the repository root with Python 3.11 or later. Use the bundled fictional catalog. The gateway sends the system instructions, question and public product cards to the named service. Review any custom catalog before sending it.

```sh
python -X utf8 -m commercegeo validate --groups L01
python -X utf8 -m commercegeo run --base-url https://api.openai.com/v1 --model gpt-5.4-mini-2026-03-17 --key-env OPENAI_API_KEY --only-groups L01 --seed 42 --timeout 180 --out runs/openai-pilot.json
python -X utf8 -m commercegeo run --base-url https://api.deepseek.com/chat/completions --model deepseek-flash --key-env DEEPSEEK_API_KEY --only-groups L01 --seed 42 --timeout 180 --out runs/deepseek-pilot.json
python -X utf8 -m commercegeo report runs/openai-pilot.json runs/deepseek-pilot.json examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out runs/pilot-comparison.html
```

### Read and extend the pilot

- Check the number of complete questions before interpreting the percentages. All models must have six valid responses to keep a question. For L01 that leaves at most two ordered observations per intent and version. A zero denominator means missing evidence.
- When available, `measurement` in each capture records the returned model, finish reason and prompt, completion and total token counts. Local captures may omit these fields. Review charges in each provider’s dashboard.
- `--only-groups L01` limits scheduling while preserving the full manifest. To extend the run, remove that flag and keep the same path, endpoint, model, seed, prompt and catalog. A completed pilot leaves 162 new requests per provider. By contrast, `--groups L01` on **run** creates a permanently smaller catalog. On **report** it selects the matched subset without calling any API.
- Authentication, quota and rate-limit errors stop collection and save progress. Check the cause first. Use `--retry-errors` only when you intend to repeat recorded failures. Successful but malformed answers stay visible for review.
- Work in the ignored `runs/` directory. Review captured answers, exported JSON, HTML and SQLite files before sharing them. The bundled pages are generated offline from reviewed examples.

## 小规模对比

上面的命令分别调用 OpenAI、DeepSeek 官方接口，再与两个不同型号的本地 Qwen 结果对照。首组 L01 每家 18 次，合计 36 次，可能产生费用。每个场景每版最多只有两个观察位置，适合核对接口和答案，样本不足以给模型排名。公开的 E-GEO 数据单独分析。

在本机用两个独立的环境变量 `OPENAI_API_KEY`、`DEEPSEEK_API_KEY` 提供凭据。`--key-env` 后只写变量名。密钥若在聊天或日志中出现过，请先撤销并换新。模型会看到购物问题和商品卡，先用随附的虚构数据。请核对对应平台的模型权限和计费，DeepSeek 别名指向的版本可能更新。

试跑命令中的 `--only-groups L01` 保留完整题库，去掉该参数并沿用其他配置及文件名即可继续。若已采集完首组，每家剩 162 次。采集命令中的 `--groups L01` 会缩小题库，报告命令中的同一参数只筛选共同样本。认证、余额或限流错误会保存进度并停止。先核实原因，再按需使用 `--retry-errors` 重试已记录的失败请求。

报告只统计各模型都完整的题，分母为零时没有可比样本。采集文件中可选的 `measurement` 保存服务返回的模型名、结束原因和用量。实际费用以服务商账单为准。请把私有文件留在 `runs/`，分享前检查回答及导出内容。
