# Build and reproduce the demo · 演示页与复现

After downloading the repository, open the walkthrough locally. Its three worked cases use the forward candidate order for the L03 conflict question, the L01 fit question and the L01 clarification question. Each case lets you compare all three listing versions and jump to the original response in the report. [Walkthrough](../examples/index.html)

The walkthrough, full report and two-model comparison open in English on the first visit. Select **中文** or **English** at the top to switch languages offline, or open a page with `?lang=zh` or `?lang=en`. For example, `report.html?lang=zh` opens the full report in Chinese. Page links carry the selected language, and browsers with local storage remember your selection. The English view translates the recorded Chinese questions and answers. Scoring and raw JSON exports use the original records. Custom text without a translation appears in its original language. [Translation files](../commercegeo/locales)

下载仓库后，可离线打开[演示首页](../examples/index.html)。首页三个案例分别来自正序的 L03 冲突题、L01 适配题和 L01 待澄清题。可比较三个版本，并跳转到对应的逐题复核窗口。

首页、完整报告和双模型报告首次打开均为英文。点击顶部的 **中文** 或在页面地址末尾加 `?lang=zh` 即可切换。站内链接沿用当前语言，浏览器允许本地存储时会记住你点选的语言。英文视图展示中文实验的译文。评分依据和导出的原始 JSON 沿用中文，未翻译的自有数据也按原文显示。

## Rebuild from the recordings · 从采集记录重建

Run this command from the repository root with Python 3.11 or later. It scores all three bundled recordings offline, reads the E-GEO ranking aggregates and checks the generated pages and results chart against the repository copies. Open `_site/index.html` to view the result. The build stops if it finds unrelated files in the output directory.

在仓库根目录运行以下命令，使用 Python 3.11 或更高版本。脚本在本地重新评分，并校验生成的页面和结果图。打开 `_site/index.html` 即可查看。若输出目录含有其他文件，构建会停止。

```sh
python -B -X utf8 scripts/build_site.py --out _site
```

## Refresh after a change · 修改演示或评分代码后

The site builder generates the walkthrough statistics and results chart. To refresh after editing a template or changing how scores are computed, run the commands below in order. If the scoring changes, check the figures quoted in the README and the corresponding tests. [Walkthrough template](../site/index.html) · [Report template](../commercegeo/report.html) · [Site builder](../scripts/build_site.py)

首页模板在 [site/index.html](../site/index.html)，报告模板在 [commercegeo/report.html](../commercegeo/report.html)。首页统计和结果图都由 [scripts/build_site.py](../scripts/build_site.py) 生成。修改后可按下面的顺序刷新示例。涉及评分口径变化时，另行复核 README 中的数字与相应测试。

```sh
python -B -X utf8 -m commercegeo report examples/qwen25-3b.json --out examples/report.html
python -B -X utf8 -m commercegeo report examples/qwen25-3b.json examples/qwen3-4b-L01.json --groups L01 --out examples/comparison.html
python -B -X utf8 scripts/build_site.py --refresh --out _site
python -B -X utf8 -m unittest discover -s tests -q
```

## GitHub Pages · 发布流程

CI runs offline checks for pushes and pull requests. To publish the three HTML pages, select **GitHub Actions** as the Pages publishing source, then open **Deploy GitHub Pages** in Actions and run it on `main`. If you substitute your own data, review the content embedded in the HTML, including product records and model replies, before publishing. You can build private experiment reports under `runs/`. [CI workflow](../.github/workflows/ci.yml) · [Pages workflow](../.github/workflows/pages.yml)

[持续集成](../.github/workflows/ci.yml)在推送和 PR 时进行离线验证。[部署工作流](../.github/workflows/pages.yml)只接受手动触发，构建任务限于 `main`。启用站点时，按 [GitHub Pages 官方说明](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)在仓库 Pages 设置中选择 GitHub Actions 作为发布源，然后在 Actions 的 Deploy GitHub Pages 工作流中选择 main 并运行。

发布目录只含 `index.html`、`report.html`、`comparison.html`。报告内嵌虚构商品、消费者问题和真实模型回复。首页另含独立复测和 E-GEO 公开排名的聚合结果。换用自有数据时，请在发布前检查所有内嵌信息。个人实验可在 `runs/` 单独生成报告。
