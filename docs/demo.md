# Build and reproduce the demo · 演示页与复现

Open the bundled walkthrough offline after downloading the repository. It follows the L03 conflict question, the L01 fit question and the L01 clarification question, all in forward candidate order. Each case shows the original, rerun and revised listing responses. [Walkthrough](../examples/index.html)

| Page | What to inspect |
| --- | --- |
| [Walkthrough](../examples/index.html) | Three worked examples with links to the underlying responses |
| [Full report](../examples/report.html) | Questions, candidates and scores for the full Qwen2.5 3B sample |
| [Local model comparison](../examples/comparison.html) | Qwen2.5 3B and Qwen3 4B on L01 |
| [Four-model pilot](../examples/pilot.html) | The same L01 questions across the two local models, GPT-5.4 mini and DeepSeek Flash |

All four pages open in English on a first visit. Use **中文 / English** to switch or append `?lang=zh` or `?lang=en` to a page URL. Links carry the current language, and browsers that permit local storage remember the selection. The translation changes the display. Scoring and raw JSON exports use the original Chinese records, and custom text without a translation appears in its original language. [Translation files](../commercegeo/locales)

下载仓库后可离线打开上表四页。首页可逐版查看 L03 冲突题、L01 适配题和 L01 待澄清题的正序回答。完整报告展示 Qwen2.5 3B 全量样本。双模型报告保留两款本地模型的 L01 对比，四模型报告加入两家云端接口的实测记录。首次访问默认英文，顶部可即时切换中文，或在地址后加 `?lang=zh`。页面链接传递语言选择，浏览器允许时会记住偏好。评分和原始 JSON 沿用中文，自有数据中尚未翻译的文本按原文显示。

## Rebuild the site · 重建站点

Run from the repository root with Python 3.11 or later. The five saved CommerceGEO recordings comprise two full Qwen2.5 3B captures, one Qwen3 4B L01 capture and one L01 capture from each cloud provider. It also reads a separate set of aggregates reconstructed from the public E-GEO FAQ rankings. It checks the pages and results chart against the repository copies. Open `_site/index.html` after the build. The script stops if the output directory contains unrelated files.

在仓库根目录使用 Python 3.11 或以上版本执行。脚本离线读取五份已保存的 CommerceGEO 记录、单独复算的 E-GEO 公开排名汇总，并核对页面与结果图。生成后打开 `_site/index.html`。若输出目录含其他文件，构建会停止。

```sh
python -B -X utf8 scripts/build_site.py --out _site
```

## Refresh the bundled pages · 刷新随附页面

After a template or scoring change, rebuild the three reports, refresh the walkthrough and chart, then run the tests. If scoring changed, also check the figures quoted in the READMEs. [Walkthrough template](../site/index.html) · [Report template](../commercegeo/report.html) · [Site builder](../scripts/build_site.py)

修改模板或评分代码后，按下列顺序重建三份报告、刷新首页和结果图，再运行测试。评分口径有变化时，请一并核对中英文 README 中的数字。

```sh
python -B -X utf8 -m commercegeo report examples/qwen25-3b.json --out examples/report.html
python -B -X utf8 -m commercegeo report examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out examples/comparison.html
python -B -X utf8 -m commercegeo report examples/openai-L01.json examples/deepseek-L01.json examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out examples/pilot.html
python -B -X utf8 scripts/build_site.py --refresh --out _site
python -B -X utf8 -m unittest discover -s tests -q
```

## GitHub Pages · 发布流程

CI runs offline checks on pushes and pull requests. Select **GitHub Actions** as the Pages publishing source, then manually run **Deploy GitHub Pages** on `main`. The four self-contained HTML files are `index.html`, `report.html`, `comparison.html` and `pilot.html`. Each report embeds its product data and model responses. Review any custom data before publishing. [CI workflow](../.github/workflows/ci.yml) · [Pages workflow](../.github/workflows/pages.yml)

推送和 PR 会触发离线检查。在仓库 Pages 设置中将发布源设为 **GitHub Actions**，再手动选择 `main` 运行 **Deploy GitHub Pages**。发布目录只含上述四份独立 HTML。自有数据、模型回答和报告明细也会内嵌在页面中，公开前请先检查。
