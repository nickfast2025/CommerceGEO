# CommerceGEO 商家检查台

本地预览版，使用 Python 3.11 或更高版本，无需安装第三方依赖。以下路径以仓库根目录为准。解压独立包后，从包含 `SKILL.md` 的目录运行，省略命令中的 `skills/commercegeo/`。

## 打开与试用

Windows 用户可以双击 [Start-CommerceGEO.cmd](../skills/commercegeo/Start-CommerceGEO.cmd)。其他系统或命令行用户可运行以下命令。

```sh
python -B -X utf8 skills/commercegeo/scripts/workbench.py --open
```

首次打开会显示虚构的电饭煲示例。点击「下载模板」可得到同一案例的 Excel 表格。刷新页面会重新加载示例。如需留存，请先导出报告。关闭启动窗口或按 Ctrl+C 可停止服务。导出文件包含输入的结构化数据，分享前请脱敏。

### 用同一条需求复测

买家希望花 300 元以内买一款两人用的电饭煲。目录中的 RC-12 售价 208 元，适合 1 至 2 人。RC-30 售价 269 元，适合 2 至 4 人。RC-20 没有经过核实的人数范围。

| 操作 | 应看到的结果 | 依据 |
| --- | --- | --- |
| 查看默认示例 | 需要修正 | 第一张卡推荐 RC-12，点开默认选择 RC-30。两款都适合两人，链接仍指错了款。 |
| 仅把第一张的落地 SKU 和落地价改为 RC-12、208 元，再检查 | 需要核实 | 第二张卡的 RC-20 仍缺少适用人数。 |
| 再从 AI 回答中删去第二张卡并检查 | 已检查项通过 | 唯一推荐的 RC-12 满足需求、价格与跳转一致。目录里的 RC-20 仍应补资料。 |

实际操作时应先修正链接或数据源，再记录新的页面结果。不能在报告里改掉原始观测来证明商城已经修复。没有观察到的页面价、库存或规格请留空。

### 换成自己的商品

用一行表示一个具体规格。纯文本先写 SKU，再写确定的事实。商品系列有多种配置时，建议用 Excel 的「商品系列」列标出哪些 SKU 可以互相对照。把每张推荐卡的顺序、重复项和未知 SKU 都保留下来。

```text
RC-12，价格 208 元，有货，适用 1-2 人
RC-30，价格 269 元，有货，适用 2-4 人
RC-20，价格 239 元，有货
```

```text
推荐 RC-12，价格 208 元，落地 SKU RC-30，落地价 269 元
推荐 RC-20，价格 239 元，落地 SKU RC-20，落地价 239 元
```

可粘贴带表头的 Excel 区域，或导入不超过 5 MB 的 .xlsx、UTF-8 CSV / TSV 商品目录、完整 JSON 案例。Excel 模板有「商品目录」「AI回答」「买家需求」三张表。请在需求表的一个单元格里输入完整条件，并将公式粘贴为值。单表商品目录也可单独导入。多组回答请使用 JSON。

### 怎么看结论

- **优化建议**逐项告诉商家应查哪份资料、核实哪个字段，或纠正推荐卡上的哪个值。已确认的不合格参数需要保留，不能为了匹配而改写。
- **SKU 核对**分开检查推荐值和点开后的实际值。推荐价与推荐款比，详情页价格与默认选中的款比。即使两个价格各自正确，指向不同 SKU 仍要修正。没有填写详情页数据时，跳转未检查。
- **商品目录**按同一 SKU 核对库存和买家条件。只检查目录时，不评判 AI 的表现。商品名称和描述不会自动变成规格依据。
- **查看识别结果**可检查实际采用的数字、单位和条件。文字输入使用本地规则，复杂语句、类目、主观偏好等需人工核对。明确缺失的证据不能从 AI 说法反推。金额需使用同一币种、同一时间点与促销条件。

## English

Open the local UI with the command above, or run these commands for an English report. The first creates a new sample file. The second checks it against the same scoring logic as the browser.

```sh
python -B -X utf8 skills/commercegeo/scripts/merchant.py --template sample.xlsx
python -B -X utf8 skills/commercegeo/scripts/merchant.py sample.xlsx --lang en
```

In the synthetic sample, change the first answer's destination to RC-12 at 208. The verdict moves from block to review because the second card has no confirmed serving range. Remove only the unverified recommendation and repeat. The remaining card passes while the catalog still flags missing evidence for RC-20. Supply observed destinations and current prices yourself. The tool does not visit live stores.

See [input and output fields](../skills/commercegeo/references/input.md). The local archive contains the browser interface. The Agensi candidate contains the offline audit scripts and samples for clients that can run Python and access sibling files.

```sh
python -B -X utf8 scripts/package_skill.py --out runs/commercegeo-local.zip
python -B -X utf8 scripts/package_skill.py --agensi --out runs/commercegeo-agensi.zip
```
