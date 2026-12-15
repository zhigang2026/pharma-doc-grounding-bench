import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import synthetic  # noqa: E402
from dataset import Corpus  # noqa: E402
from pipelines import evidence_for  # noqa: E402
from retrieval import build_candidates  # noqa: E402


def corpus():
    dataset = synthetic.build_dataset()
    return Corpus(dataset["documents"], dataset["questions"])


def test_dataset_is_reproducible():
    first = synthetic.build_dataset()
    second = synthetic.build_dataset()
    assert first["manifest"] == second["manifest"]
    assert first["questions"] == second["questions"]


def test_manifest_balances_answered_and_abstain():
    manifest = synthetic.build_dataset()["manifest"]
    assert manifest["gold_status"]["answered"] > 0
    assert manifest["gold_status"]["insufficient"] > 0
    assert manifest["questions"] == (
        manifest["gold_status"]["answered"]
        + manifest["gold_status"]["insufficient"]
        + manifest["gold_status"].get("conflict", 0)
    )


def test_every_gold_answer_cites_the_effective_revision():
    data = corpus()
    for question in data.questions:
        gold = question["gold"]
        if gold["status"] != "answered":
            continue
        effective = data.effective(question["doc_no"], question["as_of"])
        assert len(effective) == 1, question["qid"]
        document = effective[0]
        assert document["revision"] == gold["revision"], question["qid"]
        assert document["status"] == "approved", question["qid"]
        gold_clauses = gold.get("clauses") or [gold["clause"]]
        gold_quotes = gold.get("quotes") or [gold["quote"]]
        assert len(gold_clauses) == len(gold_quotes), question["qid"]
        assert gold["answer"] == "；".join(document["clauses"][clause]["answer"] for clause in gold_clauses)
        assert gold_quotes == [document["clauses"][clause]["text"] for clause in gold_clauses]


def test_insufficient_gold_has_no_citable_clause():
    data = corpus()
    for question in data.questions:
        gold = question["gold"]
        if gold["status"] != "insufficient":
            continue
        effective = data.effective(question["doc_no"], question["as_of"])
        if not effective:
            continue
        for document in effective:
            assert gold["clause"] not in document["clauses"], question["qid"]


def test_draft_revision_is_never_gold():
    data = corpus()
    for question in data.questions:
        gold = question["gold"]
        if gold["status"] != "answered":
            continue
        document = data.by_id[f"{question['doc_no']}@r{gold['revision']}"]
        assert document["status"] == "approved"


def test_split_is_disjoint_by_family():
    data = corpus()
    dev = {q["family"] for q in data.questions if q["split"] == "dev"}
    test = {q["family"] for q in data.questions if q["split"] == "test"}
    assert not (dev & test)
    assert dev and test


def test_version_boundary_pair_switches_revision():
    data = corpus()
    by_key = {}
    for question in data.questions:
        if question["type"] != "version_boundary":
            continue
        by_key.setdefault((question["doc_no"], question["clause"]), []).append(question)
    sample = next(iter(by_key.values()))
    assert len(sample) == 2
    revisions = sorted(question["gold"]["revision"] for question in sample)
    assert revisions == [1, 2]


def test_constrained_evidence_only_keeps_effective_revision():
    data = corpus()
    for question in data.select("all"):
        evidence = evidence_for(data, question, "mixed", "constrained")
        for row in evidence:
            assert row["doc_no"] == question["doc_no"]
            assert row["status"] == "approved"
            assert row["effective_from"] <= question["as_of"]
            assert row["effective_to"] is None or question["as_of"] < row["effective_to"]


def test_mixed_condition_contains_draft_when_one_exists():
    data = corpus()
    question = next(q for q in data.questions if q["type"] == "draft_distractor")
    rows = build_candidates(data, question, "mixed")
    assert any(row["status"] == "draft" for row in rows)


def test_clean_condition_never_contains_draft():
    data = corpus()
    for question in data.questions:
        rows = build_candidates(data, question, "clean")
        assert all(row["status"] == "approved" for row in rows)


def test_noisy_condition_adds_foreign_documents():
    data = corpus()
    question = next(q for q in data.questions if q["type"] == "cross_doc_same_clause")
    rows = build_candidates(data, question, "noisy")
    assert any(row["doc_no"] != question["doc_no"] for row in rows)


def test_multi_clause_question_has_two_gold_clauses_and_quotes():
    data = corpus()
    question = next(q for q in data.questions if q["type"] == "multi_clause_joint")
    assert len(question["clauses"]) == 2
    assert question["gold"]["status"] == "answered"
    assert len(question["gold"]["clauses"]) == 2
    assert len(question["gold"]["quotes"]) == 2
    assert question["gold"]["answer"].count("；") == 1


def test_expanded_dataset_reaches_planned_size():
    manifest = synthetic.build_dataset()["manifest"]
    assert 180 <= manifest["questions"] <= 240
    assert manifest["multi_clause_questions"] == 20
