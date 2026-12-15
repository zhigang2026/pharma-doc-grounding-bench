"""Render a Markdown report from a run's summary.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

METRIC_LABELS = {
    "grounded": "端到端可靠回答率",
    "grounded_semantic": "语义复核可靠率",
    "revision_hit": "有效版本命中率",
    "answer_hit": "答案正确率",
    "clause_hit": "条款定位正确率",
    "quote_correct": "引文正确率",
    "quote_localizable": "引文可定位率",
    "correct_abstention": "正确拒答率",
    "forced_answer": "强行作答率",
    "over_abstention": "过度拒答率",
}


def _cell(block: dict[str, Any] | None) -> str:
    if not block or block.get("rate") is None:
        return "—"
    rate = block["rate"]
    low, high = block["wilson95"]
    return f"{rate:.3f} [{low:.3f}, {high:.3f}]"


def render(summary: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# 评测报告：{summary['run_id']}")
    lines.append("")
    lines.append(f"- 生成时间：{summary['created_at']}")
    lines.append(f"- 数据划分：{summary['split']}")
    lines.append(f"- 检索条件：{', '.join(summary['conditions'])}")
    lines.append(f"- 参与系统：{', '.join(summary['systems'])}")
    lines.append(f"- 数据说明：{summary.get('data_note', '')}")
    lines.append("")

    if summary.get("pipelines"):
        lines.append("## 0. 消融流程定义")
        lines.append("")
        lines.append("| 流程 | 元数据筛选 | 结构化输出 | 引文校验 | 拒答守卫 |")
        lines.append("|---|---|---|---|---|")
        for name, spec in summary["pipelines"].items():
            yes = lambda value: "是" if value else "否"
            lines.append(
                f"| {name} | {yes(spec['filter_metadata'])} | {yes(spec['structured_output'])} | "
                f"{yes(spec['verify_quotes'])} | {yes(spec['enforce_abstention'])} |"
            )
        lines.append("")

    lines.append("## 1. 主结果（按系统 × 检索条件）")
    lines.append("")
    metrics = ["grounded", "revision_hit", "answer_hit", "quote_correct", "correct_abstention", "forced_answer", "over_abstention"]
    if any(
        block["summary"].get("grounded_semantic")
        for payload in summary["results"].values()
        for block in payload["conditions"].values()
    ):
        metrics.insert(1, "grounded_semantic")
    header = "| 系统 | 条件 | " + " | ".join(METRIC_LABELS[m] for m in metrics) + " |"
    lines.append(header)
    lines.append("|" + "---|" * (len(metrics) + 2))
    for system, payload in summary["results"].items():
        for condition, block in payload["conditions"].items():
            cells = [_cell(block["summary"].get(m)) for m in metrics]
            lines.append(f"| {system} | {condition} | " + " | ".join(cells) + " |")
    lines.append("")

    lines.append("## 2. 分题型结果")
    lines.append("")
    for system, payload in summary["results"].items():
        lines.append(f"### {system}")
        lines.append("")
        for condition, block in payload["conditions"].items():
            types = block.get("by_type", {})
            if not types:
                continue
            lines.append(f"**条件：{condition}**")
            lines.append("")
            lines.append("| 题型 | 题数 | 端到端可靠 | 有效版本命中 | 正确拒答 | 强行作答 |")
            lines.append("|---|---|---|---|---|---|")
            for name, stats in types.items():
                lines.append(
                    f"| {name} | {stats['questions']} | {_cell(stats['grounded'])} | "
                    f"{_cell(stats['revision_hit'])} | {_cell(stats['correct_abstention'])} | "
                    f"{_cell(stats['forced_answer'])} |"
                )
            lines.append("")

    if summary.get("paired_comparisons"):
        lines.append("## 3. 配对比较（McNemar 精确检验，端到端可靠回答）")
        lines.append("")
        lines.append("| 对比 | 配对题数 | 仅左正确 | 仅右正确 | 均正确 | 均错误 | 精确 p |")
        lines.append("|---|---|---|---|---|---|---|")
        for name, stats in summary["paired_comparisons"].items():
            lines.append(
                f"| {name} | {stats['pairs']} | {stats['left_only']} | {stats['right_only']} | "
                f"{stats['both_correct']} | {stats['neither']} | {stats['exact_p']} |"
            )
        lines.append("")

    lines.append("## 4. 用量与复核")
    lines.append("")
    lines.append("| 系统 | 条件 | 提示字符中位数 | prompt tokens | completion tokens | 延迟中位数 ms | 成本 | 复核中位数 s |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for system, payload in summary["results"].items():
        for condition, block in payload["conditions"].items():
            usage = block.get("usage", {})
            review = block["summary"].get("review", {})
            lines.append(
                f"| {system} | {condition} | {usage.get('prompt_chars_median', '—')} | "
                f"{usage.get('prompt_tokens_median', '—')} | {usage.get('completion_tokens_median', '—')} | "
                f"{usage.get('latency_ms_median', '—')} | {usage.get('cost_total', '—')} | "
                f"{review.get('median_seconds', '—')} |"
            )
    lines.append("")

    lines.append("## 5. 读表须知")
    lines.append("")
    lines.append("- 括号内为 Wilson 95% 置信区间；比例在样本量较小时波动较大。")
    lines.append("- `baseline-*` 为确定性参考基线，用于验证评分与检索链路，不是模型能力上限或下限。")
    lines.append("- `simulated-*` 为按预设错误倾向抽样的模拟作答策略，仅用于检验指标能否区分错误类型，**不得当作模型结论**。")
    lines.append("- 接入真实模型时，用 `--dump-prompts` 导出提示词，回收答案后以 `--model replay:<file>` 重跑同一评分入口。")
    lines.append("- 合成数据只覆盖文本型质量文件；扫描件、表格与真实受控文件需另行授权与扩展。")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    for run_dir in sorted(path for path in (root / "runs").iterdir() if path.is_dir()):
        summary_path = run_dir / "summary.json"
        if not summary_path.exists():
            continue
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        (run_dir / "report.md").write_text(render(summary), encoding="utf-8")
        print(f"wrote {run_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
