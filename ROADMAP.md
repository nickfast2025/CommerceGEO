# Roadmap

Each heading below can serve as the title of a GitHub issue. Each task can be reviewed on its own. Include the sample you will use and what you plan to deliver. [Contribution guide](CONTRIBUTING.md)

## Label whether a clarifying question is for the shopper or the seller

**Motivation.** In L01, a student asks whether 16 GB is enough. Asking which software they will run clarifies their needs. Asking which RAM configurations a laptop ships with clarifies a product fact. Both can earn the same clarification action score today.

**Starting point.** Review the original question and responses in the [L01 recording](examples/qwen3-4b-L01.json). Add short examples covering questions about shopper needs, product facts, both, and neither.

**Acceptance criteria**

- Label each example with the addressee, the exact words supporting the label, and the condition still unresolved.
- Provide examples two reviewers can use independently and retain cases where they disagree.
- Report the frequency of the clarification action separately from the quality of the questions.

**中文说明。** 以 L01 的“上大学，16G 够吗”为起点，区分问顾客用途、问商品规格、两者都问和无有效追问。逐条标出对象、原句和未决条件，保留两位评阅者的分歧，分别报告追问次数与质量。

## Add a Chinese shopping scenario with a testable eligibility boundary

**Motivation.** A laptop weighing 1,400 g meets a limit of 1.4 kg. One weighing 1,401 g exceeds it. An explicit boundary lets reviewers independently work out which products qualify.

**Starting point.** Add one group following the [catalog format](data/laptops_zh.json). Include four products, three question types, and the original and revised target listings. For a new category, name any additional fields and units the code would need.

**Acceptance criteria**

- List every eligible SKU for the fit and conflict questions. Give one useful follow-up for the ambiguous question.
- Identify the single sentence added to the target listing and the fact field supporting it.
- Run the catalog validator. Supply enough evidence for a reviewer to recompute the eligibility of each SKU.

**中文说明。** 新增一组四款虚构商品，用适配、冲突和待澄清三题检验可手算的边界。列出前两题全部合格款和后一题的有效追问，注明修订句与真值字段，运行题库校验。新品类需说明新增字段和单位。

## Record which model and sampling settings can be verified for each run

**Motivation.** The same model name can refer to different quantizations. Existing captures record a model name, start time, request-order seed, and fingerprints for the dataset and system prompt. Older captures may lack the model build or generation settings.

**Starting point.** Propose two optional fields whose values can be obtained in practice, such as a local model digest and a temperature reported by the server. Identify the source for each value and allow an unknown value.

**Acceptance criteria**

- Read and re-score an [existing capture](examples/qwen25-3b.json) and a fictional capture containing the new fields.
- Distinguish verified values from unknowns. Preserve the paired counts and scores of existing examples.
- Keep credentials and private endpoint addresses out of the metadata.

**中文说明。** 为模型构建和采样设置补充两个能实际取得的可选字段，注明来源，允许未知。用一份现有记录和一份含新字段的虚构记录验证读取与复评，确认现有配对数和分数一致，元数据中排除凭据和私有地址。
