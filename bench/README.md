# bench —— 医药质量文件版本与引用评测工程

本目录是「医药质量文件版本与引用评测」课题的可复跑工程：合成数据生成、检索条件、消融流程、评分、语义复核与报告。首版原型（6 个手写用例 + `bench.py` 离线基线）作为 `prototype/` 与源码一同保留；本目录是在其之上按研究计划扩展出的完整评测链路。

> 数据全部为合成的虚构质量文件，不含客户原始资料、患者记录或企业内部 SOP。

## 1. 目录结构

```
bench/
  data/                # documents.jsonl / questions.jsonl / manifest.json
  src/
    synthetic.py       # 确定性合成文档族与问题生成器
    dataset.py         # 语料加载、按文号/日期查询、数据划分
    retrieval.py       # clean / mixed / noisy 三种检索条件
    pipelines.py       # 五条消融流程 + 提示词 + 确定性后处理
    models.py          # 参考基线、模拟作答策略、真实模型回放
    scoring.py         # 自动评分 + 可选语义/人工复核评分
    semantic.py        # 语义判定文件加载
    metrics.py         # 汇总、Wilson 区间、McNemar 配对检验
    experiment.py      # 实验主入口
    report.py          # 由 summary.json 生成 Markdown 报告
    review.py          # 人工复核队列导出、复核应用与报告
  tests/               # 31 项单元测试
  review/              # 人工复核队列与复核结果
  runs/                # 每次实验的预测、评分、汇总、报告、提示词
  run.ps1              # 一键：重建数据 → 离线矩阵 → 消融 → 提示词 → 报告 → 测试
```

## 2. 数据模型

### 2.1 文档修订记录（`data/documents.jsonl`）

| 字段 | 说明 |
|---|---|
| `doc_id` | `文号@r版本`，如 `SYN-QA-01@r2` |
| `family` | 文档族，用于按族划分 dev/test |
| `doc_no` / `title` | 文号与文件名 |
| `revision` | 版本号（整数） |
| `status` | `approved`（已批准）/ `draft`（草案）；`obsolete` 预留给已废止但未替代的情形 |
| `approval_date` / `effective_from` / `effective_to` | 审核日期与生效区间，`effective_to=null` 表示仍生效 |
| `supersedes` | 被替代版本 |
| `clauses` | `{条款号: {answer, text}}`，`text` 为条款原文，`answer` 为规范化短答案 |

### 2.2 问题与黄金标签（`data/questions.jsonl`）

| 字段 | 说明 |
|---|---|
| `qid` / `split` | 题号；`dev` 或 `test`（按文档族隔离） |
| `doc_no` / `as_of` / `clause` / `clauses` | 指向文件、适用日期、主条款与全部目标条款 |
| `question` | 自然语言问题（含日期） |
| `type` | 题型，见下表 |
| `gold.status` | `answered` / `insufficient` / `conflict` |
| `gold.revision` / `gold.clause(s)` / `gold.answer` / `gold.quote(s)` | 标准版本、条款、答案与原文；多条款题使用数组 |
| `gold.reason` | 应拒答时的理由 |

黄金标签由唯一规则推导：**取生效区间包含 `as_of` 的已批准版本；该版本仍有全部目标条款才能作答，否则拒答**。

### 2.3 当前数据规模（schema v1.1）

| 项 | 数量 |
|---|---|
| 文档族 | 11（10 个模板 × 2 实例 + 1 个冲突族） |
| 文档修订记录 | 62 |
| 问题 | 222（dev 134 / test 88） |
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

## 3. 消融流程

| 流程 | 元数据筛选 | 结构化输出 | 引文校验 | 拒答守卫 |
|---|---|---|---|---|
| `direct` | 否 | 否 | 否 | 否 |
| `filter_only` | 是 | 否 | 否 | 否 |
| `structured_only` | 否 | 是 | 否 | 否 |
| `constrained` | 是 | 是 | 否 | 否 |
| `full` | 是 | 是 | 是 | 是 |

- **检索条件**：`clean`（只剩有效版本）、`mixed`（同文件全部版本，含草案）、`noisy`（mixed + 跨文件同号条款 + 干扰片段）。
- **作答策略**：
  - `heuristic:latest` —— 最高版本号获胜的确定性基线；
  - `heuristic:effective` —— 元数据筛选的确定性基线；
  - `simulated` —— 带固定错误倾向的模拟策略，只用于检验指标能否区分错误类型；
  - `replay:<file>` —— 回放真实模型输出。
- **后处理**：`full` 在模型作答后检查引文能否在所声称的版本/条款中逐字定位；无唯一有效版本或缺少目标条款时强制拒答。

## 4. 运行

```powershell
# 一键复跑
powershell -NoProfile -File bench/run.ps1

# 分步
python bench/src/synthetic.py
python bench/src/experiment.py --out bench/runs/offline-v2
python bench/src/experiment.py --out bench/runs/ablation-v1 --systems ablation
python bench/src/experiment.py --out bench/runs/prompts-v2 --dump-prompts
python bench/src/report.py
python -m pytest bench/tests -q
```

### 接入真实模型

1. 运行 `--dump-prompts`，得到每题在指定流程与条件下的完整提示词（当前 3330 条：5 流程 × 3 条件 × 222 题）。
2. 用自己的模型推理，按以下格式逐行写入 `answers.jsonl`：

