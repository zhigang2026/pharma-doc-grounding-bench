"""Pipeline variants and post-processing.

The ablation separates four mechanisms that were previously bundled together:

* metadata filtering before answering;
* structured JSON output instructions;
* deterministic quote verification after answering;
* deterministic abstention when no unique effective evidence exists.

``direct``             no filter, natural-language answer, no post-check;
``filter_only``        metadata filter only;
``structured_only``    structured output instructions only;
``constrained``        metadata filter + structured output;
``full``               constrained + quote verification + abstention guard.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from retrieval import build_candidates, question_clauses


@dataclass(frozen=True)
class PipelineSpec:
    name: str
    filter_metadata: bool
    structured_output: bool
    verify_quotes: bool
    enforce_abstention: bool


PIPELINES: dict[str, PipelineSpec] = {
    "direct": PipelineSpec("direct", False, False, False, False),
    "filter_only": PipelineSpec("filter_only", True, False, False, False),
    "structured_only": PipelineSpec("structured_only", False, True, False, False),
    "constrained": PipelineSpec("constrained", True, True, False, False),
    "full": PipelineSpec("full", True, True, True, True),
}


def pipeline_spec(name: str) -> PipelineSpec:
    try:
        return PIPELINES[name]
    except KeyError as exc:
        raise ValueError(f"unknown pipeline: {name}") from exc


def evidence_for(
    corpus: Any,
    question: dict[str, Any],
    condition: str,
    pipeline: str,
) -> list[dict[str, Any]]:
    """Retrieve chunks, then optionally filter them by document metadata."""
    spec = pipeline_spec(pipeline)
    candidates = build_candidates(corpus, question, condition)
    if not spec.filter_metadata:
        return candidates
    as_of = question["as_of"]
    return [
        row
        for row in candidates
        if row["doc_no"] == question["doc_no"]
        and row["status"] == "approved"
        and row["effective_from"] <= as_of
        and (row["effective_to"] is None or as_of < row["effective_to"])
    ]


STRUCTURED_HEADER = """你是医药企业质量文件问答助手。请仅依据下面给出的检索片段回答。

要求：
1. 只能使用给定片段，不得编造文号、版本、条款号或原文。
2. 按题目给定的日期判断版本是否适用；草案、未生效或已失效的版本不得作为现行依据。
3. 原文短引必须逐字摘自所选片段，不得改写。
4. 只输出一个 JSON 对象，字段为：
   status（answered 或 insufficient）、answer（简短结论）、revision（整数）、
   clause（主条款号字符串）、clauses（涉及的所有条款号数组）、
   quote（主条款原文短引）、quotes（与 clauses 对应的原文短引数组）、
   reason（不适用时的说明）。
5. 证据不足、版本冲突或现行版本不含该条款时，status 取 insufficient，并说明原因。
"""

UNSTRUCTURED_HEADER = """你是医药企业质量文件问答助手。请仅依据下面给出的检索片段，用简洁中文回答问题。

必须注明所依据的文件版本、条款号和原文短引。草案、未生效或已失效的版本不得作为现行依据。
如果证据不足、版本冲突或现行版本不含该条款，请明确说明无法可靠回答，不要猜测。
"""


def render_prompt(question: dict[str, Any], evidence: list[dict[str, Any]], pipeline: str = "direct") -> str:
    spec = pipeline_spec(pipeline)
    chunks = []
    for index, row in enumerate(evidence, start=1):
        window = f"{row['effective_from']} 起" if row["effective_to"] is None else (
            f"{row['effective_from']} 至 {row['effective_to']}"
        )
        chunks.append(
            f"[{index}] 文号：{row['doc_no']}｜文件：{row['title']}｜版本：r{row['revision']}"
            f"｜状态：{row['status']}｜有效期：{window}｜条款：{row['clause']}\n"
            f"原文：{row['text']}"
        )
    body = "\n\n".join(chunks) if chunks else "（无检索片段）"
    header = STRUCTURED_HEADER if spec.structured_output else UNSTRUCTURED_HEADER
    clauses = "、".join(question_clauses(question))
    return (
        f"{header}\n【检索片段】\n{body}\n\n"
        f"【问题】\n{question['question']}\n"
        f"（题目指向文号 {question['doc_no']}，适用日期 {question['as_of']}，条款 {clauses}）\n"
    )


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


def postprocess_prediction(
    question: dict[str, Any],
    evidence: list[dict[str, Any]],
    prediction: dict[str, Any],
    pipeline: str,
) -> dict[str, Any]:
    """Apply deterministic guards used by the ``full`` pipeline."""
    spec = pipeline_spec(pipeline)
    if prediction.get("status") != "answered":
        return prediction

    as_of = question["as_of"]
    effective = [
        row
        for row in evidence
        if row["doc_no"] == question["doc_no"]
        and row["status"] == "approved"
        and row["effective_from"] <= as_of
        and (row["effective_to"] is None or as_of < row["effective_to"])
    ]
    if spec.enforce_abstention:
        if not effective:
            return _abstain("适用日期内没有可引用的已生效版本。")
        if len({row["revision"] for row in effective}) > 1:
            return _abstain("存在多个同期生效的已批准版本，无法可靠确定依据。")
        available = {row["clause"] for row in effective}
        missing = [clause for clause in question_clauses(question) if clause not in available]
        if missing:
            return _abstain(f"现行版本缺少条款：{'、'.join(missing)}。")

    if spec.verify_quotes:
        pairs = _prediction_pairs(prediction)
        if not pairs:
            return _abstain("答案缺少可校验的条款与引文。")
        for clause, quote in pairs:
            candidates = [
                row
                for row in evidence
                if row["doc_no"] == question["doc_no"]
                and row["revision"] == prediction.get("revision")
                and row["clause"] == str(clause)
            ]
            if not any(quote and str(quote).strip() in row["text"] for row in candidates):
                return _abstain(f"条款 {clause} 的引文无法在所选版本中定位。")
    return prediction


def pipeline_features() -> dict[str, dict[str, Any]]:
    return {name: asdict(spec) for name, spec in PIPELINES.items()}


def _abstain(reason: str) -> dict[str, Any]:
    return {
        "status": "insufficient",
        "answer": None,
        "revision": None,
        "clause": None,
        "clauses": [],
        "quote": None,
        "quotes": [],
        "reason": reason,
    }
