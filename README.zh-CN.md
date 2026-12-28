# VeryMath Benchmark

## 从查文献到写论文的研究项目

[完整对照报告](results/research-comparison/README.zh-CN.md) · [五组成绩总表](results/research-comparison/overview.zh-CN.csv) · [补充对照与 24 份评审](results/opencode-guided-v1/README.zh-CN.md) · [八个反例的复算依据](docs/research-findings.zh-CN.md)

OpenCode 2.5.1 与 GLM-5.3-Flash 共完成八个项目的 56 次独立运行，交回 25 篇论文、30 份程序。24 份研究材料齐全，12 份程序通过各自全部保留输入。没有一次同时达到六项研究质量要求。两套对照没有显示使用 Skill 能带来稳定的整体收益。

[项目规程](docs/research.zh-CN.md) · [八个项目题面](research/projects.json) · [文献来源](research/library.json) · [六项评审要求](research/rubric.json) · [独立数学核验](docs/research-math.zh-CN.md)

[主试验结果](results/opencode-research-v1/README.zh-CN.md) · [32 份匿名评审](results/opencode-research-v1/reviews.zh-CN.csv) · [分项目表现](results/opencode-research-v1/projects.zh-CN.csv) · [程序输出核验](results/opencode-research-v1/fields.zh-CN.csv)

自由安排研究的 16 对会话中，无 Skill 组保存了 4 篇论文，自选并加载 VeryMath 组保存了 6 篇。分别有 1 份和 3 份程序通过全部保留输入。两组均未有一次六项同时通过。每次平均通过项数的组间差值为 +0.125，按项目重抽的 95% 区间为 −0.50 到 +0.75。自选组有 15 次只加载了反例搜索，1 次只加载了例子构造。不能据此推断每个方法都能改善研究。

同一个 Agent 在独立工作区检索论文、按页查证、自行提出猜想、编写反例搜索、修订论断、证明一般结果、提交可重复调用的实验程序并完成论文。每个项目各运行两轮，每轮比较无 Skill 与自行选取并加载 VeryMath 的条件。两组均可查阅相同的 36 篇论文，使用相同的 Python 环境，每个会话有 40 个模型步骤和 20 分钟。

主要成绩要求一份研究工作在文献、猜想、反例搜索、证明、实验和论文六项中全部通过。程序在独立环境逐例执行，论证和引用另行评阅。相同项目的两轮重复以及同一程序的测试输入不增加独立项目数。

在[带进度提示的配对](docs/research-guided.zh-CN.md)与[六个指定方法对照](docs/research-sequence.zh-CN.md)中，每种条件各有 8 个项目。无 Skill、自选 Skill、指定六项的平均通过项数分别为 2.50、2.50、2.625，程序全过数分别为 3、3、2。指定组有一份程序只因分数返回格式失分，允许分子分母对之后，三组各有 3 份程序全过。保留输入和评分规则没有更改。补充组同时改变了提示与推理档，不能直接与主试验相减。

## OpenCode 与 GLM 的多轮评测

[OpenCode 多轮评测规程](docs/opencode.zh-CN.md) · [七个方法的程序交付题](extensions/agent_programs.json)

[完整分析](results/opencode-glm-5.3-flash/README.zh-CN.md) · [52 个 Skill 的成绩、调用与程序验收总表](results/opencode-glm-5.3-flash/overview.zh-CN.csv) · [逐题工具记录](results/opencode-glm-5.3-flash/tasks.zh-CN.csv)

在 OpenCode 2.5.1 中，每道题建立三个独立会话，由 GLM-5.3-Flash 决定是否计算、核对和修改答案。三组有相同的 Python 计算、输入读取、交付和复查工具。最后一份成功保存的文件按冻结的 156 道题独立计分。

