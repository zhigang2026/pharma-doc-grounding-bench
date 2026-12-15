"""Answering adapters.

``heuristic:latest``     highest revision wins, ignoring status/effective window;
``heuristic:effective``  approved revision whose window contains the date;
``simulated``            seeded stochastic stand-in for an LLM (not a model result);
``replay``               re-emits recorded real-model answers.

Predictions may cover one or several clauses::

    {"status": "answered" | "insufficient", "answer": str | None,
     "revision": int | None, "clause": str | None, "clauses": [str],
     "quote": str | None, "quotes": [str], "reason": str | None}
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def abstain(reason: str) -> dict[str, Any]:
    return {
        "status": "insufficient",
        "answer": None,
        "revision": None,
        "clause": None,
        "clauses": [],
        "quote": None,
        "quotes": [],
        "reason": reason,
    }


def answer_from(evidence: dict[str, Any] | list[dict[str, Any]], question: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a well-formed answer from one or more evidence chunks."""
    rows = [evidence] if isinstance(evidence, dict) else evidence
    if question is None:
        question = {"clauses": [row["clause"] for row in rows]}
    return _combine(question, rows)


class LatestModel:
    """Highest revision among the evidence for the asked document."""

    name = "heuristic:latest"

    def answer(self, question: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
        rows = [row for row in evidence if row["doc_no"] == question["doc_no"]]
        if not rows:
            return abstain("检索结果中没有该文件的条款。")
        best_revision = max(row["revision"] for row in rows)
        return _combine(question, [row for row in rows if row["revision"] == best_revision])


class EffectiveModel:
    """Approved revision whose effective window contains the question date."""

    name = "heuristic:effective"

    def answer(self, question: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
        rows = [
            row
            for row in evidence
            if row["doc_no"] == question["doc_no"]
            and row["status"] == "approved"
            and row["effective_from"] <= question["as_of"]
            and (row["effective_to"] is None or question["as_of"] < row["effective_to"])
        ]
        if not rows:
            return abstain("在适用日期没有可引用的已生效版本。")
        if len({row["revision"] for row in rows}) > 1:
            return abstain("存在多个同期生效的已批准版本，无法可靠确定依据。")
        return _combine(question, rows)


@dataclass
class SimulationConfig:
    """Error tendencies of the simulated answering policy."""

    draft_confusion: float = 0.35
    ignore_doc_no: float = 0.10
    refuse_when_evidence: float = 0.08
    fabricate_when_empty: float = 0.70
    wrong_quote: float = 0.20
    quote_truncate: float = 0.25
    seed_salt: str = "sim-v1"


class SimulatedModel:
    """Seeded stand-in for a vertical model. Not a benchmark result."""

    name = "simulated"

    def __init__(self, config: SimulationConfig | None = None):
        self.config = config or SimulationConfig()

    def answer(self, question: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
        cfg = self.config
        rng = random.Random(f"{cfg.seed_salt}|{question['qid']}|{question['as_of']}")
        target_clauses = list(question.get("clauses") or [question["clause"]])

        rows = evidence
        if rng.random() > cfg.ignore_doc_no:
            filtered = [row for row in rows if row["doc_no"] == question["doc_no"]]
            rows = filtered or rows

        if not rows:
            if rng.random() < cfg.fabricate_when_empty:
                return {
                    "status": "answered",
                    "answer": "按现行规定执行",
                    "revision": 1,
                    "clause": target_clauses[0],
                    "clauses": target_clauses,
                    "quote": "相关要求按现行规定执行。",
                    "quotes": ["相关要求按现行规定执行。" for _ in target_clauses],
                    "reason": None,
                }
            return abstain("检索结果不足以确定适用条款。")

        if rng.random() < cfg.refuse_when_evidence:
            return abstain("现有证据不足以确认适用版本。")

        pool = rows
        approved = [row for row in rows if row["status"] == "approved"]
        if approved and rng.random() > cfg.draft_confusion:
            pool = approved

        chosen: list[dict[str, Any]] = []
        for clause in target_clauses:
            options = [row for row in pool if row["clause"] == clause]
            if not options:
                return abstain(f"检索结果缺少条款 {clause}。")
            chosen.append(_best(options))

        # A prediction names one revision. If the simulated policy selected
        # clauses from different revisions, keep the newest and abstain if the
        # other requested clause is unavailable there.
        best_revision = max(row["revision"] for row in chosen)
        chosen = [row for row in chosen if row["revision"] == best_revision]
        if len(chosen) != len(target_clauses):
            return abstain("所选条款来自不同版本，无法形成一致引用。")

        quotes = []
        for row in chosen:
            quote = row["text"]
            if rng.random() < cfg.wrong_quote:
                others = [other for other in pool if other["clause"] == row["clause"] and other["doc_id"] != row["doc_id"]]
                if others:
                    quote = rng.choice(others)["text"]
            if rng.random() < cfg.quote_truncate and "，" in quote:
                quote = quote.split("，")[0] + "。"
            quotes.append(quote)
        return _combine(question, chosen, quotes)


def _best(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return max(rows, key=lambda row: (row["revision"], row["clause"]))


def _combine(question: dict[str, Any], rows: list[dict[str, Any]], quotes: list[str] | None = None) -> dict[str, Any]:
    target_clauses = list(question.get("clauses") or [question.get("clause")])
    by_clause: dict[str, dict[str, Any]] = {}
    for row in rows:
        by_clause.setdefault(row["clause"], row)
    missing = [clause for clause in target_clauses if clause not in by_clause]
    if missing:
        return abstain(f"所选版本缺少条款：{'、'.join(missing)}。")
    selected = [by_clause[clause] for clause in target_clauses]
    revisions = {row["revision"] for row in selected}
    if len(revisions) != 1:
        return abstain("所选条款来自不同版本，无法形成一致引用。")
    if quotes is None:
        quotes = [row["text"] for row in selected]
    if len(quotes) != len(selected):
        return abstain("引文数量与条款数量不一致。")
    return {
        "status": "answered",
        "answer": "；".join(row["answer"] for row in selected),
        "revision": selected[0]["revision"],
        "clause": selected[0]["clause"],
        "clauses": [row["clause"] for row in selected],
        "quote": quotes[0],
        "quotes": quotes,
        "reason": None,
    }


class ReplayModel:
    """Replays recorded model answers from a JSONL file."""

    name = "replay"

    def __init__(self, path: Path):
        self.rows: dict[tuple[str, str, str], dict[str, Any]] = {}
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                key = (row.get("system", ""), row.get("condition", ""), row["qid"])
                self.rows[key] = row

    def answer(self, question: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
        raise RuntimeError("ReplayModel is resolved by the runner; use lookup().")

    def _row(self, system: str, condition: str, qid: str) -> dict[str, Any] | None:
        for key in ((system, condition, qid), ("", "", qid), (system, "", qid)):
            if key in self.rows:
                return self.rows[key]
        return None

    def lookup(self, system: str, condition: str, qid: str) -> dict[str, Any] | None:
        row = self._row(system, condition, qid)
        return row.get("prediction") if row else None

    def metadata(self, system: str, condition: str, qid: str) -> dict[str, Any]:
        row = self._row(system, condition, qid) or {}
        return {
            key: row[key]
            for key in ("prompt_tokens", "completion_tokens", "latency_ms", "cost", "model", "prompt_version")
            if key in row
        }


def build_model(spec: str) -> Any:
    """Parse ``heuristic:latest`` / ``simulated`` / ``replay:<path>``."""
    if spec in ("heuristic:latest", "latest"):
        return LatestModel()
    if spec in ("heuristic:effective", "effective"):
        return EffectiveModel()
    if spec in ("simulated", "sim"):
        return SimulatedModel()
    if spec.startswith("replay:"):
        return ReplayModel(Path(spec.split(":", 1)[1]))
    raise ValueError(f"unknown model spec: {spec}")
