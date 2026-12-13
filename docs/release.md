# CommerceGEO v0.1.0 release candidate

[English overview](../README.md) · [中文介绍](../README.zh-CN.md) · [Evidence](evidence.md) · [Issue proposals](../ROADMAP.md)

## What ships

CommerceGEO measures shopping decisions within a fixed catalog of 40 fictional laptops and 30 Chinese questions. The experiment varies listing text and candidate order. The bilingual walkthrough and reports open in English, and the source questions and responses remain in Chinese.

- Offline scoring uses five saved captures across two full Qwen2.5 3B runs, one Qwen3 4B L01 pilot and one L01 capture each for OpenAI `gpt-5.4-mini-2026-03-17` and DeepSeek `deepseek-flash`. The CLI exports HTML, summary JSON and SQLite.
- The [two-local-model comparison](../examples/comparison.html) and the [four-model L01 pilot](../examples/pilot.html) are both included.
- A separate analysis recomputes first-place, top-three and top-five visibility for 1,864 matched queries from the public E-GEO FAQ ranking archive. [Archived ranking aggregates](../examples/external_rankings.json)

## What the captures show

Across the two full local runs, adding one true specification increased top-three exposure for eligible targets on the shared sample. Ineligible targets appeared first more often in both runs. These measurements cover selection within supplied candidates. Open-web retrieval and sales lie outside their scope. [Full experiment and limitations](evidence.md)

Each cloud model received 18 L01 task slots. Four OpenAI connection failures were retried individually. OpenAI returned 16 valid responses and two recommendations with empty item lists. DeepSeek returned 18 valid responses. Common pairing removes the conflict question for all four models, leaving two fit and two clarification observations per listing version and model. With the revised listing, both cloud models chose L01-B in both orders for the fit question. On the ambiguous question DeepSeek asked for clarification twice, and GPT recommended products twice. This is a behavioral case study of one product group. [Pilot analysis](pilot.md) · [Reproduce the pilot](cloud.md)

## 中文发布说明

CommerceGEO 在固定目录中评测中文导购。题库包含 40 款虚构笔记本、30 道问题，每题考察两种展示顺序和三种文案版本。双语演示和报告首次访问默认英文，原始题目和回答保留中文。

- 五份记录支持离线复评，包括两轮 Qwen2.5 3B 全量记录、一轮 Qwen3 4B 的 L01 记录，以及 OpenAI 与 DeepSeek 各一轮 L01 接口记录。可导出 HTML、JSON 和 SQLite。
- 本地双模型报告继续保留，新增 L01 四模型报告。另行复算的 E-GEO 公开 FAQ 排名包含 1,864 条共同查询，指标为首位、前三和前五曝光。
- 两轮本地全量实验的共同样本中，补充一条真实规格后，适配目标款都更常进入前三，冲突目标款也更常被排在首位。范围限于给定的候选商品。
- 云端两家各覆盖 18 个题位。OpenAI 仅重试了 4 个连接失败的题位，另有 2 份“推荐但商品列表为空”的回答格式无效，最终 16/18 有效。DeepSeek 18/18 有效。四模型共同配对排除冲突题，每个模型每版保留适配与待澄清各两种顺序，共 4 个观察。修订版中，两家在适配题两次都选 L01-B。在待澄清题中，DeepSeek 两次追问，GPT 两次直接推荐。该结果展示单组行为。

[全量数据与限制](evidence.zh-CN.md) · [四模型试跑解读](pilot.md) · [云端试跑复现](cloud.md) · [构建与部署](demo.md)
