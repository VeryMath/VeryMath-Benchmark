# OpenCode 多轮 Agent 评测

## 研究问题

在同一模型、相同任务、常用数学库和提交接口下，允许 OpenCode 自主查询 VeryMath 之后，最终交付物能多通过多少题？如果用户提前点名对应入口，情况有什么不同？本组只比较同一 OpenCode 环境内的条件，不能用它与旧版 MLX 的差值推断框架或模型单独带来的变化。

## 预先固定的对照

原始题集与前次 156 题完全相同。每题三个独立的新会话，按种子 133983 先排列任务，再在每题内排列条件。

| 条件 | 可用方法 | 模型的操作 |
|---|---|---|
| none | 无 VeryMath，禁用原生 Skill 工具 | 直接研究问题，使用公共工具并提交 |
| native | 完整 52 个入口 | 看实际题目，自己判断是否调用及选用哪个方法 |
| named | 同一组 52 个入口 | 题目末尾另给方法名，要求先加载该方法 |

三组都可以读取输入、自行编写并执行 Python、提交结果、回读并再次提交。提交只反馈保存状态、字段数和实际数据类型。评测答案、参考依据和对错不会提供给模型。两个有方法的条件都通过 OpenCode 原生 `skill` 加载按 Git 提交核验的入口，可以进一步使用该包目录内的脚本和参考文件。模板不会自动填入方法手册。以原生工具成功事件统计实际加载，跳过、错选、多次加载和没有提交的会话都保留在分母。

已固定的指标和预算如下。

- 首要结果为每组 156 项任务中，最后一次保存的结果文件按原始严格规则完全通过的比例。首先比较 native 与 none，再比较 named 与 none、named 与 native。记录新增通过、退步、均通过、均未通过。以方法为单位整体重抽 20000 次，报告差值的 95% 区间。第二种口径只允许布尔目标对应的小写 `"true"` 和 `"false"`，沿用上次的敏感性检查。
- 每个问题独立启动一次 `opencode --standalone run`，最多 8 个模型步骤，限时 240 秒。应用请求温度 0、单步输出上限 4096 token，使用本机提供方预设的模型选项。最终以 OpenCode 会话元数据记录的实际用量为准。最多并行两个独立会话。模型的绝对版本和费用以服务商为准，不把本地的 cost=0 当作账单。
- 没有成功保存的交付物、超时、返回字段不符和错误答案均记未通过。确认属于服务中断的调用保留中断记录，恢复时只能继续缺失项。不得用多次调用中的最高成绩。格式不合格和数学判断错误分列。简短依据需存在，自动程序不认可其证明正确性。
- 单列原生调用、命中方法、成功运行 Python、计算失败后恢复、使用包内材料、复查及再次提交的统计。实际选择加载的任务是模型自行选择的，不能拿这批题与其他不同问题直接比较并宣称因果收益。
- OpenCode 有工具读写和多轮决策能力。此处使用有限权限的本地数学环境。没有开放 shell、自由联网、外部软件部署或任意工作区访问。工具相关题检查所给条件下的判断，不能据成绩推断已真实运行 MATLAB、Danus 或 Lean 项目。

## 复现准备

本组使用 macOS、OpenCode 2.5.1、GLM-5.3-Flash 与本机已配置的提供方适配器。公开目录仅登记模型 ID，不包含连接地址或凭据。需要先配置已授权的 OpenCode 本地提供方，支持原生工具调用、JSON 配置和本地文件适配器。另需安装标准评测依赖和 `mcp>=1.25,<2`。解释器可相同也可分别指定。请先阅读计算器的系统权限和固定源码。运行器使用空工作区和私有临时会话。外部请求可能花费额度。

```bash
python -m vmbench.agentic prepare --repos .work/repos
python -m vmbench.agentic run --repos .work/repos --model "$OPENCODE_MODEL" \
  --mcp-python "$MCP_PYTHON" --workers 2 --run local-runs/glm-agent --count 3
```

