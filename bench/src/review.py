"""Human-review queue and reviewed-score generation.

Commands::

    python bench/src/review.py export --run bench/runs/ablation-v1 --out bench/review/queue.jsonl
    python bench/src/review.py apply --run bench/runs/ablation-v1 --reviews bench/review/reviewed.jsonl --out bench/review/applied

The exported queue contains every automatic error plus a deterministic audit
sample of automatically correct rows. Reviewers fill the ``review`` object;
``apply`` writes reviewed scores, a semantic-judgment file and a summary.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from pathlib import Path
from typing import Any

from dataset import read_jsonl, write_jsonl
from metrics import summarize


def review_id(system: str, condition: str, qid: str) -> str:
    return f"{system}|{condition}|{qid}"


def _maps(run_dir: Path) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    predictions = {(row["system"], row["condition"], row["qid"]): row for row in read_jsonl(run_dir / "predictions.jsonl")}
    scores = {(row["system"], row["condition"], row["qid"]): row for row in read_jsonl(run_dir / "scores.jsonl")}
    questions = {row["qid"]: row for row in read_jsonl(run_dir.parents[1] / "data" / "questions.jsonl")}
    return predictions, scores, questions


def export_queue(run_dir: Path, out: Path, audit_rate: float = 0.05, seed: int = 20261214) -> int:
    predictions, scores, questions = _maps(run_dir)
    rng = random.Random(seed)
    rows = []
    for key in sorted(scores):
        score = scores[key]
        if score["gold_status"] == "answered":
            needs_review = not score["grounded"]
        else:
            needs_review = bool(score["forced_answer"])
        audit = rng.random() < audit_rate
        if not (needs_review or audit):
            continue
        prediction_row = predictions.get(key, {})
        question = questions.get(score["qid"], {})
        rows.append(
            {
                "review_id": review_id(*key),
                "system": score["system"],
                "condition": score["condition"],
                "qid": score["qid"],
                "review_reason": "automatic_error" if needs_review else "correct_audit_sample",
                "question": question,
                "gold": question.get("gold"),
                "prediction": prediction_row.get("prediction"),
                "auto": {
                    key_name: score.get(key_name)
                    for key_name in (
                        "revision_hit",
                        "clause_hit",
                        "answer_hit",
                        "quote_localizable",
                        "quote_correct",
                        "grounded",
                        "correct_abstention",
                        "forced_answer",
                    )
                },
                "review": {
                    "answer_equivalent": None,
                    "quote_supported": None,
                    "review_seconds": None,
                    "reviewer": None,
                    "notes": None,
                },
            }
        )
    write_jsonl(out, rows)
    out.with_suffix(".README.md").write_text(
        "# 人工复核队列\n\n"
        "逐行填写 `review`：\n\n"
        "- `answer_equivalent`：预测答案与标准答案是否语义等价；拒答题可留空。\n"
        "- `quote_supported`：引文是否被所声称的版本/条款支持；拒答题可留空。\n"
        "- `review_seconds`：本题复核耗时（秒）。\n"
        "- `reviewer`：复核人代号。\n"
        "- `notes`：理由或争议说明。\n\n"
        "完成后运行 `review.py apply`。自动评分会保留，语义复核单独报告。\n",
        encoding="utf-8",
    )
    print(f"wrote {len(rows)} review rows to {out}")
    return 0


def apply_reviews(run_dir: Path, reviews_path: Path, out_dir: Path) -> int:
    reviews = {}
    for row in read_jsonl(reviews_path):
        key = (row.get("system", ""), row.get("condition", ""), row["qid"])
        if key in reviews:
            raise ValueError(f"duplicate review: {key}")
        reviews[key] = row

    scores = read_jsonl(run_dir / "scores.jsonl")
    reviewed_scores = []
    judgment_rows = []
    for score in scores:
        key = (score["system"], score["condition"], score["qid"])
        review = reviews.get(key)
        if not review:
            reviewed_scores.append(score)
            continue
        payload = review.get("review", review)
        row = dict(score)
        row["review_seconds"] = payload.get("review_seconds")
        row["reviewer"] = payload.get("reviewer")
        row["review_notes"] = payload.get("notes")
        if row["gold_status"] == "answered" and row["answered"]:
            answer_equivalent = payload.get("answer_equivalent")
            quote_supported = payload.get("quote_supported")
            row["answer_hit_semantic"] = bool(row["answer_hit"] if answer_equivalent is None else answer_equivalent)
            row["quote_correct_semantic"] = bool(
                row["revision_hit"]
                and row["clause_hit"]
                and (row["quote_correct"] if quote_supported is None else quote_supported)
            )
            row["grounded_semantic"] = bool(
                row["revision_hit"] and row["clause_hit"] and row["answer_hit_semantic"] and row["quote_correct_semantic"]
            )
            judgment_rows.append(
                {
                    "system": row["system"],
                    "condition": row["condition"],
                    "qid": row["qid"],
                    "answer_equivalent": answer_equivalent,
                    "quote_supported": quote_supported,
                    "grader": payload.get("reviewer"),
                    "review_seconds": payload.get("review_seconds"),
                    "rationale": payload.get("notes"),
                }
            )
        reviewed_scores.append(row)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(out_dir / "reviewed_scores.jsonl", reviewed_scores)
    write_jsonl(out_dir / "judgments.jsonl", judgment_rows)

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in reviewed_scores:
        grouped.setdefault((row["system"], row["condition"]), []).append(row)
    results = []
    for (system, condition), rows in sorted(grouped.items()):
        auto = summarize(rows)
        reviewed = summarize(rows)
        results.append(
            {
                "system": system,
                "condition": condition,
                "auto_grounded": auto["grounded"],
                "reviewed_grounded": reviewed.get("grounded_semantic"),
                "review": reviewed.get("review"),
                "questions": len(rows),
            }
        )
    summary = {"run_id": run_dir.name, "reviews_applied": len(judgment_rows), "results": results}
    (out_dir / "reviewed_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "review_report.md").write_text(_render_review_report(summary), encoding="utf-8")
    print(f"applied {len(judgment_rows)} reviews; wrote {out_dir}")
    return 0


def _render_review_report(summary: dict[str, Any]) -> str:
    lines = [
        f"# 人工复核报告：{summary['run_id']}",
        "",
        f"- 已应用复核：{summary['reviews_applied']}",
        "- 自动评分保留；语义复核可靠率单独报告。",
        "",
        "| 系统 | 条件 | 题数 | 自动可靠率 | 复核可靠率 | 复核数 | 复核中位数 s |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in summary["results"]:
        auto = row["auto_grounded"]
        reviewed = row["reviewed_grounded"]
        review = row["review"] or {}
        auto_text = "—" if not auto or auto.get("rate") is None else f"{auto['rate']:.3f}"
        reviewed_text = "—" if not reviewed or reviewed.get("rate") is None else f"{reviewed['rate']:.3f}"
        lines.append(
            f"| {row['system']} | {row['condition']} | {row['questions']} | {auto_text} | "
            f"{reviewed_text} | {review.get('reviewed', 0)} | {review.get('median_seconds', '—')} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    export = subparsers.add_parser("export")
    export.add_argument("--run", required=True, type=Path)
    export.add_argument("--out", required=True, type=Path)
    export.add_argument("--audit-rate", type=float, default=0.05)
    export.add_argument("--seed", type=int, default=20261214)

    apply = subparsers.add_parser("apply")
    apply.add_argument("--run", required=True, type=Path)
    apply.add_argument("--reviews", required=True, type=Path)
    apply.add_argument("--out", required=True, type=Path)

    args = parser.parse_args(argv)
    if args.command == "export":
        return export_queue(args.run, args.out, args.audit_rate, args.seed)
    return apply_reviews(args.run, args.reviews, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
