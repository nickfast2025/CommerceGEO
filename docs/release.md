# CommerceGEO v0.1.0 · Release notes · 发布说明

[English overview](../README.md) · [中文介绍](../README.zh-CN.md) · [Build the demo](demo.md) · [Issue proposals](../ROADMAP.md)

## Three models on the same 30 shopping questions

The main report compares GPT-5.4 mini, DeepSeek Flash and Qwen2.5 3B within a fixed catalog of 40 fictional laptops. The 30 Chinese questions cover fit, conflict and requests that need clarification. Each question runs against three listing versions in two candidate orders. That gives 180 slots per model and 540 across the experiment. Each cloud model reused 18 L01 slots from its pilot and added 162 for nine more groups. Qwen2.5 3B contributes its first full local run.

The bilingual report distinguishes recorded slots, valid responses and the questions that retain every required answer across all three models. It gives the denominator for each paired metric, with the candidates and responses available for inspection. [Main report](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en) · [Results and denominators](full.md) · [Replay the cloud comparisons](cloud.md)

Of 540 slots, 531 answers passed the format checks. Twenty-two questions had complete results across all models. GPT and DeepSeek both placed the eligible target in the top three in 18 of 18 revised fit trials. GPT returned 14 fully compliant lists and DeepSeek returned 18. [Inspect a list with an over-budget laptop](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en#L04/fit/reverse)

## Additional evidence

- **Four-model L01 pilot.** Qwen3 4B joins the three main models for one group. GPT had 16 valid responses in 18 slots and DeepSeek had 18. The common sample retained the fit and clarification questions in both orders. With revised copy, both cloud models chose L01-B twice on the fit question. DeepSeek asked for clarification twice on the ambiguous question, and GPT recommended products twice. [Four-model pilot](https://nickfast2025.github.io/CommerceGEO/pilot.html?lang=en) · [Pilot analysis](pilot.md) · [Two-local-model comparison](https://nickfast2025.github.io/CommerceGEO/comparison.html?lang=en)
- **Local repeat run.** Across two complete Qwen2.5 3B runs, adding one accurate specification increased top-three exposure for eligible targets on their common sample. Ineligible targets also appeared first more often in both runs. These observations measure selection among the supplied candidates. [Local experiment](evidence.md) · [First local run](https://nickfast2025.github.io/CommerceGEO/report.html?lang=en)
- **Public ranking archive.** A separate reanalysis recomputes first-place, top-three and top-five visibility for 1,864 matched queries from the public E-GEO FAQ ranking archive. [Archived ranking aggregates](../examples/external_rankings.json)

## Reproduce the results

Seven saved CommerceGEO files support offline scoring. The five self-contained HTML pages open in English and can switch to Chinese. The original questions and answers are in Chinese. The CLI also exports summary JSON and SQLite. [Walkthrough](https://nickfast2025.github.io/CommerceGEO/?lang=en) · [Build commands](demo.md)

## 中文发布说明

540 个位置中，531 份回答格式有效，三个模型共同保留 22 道题。补全规格后，两款云端模型在 18 次适配测试中都把目标款列入前三。逐项检查整份清单，GPT 有 14 份全合规，DeepSeek 有 18 份。[查看多列了一台超预算电脑的清单](https://nickfast2025.github.io/CommerceGEO/full.html?lang=zh#L04/fit/reverse)

三模型主实验在固定目录内比较 GPT-5.4 mini、DeepSeek Flash 和 Qwen2.5 3B。题库含 40 款虚构笔记本、30 道中文导购问题，涵盖适配、冲突和待澄清。每题使用三种文案、两种候选顺序，每模型 180 个题位，共 540 个。两家云端各复用原试点 18 个 L01 题位，再追加九组 162 个题位。本地模型采用第一轮 Qwen2.5 3B 全量记录。报告分别给出题位数、有效回答数和跨模型共同配对样本，可以逐题核对候选款、回答和指标分母。[三模型报告](https://nickfast2025.github.io/CommerceGEO/full.html?lang=zh) · [主实验结论与分母](full.md) · [云端复现](cloud.md)

- **L01 四模型试点。** 加入 Qwen3 4B，仅考察一组。GPT 为 16/18 有效，DeepSeek 为 18/18。共同样本保留适配和待澄清两道题的正反顺序。修订版中，两家在适配题两次都选 L01-B。遇到待澄清题，DeepSeek 两次追问，GPT 两次直接推荐。另保留 L01 双本地模型报告。[四模型试点](https://nickfast2025.github.io/CommerceGEO/pilot.html?lang=zh) · [试点解读](pilot.md) · [两款本地模型对比](https://nickfast2025.github.io/CommerceGEO/comparison.html?lang=zh)
- **本地重复实验。** 在两轮 Qwen2.5 3B 的共同样本中，补入一条真实规格后，适配目标款都更常进入前三，冲突目标款也更常被排在首位。结果描述给定候选内的选择。[本地实验与限制](evidence.zh-CN.md)
- **公开排名归档。** E-GEO 单独复算 1,864 条共同查询的首位、前三和前五曝光。[归档复算数据](../examples/external_rankings.json)

七份 CommerceGEO 记录可离线复评。五份独立 HTML 均可切换中英文，首次访问默认英文，原始提问和回答沿用中文。命令行还可导出汇总 JSON 和 SQLite。[离线演示](https://nickfast2025.github.io/CommerceGEO/?lang=zh) · [构建与部署](demo.md)
