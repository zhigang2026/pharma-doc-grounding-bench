import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import synthetic  # noqa: E402
from dataset import Corpus  # noqa: E402
from models import abstain, build_model  # noqa: E402
from pipelines import PIPELINES, evidence_for, postprocess_prediction, render_prompt  # noqa: E402


def corpus():
    dataset = synthetic.build_dataset()
    return Corpus(dataset["documents"], dataset["questions"])


def test_pipeline_ablation_has_five_distinct_feature_sets():
    assert set(PIPELINES) == {"direct", "filter_only", "structured_only", "constrained", "full"}
    assert PIPELINES["direct"].filter_metadata is False
    assert PIPELINES["filter_only"].filter_metadata is True
    assert PIPELINES["structured_only"].structured_output is True
    assert PIPELINES["constrained"].structured_output is True
    assert PIPELINES["full"].verify_quotes is True
    assert PIPELINES["full"].enforce_abstention is True


def test_filter_only_removes_draft_but_structured_only_keeps_it():
    data = corpus()
    question = next(q for q in data.questions if q["type"] == "draft_distractor")
    filtered = evidence_for(data, question, "mixed", "filter_only")
    unstructured = evidence_for(data, question, "mixed", "structured_only")
    assert all(row["status"] == "approved" for row in filtered)
    assert any(row["status"] == "draft" for row in unstructured)


def test_prompt_style_changes_with_pipeline():
    data = corpus()
    question = data.questions[0]
    evidence = evidence_for(data, question, "mixed", "direct")
    direct = render_prompt(question, evidence, "direct")
    structured = render_prompt(question, evidence, "structured_only")
    assert "只输出一个 JSON 对象" not in direct
    assert "只输出一个 JSON 对象" in structured


def test_full_pipeline_rejects_unlocalizable_quote():
    data = corpus()
    question = next(q for q in data.questions if q["gold"]["status"] == "answered")
    evidence = evidence_for(data, question, "mixed", "full")
    prediction = build_model("heuristic:effective").answer(question, evidence)
    prediction["quote"] = "这段引文不存在于任何条款。"
    prediction["quotes"] = [prediction["quote"]]
    result = postprocess_prediction(question, evidence, prediction, "full")
    assert result["status"] == "insufficient"
    assert "引文" in result["reason"]


def test_full_pipeline_abstains_when_effective_clause_missing():
    data = corpus()
    question = next(q for q in data.questions if q["type"] == "clause_removed")
    evidence = evidence_for(data, question, "mixed", "full")
    prediction = {
        "status": "answered",
        "answer": "T-01",
        "revision": 2,
        "clause": "3.2",
        "clauses": ["3.2"],
        "quote": "培训复核使用 T-01 模板。",
        "quotes": ["培训复核使用 T-01 模板。"],
        "reason": None,
    }
    result = postprocess_prediction(question, evidence, prediction, "full")
    assert result["status"] == "insufficient"
    assert result["reason"]


def test_direct_pipeline_does_not_apply_full_guard():
    data = corpus()
    question = next(q for q in data.questions if q["gold"]["status"] == "answered")
    evidence = evidence_for(data, question, "mixed", "direct")
    prediction = build_model("heuristic:effective").answer(question, evidence)
    prediction["quote"] = "不存在的引文"
    prediction["quotes"] = [prediction["quote"]]
    assert postprocess_prediction(question, evidence, prediction, "direct")["status"] == "answered"
