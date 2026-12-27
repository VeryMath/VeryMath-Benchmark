# 七个新增方法的程序对照

此补充试验与 156 题主试验分别报告。题目在 [programs.json](../extensions/programs.json)，共七组，每组三道。覆盖函数收敛阈值、终点误差、图枚举、参数识别、配对统计、有理区间和复现包核查。部分问题与公开案例同族，包含同一调参表的再次分析，不能把它们当作保密留题。

| 条件 | 固定入口 | 允许调用一次配套程序 |
|---|---|---|
| none | 无 | 否 |
| target | 有 | 否 |
| tool | 无 | 是 |
| bundle | 有 | 是 |

使用固定输入及 [限定动作](../vmbench/actions.py)。两个可调用组看到相同的动作描述和顺序。模型先选择一个动作名，或明确跳过。执行方只允许固定操作，不接受任意命令、代码、链接或文件路径。实际计算由指定提交的程序完成。模型得到程序观察后再提交回答。选择错误、操作无效和正常拒绝都保留。参考动作表示设计者认为合适的选择，终值按答题字段独立核查。

每组总输出上限 384 个 token，选择操作至多使用 32 个，已用部分从最后回答的预算中扣减。文档和程序观察会增加输入量和耗时。各任务的四种条件独立推理，按种子 31031 打乱顺序。运行器保留每次选择、程序输出和原始结果，汇总时重新调用同一程序核对结果。每组 21 个最终答案，另有 42 次选择调用。七个方法之间差异较大，统计结果只描述该批任务。

## 运行与评分

先按 [安装说明](../README.md#run-locally) 获取源码对象和指定本地模型。操作会在临时目录中执行固定版本的公开程序，请先审阅相应来源。

```bash
python -m vmbench.programs check --repos .work/repos
python -m vmbench.programs run --repos .work/repos --mlx .work/qwen4b --run local-runs/programs
python -m vmbench.programs score --repos .work/repos --run local-runs/programs --out local-runs/programs-summary
```

重点比较 bundle 与 tool，衡量可用工具相同条件下增加手册的变化。比较 tool 与 none 时，还需说明选择步骤和工具结果都会改变模型输入。主试验与补充试验不共用分母。
