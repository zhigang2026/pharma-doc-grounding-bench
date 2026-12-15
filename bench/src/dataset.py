"""Load the generated dataset and expose indexed lookups."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


class Corpus:
    """Documents plus the lookups the harness needs."""

    def __init__(self, documents: list[dict[str, Any]], questions: list[dict[str, Any]]):
        self.documents = documents
        self.questions = questions
        self.by_doc_no: dict[str, list[dict[str, Any]]] = {}
        for document in documents:
            self.by_doc_no.setdefault(document["doc_no"], []).append(document)
        for revisions in self.by_doc_no.values():
            revisions.sort(key=lambda item: item["revision"])
        self.by_id = {document["doc_id"]: document for document in documents}

    @classmethod
    def load(cls, data_dir: Path = DATA_DIR) -> "Corpus":
        return cls(
            read_jsonl(data_dir / "documents.jsonl"),
            read_jsonl(data_dir / "questions.jsonl"),
        )

    def revisions(self, doc_no: str) -> list[dict[str, Any]]:
        return self.by_doc_no.get(doc_no, [])

    def clause_text(self, doc_id: str, clause: str) -> str | None:
        document = self.by_id.get(doc_id)
        if document is None:
            return None
        entry = document["clauses"].get(clause)
        return entry["text"] if entry else None

    def effective(self, doc_no: str, as_of: str) -> list[dict[str, Any]]:
        hits = []
        for document in self.revisions(doc_no):
            if document["status"] != "approved":
                continue
            if document["effective_from"] > as_of:
                continue
            end = document["effective_to"]
            if end is not None and as_of >= end:
                continue
            hits.append(document)
        return hits

    def select(self, split: str = "all", types: list[str] | None = None) -> list[dict[str, Any]]:
        rows = self.questions
        if split != "all":
            rows = [row for row in rows if row["split"] == split]
        if types:
            rows = [row for row in rows if row["type"] in types]
        return rows
