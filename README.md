# 医药质量文件版本与引用评测

医药企业的质量文件会随流程反复修订。同一问题可能同时检索到旧版、已生效新版和草案；垂直模型若引用已作废的条款，或把草案当成现行规定，审核人员就必须重新定位原文。

本项目用**合成质量文件**构建可复跑评测集，检验模型能否：按指定日期选择当期有效版本、引用正确条款与原文、在证据不足或版本冲突时明确说明。所有数据为虚构，不含客户原始资料、患者记录或企业内部 SOP。

## 目录结构

| 目录 | 内容 |
|---|---|
| [`bench/`](bench/README.md) | 完整评测工程：合成数据生成、三种检索条件、五条消融流程、自动/语义评分、人工复核、报告、31 项单元测试 |
| [`prototype/`](prototype/README.md) | 首版原型：6 个手写用例 + `bench.py` 离线基线（保留可追溯，仅用标准库） |

`bench/` 是 `prototype/` 的扩展：同一套评分口径，题集从 6 道扩到 222 道，并补齐消融流程、统计检验与人工复核链路。

## 数据集规模（schema v1.1）

| 项 | 数量 |
|---|---|
| 文档族 | 11（10 个模板 × 2 实例 + 1 个版本冲突族） |
| 文档修订记录 | 62 |
| 问题 | 222（dev 134 / test 88，按文档族隔离） |
| 可作答 / 应拒答 / 冲突 | 140 / 80 / 2 |
| 多条款联合题 | 20 |

| 题型 | 题数 | 考查点 |
|---|---|---|
| `version_boundary` | 40 | 换版前一天与生效当日 |
| `draft_distractor` | 20 | 草案混入，不得当现行规定 |
| `future_draft` | 20 | 草案已存在但尚未生效 |
| `clause_removed` | 20 | 新版删除条款，旧版已失效 |
| `draft_only_clause` | 20 | 条款仅存在于草案 |
| `pre_history` | 20 | 适用日期早于首版 |
| `cross_doc_same_clause` | 20 | 跨文件同号条款消歧 |
| `late_current` | 20 | 现行版本长期有效，草案不得提前替代 |
| `multi_clause_joint` | 20 | 同时引用同一现行版本中的多个条款 |
| `evidence_gap` | 20 | 语料中不存在该条款 |
| `conflict` | 2 | 两个同期生效版本互相矛盾 |

黄金标签由单一规则推导：**取生效区间包含 `as_of` 的已批准版本；该版本仍有全部目标条款才可作答，否则拒答**。

## 评测设计

**检索条件**：`clean`（只剩有效版本）、`mixed`（同文件全部版本，含草案）、`noisy`（mixed + 跨文件同号条款 + 干扰片段）。

**五条消融流程**：

| 流程 | 元数据筛选 | 结构化输出 | 引文校验 | 拒答守卫 |
|---|---|---|---|---|
| `direct` | 否 | 否 | 否 | 否 |
| `filter_only` | 是 | 否 | 否 | 否 |
| `structured_only` | 否 | 是 | 否 | 否 |
| `constrained` | 是 | 是 | 否 | 否 |
| `full` | 是 | 是 | 是 | 是 |

**指标**：有效版本命中率、答案正确率、条款定位正确率、引文可定位率、引文正确率、端到端可靠回答率（主指标）、正确拒答率、强行作答率、过度拒答率；比例报告 Wilson 95% 区间，同题集系统比较用 McNemar 精确检验。自动评分与语义复核分列保留，不互相覆盖。

## 快速开始

需要 Python 3.10+（工程部分还需 pytest）。

```powershell
powershell -NoProfile -File bench/run.ps1
```

或分步：

```powershell
python bench/src/synthetic.py                                      # 生成 62 份文档 / 222 题
python bench/src/experiment.py --out bench/runs/offline-v2          # 离线矩阵
python bench/src/experiment.py --out bench/runs/ablation-v1 --systems ablation
python bench/src/experiment.py --out bench/runs/prompts-v2 --dump-prompts
python bench/src/report.py
python -m pytest bench/tests -q                                    # 31 项测试
```

原型单独运行：

```sh
cd prototype && python bench.py
```

## 当前位置

**已完成**

- 数据 schema v1.1、确定性合成数据集（222 题 / 11 题型 / 20 道多条款联合题）。
- 三种检索条件 × 五条消融流程、逐题评分（版本/条款/答案/引文/拒答）、Wilson 区间与 McNemar 检验、Markdown 报告。
- 3330 条真实模型提示词导出接口、真实模型答案回放接口、语义判定接口、人工复核队列（导出/应用/报告）、31 项单元测试。
- 离线矩阵 `offline-v2`、按文档族隔离的 `offline-v2-test`、消融 `ablation-v1` 均已产出（结果表见 `bench/runs/*/report.md`）。

**尚未完成**

- 真实模型五流程 × 三条件对照（课题核心结论来源）。
- 对真实模型错误样本的实际人工复核（队列已导出，尚未填写）。
- `full` 流程过度拒答的分级/阈值策略。
- 附件与表格、跨多版本时间线题型，以及更多冲突族样本。
- token、延迟与成本统计。

> **边界**：已产出结果均来自确定性参考基线（`baseline-*`）与人为设定错误倾向的模拟策略（`simulated-*`），只证明评测链路与指标能区分机制，**不是模型结论**。

## 离线结果摘要（mixed 条件，端到端可靠回答率 / 正确拒答率）

| 系统 | 端到端可靠 | 正确拒答 | 说明 |
|---|---|---|---|
| `baseline-direct` | 0.000 | 0.244 | 最高版本号基线 |
| `baseline-filter-only` | 1.000 | 0.976 | 仅元数据筛选即足以恢复确定性基线 |
| `baseline-structured-only` | 0.000 | 0.244 | 结构化提示无法改变确定性策略 |
| `baseline-constrained` | 1.000 | 1.000 | 筛选 + 有效版本策略 + 冲突识别 |
| `baseline-full` | 1.000 | 1.000 | 完整守卫 |
| `simulated-direct` | 0.279 | 0.195 | 未筛选 |
| `simulated-filter-only` | 0.693 | 0.281 | 筛选消除检索条件差异 |
| `simulated-structured-only` | 0.279 | 0.195 | 模拟策略不受提示格式影响 |
| `simulated-constrained` | 0.693 | 0.281 | 仍会强行作答 |
| `simulated-full` | 0.693 | 1.000 | 拒答守卫消除强行作答，但过度拒答升至 0.307 |

## 可复现性说明

仓库保留数据、源码、测试、汇总 `summary.json` 与逐题 `report.md`。逐题预测与评分（`runs/**/*.jsonl`，约 15 MB）、3330 条提示词、人工复核队列原文件体积较大，未纳入版本库，运行上面的命令即可在同一随机种子下重新生成。

## 合规边界

全部流程、文号、日期与字段均为合成的演示设定，公开仓库与本地实验均使用合成质量文件。后续引入真实材料需先完成授权、脱敏与访问审查。

## 联系

深圳明数科技有限公司 · 洪志刚（zhigang.hong@mstech.ai）
