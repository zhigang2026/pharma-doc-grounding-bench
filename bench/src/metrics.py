"""Aggregation helpers: rates, Wilson intervals and a paired McNemar test."""

from __future__ import annotations

import math
import statistics
from typing import Any, Iterable


def rate(hits: int, total: int) -> float | None:
    return round(hits / total, 4) if total else None


def wilson(hits: int, total: int, z: float = 1.96) -> list[float | None]:
    if total == 0:
        return [None, None]
    p = hits / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [round(max(0.0, centre - margin), 4), round(min(1.0, centre + margin), 4)]


def _binary(row: dict[str, Any], key: str) -> bool:
    return bool(row.get(key))


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    answered_gold = [row for row in rows if row["gold_status"] == "answered"]
    abstain_gold = [row for row in rows if row["gold_status"] != "answered"]
    answered_pred = [row for row in rows if row["answered"]]

    def block(items: list[dict[str, Any]], key: str) -> dict[str, Any]:
        hits = sum(1 for row in items if _binary(row, key))
        return {"hits": hits, "total": len(items), "rate": rate(hits, len(items)), "wilson95": wilson(hits, len(items))}

    result = {
        "questions": len(rows),
        "gold_answered": len(answered_gold),
        "gold_abstain": len(abstain_gold),
        "predictions_answered": len(answered_pred),
        "revision_hit": block(answered_gold, "revision_hit"),
        "answer_hit": block(answered_gold, "answer_hit"),
        "clause_hit": block(answered_gold, "clause_hit"),
        "quote_correct": block(answered_gold, "quote_correct"),
        "grounded": block(answered_gold, "grounded"),
        "quote_localizable": block(answered_pred, "quote_localizable"),
        "correct_abstention": block(abstain_gold, "correct_abstention"),
        "forced_answer": block(abstain_gold, "forced_answer"),
        "over_abstention": block(answered_gold, "over_abstention"),
    }
    if any(row.get("grounded_semantic") is not None for row in rows):
        result["answer_hit_semantic"] = block(answered_gold, "answer_hit_semantic")
        result["quote_correct_semantic"] = block(answered_gold, "quote_correct_semantic")
        result["grounded_semantic"] = block(answered_gold, "grounded_semantic")
    review_seconds = [row["review_seconds"] for row in rows if row.get("review_seconds") is not None]
    if review_seconds:
        result["review"] = {
            "reviewed": len(review_seconds),
            "total_seconds": round(sum(review_seconds), 2),
            "median_seconds": round(statistics.median(review_seconds), 2),
            "mean_seconds": round(statistics.mean(review_seconds), 2),
        }
    return result


def by_type(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(row["type"], []).append(row)
    return {key: summarize(grouped[key]) for key in sorted(grouped)}


def _binom_two_sided(k: int, n: int) -> float:
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(0, min(k, n - k) + 1))
    return round(min(1.0, 2 * tail / (2**n)), 4)


def mcnemar(
    left: Iterable[dict[str, Any]],
    right: Iterable[dict[str, Any]],
    key: str = "grounded",
) -> dict[str, Any]:
    """Paired comparison on the same question set, keyed by (condition, qid)."""
    index_right = {(row["condition"], row["qid"]): row for row in right}
    left_only = right_only = both = neither = 0
    for row in left:
        other = index_right.get((row["condition"], row["qid"]))
        if other is None:
            continue
        a, b = _binary(row, key), _binary(other, key)
        if a and b:
            both += 1
        elif a:
            left_only += 1
        elif b:
            right_only += 1
        else:
            neither += 1
    discordant = left_only + right_only
    return {
        "pairs": both + left_only + right_only + neither,
        "both_correct": both,
        "left_only": left_only,
        "right_only": right_only,
        "neither": neither,
        "exact_p": _binom_two_sided(min(left_only, right_only), discordant),
    }
