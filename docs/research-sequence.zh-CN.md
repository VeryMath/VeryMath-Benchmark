# 六个指定方法的探索性对照

自由研究组的评审封存后，16 次启用 VeryMath 的会话中有 15 次只选了反例搜索，1 次只选了例子构造。这个结果只能说明该选择方式下的表现。为检验明确指定各研究环节的方法能否帮助完成项目，追加八个独立会话。新增会话在单独的目录中记录，保留原来的两套对照。

## 指定方法

| 环节 | 必须成功加载的原生 Skill |
|---|---|
| 文献检索与阅读 | `math-paper-reading` |
| 登记猜想 | `discover-math-problems` |
| 自行试算和记录反例搜索 | `counterexample-search` |
| 记录定理与证明草稿 | `proof-blueprint-review` |
| 交付复算程序 | `experiment-design` |
| 保存完整论文 | `paper-writing`，同时核验以上五项 |

方法顺序和入口由[清单](../research/sequence.json)固定。仍提供原有 52 个完整包，指定方法可以提前加载。只有本会话数据库中成功的原生调用才满足前置要求。每次都由 Agent 选择文献、拟定命题、设计检索与实验、完成论文。没有附加的数学答案或评分反馈。允许使用其他包。每一步加载都占用相同的 40 步与 20 分钟预算。是否确实掌握或正确使用方法另由研究成果反映。

## 比较范围

在[带进度提示的实验](research-guided.zh-CN.md)基础上保留模型、推理档、研究工具、题面、文献库、验收输入与评分标准。新增会话单独运行，每题一次，复用八个项目各自已有的无方法和自行选择条件。三种条件合计 24 个独立会话，分母均为 8 个项目。全部材料重新随机编号，评审者按同一套规则逐份判断，封存结果后才展示三组对应关系。

这项追加实验由主试验中观察到的选择集中现象引出。指定方法的会话晚于前两组，可能受到模型服务时段的影响，结果只作探索性报告。不可把复用的基线当成新的独立样本。额外的工具要求及输入长度也属于本次干预。与自由研究组相比推理档和进度工具都不同，不能跨组直接计算方法收益。

## 运行与核对

先完成[带进度提示的配对](research-guided.zh-CN.md)，保留原始目录。统一评审时不要事先揭示两组对应关系。追加会话的执行器逐个核对原有 16 个会话的摘要、版本和输入，在新目录按原样保留它们。八个新增问题按种子 37411 排列，每次同时运行两个不同项目。

```bash
python -m vmbench.research_studies --run local-runs/guided-v1
python -m vmbench.sequence_runtime --paired local-runs/guided-v1 --run local-runs/combined-v1 \
  --repos .work/repos --model "$OPENCODE_MODEL" --mcp-python "$MCP_PYTHON"
python -m vmbench.research_studies --run local-runs/combined-v1
python -m vmbench.research_review build --run local-runs/combined-v1 --out private/guided-review
```

另开路径图试运行时，加 `--pilot` 并改用独立目录。前 16 份的首次独立验收结果按提交摘要保留，新组不重复执行其验收。其余评审与汇总命令见[复现规程](research.md)。