移除 `--count 3` 后使用相同设置继续剩余项。不要同时启动两个独立调度器。命令默认从 OpenCode 的 JSON 配置中只读取选中提供方。计算器在 macOS 独立进程内先应用限制，再读取模型代码。它只允许读取当前会话输入或已加载的一个包，写入限制在临时目录内，不向计算进程传递提供方环境变量。

原始题集摘要为 `2f68a855e3fdfbf99591ed520d055cb8f027f77668ed3c576fd6fbca1143783a`。468 个会话的任务和条件顺序摘要为 `485abbb8736c9068c1a06cb780937ea9d273c977bf905515e53c02c610acfa46`。

## 工具调用与复核

- `bench_material` 读取任务文件。题目正文和字段说明也会随首条消息给出。
- `bench_python` 允许模型自行编写计算程序，使用标准库、NumPy、SymPy、SciPy 或 NetworkX。在计算进程启动后、读取模型代码前应用 macOS 限制，标准输入只接收本次程序。工作区默认只有输入。指定包名时，必须先有当前会话的原生加载记录。仅挂载该包对应的只读目录。单次计算限 8 秒 CPU、15 秒墙钟时间和 8000 字节输出。变量不跨调用保存。
- `bench_submit` 保存有序答案和简短依据，不告诉模型得分。最后一次成功提交作为评测对象。
- `bench_inspect` 允许模型自行检查已交付的答案。

所有组都可自行决定是否计算、查看或修订。成功启动工具只说明交互已发生，程序退出状态、数学判定和可复算性需分别检查。一个会话可能调用多次工具。界面耗时包含命令启动、服务请求和本地工具，不直接与单次本地模型推理时延比较。记账采用 OpenCode 报告的 token 数，推理强度是配置请求值，无法据此确认提供方内部的推理过程。

```bash
python -m vmbench.agent_report progress --run local-runs/glm-agent
python -m vmbench.agent_report export --run local-runs/glm-agent --out local-runs/glm-results
python -m vmbench.agent_report verify --out local-runs/glm-results
python -m vmbench.agent_review --run local-runs/glm-agent --out private/glm-review
```

原始会话不公开。公开统计只保留方法 ID、动作次数、是否交付、得分、用量、时长和摘要，不包含会话内容、用户连接配置、程序原文和私有服务地址。复算公开记录可以核查分母与统计，不等于重新调用服务商或独立复审所有证明。

最后一条命令生成本机匿名待审表。只向获准审阅者提供 `review/` 中已经核对过的材料，`private-key.json` 留在组织者手中。提交正文有可能提及具体工具，匿名程度需另行检查。

## 可执行程序交付

[七道额外的程序题](../extensions/agent_programs.json)使用同一原生 OpenCode 工具和三个条件。模型先在本地计算环境自行编写及试算，再用提交接口交出可多次调用的 Python 函数。每个条件各 7 个新会话。每项使用 20 组未提供给模型的数学输入。只有 20 组全部正确才认定该程序完整通过。每个程序在独立计算环境中一次批量调用，异常退出时不能交付整组结果，记零。单独保留通过的输入数，140 个输入不能视为 140 个独立项目。

核验使用整数、分数、符号解、图枚举和直接复算等方法。数据和参考判定见 [验收代码](../vmbench/program_judge.py)。这些是公开诊断题。首次运行时输入与标准答案对模型隐藏，发布后不可再用作保密留题。

| 项目 | 首次试验固定的 SHA-256 |
|---|---|
| 七道题 | `66c395b2abe60aeb7cf28aea7cb7fa98fb1be98f98c0d25d220b1109def165f0` |
| 140 组输入 | `8202e07afb101e73dda71eca7b32345ce95d881a9e88d3c8ed5a57640cdfce17` |
| 参考输出 | `d57b5d42c8eabf7205087cce8f6558657684304c690301df8c6d7300011798e3` |
| 21 次交付的顺序 | `66e4c9406b66797d2a57ce123c3b24acbf3e38073e16df1b99487a72130448e0` |