| 组别 | 通过数 | 通过率 | 实际加载 VeryMath | 中位耗时 |
|---|---:|---:|---:|---:|
| 无 VeryMath | 127/156 | 81.41% | 0 | 8.45 秒 |
| 自主选择 | 146/156 | 93.59% | 16 | 10.53 秒 |
| 点名使用 | 149/156 | 95.51% | 156 | 13.97 秒 |

自主选择比无 VeryMath 提高 12.18 个百分点，点名组提高 14.10 个百分点。自选组在 140 道未加载手册的题上也净增 9 题，可见目录和工具配置本身也参与了比较。整套对照不单独识别手册正文的因果效应。两组均有 52 个方法可用，点名组在全部 156 道题都实际加载了对应方法。

另在 [七道程序交付题](results/opencode-glm-5.3-flash/programs.zh-CN.md)上，三组通过全部验收输入的程序分别为 7、7、5 份。点名组的两次失败分别来自缺少观测一致性检查和统计均值计算错误。不能用单次提交、试算成功或手册调用代替独立复算。

额外要求调用指定参考函数时，手册与计算目录分开的条件下有 5 题进入目标函数，3 题通过。统一为完整的包目录后，7 题都进入了目标函数，5 题通过。两次复测使用相同的七道题。主测试 468 个会话、程序交付 21 个会话、目录复测 14 个会话，共 503 个独立会话，三部分分别计分。

## Qwen3-4B 的单轮文本评测

[Qwen3-4B 成绩总表](results/qwen3-4b-v1/overview.zh-CN.csv) · [全部方法与固定源码](results/routing/methods.csv) · [逐题检索结果](results/routing/README.zh-CN.md) · [复查命令](docs/reproduce.md)

在同一台 M4 上使用 Qwen3-4B-Instruct-2507 的 4 位量化版本，先固定题目、来源、分组、预算和判定方式，再运行 624 次推理。下表的主要成绩要求一题的所有字段都正确。

| 条件 | 原始通过 | 相对无手册 | 统一布尔写法后 |
|---|---:|---:|---:|
| 无手册 | 72/156 | 基准 | 82/156 |
| 指定对应的 Skill | 61/156 | −7.05 个百分点 | 91/156 |
| 新版 52 项自动选择 | 60/156 | −7.69 个百分点 | 86/156 |
| 旧版 45 项自动选择 | 51/156 | −13.46 个百分点 | 83/156 |

原始规则要求 JSON 布尔值。查看结果后发现，带引号的布尔值在不同组出现的频率不同。单独允许与目标相符的 `"true"` 和 `"false"` 后，指定入口的差值变为 +5.77 个百分点。两种差值的 95% 重抽区间都包含零。当前结果对输出格式敏感，不足以证明给整份手册能带来稳定的数学能力提升。

七个新方法另有 21 道工具试验题。无辅助通过 6 题，只给手册 4 题，只给程序 12 题，同时提供手册与程序 12 题。程序组采用受限操作菜单并实际运行配套程序。两组总分相同，但各自有 4 道对方没有答对的题。

每个方法还增加一道不含布尔值的题。只输出数值和短标识时，无手册通过 2/52，指定入口通过 11/52。观察到低基线后，保持同一批题，恢复主试验的简短说明和输出预算，结果分别为 **21/52 和 29/52**。净增 8 题中工具流程占 7 题、数学占 1 题，证据判断持平。两种答题方式分别报告。

总计有 229 道题、1,020 份最终回答和 42 次选用程序的请求。主试验、工具对照与同题复测使用不同条件，不能将它们合并为一个通过率。公开数据可复算逐题判定的汇总值。核验自然语言论证仍需要独立审阅。

[主试验分析](results/qwen3-4b-v1/main.zh-CN.md) · [工具对照分析](results/qwen3-4b-v1/programs.zh-CN.md) · [短答复测](results/qwen3-4b-v1/short.zh-CN.md) · [52 项原始成绩](results/qwen3-4b-v1/primary-skills.csv) · [敏感性检查与短答规程](docs/short.zh-CN.md)

## 评测范围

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
