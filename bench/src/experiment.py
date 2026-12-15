"""Experiment runner.

Offline usage::

    python bench/src/experiment.py --out runs/offline-v2
    python bench/src/experiment.py --out runs/ablation-v1 --systems ablation
    python bench/src/experiment.py --out runs/prompts --dump-prompts

Real-model usage::

    python bench/src/experiment.py --out runs/model-v1 --model replay:runs/model-v1/answers.jsonl
    python bench/src/experiment.py --out runs/model-v1-sem --model replay:... --semantic-judgments judgments.jsonl

The offline run executes deterministic reference baselines and a simulated
answering policy. It proves the harness end to end; it is *not* a model result.
"""

from __future__ import annotations

import argparse
import json
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any

from dataset import Corpus, read_jsonl, write_jsonl
from metrics import by_type, mcnemar, summarize
from models import ReplayModel, abstain, build_model
from pipelines import PIPELINES, evidence_for, pipeline_features, postprocess_prediction, render_prompt
from retrieval import CONDITIONS
from scoring import score_one

SYSTEMS: dict[str, tuple[str, str]] = {
    "baseline-direct": ("direct", "heuristic:latest"),
    "baseline-filter-only": ("filter_only", "heuristic:latest"),
    "baseline-structured-only": ("structured_only", "heuristic:latest"),
    "baseline-constrained": ("constrained", "heuristic:effective"),
    "baseline-full": ("full", "heuristic:effective"),
    "simulated-direct": ("direct", "simulated"),
    "simulated-filter-only": ("filter_only", "simulated"),
    "simulated-structured-only": ("structured_only", "simulated"),
    "simulated-constrained": ("constrained", "simulated"),
    "simulated-full": ("full", "simulated"),
}
DEFAULT_SYSTEMS = [
    "baseline-direct",
    "baseline-constrained",
    "simulated-direct",
    "simulated-constrained",
]
ABLATION_SYSTEMS = list(SYSTEMS)


def _judgment_key(system: str, condition: str, qid: str) -> tuple[str, str, str]:
    return system, condition, qid


def load_judgments(path: Path | None) -> dict[tuple[str, str, str], dict[str, Any]]:
    if path is None:
        return {}
    judgments = {}
    for row in read_jsonl(path):
        judgments[_judgment_key(row.get("system", ""), row.get("condition", ""), row["qid"])] = row
    return judgments


