# 方法入口检索结果

[52 个方法及源码位置](methods.csv) · [156 条检索明细](routes.csv) · [评测设计](../../docs/protocol.zh-CN.md)

每题只把题目正文交给 Co-Math 检索器，前 1 或前 3 项中包含预先指定的入口才计为命中。旧版检索 45 项，新版检索 52 项。两版候选都只含公开方法。未返回结果也计入分母。表中分数衡量选择与指定入口的一致性，其他方法也可能答对问题。

| 范围 | 题数 | 旧版首选 | 新版首选 | 旧版前三 | 新版前三 |
|---|---:|---:|---:|---:|---:|
| 全部方法 | 156 | 36 | 100 | 57 | 133 |
| 两版共有的 45 个方法 | 135 | 36 | 89 | 57 | 117 |
| 新增 7 个方法 | 21 | 0 | 11 | 0 | 16 |
| 数学 | 72 | 14 | 47 | 22 | 62 |
| 证据判断 | 51 | 7 | 24 | 11 | 39 |
| 工具流程 | 33 | 15 | 29 | 24 | 32 |

新版中，32 个方法在各自的三道题上都进入前三。17 个方法三次都排第一。以下五个方法三次均未排第一。任务只有三道，应查看逐题结果后再判断需要调整的方向。

| 入口 | 三题中进入前三的次数 |
|---|---:|
| graph-theory-researcher | 2 |
| math-paper-reading | 3 |
| math-paper-review | 2 |
| open-problem-research-pipeline | 2 |
| paper-writing | 1 |

## 重放

在仓库根目录准备指定版本并核对两个 CSV。需要 Git、Python 3.11 以上版本、仓库依赖和固定提交的源码。使用本地副本时将 `.work/repos` 换成已有仓库的共同父目录，并跳过获取步骤。

```bash
python -m vmbench fetch --repos .work/repos
python -m vmbench prepare --repos .work/repos --plan .work/v1
python -m vmbench.inventory --plan .work/v1 --repos .work/repos --out results/routing --verify
```
