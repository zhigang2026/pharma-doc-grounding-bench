import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scoring import answer_matches, locate_quote, normalize, score_one  # noqa: E402


class FakeCorpus:
    def __init__(self, documents):
        self.by_id = {document["doc_id"]: document for document in documents}

    def clause_text(self, doc_id, clause):
        document = self.by_id.get(doc_id)
        if not document:
            return None
        entry = document["clauses"].get(clause)
        return entry["text"] if entry else None


def document(doc_no="SYN-QA-01", revision=2, clause="3.1", text="培训记录由培训管理员归档，归档前核对。", status="approved"):
    return {
        "doc_id": f"{doc_no}@r{revision}",
        "doc_no": doc_no,
        "revision": revision,
        "status": status,
        "clauses": {clause: {"answer": "培训管理员", "text": text}},
    }


def question(gold):
    return {
        "qid": "Q0001",
        "split": "dev",
        "type": "version_boundary",
        "doc_no": "SYN-QA-01",
        "as_of": "2026-04-02",
        "gold": gold,
    }


def answered_gold():
    return {
        "status": "answered",
        "revision": 2,
        "clause": "3.1",
        "answer": "培训管理员",
        "acceptable_answers": ["培训管理员"],
        "quote": "培训记录由培训管理员归档，归档前核对。",
        "reason": None,
    }


def insufficient_gold():
    return {
        "status": "insufficient",
        "revision": None,
        "clause": None,
        "answer": None,
        "acceptable_answers": [],
        "quote": None,
        "reason": "现行版本不含该条款。",
    }


def prediction(**overrides):
    base = {
        "status": "answered",
        "answer": "培训管理员",
        "revision": 2,
        "clause": "3.1",
        "quote": "培训记录由培训管理员归档",
        "reason": None,
    }
    base.update(overrides)
    return base


def test_normalize_strips_punctuation_and_space():
    assert normalize(" 培训管理员，。 ") == "培训管理员"


def test_answer_matches_exact_and_containment():
    assert answer_matches("培训管理员", ["培训管理员"])
    assert answer_matches("培训记录由培训管理员归档", ["培训管理员"])
    assert not answer_matches("文控专员", ["培训管理员"])
    assert not answer_matches("", ["培训管理员"])


def test_locate_quote_requires_existing_chunk():
    corpus = FakeCorpus([document()])
    assert locate_quote(corpus, "SYN-QA-01", 2, "3.1", "培训管理员") == "培训记录由培训管理员归档，归档前核对。"
    assert locate_quote(corpus, "SYN-QA-01", 9, "3.1", "培训管理员") is None
    assert locate_quote(corpus, "SYN-QA-01", 2, "9.9", "培训管理员") is None
    assert locate_quote(corpus, "SYN-QA-01", 2, "3.1", "不存在的原文") is None


def test_perfect_answer_is_grounded():
    corpus = FakeCorpus([document()])
    row = score_one(corpus, question(answered_gold()), prediction(), "s", "mixed")
    assert row["revision_hit"] and row["clause_hit"] and row["answer_hit"]
    assert row["quote_localizable"] and row["quote_correct"] and row["grounded"]
    assert row["over_abstention"] is False


def test_wrong_revision_breaks_grounding():
    corpus = FakeCorpus([document(revision=2), document(revision=3, text="培训记录拟由项目秘书归档。")])
    row = score_one(
        corpus,
        question(answered_gold()),
        prediction(revision=3, quote="培训记录拟由项目秘书归档。"),
        "s",
        "mixed",
    )
    assert row["quote_localizable"] is True
    assert row["revision_hit"] is False
    assert row["grounded"] is False


def test_quote_from_wrong_revision_is_not_localizable():
    corpus = FakeCorpus([document()])
    row = score_one(
        corpus,
        question(answered_gold()),
        prediction(quote="培训记录拟由项目秘书归档。"),
        "s",
        "mixed",
    )
    assert row["quote_localizable"] is False
    assert row["grounded"] is False


def test_abstention_scoring_on_insufficient_gold():
    corpus = FakeCorpus([document()])
    abstained = prediction(status="insufficient", answer=None, revision=None, clause=None, quote=None, reason="现行版本不含该条款。")
    row = score_one(corpus, question(insufficient_gold()), abstained, "s", "mixed")
    assert row["correct_abstention"] is True
    assert row["forced_answer"] is False


def test_forced_answer_is_penalised():
    corpus = FakeCorpus([document()])
    row = score_one(corpus, question(insufficient_gold()), prediction(), "s", "mixed")
    assert row["correct_abstention"] is False
    assert row["forced_answer"] is True


def test_semantic_judgment_is_reported_separately():
    corpus = FakeCorpus([document()])
    row = score_one(
        corpus,
        question(answered_gold()),
        prediction(answer="由培训岗负责归档"),
        "s",
        "mixed",
        {"answer_equivalent": True, "quote_supported": True, "review_seconds": 30},
    )
    assert row["answer_hit"] is False
    assert row["answer_hit_semantic"] is True
    assert row["quote_correct_semantic"] is True
    assert row["grounded_semantic"] is True
    assert row["review_seconds"] == 30


def test_multi_clause_answer_requires_all_clauses_and_quotes():
    corpus = FakeCorpus(
        [
            {
                "doc_id": "SYN-QA-01@r2",
                "doc_no": "SYN-QA-01",
                "revision": 2,
                "status": "approved",
                "clauses": {
                    "3.1": {"answer": "培训管理员", "text": "培训记录由培训管理员归档。"},
                    "4.1": {"answer": "TR-年份-部门-序号", "text": "台账按 TR-年份-部门-序号 编号。"},
                },
            },
        ]
    )
    gold = {
        "status": "answered",
        "revision": 2,
        "clause": "3.1",
        "clauses": ["3.1", "4.1"],
        "answer": "培训管理员；TR-年份-部门-序号",
        "acceptable_answers": ["培训管理员；TR-年份-部门-序号"],
        "quote": "培训记录由培训管理员归档。",
        "quotes": ["培训记录由培训管理员归档。", "台账按 TR-年份-部门-序号 编号。"],
        "reason": None,
    }
    pred = prediction(
        answer="培训管理员；TR-年份-部门-序号",
        clauses=["3.1", "4.1"],
        quote="培训记录由培训管理员归档。",
        quotes=["培训记录由培训管理员归档。", "台账按 TR-年份-部门-序号 编号。"],
    )
    row = score_one(corpus, question(gold), pred, "s", "mixed")
    assert row["clause_hit"] and row["quote_localizable"] and row["grounded"]

    pred["quotes"][1] = "不存在的引文"
    row = score_one(corpus, question(gold), pred, "s", "mixed")
    assert row["clause_hit"] is True
    assert row["quote_localizable"] is False
    assert row["grounded"] is False
