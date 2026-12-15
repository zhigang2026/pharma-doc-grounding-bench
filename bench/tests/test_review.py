import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from review import apply_reviews, export_queue  # noqa: E402


def _write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def _make_run(tmp_path):
    bench = tmp_path / "bench"
    run = bench / "runs" / "run-v1"
    run.mkdir(parents=True)
    question = {
        "qid": "Q0001",
        "gold": {"status": "answered", "answer": "培训管理员"},
    }
    _write_jsonl(bench / "data" / "questions.jsonl", [question])
    _write_jsonl(
        run / "predictions.jsonl",
        [{"system": "s", "condition": "mixed", "qid": "Q0001", "prediction": {"status": "answered", "answer": "由培训管理员负责"}}],
    )
    _write_jsonl(
        run / "scores.jsonl",
        [
            {
                "system": "s",
                "condition": "mixed",
                "qid": "Q0001",
                "gold_status": "answered",
                "answered": True,
                "revision_hit": True,
                "clause_hit": True,
                "answer_hit": False,
                "quote_localizable": True,
                "quote_correct": True,
                "grounded": False,
                "correct_abstention": None,
                "forced_answer": None,
            }
        ],
    )
    return run


def test_export_queue_contains_automatic_error(tmp_path):
    run = _make_run(tmp_path)
    out = tmp_path / "queue.jsonl"
    export_queue(run, out, audit_rate=0)
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    assert rows[0]["review_reason"] == "automatic_error"
    assert rows[0]["review"]["answer_equivalent"] is None


def test_apply_reviews_produces_semantic_score_and_judgment(tmp_path):
    run = _make_run(tmp_path)
    reviews = tmp_path / "reviews.jsonl"
    _write_jsonl(
        reviews,
        [
            {
                "system": "s",
                "condition": "mixed",
                "qid": "Q0001",
                "review": {
                    "answer_equivalent": True,
                    "quote_supported": True,
                    "review_seconds": 12.5,
                    "reviewer": "A",
                    "notes": "语义等价",
                },
            }
        ],
    )
    out = tmp_path / "applied"
    apply_reviews(run, reviews, out)
    scores = [json.loads(line) for line in (out / "reviewed_scores.jsonl").read_text(encoding="utf-8").splitlines()]
    assert scores[0]["answer_hit"] is False
    assert scores[0]["answer_hit_semantic"] is True
    assert scores[0]["grounded_semantic"] is True
    assert scores[0]["review_seconds"] == 12.5
    assert (out / "judgments.jsonl").exists()
    assert (out / "review_report.md").exists()
