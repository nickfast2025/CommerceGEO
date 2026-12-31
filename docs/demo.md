# Build and reproduce the demo · 演示页与复现

Start at the [walkthrough](https://nickfast2025.github.io/CommerceGEO/?lang=en). Browse the three-model comparison there, then select a question in the [main report](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en) to inspect the four candidates and each saved answer. The six pages also open offline after downloading the repository.

| Page | What to inspect |
| --- | --- |
| [Offer check and quiz](https://nickfast2025.github.io/CommerceGEO/check.html?lang=en) | Paste your own observations or try the 12 rice cooker cases in English, Chinese, Japanese or Brazilian Portuguese. This page uses no local storage. |
| [Walkthrough](https://nickfast2025.github.io/CommerceGEO/?lang=en) | Three-model results and three worked Qwen2.5 3B cases |
| [Three-model main report](https://nickfast2025.github.io/CommerceGEO/full.html?lang=en) | GPT-5.4 mini, DeepSeek Flash and Qwen2.5 3B across 30 questions, with 180 slots each (540 total) and separate common-sample scores |
| [Four-model L01 pilot](https://nickfast2025.github.io/CommerceGEO/pilot.html?lang=en) | The same three models plus Qwen3 4B on four fictional laptops and three questions |
| [Local model comparison](https://nickfast2025.github.io/CommerceGEO/comparison.html?lang=en) | Qwen2.5 3B and Qwen3 4B on L01 |
| [Qwen2.5 3B report](https://nickfast2025.github.io/CommerceGEO/report.html?lang=en) | Individual answers and scores from the first full Qwen2.5 3B run |

Each page opens in English on a first visit. Select **中文 / English**, or add `?lang=zh` or `?lang=en` to the URL. Links carry the current selection, and browsers that permit local storage remember it. The models received Chinese prompts. Scoring and raw JSON exports use the original records. Custom text without a translation appears in its original language. [Translation files](../commercegeo/locales)

下载仓库后可离线打开六页。先在[首页](https://nickfast2025.github.io/CommerceGEO/?lang=zh)查看三模型对比，再进[主报告](https://nickfast2025.github.io/CommerceGEO/full.html?lang=zh)逐题检查候选款和回答。主实验覆盖 30 道题，每模型 180 个题位，合计 540 个，评分单列共同配对分母。另有 L01 四模型试点、L01 两款本地模型对比和第一轮 Qwen2.5 3B 单模型报告。首页还保留 L03 冲突、L01 适配和 L01 待澄清三个正序案例，可逐版查看。首次访问默认英文，可用 **中文 / English** 切换或在地址后加 `?lang=zh` 或 `?lang=en`。页面链接传递选择，浏览器允许时会记住偏好。实测提问、评分和原始 JSON 均沿用中文记录，新增数据缺少译文时展示原文。

## Rebuild the site · 重建站点

Run this command from the repository root with Python 3.11 or later, then open `_site/index.html`. The builder checks the six pages and results chart against the bundled copies. Choose an empty directory or an existing site output directory.

```sh
python -B -X utf8 scripts/build_site.py --out _site
```

The builder reads seven saved CommerceGEO files. Two are full cloud captures, two are their L01 snapshots, two are full Qwen2.5 3B runs and one is a Qwen3 4B L01 run. Each full cloud capture reuses its 18 L01 slots. Only the first Qwen2.5 3B run enters the three-model main comparison. The E-GEO ranking chart uses separate aggregates from a public archive. [Main experiment](full.md) · [Pilot analysis](pilot.md)

在仓库根目录用 Python 3.11 或以上版本执行上述命令，然后打开 `_site/index.html`。脚本核对六个页面和结果图，输出到空目录或已有的站点构建目录。七份记录包含两家云端各一份全量记录和一份 L01 快照、两轮 Qwen2.5 3B 全量记录及一轮 Qwen3 4B 的 L01 记录。云端全量记录复用各自 L01 已有的 18 个题位。三模型主实验采用第一轮 Qwen2.5 3B。E-GEO 排名图另读公开归档的复算汇总。

The public build also places three localized share pages and three PNGs under `_site/7/`. The [English](https://nickfast2025.github.io/CommerceGEO/7/), [Chinese](https://nickfast2025.github.io/CommerceGEO/7/zh.html) and [Brazilian Portuguese](https://nickfast2025.github.io/CommerceGEO/7/pt.html) cards all point to [issue #7](https://github.com/nickfast2025/CommerceGEO/issues/7). The example compares an AI quote with a displayed page price. No purchase was observed.

线上版另含三语分享页及配图，二维码和留言按钮都指向同一条讨论。离线演示压缩包保留原有六页。

## Refresh the bundled pages · 刷新随附页面

After a template or scoring change, rebuild the four reports, refresh the walkthrough and chart, then run the tests. Check any figures quoted in the project documentation after a scoring change. [Walkthrough template](../site/index.html) · [Report template](../commercegeo/report.html) · [Builder](../scripts/build_site.py)

修改模板或评分代码后，按下列命令重建四份报告、刷新首页和结果图，再运行测试。评分口径有变化时，一并核对文档引用的数字。

```sh
python -B -X utf8 -m commercegeo report examples/openai-full.json examples/deepseek-full.json examples/qwen25-3b.json --out examples/full.html
python -B -X utf8 -m commercegeo report examples/openai-L01.json examples/deepseek-L01.json examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out examples/pilot.html
python -B -X utf8 -m commercegeo report examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out examples/comparison.html
python -B -X utf8 -m commercegeo report examples/qwen25-3b.json --out examples/report.html
python -B -X utf8 scripts/build_site.py --refresh --out _site
python -B -X utf8 -m unittest discover -s tests -q
```

## GitHub Pages · 发布流程

CI runs offline checks on pushes and pull requests. Select **GitHub Actions** as the Pages publishing source, then manually run **Deploy GitHub Pages** on `main`. The Pages artifact contains the five self-contained HTML files listed above. Each report embeds product data and model responses. Review any custom records before publishing. [CI workflow](../.github/workflows/ci.yml) · [Pages workflow](../.github/workflows/pages.yml)

推送和 PR 会触发离线检查。在仓库 Pages 设置中将发布源设为 **GitHub Actions**，再手动选择 `main` 运行 **Deploy GitHub Pages**。发布目录含上表六份独立 HTML。商品卡、模型回答和报告明细都会内嵌到页面，公开自有数据前请核对内容。
