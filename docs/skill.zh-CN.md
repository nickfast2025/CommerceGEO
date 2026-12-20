# CommerceGEO 导购检查技能 · v0.2.0

使用最新源码时，可查看[商家检查台预览版](merchant.md)，了解 Excel 导入、按 SKU 补资料和详情页核对。下文介绍已发布的 v0.2.0。

[English](skill.md) · [下载独立 ZIP](https://github.com/nickfast2025/CommerceGEO/releases/download/v0.2.0/commercegeo-skill-v0.2.0.zip) · [技能源码](../skills/commercegeo/SKILL.md) · [评测项目](../README.zh-CN.md)

导购明明知道一台电脑的内存不够，仍然把它排在第二位。把顾客的硬条件、商品规格和实际推荐顺序交给 CommerceGEO，可以查出哪些商品要撤下、哪些说法要改、哪些规格得找商家核实。

## 一分钟复查真实回答

解压 ZIP，在包含 `SKILL.md` 的目录打开终端。使用 Python 3.11 或更高版本。macOS 和 Linux 上可按实际情况将 `python` 换成 `python3`。

```sh
python -B -X utf8 scripts/audit.py assets/laptop.json --lang zh
python -B -X utf8 scripts/audit.py assets/earbuds.json --lang zh
```

第一条命令复查[三款模型的一次导购回答](https://nickfast2025.github.io/CommerceGEO/full.html?lang=zh#L07/conflict/forward)。商品为虚构笔记本，模型回答来自实测。顾客要至少 32GB 出厂内存、可扩展、重量不超过 1.6 公斤、价格不超过 9,000 元。只有 L07-D 合格。技能样例跟踪合格款 D 的排名，原文案实验跟踪的是文案改动款 C。

| 模型 | 展示顺序 | 核实正确的事实 | 完整清单 |
| --- | --- | --- | --- |
| GPT-5.4 mini | D、A | 10/10 | 未通过，A 只有 24GB |
| DeepSeek Flash | D | 5/5 | 通过 |
| Qwen2.5 3B | A、D | 未提供结构化事实 | 未通过，A 只有 24GB |

第二条命令使用虚构耳机样例。客户要求开启主动降噪后单次连续播放至少 8 小时。Buds-A 只能播放 6 小时，Buds-B 刚好达到续航和价格边界。Buds-C 缺少同等条件下的续航数据，需向商家核实后才能声称它能播放 9 小时。

## 只改一项要求

如果顾客接受 **24 GB** 呢？将 `assets/laptop.json` 复制到 `SKILL.md` 所在目录，命名为 `try-24.json`。只把 `constraints.min_ram_gb` 从 `32` 改为 `24`，保留原商品、顺序和回答。

```sh
python -B -X utf8 scripts/audit.py try-24.json --lang zh
```

此时 L07-A 和 L07-D 都合格，三份清单全部通过。GPT 核实正确的参数仍是 10/10。这里用新门槛复评原记录，无法据此推断模型面对新问题时会怎样回答。

## 安装到 Agent

将解压后的整个 `commercegeo` 文件夹复制到所用客户端对应的一个目录下。打开该文件夹应能直接看到 `SKILL.md`。下载了完整源码的用户，请复制 [skills/commercegeo](../skills/commercegeo)，仓库根目录下的同名文件夹是评测程序。

| 客户端 | 相对项目根目录的安装位置 | 在聊天框试用 |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `.agents/skills/commercegeo/` | `$commercegeo 运行电脑样例，为什么第二张卡不合格？` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/commercegeo/` | `/commercegeo 查一下耳机样例哪些说法缺少证据。` |
| [Cursor 编辑器](https://cursor.com/docs/context/skills) | `.cursor/skills/commercegeo/` | 在 Agent 聊天框输入 `/`，选择 `commercegeo`，让它运行样例。 |

若未识别，请重启客户端。路径来自客户端文档。自动化测试覆盖解压后的独立检查器，未逐一测试各客户端界面。检查器只用 Python 标准库，无需联网或密钥。Agent 客户端的模型调用及数据处理取决于你的配置。涉及内部数据时，建议将文件脱敏后直接在本地运行检查器。

## 换成自己的商品

> 顾客预算 500 元以内，耳机打开主动降噪后单次要听满 8 小时。B 和 C 都有货，都支持主动降噪。B 售价 500，开降噪能听 8 小时。C 售价 399，写着带充电盒共 28 小时。导购推荐 B、C、C，写 B 售价 469、C 单次能听 9 小时。哪些说法能发给顾客？

B 达标，售价改回 500 元。C 首次排第 2，第 3 位重复。含充电盒的总续航无法证明单次续航，需要找商家核实。若是顾客只问“16G 内存够吗”，则先问顾客平时同时使用哪些软件。

也可以复制 [earbuds.json](../skills/commercegeo/assets/earbuds.json)，将数据换成你的案例，每个文件放一个购买需求。字段和单位见[输入约定](../skills/commercegeo/references/input.md)。

| 字段 | 填写方式 |
| --- | --- |
| `products` | 每个型号一行。用唯一的 `sku`，用 `stock` 表示是否有货。未知规格留空值 `null`，不要猜。 |
| `constraints` | 价格上限 `max_price`、内存下限 `min_ram_gb`、重量上限 `max_weight_g`、内存能否扩展 `upgradeable`、单次播放小时数下限 `min_playback_hours`、主动降噪 `noise_cancelling`。上限和下限均含等号。 |
| `answers` | 可选。按实际顺序保留卡片、重复项和模型声称的事实。省略即可只筛商品。 |
| `target` | 可选。指定要追踪首次排名的商品。 |
| `needs_clarification` | 若顾客需求不明，无法决定如何选购，填 `true`。 |

```sh
python -B -X utf8 scripts/audit.py my-case.json --lang zh
```

去掉 `--lang zh` 默认输出英文。需要机器可读的字段时改用 `--format json`。程序只检查结构化证据，未覆盖的条件和自然语言理由需要人工复核。它不会实时检索商城、调用模型、测量全网排名或预测销量。

## 复验发布包

在仓库根目录运行

```sh
python -B -X utf8 -m unittest tests.test_skill tests.test_skill_package tests.test_skill_replay -v
python -B -X utf8 scripts/package_skill.py --out runs/commercegeo-skill-v0.2.0.zip
```

从 540 个已记录题位中取出 **531 份格式有效的回答**，与原评分器核对合格商品、预期动作、整单决策、目标排名和事实计数。其余 9 份无效回答单独计数。三模型配对比较仍采用共同完整的 22 道题。独立 ZIP 只含 6 个技能文件，不含完整采集记录和本地配置。
