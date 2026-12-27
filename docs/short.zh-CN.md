# 结构化输出的敏感性检查

主试验完成后发现部分回答把 JSON 的布尔值写成小写字符串。下列两项属于观察结果后设计的补充分析。原始得分、输出上限和主要比较保持不变。

## 对同一回答重算

只对可完整解析且数组长度正确的回答，将布尔目标对应的精确小写字符串 `"true"` 和 `"false"` 与同值 JSON 布尔值视作等价。其他字符串、数字和答案位置均保持原判定。没有补写被截断的回答。逐项记录哪些位置改变了整题判定。原始回答只在本机处理。

核对公开记录时执行以下命令。公开材料可重算计数和配对差值，检查原始文本仍需本机受限记录。

```bash
python -m vmbench.boolean_check verify --public results/qwen3-4b-v1
```

## 另一批短答题

[52 道新题](../extensions/short.json)覆盖每个方法一次，共 119 个数字或短标识字段。全部用中文，没有布尔值。输出为一个无附加说明的 JSON 数组。数字允许原有的精确分数表示和固定绝对容差。无效数组和超限未完成回答计入分母。每次最多 128 个输出 token。在同一模型和解码方式下比较四个条件。

| 条件 | 文档 |
|---|---|
| none | 无 |
| target | 预先指定的完整入口文件 |
| auto52 | 新版检索第一项的完整入口文件 |
| without_version_section | 指定入口，去除发送给模型的版本检查说明，其余文字保留 |

第四组只在已经验证提交、固定来源且没有外部操作的试验中使用。它不修改仓库，也不改变版本核验。版本说明由 Markdown 解析器定位，从该二级标题开始到下一个一级或二级标题前为止。

四组的顺序种子为 20261229。题目与指令在开始这一轮推理前固定。题集摘要为 `36c9378d8f48f03172cab96cb5e60bf106c144a19e61cde94b328a230d51adb4`，208 次请求的计划摘要为 `f384c9540888550ea072398c0055a188b31cc07d76747b97ffe706f5fa14a52a`。每个方法只有一道另外编写的题，部分沿用相同数学问题族。题型、回答格式、预算均与主试验有差异，不能把两批分数变化归因于单个因素。

```bash
python -m vmbench.short prepare --repos .work/repos
python -m vmbench.short run --repos .work/repos --mlx .work/qwen4b --run local-runs/short
python -m vmbench.short export --repos .work/repos --run local-runs/short --out results/qwen3-4b-v1
python -m vmbench.short verify --repos .work/repos --out results/qwen3-4b-v1
```
