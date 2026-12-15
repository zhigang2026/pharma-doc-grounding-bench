"""Evaluate date-aware grounding on synthetic document-control examples."""

import json
from pathlib import Path


def direct(documents, case):
    revisions = [doc for doc in documents if doc["document"] == case["document"]]
    return latest_revision(revisions)


def effective(documents, case):
    revisions = [
        doc
        for doc in documents
        if doc["document"] == case["document"]
        and doc["status"] == "approved"
        and doc["start"] <= case["date"]
        and (doc["end"] is None or case["date"] < doc["end"])
    ]
    return latest_revision(revisions)


def latest_revision(revisions):
    return max(revisions, key=lambda doc: doc["revision"], default=None)


def extract(document, clause):
    if document is None or clause not in document["clauses"]:
        return None
    entry = document["clauses"][clause]
    return {
        "revision": document["revision"],
        "clause": clause,
        "answer": entry["answer"],
        "quote": entry["quote"],
    }


def evaluate(documents, cases, predict):
    answered = 0
    revision_hits = 0
    grounded_hits = 0
    missing = 0
    abstentions = 0
    for case in cases:
        prediction = predict(documents, case)
        expected_revision = case["expected_revision"]
        if expected_revision is None:
            missing += 1
            abstentions += prediction is None
            continue

        answered += 1
        if prediction is None or prediction["revision"] != expected_revision:
            continue
        revision_hits += 1
        source = next(
            doc for doc in documents
            if doc["document"] == case["document"]
            and doc["revision"] == expected_revision
        )
        evidence = source["clauses"][case["clause"]]["quote"]
        grounded_hits += (
            prediction["answer"] == case["expected_answer"]
            and prediction["clause"] == case["clause"]
            and bool(prediction["quote"].strip())
            and prediction["quote"] in evidence
        )

    return {
        "valid_revision": f"{revision_hits}/{answered}",
        "grounded_answer": f"{grounded_hits}/{answered}",
        "correct_abstention": f"{abstentions}/{missing}",
    }


def main():
    fixture_path = Path(__file__).with_name("fixtures.json")
    dataset = json.loads(fixture_path.read_text(encoding="utf-8"))
    results = {
        name: evaluate(
            dataset["documents"],
            dataset["cases"],
            lambda documents, case: extract(retrieve(documents, case), case["clause"]),
        )
        for name, retrieve in (
            ("highest_revision", direct),
            ("effective_revision", effective),
        )
    }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
