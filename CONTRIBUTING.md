# Contributing

Pick a question from the [roadmap](ROADMAP.md) and describe what you want to check in an issue. If you already have an example or a fix, you can open a pull request directly. One catalog group, one reproducible scoring discrepancy, or a small set of annotations documenting a disagreement is enough for a review. English and Chinese submissions are welcome.

**Review a shopping follow-up.** Open [the offline L01 exercise](examples/l01-review.html) in your browser from a local copy. Choose who could answer A or B and explain what would still be unknown. The page supports English, Chinese and Brazilian Portuguese. Review your draft before opening issue #6. Nothing is posted automatically.

## Propose a catalog group

Follow the [Chinese catalog](data/laptops_zh.json). Use four fictional products with unique SKUs and one independent spec sheet for the three questions.

- **Fit.** Name the hard constraints the target meets and list every eligible SKU.
- **Conflict.** Identify the condition the target violates and list every eligible alternative. Explain why if none qualify.
- **Clarification.** Identify the missing shopper requirement. Give two possible answers that would change the recommendation.

In the revision, add one verified fact to the target listing. Include the exact sentence and its source field in the PR. For a new category that needs additional fields, start with one group and the question it would test.

## Reproduce a result

Run the relevant checks from the repository root. The bundled recordings can be scored offline.

```sh
python -X utf8 -m commercegeo validate
python -X utf8 -m unittest discover -s tests -q
python -X utf8 -m commercegeo report examples/qwen25-3b.json --groups L01 --out runs/review.html
```

For a scoring change, provide one minimal response and the action, rank or denominator before and after the change. Include the group ID, question type, display order, listing version and `k`. Explain how any missing response affects pairing. Keep personal captures in `runs/`. Replace buyer and order details, secrets and private service addresses with fictional values before sharing a minimal excerpt.

## 中文说明

可以从[路线图](ROADMAP.md)选题，也可以直接提交现成样例或修复。一个商品组、一条可复现的评分差异，或一组记录评阅分歧的标注都可以单独评审。

**独立复核一条导购追问。** 下载项目后，用浏览器打开[三语练习页](examples/l01-review.html)，从 A、B 中选一条判断谁能回答，写下回答后仍不确定的事。先写完，再打开第 6 号议题。页面只生成草稿，由你决定是否提交。

商品组沿用[中文题库](data/laptops_zh.json)，用四款虚构商品、唯一 SKU 和同一份独立规格回答三道题。适配题列出目标满足的条件和全部合格 SKU。冲突题说明目标违反的条件、合格替代品或全组无解的原因。待澄清题指出缺少的信息，并举例说明哪两种回答会改变推荐。修订仅为目标补一条规格，PR 提供原句和真值字段。新品类可先提一组商品及其要检验的问题。

复核时运行上方相应命令。评分修改请给最小回答、改动前后的动作、排名或分母，注明组 ID、题型、展示顺序、文案版本、`k` 及缺失回答对配对的影响。个人记录放在 `runs/`。公开附件使用最小脱敏片段，买家、订单、密钥和内网地址用虚构值代替。
