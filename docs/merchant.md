# CommerceGEO 商家检查台

本地预览版，使用 Python 3.11 或更高版本，无需安装第三方依赖。以下路径以仓库根目录为准。解压独立包后，从包含 `SKILL.md` 的目录运行，省略命令中的 `skills/commercegeo/`。

## 打开与试用

Windows 用户可以双击 [Start-CommerceGEO.cmd](../skills/commercegeo/Start-CommerceGEO.cmd)。其他系统或命令行用户可运行以下命令。

```sh
python -B -X utf8 skills/commercegeo/scripts/workbench.py --open
```

首次打开会显示虚构的电饭煲示例。点击「下载模板」可得到同一案例的 Excel 表格。刷新页面会重新加载示例。如需留存，请先导出报告。关闭启动窗口或按 Ctrl+C 可停止服务。导出文件包含输入的结构化数据，分享前请脱敏。

也可以先试[无需安装的交互演示](https://nickfast2025.github.io/CommerceGEO/?lang=zh#merchant)。在线版只使用虚构商品，本地版可以检查你自己的资料。

### 用同一条需求复测

买家希望花 300 元以内买一款两人用的电饭煲。目录中的 RC-12 售价 208 元，适合 1 至 2 人。RC-30 售价 269 元，适合 2 至 4 人。RC-20 没有经过核实的人数范围。

| 操作 | 应看到的结果 | 依据 |
| --- | --- | --- |
| 查看默认示例 | 需要修正 | 第一张卡推荐 RC-12，点开默认选择 RC-30。两款都适合两人，链接仍指错了款。 |
| 仅把第一张的落地 SKU 和落地价改为 RC-12、208 元，再检查 | 需要核实 | 第二张卡的 RC-20 仍缺少适用人数。 |
| 另假设厂商确认 RC-20 适合 1 至 3 人 | 已检查项通过 | 第二款也能确认适合两人。两张推荐卡顺序不变。 |
| 如果厂商确认的是 3 至 4 人 | 需要修正 | 缺失的参数补齐了，但这款不符合两人需求。 |

实际操作时应先修正链接或数据源，再记录新的页面结果。不能在报告里改掉原始观测来证明商城已经修复。没有观察到的页面价、库存或规格请留空。

### 把一次核对变成可复测的记录

1. 点「竞品诊断」，选择我的商品 RC-20、对照商品 RC-12。两款都在预算内，但 RC-20 没有适用人数，RC-12 有错误跳转。只看排名无法推断 AI 为什么选择其中一款。
2. 点「整改清单 Excel」。第一张表按问题列出 SKU、依据和操作建议，可填负责人、复测状态与记录。查看过竞品诊断后，工作簿还会附上所选两款的比较。这个工作簿供协作，导入新数据请用「下载模板」。
3. 打开「前后对比」，点「保存为修改前」，再更新资料和复测回答，点击「检查推荐」。电饭煲示例也可以直接点「试试修正示例」。导出整改清单可带上前后对比表。
4. 跨天复测请在修改前点击「报告 JSON」。回来后先导入该文件，设为修改前的记录，再导入新表格。导入报告时以其中的当前资料重新核验，历史结论不直接复用。刷新页面会清除临时对照。

两次采集请保持买家问法、商品顺序、模型、地区、币种和促销口径一致。比较时按 SKU 和回答标签匹配，重复卡只记录首次排名。未采集回答时只核对商品。两次候选集合不同就不比较排名。程序能检查已识别的条件和币种差异，其他条件需手动核实。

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

In the [fictional demo](https://nickfast2025.github.io/CommerceGEO/?lang=en#merchant), change the first card's destination to RC-12 at 208. The verdict moves from block to review because the second card has no confirmed serving range. A verified 1–3 person range for RC-20 clears the check. A 3–4 person range excludes it. Supply observed destinations and current prices yourself. The tool does not visit live stores.

For a retest, save a copy of the first workbook as before.xlsx. Record the next observation in after.xlsx. Use the same buyer question, ordered candidates, model labels, market, currency and promotions. The comparison uses first recorded ranks and skips ranks if either observation is missing or the candidate set changed. A single retest cannot establish why the results changed.

```sh
python -B -X utf8 skills/commercegeo/scripts/merchant.py after.xlsx --before before.xlsx --compare-skus RC-20 RC-12 --worklist actions.xlsx --format json
```

Use a new output filename for each Excel worklist. It includes suggested actions, owners, retest status and notes, with extra sheets for the selected comparisons. The comparison labels and worklist are in Chinese. You can reuse an exported JSON report with no input warnings as the earlier snapshot.

See [input and output fields](../skills/commercegeo/references/input.md). The local archive contains the browser interface. The Agensi candidate contains the offline audit scripts and samples for clients that can run Python and access sibling files.

```sh
python -B -X utf8 scripts/package_skill.py --out runs/commercegeo-local.zip
python -B -X utf8 scripts/package_skill.py --agensi --out runs/commercegeo-agensi.zip
```