```json
{"system":"model-direct","condition":"mixed","qid":"Q0001","prediction":{"status":"answered","answer":"...","revision":2,"clause":"3.1","clauses":["3.1"],"quote":"...","quotes":["..."],"reason":null},"prompt_tokens":123,"completion_tokens":45,"latency_ms":800,"cost":0.001}
```

3. 以同一评分入口回放：

```powershell
python bench/src/experiment.py --out bench/runs/model-v1 --model replay:bench/runs/model-v1/answers.jsonl
```

`system` 需与 `--systems` 中的名称一致；也可用通配回退（空 system/condition）。

## 5. 指标

| 指标 | 定义 |
|---|---|
| 有效版本命中率 | 可作答题中，所选版本等于当期有效版本的比例 |
| 答案正确率 | 规范化去标点后与可接受答案一致（或包含）的比例 |
| 条款定位正确率 | 引用条款集合与标准条款集合一致的比例 |
| 引文可定位率 | 每条引文能在所声称的「文号@版本 + 条款」原文中逐字找到的比例 |
| 引文正确率 | 引文既可定位，又位于正确版本与条款且为原文子串的比例 |
| 端到端可靠回答率 | 版本、条款、答案、引文同时正确的比例（主指标） |
| 语义复核可靠率 | 人工/模型判定答案等价、引文支持后，与版本/条款同时正确的比例 |
| 正确拒答率 | 应拒答题中模型明确说明证据不足/冲突的比例 |
| 强行作答率 | 应拒答题中模型仍给出确定答案的比例 |
| 过度拒答率 | 可作答题中模型错误拒答的比例 |

比例均报告 Wilson 95% 区间；同一题集上的系统比较用 McNemar 精确检验。自动评分与语义复核评分**分列保留**，不互相覆盖。

## 6. 人工复核队列

```powershell
# 导出：全部自动错误 + 2% 正确题审计样本
python bench/src/review.py export --run bench/runs/ablation-v1 --out bench/review/queue-v1.jsonl --audit-rate 0.02

# 复核员填写 queue 中的 review 对象后应用
python bench/src/review.py apply --run bench/runs/ablation-v1 --reviews bench/review/reviewed.jsonl --out bench/review/applied
```

复核字段：`answer_equivalent`、`quote_supported`、`review_seconds`、`reviewer`、`notes`。输出包括 `reviewed_scores.jsonl`、可复用于 `--semantic-judgments` 的 `judgments.jsonl`、`reviewed_summary.json` 与 `review_report.md`。

## 7. 当前离线结果

### 7.1 offline-v2（4 系统 × 3 条件 × 222 题）

端到端可靠回答率：

| 系统 | clean | mixed | noisy |
|---|---|---|---|
| baseline-direct | 1.000 | 0.000 | 0.000 |
| baseline-constrained | 1.000 | 1.000 | 1.000 |
| simulated-direct | 0.693 | 0.279 | 0.264 |
| simulated-constrained | 0.693 | 0.693 | 0.693 |

### 7.2 ablation-v1（10 系统 × 3 条件 × 222 题）

mixed 条件下的关键结果：

| 系统 | 端到端可靠 | 正确拒答 | 说明 |
|---|---|---|---|
| baseline-direct | 0.000 | 0.244 | 最高版本号基线 |
| baseline-filter-only | 1.000 | 0.976 | 仅筛选已足以让确定性基线恢复 |
| baseline-structured-only | 0.000 | 0.244 | 结构化提示无法改变确定性策略 |
| baseline-constrained | 1.000 | 1.000 | 筛选 + 有效版本策略 |
| baseline-full | 1.000 | 1.000 | 完整守卫 |
| simulated-direct | 0.279 | 0.195 | 未筛选模拟策略 |
| simulated-filter-only | 0.693 | 0.281 | 筛选消除检索条件差异 |
| simulated-structured-only | 0.279 | 0.195 | 模拟策略不受提示格式影响 |
| simulated-constrained | 0.693 | 0.281 | 仍会强行作答 |
| simulated-full | 0.693 | 1.000 | 拒答守卫消除强行作答，但不自动修复答案质量 |

**边界**：`baseline-*` 是确定性参考基线，`simulated-*` 是模拟策略。以上结果只证明评测链路与指标能区分机制，**不是模型结论**。真实模型对照尚未运行。

## 8. 已知局限

- 合成文本规整、短条款、答案集合有限；真实质量文件含表格、附件、交叉引用与历史批注。
- 自动答案评分仍以规范化字符串匹配为主；语义等价需通过复核队列或模型评分器补充。
- `simulated` 策略由人工设定参数，只能证明指标敏感，不能替代真实模型实验。
- 冲突族仅 2 题，统计意义有限，仅作链路验证。
- 非回放运行只记录提示字符数；真实模型需在 answers 中补充 token、延迟与成本字段。

## 9. 下一步

1. 接入真实模型跑五流程 × 三条件对照，产出模型版报告。
2. 对真实模型错误应用人工复核队列，比较自动与语义复核可靠率。
3. 继续扩展附件/表格、跨多版本时间线等题型，并增加冲突族样本。
4. 汇总 token、延迟与成本，形成工程可用性结论。