def run_system(
    corpus: Corpus,
    system: str,
    pipeline: str,
    model: Any,
    condition: str,
    questions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    predictions = []
    for question in questions:
        evidence = evidence_for(corpus, question, condition, pipeline)
        usage: dict[str, Any] = {}
        if isinstance(model, ReplayModel):
            prediction = model.lookup(system, condition, question["qid"])
            if prediction is None:
                prediction = abstain("replay 文件缺少该题输出。")
            else:
                prediction = dict(prediction)
                prediction.setdefault("reason", None)
            usage = model.metadata(system, condition, question["qid"])
        else:
            prediction = model.answer(question, evidence)
        prediction = postprocess_prediction(question, evidence, prediction, pipeline)
        prompt_chars = len(render_prompt(question, evidence, pipeline))
        predictions.append(
            {
                "system": system,
                "pipeline": pipeline,
                "condition": condition,
                "qid": question["qid"],
                "split": question["split"],
                "type": question["type"],
                "prompt_chars": prompt_chars,
                "prompt_tokens_estimate": prompt_chars,
                "usage": usage,
                "prediction": prediction,
            }
        )
    return predictions


def dump_prompts(corpus: Corpus, conditions: list[str], pipelines: list[str], questions: list[dict[str, Any]], out: Path) -> None:
    rows = []
    for pipeline in pipelines:
        for condition in conditions:
            for question in questions:
                evidence = evidence_for(corpus, question, condition, pipeline)
                rows.append(
                    {
                        "pipeline": pipeline,
                        "condition": condition,
                        "qid": question["qid"],
                        "type": question["type"],
                        "split": question["split"],
                        "gold_status": question["gold"]["status"],
                        "prompt": render_prompt(question, evidence, pipeline),
                    }
                )
    path = out / "prompts.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_jsonl(path, rows)
    print(f"wrote {len(rows)} prompts to {path}")


def _usage_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    prompt_chars = [row["prompt_chars"] for row in rows]
    result: dict[str, Any] = {
        "prompt_chars_total": sum(prompt_chars),
        "prompt_chars_median": round(statistics.median(prompt_chars), 1) if prompt_chars else 0,
    }
    for key in ("prompt_tokens", "completion_tokens", "latency_ms", "cost"):
        values = [row["usage"][key] for row in rows if key in row["usage"] and row["usage"][key] is not None]
        if values:
            result[f"{key}_total"] = round(sum(values), 4)
            result[f"{key}_median"] = round(statistics.median(values), 4)
            result[f"{key}_reported"] = len(values)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="output directory (e.g. runs/offline-v2)")
    parser.add_argument("--split", default="all", choices=["all", "dev", "test"])
    parser.add_argument("--conditions", default="clean,mixed,noisy")
    parser.add_argument("--systems", default=",".join(DEFAULT_SYSTEMS), help="comma list or 'ablation'")
    parser.add_argument("--model", default="", help="override every system with one model spec")
    parser.add_argument("--replay", default="", help="replay file with recorded model answers")
    parser.add_argument("--semantic-judgments", default="", help="JSONL with answer_equivalent / quote_supported judgments")
    parser.add_argument("--dump-prompts", action="store_true")
    args = parser.parse_args(argv)

    corpus = Corpus.load()
    conditions = [item.strip() for item in args.conditions.split(",") if item.strip()]
    for condition in conditions:
        if condition not in CONDITIONS:
            parser.error(f"unknown condition: {condition}")
    questions = corpus.select(args.split)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    if args.dump_prompts:
        dump_prompts(corpus, conditions, list(PIPELINES), questions, out)
        return 0

    systems = ABLATION_SYSTEMS if args.systems == "ablation" else [item.strip() for item in args.systems.split(",") if item.strip()]
    for system in systems:
        if system not in SYSTEMS and not args.model:
            parser.error(f"unknown system: {system}")

    judgments = load_judgments(Path(args.semantic_judgments)) if args.semantic_judgments else {}
    run_id = out.name
    predictions: list[dict[str, Any]] = []
    scores: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "run_id": run_id,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "split": args.split,
        "conditions": conditions,
        "systems": systems,
        "data_note": "离线基线 + 模拟作答策略，不代表真实模型成绩。",
        "dataset_manifest": json.loads((Path(__file__).resolve().parents[1] / "data" / "manifest.json").read_text(encoding="utf-8")),
        "pipelines": pipeline_features(),
        "results": {},
    }

    for system in systems:
        pipeline, model_spec = SYSTEMS[system]
        if args.model:
            model_spec = args.model
        if args.replay:
            model_spec = f"replay:{args.replay}"
        model = build_model(model_spec)
        per_condition: dict[str, Any] = {}
        for condition in conditions:
            rows = run_system(corpus, system, pipeline, model, condition, questions)
            predictions.extend(rows)
            scored = [
                score_one(
                    corpus,
                    q,
                    r["prediction"],
                    system,
                    condition,
                    judgments.get(_judgment_key(system, condition, q["qid"])),
                )
                for q, r in zip(questions, rows)
            ]
            scores.extend(scored)
            per_condition[condition] = {
                "summary": summarize(scored),
                "by_type": by_type(scored),
                "usage": _usage_summary(rows),
            }
        summary["results"][system] = {"pipeline": pipeline, "model": model_spec, "conditions": per_condition}

    summary["paired_comparisons"] = _paired(scores, systems)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_jsonl(out / "predictions.jsonl", predictions)
    write_jsonl(out / "scores.jsonl", scores)

    print(json.dumps(_headline(summary), ensure_ascii=False, indent=2))
    return 0


def _paired(scores: list[dict[str, Any]], systems: list[str]) -> dict[str, Any]:
    by_system: dict[str, list[dict[str, Any]]] = {}
    for row in scores:
        by_system.setdefault(row["system"], []).append(row)
    pairs = {}
    for left in systems:
        for right in systems:
            if left >= right:
                continue
            pairs[f"{left} vs {right}"] = mcnemar(by_system[left], by_system[right])
    return pairs


def _headline(summary: dict[str, Any]) -> dict[str, Any]:
    table = {}
    for system, payload in summary["results"].items():
        table[system] = {
            condition: {
                "grounded": payload["conditions"][condition]["summary"]["grounded"]["rate"],
                "grounded_semantic": payload["conditions"][condition]["summary"].get("grounded_semantic", {}).get("rate"),
                "revision_hit": payload["conditions"][condition]["summary"]["revision_hit"]["rate"],
                "correct_abstention": payload["conditions"][condition]["summary"]["correct_abstention"]["rate"],
                "forced_answer": payload["conditions"][condition]["summary"]["forced_answer"]["rate"],
                "over_abstention": payload["conditions"][condition]["summary"]["over_abstention"]["rate"],
            }
            for condition in payload["conditions"]
        }
    return table


if __name__ == "__main__":
    raise SystemExit(main())
