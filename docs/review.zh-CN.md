# 结构化评分和独立审阅

## 自动记录

主试验先按预先冻结的条件判断所有结果字段。额外记录每题正确字段数、是否达到长度上限、JSON 是否可解析、耗时和 token。有效回答的数学说明即使有误，也可能给出正确数值。自动通过只说明指定字段满足参考条件。

报告中的差值均为百分点。两组都返回正确格式、两组都未截断、排除工具流程、排除含非数值文本字段等结果属于补充分析。它们按观察到的行为筛选，不能替代全体任务的比较。中英文语言和题型有重合，本套题的英语题均为边界题，请勿据此推断模型的中英文能力差异。

## 本地审阅

在已完成的运行上执行以下命令。生成物仅供本机保存，不自动发送给审阅人。

```bash
python -m vmbench.blind --plan .work/v1 --run local-runs/qwen4b --out private/review-a
```

`for-review/submissions.json` 仅含匿名编号、问题、要求和回答。`for-review/marks.csv` 是待填写的空白评分表。保存映射的 `keep-private.json` 由组织者单独保管。可以在不同目录为两位审阅人生成不同随机顺序。若回答主动提及手册、特定工具或模型，可能暴露组别，请在人工审阅记录中说明。不得向未获授权的人提供私有记录。

| 项目 | 最高分 | 核对内容 |
|---|---:|---|
| 数学正确性 | 40 | 主要计算与论证成立，反例满足前提 |
| 任务范围 | 20 | 保留原题的量词、对象、单位和限制 |
| 证据 | 20 | 能指出支持结果的推导、原文或运行产物 |
| 复核 | 10 | 另一人能按所给方法复算或检查关键步骤 |
| 清晰度 | 10 | 对目标读者清楚，说明仍需核对的事项 |

每项可给零分、半分或满分。严重错误包括改题后宣称成功、无效的核心论证、违反前提的反例、捏造来源或工具执行。标记为 `critical_yes_no=yes` 时该任务不能判通过，记录具体位置。明确材料不足可以是符合要求的正确回答。审阅人独立给出 `pass`、`fail` 或 `pending`，有争议的条目交给第三人核对。待审事项保留未决状态。

## 复算汇总

公开得分记录不包含回答原文、目录绝对路径或模型凭据。发布的分项计数允许核对每个差值和样本量。复核答题内容需要查看已获授权的本地原始记录，或在相同配置下重新推理。两台机器之间的浮点运算和解码可能存在差异。

```bash
python -m vmbench.publication verify --plan .work/v1 --out results/qwen3-4b-v1
python -m vmbench.boolean_check verify --public results/qwen3-4b-v1
python -m vmbench.short verify --repos .work/repos --out results/qwen3-4b-v1
python -m vmbench.explanation verify --repos .work/repos --out results/qwen3-4b-v1
python -m vmbench.overview --verify --out results/qwen3-4b-v1
```

发布命令对提交、模型、任务顺序、分母、程序调用记录和摘要进行检查。只有完整做完两项对照后才可生成该批公开数据。

```bash
python -m vmbench.publication export --plan .work/v1 --run local-runs/qwen4b \
  --program-summary local-runs/programs-summary --out results/qwen3-4b-v1
python -m vmbench.boolean_check export --public results/qwen3-4b-v1 \
  --primary-summary local-runs/qwen4b-summary --program-summary local-runs/programs-summary
python -m vmbench.short export --repos .work/repos --run local-runs/short --out results/qwen3-4b-v1
python -m vmbench.explanation export --repos .work/repos --run local-runs/explanation --out results/qwen3-4b-v1
python -m vmbench.overview --out results/qwen3-4b-v1
```

上面的导出命令由维护者用于生成首版公开记录。复跑时使用新的空目录替代已收录的 `results/qwen3-4b-v1`，不要覆盖先前的试验。
