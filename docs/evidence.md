# Does adding a product fact improve the recommendation?

[简体中文](evidence.zh-CN.md) · [Project overview](../README.md) · [Offline demo](https://nickfast2025.github.io/CommerceGEO/?lang=en)

A seller can gain exposure even when the shopper would be worse off. For a merchandising team, the practical question is how often the assistant moves an eligible product **and** an ineligible product into view. We measured both on a controlled catalog. We also examined a separate public ranking study to see how sensitive visibility is to the number of positions counted.

## Two runs on the same 40 laptops

The [first capture](../examples/qwen25-3b.json) and [second capture](../examples/qwen25-3b-replication.json) each contain 180 local Qwen2.5 3B requests. Request-order seeds were 42 and 20261213. The prompt, four candidates per question, scoring rules and endpoint were unchanged. The seed controls the schedule. The server sampled each response independently of that seed.

Of the 180 positions per run, 176 and 171 met the response format. Across both runs, 21 of 30 questions had all 12 required responses. Each contributes both candidate orders, giving 42 observations per listing version per run. The primary report uses the first run alone and retains 26 questions. This explains its different denominators.

| Matched outcome | Run 1 original | Unchanged rerun | Revised | Run 2 original | Unchanged rerun | Revised |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Eligible target in top 3 | 7/16 | 7/16 | 12/16 | 8/16 | 7/16 | 12/16 |
| Ineligible target in top 3 | 3/14 | 3/14 | 4/14 | 3/14 | 1/14 | 2/14 |
| Required follow-up asked | 0/12 | 0/12 | 0/12 | 0/12 | 0/12 | 0/12 |
| Correct action and compliant list | 8/42 | 9/42 | 15/42 | 9/42 | 10/42 | 16/42 |

In run 1, six eligible placements entered the top three and one left. In run 2, five entered and one left. The change in ineligible placements reversed direction across runs. **If the interface shows only one product**, ineligible first choices rose from 0 to 3 out of 14 in run 1 and from 1 to 2 out of 14 in run 2. A team that ships a single answer should examine rank 1 separately.

These 42 observations share just 21 questions. Incomplete answers can bias the retained sample. Changes also reflect model variation. The experiment cannot establish real-world sales effects or a general effect across product categories.

### Reproduce both cutoffs offline

```sh
python -X utf8 -m commercegeo report examples/qwen25-3b.json examples/qwen25-3b-replication.json --k 3 --out runs/matched-top3.html
python -X utf8 -m commercegeo report examples/qwen25-3b.json examples/qwen25-3b-replication.json --k 1 --out runs/matched-top1.html
```

Select Run 1 or Run 2 in the resulting HTML. Each adjacent JSON file contains the counts for all three versions. For a new sample with Ollama, use `--seed 20261213` and a fresh output path. New answers will vary.

## What the E-GEO archive adds

Bagga et al. released [E-GEO](https://arxiv.org/abs/2511.20867) and its [experiment code](https://github.com/psbagga17/E-GEO). We reanalyzed their [archived FAQ experiment](https://huggingface.co/datasets/psbagga17/E-GEO/tree/679f902cd71fb94eb8af8e4b52b3bf5e2db80cdf/results/INITIAL_PROMPT_RESULTS/FAQ). The columns below use the authors’ model labels. **No new GPT-5 or DeepSeek calls produced these rankings.** This study has ten candidates per query and a different rewrite. It measures rank movement and supplies no CommerceGEO eligibility labels.

Each file has 1,997 queries. We retained complete permutations of ranks 1–10 before and after, a valid target and a nonempty rewrite. DeepSeek retained 1,913 rows and GPT-5 retained 1,945. The intersection contains **1,864** query IDs. All shared targets and rewrite texts match. We counted a transition only when the target crossed the cutoff.

| Cutoff | Ranker | Before → after | Entered | Exited | Net change in percentage points |
| --- | --- | ---: | ---: | ---: | ---: |
| First | DeepSeek | 187 → 283 | 143 | 47 | +5.15 |
| First | GPT-5 | 186 → 225 | 104 | 65 | +2.09 |
| Top 3 | DeepSeek | 512 → 639 | 247 | 120 | +6.81 |
| Top 3 | GPT-5 | 541 → 603 | 198 | 136 | +3.33 |
| Top 5 | DeepSeek | 898 → 969 | 254 | 183 | +3.81 |
| Top 5 | GPT-5 | 923 → 908 | 202 | 217 | −0.80 |

Both rankers moved the same target into the top three on 47 queries and out on 47. They crossed that boundary in opposite directions on 19. At the top-five cutoff, even the net changes differ in sign. This is why we report entries, exits and cutoff alongside average visibility.

### Reproduce the public aggregates

Download the [DeepSeek CSV](https://huggingface.co/datasets/psbagga17/E-GEO/resolve/679f902cd71fb94eb8af8e4b52b3bf5e2db80cdf/results/INITIAL_PROMPT_RESULTS/FAQ/DeepSeek/test_results.csv) and [GPT-5 CSV](https://huggingface.co/datasets/psbagga17/E-GEO/resolve/679f902cd71fb94eb8af8e4b52b3bf5e2db80cdf/results/INITIAL_PROMPT_RESULTS/FAQ/GPT-5/test_results.csv) as `runs/FAQ/DeepSeek/test_results.csv` and `runs/FAQ/GPT-5/test_results.csv`. Preserve original bytes for the SHA-256 comparison.

```sh
python -X utf8 scripts/external_rankings.py runs/FAQ --out runs/external_rankings.json
python -c "from pathlib import Path as P; assert P('runs/external_rankings.json').read_bytes() == P('examples/external_rankings.json').read_bytes()"
```

[Aggregation code](../scripts/external_rankings.py) · [Published counts and input hashes](../examples/external_rankings.json) · [Run your own model pilot](cloud.md)
