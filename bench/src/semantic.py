"""Semantic-judgment storage.

A judgment file is JSONL with one row per reviewed prediction::

    {"system":"...","condition":"mixed","qid":"Q0001",
     "answer_equivalent":true,"quote_supported":false,
     "grader":"human:A","review_seconds":42,"rationale":"..."}

The file can be produced by a human reviewer or by a model grader. Automatic
scores are always retained; semantic metrics are additional columns.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from dataset import read_jsonl


def judgment_key(system: str, condition: str, qid: str) -> tuple[str, str, str]:
    return system, condition, qid


def load_judgments(path: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    rows = read_jsonl(path)
    return {
        judgment_key(row.get("system", ""), row.get("condition", ""), row["qid"]): row
        for row in rows
    }
