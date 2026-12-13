# CommerceGEO v0.1.0 release candidate

[English overview](../README.md) · [中文介绍](../README.zh-CN.md) · [Evidence](evidence.md) · [Issue proposals](../ROADMAP.md)

## What ships

CommerceGEO evaluates Chinese shopping decisions in a fixed catalog. Ask whether a laptop with 16 GB is enough, then inspect the assistant’s choice, the facts it cited and the conditions the shopper gave. The interactive walkthrough and reports open in English and include a Chinese switch. Raw questions and responses stay in Chinese.

- Score 40 fictional laptops across 30 questions, two candidate orders and three versions of a listing.
- Replay two full Qwen2.5 3B runs and one 18-request Qwen3 4B pilot offline. Export HTML, JSON or a SQLite database.
- Compare first-place, top-three and top-five visibility in 1,864 matched queries from the public E-GEO FAQ archive.
- Start a [small cloud pilot](cloud.md) and resume later without repeating completed requests.

## How to read the results

Across the two full runs, adding one true specification increased top-three exposure for eligible targets on the shared sample. Ineligible targets appeared first more often in both runs. The fixed shortlist excludes web retrieval, and these counts cannot establish a sales effect. The archived E-GEO rankings are a separate analysis. This candidate includes no live OpenAI or DeepSeek responses.

## 中文发布说明

首版聚焦中文导购在给定候选商品中的选择。英文界面可切换中文，原始题目和模型回答保留中文。提供两轮 Qwen2.5 3B 全量记录、一轮 Qwen3 4B 小样本、SQLite 问数导出，以及 E-GEO 公开排名复算。

共同样本中，补充一条真实规格后，两轮适配商品都更常进入前三，冲突商品被排在第一的次数也都上升了。现有结果不能推断开放平台曝光或销量。本候选版未包含新调用 OpenAI 或 DeepSeek 得到的回答。

[复核数据和限制](evidence.zh-CN.md) · [云模型试跑步骤](cloud.md#小规模对比) · [演示构建与部署](demo.md)