```bash
python -m vmbench.agent_programs prepare
python -m vmbench.agent_programs run --repos .work/repos --model "$OPENCODE_MODEL" \
  --mcp-python "$MCP_PYTHON" --run local-runs/glm-programs
python -m vmbench.agent_programs export --run local-runs/glm-programs --out local-runs/glm-results
python -m vmbench.agent_programs verify --out local-runs/glm-results
```

执行和评分都需要支持相同权限限制的 macOS 环境。其他系统可以复查输入、参考答案及已经公开的统计。本实验不自动公开脚本、提交依据或本机运行日志。

## 额外的参考程序检查

三组程序交付结束后，所有模型会话均未使用包目录参数，点名组有两份程序未通过全部输入。基于这个观察，另做一次探索性复测。在全部七道题上保持相同模型、原始目标、评分函数和 20 组验收输入，额外要求调用指定的包内函数核对自选样例。预先指定的函数见 [reference_targets.py](../vmbench/reference_targets.py)。指令中不提供前一次失败的位置、回答或验收输入。

本轮为七个新会话。执行追踪记录包内指定文件的目标函数是否被调用，以及调用所在的计算步骤是否正常结束。它不证明核对过程充分，也不替代独立验收。将它与前三组分开报告，不能把它算成另一套未见题。该轮计划摘要为 `a58f97a1872c713f2f5e1ac548255271428ee200204041b0bd9753968012d4c5`。

```bash
python -m vmbench.reference_trial run --repos .work/repos --model "$OPENCODE_MODEL" \
  --mcp-python "$MCP_PYTHON" --layout packages --run local-runs/glm-reference-packages
python -m vmbench.reference_trial export --run local-runs/glm-reference-packages --out local-runs/glm-results/packages
python -m vmbench.reference_trial verify --out local-runs/glm-results/packages
```

## 路径诊断

主测试和第一批三组程序交付使用 `catalog` 布局。为避免把子模块列成额外技能，原生检索入口位于只含公开 SKILL.md 的目录，计算器在显式传入包名时读取完整包。两处的入口内容一致，但目录不同。在明确要求调用参考函数的第一次探索性运行中，GLM 曾按原生目录的绝对路径寻找脚本，引发文件不存在错误。模型不一定知道它需要改用以实际包为根的相对路径。

修正方式是使用 `--layout packages`，向 OpenCode 传入 52 个完整入口的实际父目录，继续将原生调用权限限制在这 52 个名称。每个入口的 SHA-256 在模型运行前核对。路径修正后，在新会话里重复同一套七题、同一指令与同一验收代码。两种目录布局的结果均保存，第一轮受路径问题影响。若要重新运行原布局，将上面的参数改为 `--layout catalog`、运行目录改为 `local-runs/glm-reference-catalog`，输出目录改为 `local-runs/glm-results/catalog`。

主测试的 468 个会话和原三组 21 个程序会话均无通过包目录参数访问附属程序的记录。它们描述原有配置下的可见目录与方法加载，不能用来估计修正路径后完整包的表现。

## 公开记录复算

以下命令会复算主测试、程序交付、两种目录下的参考调用情况和 [52 个 Skill 的总表](../results/opencode-glm-5.3-flash/overview.zh-CN.csv)。总表检查四组记录的摘要是否有重复，并核对两次复测使用的指令、函数和题序。复算不需要模型服务，不执行模型生成的代码。重新核验原始作答与交付程序需要经授权的本地记录。

```bash
public=results/opencode-glm-5.3-flash
python -m vmbench.agent_report verify --out "$public"
python -m vmbench.agent_programs verify --out "$public"
python -m vmbench.reference_trial verify --out "$public/catalog"
python -m vmbench.reference_trial verify --out "$public/packages"
python -m vmbench.agent_tables --verify --out "$public"
```

如需生成本地总表，先将主测试和程序验收导出到 `local-runs/glm-results`，将两次参考函数复测分别导出到其子目录 `catalog` 与 `packages`。执行 `python -m vmbench.agent_tables --out local-runs/glm-results` 即可生成 `overview.zh-CN.csv`。
