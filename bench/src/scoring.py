"""Per-question scoring, including optional semantic/human judgments.

Gold answers use one deterministic rule: the approved revision whose effective
window contains the question date, and only clauses still present there.
Automatic metrics remain the primary result. Semantic judgments are reported
separately and never silently replace the automatic score.
"""

from __future__ import annotations

import re
from typing import Any

_PUNCT = re.compile(r"[\s\u3000，。；：、,.;:!?！？（）()\[\]【】《》<>“”\"'’‘\-—_/|]+")


def normalize(text: str | None) -> str:
    return _PUNCT.sub("", text or "").strip()


def answer_matches(predicted: str | None, acceptable: list[str]) -> bool:
    value = normalize(predicted)
    if not value:
        return False
    for candidate in acceptable:
        target = normalize(candidate)
        if not target:
            continue
        if value == target:
            return True
        if len(target) >= 2 and target in value:
            return True
    return False


def locate_quote(corpus: Any, doc_no: str, revision: Any, clause: Any, quote: str | None) -> str | None:
    """Return the source text when ``quote`` is a verbatim substring."""
    if not quote or revision is None or clause is None:
        return None
    text = corpus.clause_text(f"{doc_no}@r{revision}", str(clause))
    if text is None:
        return None
    return text if quote.strip() and quote.strip() in text else None


def _gold_clauses(gold: dict[str, Any]) -> list[str]:
    if gold.get("clauses"):
        return [str(item) for item in gold["clauses"]]
    return [str(gold["clause"])] if gold.get("clause") is not None else []


def _gold_quotes(gold: dict[str, Any]) -> list[str]:
    if gold.get("quotes"):
        return [str(item) for item in gold["quotes"]]
    return [str(gold["quote"])] if gold.get("quote") else []


def _prediction_pairs(prediction: dict[str, Any]) -> list[tuple[Any, Any]]:
    clauses = prediction.get("clauses")
    quotes = prediction.get("quotes")
    if clauses is None and prediction.get("clause") is not None:
        clauses = [prediction.get("clause")]
    if quotes is None and prediction.get("quote") is not None:
        quotes = [prediction.get("quote")]
    if not isinstance(clauses, list) or not isinstance(quotes, list):
        return []
    if len(clauses) != len(quotes):
        return []
    return list(zip(clauses, quotes))


def score_one(
    corpus: Any,
    question: dict[str, Any],
    prediction: dict[str, Any],
    system: str,
    condition: str,
    judgment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    gold = question["gold"]
    judgment = judgment or {}
    answered = prediction.get("status") == "answered"
    gold_clauses = _gold_clauses(gold)
    gold_quotes = _gold_quotes(gold)
    predicted_pairs = _prediction_pairs(prediction)
    predicted_clauses = [str(clause) for clause, _ in predicted_pairs]

    row: dict[str, Any] = {
        "system": system,
        "condition": condition,
        "qid": question["qid"],
        "split": question["split"],
        "type": question["type"],
        "doc_no": question["doc_no"],
        "as_of": question["as_of"],
        "gold_status": gold["status"],
        "predicted_status": prediction.get("status"),
        "predicted_revision": prediction.get("revision"),
        "gold_revision": gold["revision"],
        "answered": answered,
        "revision_hit": False,
        "clause_hit": False,
        "answer_hit": False,
        "quote_localizable": False,
        "quote_correct": False,
        "grounded": False,
        "correct_abstention": None,
        "over_abstention": None,
        "forced_answer": None,
        "reason": prediction.get("reason"),
        "answer_hit_semantic": None,
        "quote_correct_semantic": None,
        "grounded_semantic": None,
        "review_seconds": judgment.get("review_seconds"),
        "reviewer": judgment.get("reviewer") or judgment.get("grader"),
        "review_notes": judgment.get("notes") or judgment.get("rationale"),
    }

    located_flags = []
    for clause, quote in predicted_pairs:
        located_flags.append(
            locate_quote(corpus, question["doc_no"], prediction.get("revision"), clause, quote) is not None
        )
    row["quote_localizable"] = bool(predicted_pairs) and all(located_flags)

    if gold["status"] == "answered":
        row["revision_hit"] = answered and prediction.get("revision") == gold["revision"]
        row["clause_hit"] = bool(
            answered
            and len(predicted_clauses) == len(gold_clauses)
            and set(predicted_clauses) == set(gold_clauses)
        )
        row["answer_hit"] = answered and answer_matches(prediction.get("answer"), gold["acceptable_answers"])
        row["quote_correct"] = bool(
            row["quote_localizable"]
            and row["revision_hit"]
            and row["clause_hit"]
            and len(predicted_pairs) == len(gold_quotes)
            and all(
                str(dict(predicted_pairs).get(clause, "")).strip() in source
                for clause, source in zip(gold_clauses, gold_quotes)
            )
        )
        row["grounded"] = bool(
            row["revision_hit"] and row["clause_hit"] and row["answer_hit"] and row["quote_correct"]
        )
        row["over_abstention"] = not answered

        if judgment:
            answer_equivalent = judgment.get("answer_equivalent", row["answer_hit"])
            quote_supported = judgment.get("quote_supported", row["quote_correct"])
            row["answer_hit_semantic"] = bool(answered and (row["answer_hit"] or answer_equivalent is True))
            row["quote_correct_semantic"] = bool(
                answered
                and row["revision_hit"]
                and row["clause_hit"]
                and (row["quote_correct"] or quote_supported is True)
            )
            row["grounded_semantic"] = bool(
                row["revision_hit"]
                and row["clause_hit"]
                and row["answer_hit_semantic"]
                and row["quote_correct_semantic"]
            )
    else:
        row["correct_abstention"] = not answered
        row["forced_answer"] = answered

    return row
