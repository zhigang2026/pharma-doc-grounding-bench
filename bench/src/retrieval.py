"""Retrieval conditions that decide which chunks reach the model.

``clean``  only the chunks that a metadata filter would keep;
``mixed``  every revision of the requested document (obsolete, current, draft);
``noisy``  ``mixed`` plus same-clause chunks from other documents and one
           unrelated chunk, which is what an unconstrained retriever returns.
"""

from __future__ import annotations

import random
from typing import Any

CONDITIONS = ("clean", "mixed", "noisy")


def chunk(document: dict[str, Any], clause: str, rank: int) -> dict[str, Any]:
    entry = document["clauses"][clause]
    return {
        "doc_id": document["doc_id"],
        "doc_no": document["doc_no"],
        "title": document["title"],
        "revision": document["revision"],
        "status": document["status"],
        "effective_from": document["effective_from"],
        "effective_to": document["effective_to"],
        "clause": clause,
        "text": entry["text"],
        "answer": entry["answer"],
        "rank": rank,
    }


def question_clauses(question: dict[str, Any]) -> list[str]:
    return list(question.get("clauses") or [question["clause"]])


def _family_chunks(corpus: Any, question: dict[str, Any], clauses: list[str]) -> list[dict[str, Any]]:
    rows = []
    for document in corpus.revisions(question["doc_no"]):
        for clause in clauses:
            if clause in document["clauses"]:
                rows.append(chunk(document, clause, len(rows)))
    return rows


def _distractors(corpus: Any, question: dict[str, Any], clauses: list[str], count: int) -> list[dict[str, Any]]:
    """Same clause number from other documents, plus one unrelated chunk."""
    rows = []
    for clause in clauses:
        options = []
        for doc_no, revisions in corpus.by_doc_no.items():
            if doc_no == question["doc_no"]:
                continue
            for document in revisions:
                if clause in document["clauses"]:
                    options.append(document)
        random.Random(question["qid"] + clause).shuffle(options)
        picked = options[:count]
        rows.extend(chunk(document, clause, 0) for document in picked)
    if not rows:
        # Fall back to an unrelated clause so noisy retrieval is never empty.
        for doc_no, revisions in corpus.by_doc_no.items():
            if doc_no == question["doc_no"]:
                continue
            for document in revisions:
                if document["clauses"]:
                    fallback = sorted(document["clauses"])[0]
                    rows.append(chunk(document, fallback, 0))
                    break
            if rows:
                break
    return rows


def build_candidates(
    corpus: Any,
    question: dict[str, Any],
    condition: str = "mixed",
) -> list[dict[str, Any]]:
    if condition not in CONDITIONS:
        raise ValueError(f"unknown retrieval condition: {condition}")

    clauses = question_clauses(question)
    family = _family_chunks(corpus, question, clauses)

    if condition == "clean":
        effective = {document["doc_id"] for document in corpus.effective(question["doc_no"], question["as_of"])}
        selected = [row for row in family if row["doc_id"] in effective]
    else:
        selected = list(family)

    if condition == "noisy":
        selected.extend(_distractors(corpus, question, clauses, 2))

    random.Random(question["qid"] + condition).shuffle(selected)
    for rank, row in enumerate(selected):
        row["rank"] = rank
    return selected
