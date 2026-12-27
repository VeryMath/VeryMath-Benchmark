# VeryMath Benchmark

[全部方法与固定源码](results/routing/methods.csv) · [逐题检索结果](results/routing/README.zh-CN.md)

[English](README.md) · [评测规程](docs/protocol.zh-CN.md) · [固定源码版本](locks/sources.json)

给同一模型同一道数学研究任务，比较不给方法、指定正确方法、由旧版自动选方法和由新版自动选方法四种条件。九个仓库的 52 个公开 Skill 各有三题，共 156 题。数学、证据判断和工具流程分别统计。每道题都注明可检查的字段和判断依据。

## 使用

从本仓库根目录运行 [英文说明中的命令](README.md#run-locally)。需要 Git 与 Python 3.11 以上版本。已有包含对应提交的仓库时，给 `prepare --repos` 传入它们共同的父目录。准备命令会在独立目录中调用 [Co-Math](https://github.com/VeryMath/co-mathematician) 两个固定版本的检索逻辑，建议先审阅来源。默认使用本地 MLX 运行，其他设备可以显式指定兼容接口。

完整四组共 624 次请求。只比较是否提供指定 Skill 时，可用 `--arms none target`，共 312 次。远程服务可能产生费用，使用前核对服务、数据权限与预算。结果保存在本机，默认不上传原始回答和私有材料。

长时间运行时可执行 `python -m vmbench.progress --plan .work/v1 --run local-runs/qwen4b` 查看已保存的请求和完整配对数。命令只核对完整性。中断后重新运行原命令可接续缺项。请先确认原进程已退出，避免重复调用。

## 阅读结果

[七个新增方法的程序对照](docs/programs.zh-CN.md)另用 21 道题，分别比较只给程序、只给手册、两者都给和两者都不给。

[独立审阅说明](docs/review.zh-CN.md)介绍匿名审阅表、统计范围和结果复查。

计分命令生成 `summary.json`、`skills.csv` 和 `items.json`。前三名命中衡量检索，回答正确率衡量给定字段的准确性。完整数学证明、真实工具执行和多人协作分别需要额外验证。每个 Skill 只有三道公开题，单项用于排查失败原因。

九份题库分别覆盖 [论文阅读](tasks/reading.json)、[优化](tasks/optimization.json)、[计算数学](tasks/computing.json)、[Lean](tasks/lean.json)、[自动研究](tasks/research.json)、[演化实验](tasks/evolving.json)、[写作](tasks/writing.json)、[数学工具](tasks/tools.json) 和 [SageMath](tasks/symbolic.json)。
