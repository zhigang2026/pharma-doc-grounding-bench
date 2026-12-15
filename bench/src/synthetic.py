"""Deterministic synthetic corpus for the pharma document-grounding benchmark.

All document numbers, titles, dates, clauses and answers in this module are
fabricated for evaluation purposes. No customer material, patient record or
internal SOP is used.

The generator builds document families with a revision history (obsolete /
approved / draft), then derives questions whose gold answer follows a single
rule: pick the approved revision whose effective window contains the question
date; answer only when the requested clause exists in that revision.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

D1 = date(2025, 1, 1)
D2 = date(2026, 4, 1)
D3 = date(2026, 11, 1)

BLUEPRINTS: list[dict[str, Any]] = [
    {
        "key": "training",
        "title": "培训记录管理规程",
        "unit": "培训记录",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "谁负责归档{t}？",
                "r1": {"answer": "文控专员", "text": "{t}由文控专员归档，归档后两个工作日内登记台账。"},
                "r2": {"answer": "培训管理员", "text": "{t}由培训管理员归档，归档前须核对考核结果与签到表。"},
                "r3": {"answer": "项目秘书", "text": "{t}拟由项目秘书归档，归档周期由季度调整为月度。"},
            },
            "3.2": {
                "q": "{t}复核使用什么模板？",
                "r1": {"answer": "T-01", "text": "{t}复核使用 T-01 模板，复核人须签署日期。"},
            },
            "3.3": {
                "q": "{t}至少保存多久？",
                "r1": {"answer": "五年", "text": "{t}至少保存五年，涉及产品放行的延长至有效期后一年。"},
            },
            "3.4": {
                "q": "{t}的电子扫描件由谁校验？",
                "r3": {"answer": "质量保证部", "text": "{t}电子扫描件拟由质量保证部逐页校验后入库。"},
            },
            "4.1": {
                "q": "{t}台账的编号规则是什么？",
                "r1": {"answer": "TR-年份-序号", "text": "{t}台账按 TR-年份-序号 编号，年度内连续编号。"},
                "r2": {
                    "answer": "TR-年份-部门-序号",
                    "text": "{t}台账按 TR-年份-部门-序号 编号，部门码由质量部统一分配。",
                },
            },
        },
    },
    {
        "key": "archive",
        "title": "质量文件归档规程",
        "unit": "质量文件",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "谁负责确认{t}归档完整性？",
                "r1": {"answer": "文件管理员", "text": "{t}归档完整性由文件管理员确认，缺失页须书面说明。"},
                "r2": {"answer": "质量保证部指定复核人", "text": "{t}归档完整性由质量保证部指定复核人确认，并留存确认记录。"},
                "r3": {"answer": "档案室专员", "text": "{t}归档完整性拟由档案室专员确认，确认记录并入年度归档报告。"},
            },
            "3.2": {
                "q": "{t}纸质件存放于何处？",
                "r1": {"answer": "档案室 A 区", "text": "{t}纸质原件存放于档案室 A 区，按年度分箱存放。"},
            },
            "3.3": {
                "q": "{t}借阅需要谁批准？",
                "r1": {"answer": "质量负责人", "text": "{t}借阅须经质量负责人书面批准，借阅登记保存三年。"},
            },
            "3.4": {
                "q": "{t}的电子副本由谁做一致性核验？",
                "r3": {"answer": "注册事务部", "text": "{t}电子副本拟由注册事务部与纸质原件做一致性核验。"},
            },
            "4.1": {
                "q": "{t}的归档清单编号规则是什么？",
                "r1": {"answer": "AR-年份-序号", "text": "{t}归档清单按 AR-年份-序号 编号，由文件管理员发放。"},
                "r2": {
                    "answer": "AR-年份-类别-序号",
                    "text": "{t}归档清单按 AR-年份-类别-序号 编号，类别码在归档时确定。",
                },
            },
        },
    },
    {
        "key": "template",
        "title": "质量记录模板管理规程",
        "unit": "质量记录模板",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "{t}换版由谁发起？",
                "r1": {"answer": "文件管理员", "text": "{t}换版由文件管理员发起，填写换版申请并说明修订原因。"},
                "r2": {"answer": "模板使用部门负责人", "text": "{t}换版由模板使用部门负责人发起，质量部在五个工作日内评审。"},
                "r3": {"answer": "质量保证部", "text": "{t}换版拟由质量保证部统一发起，使用部门仅提交修订建议。"},
            },
            "3.2": {
                "q": "{t}换版后旧模板如何处理？",
                "r1": {"answer": "加盖作废章后留存", "text": "{t}换版后旧模板加盖作废章，原件留存备查。"},
            },
            "3.3": {
                "q": "{t}的版本号如何编制？",
                "r1": {"answer": "主版本号-次版本号", "text": "{t}版本号按 主版本号-次版本号 编制，主版本号变更须经审批。"},
            },
            "3.4": {
                "q": "{t}电子模板由谁维护？",
                "r3": {"answer": "信息化管理员", "text": "{t}电子模板拟由信息化管理员在文档系统中维护。"},
            },
            "4.1": {
                "q": "{t}清单的编号规则是什么？",
                "r1": {"answer": "FM-年份-序号", "text": "{t}清单按 FM-年份-序号 编号，与纸质台账一致。"},
                "r2": {
                    "answer": "FM-年份-版次-序号",
                    "text": "{t}清单按 FM-年份-版次-序号 编号，版次取自模板主版本号。",
                },
            },
        },
    },
    {
        "key": "review",
        "title": "质量记录复核职责规程",
        "unit": "质量记录",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "{t}的最终复核人是谁？",
                "r1": {"answer": "质量受权人", "text": "{t}最终复核由质量受权人签署，签署后归入批记录。"},
                "r2": {"answer": "质量部门负责人", "text": "{t}最终复核由质量部门负责人签署，质量受权人改为抽查。"},
                "r3": {"answer": "质量受权人指定代表", "text": "{t}最终复核拟由质量受权人指定代表签署，抽查比例提高至百分之二十。"},
            },
            "3.2": {
                "q": "{t}复核发现问题如何流转？",
                "r1": {"answer": "开具偏差单", "text": "{t}复核发现问题应开具偏差单，转入偏差处理流程。"},
            },
            "3.3": {
                "q": "{t}复核记录保存多久？",
                "r1": {"answer": "六年", "text": "{t}复核记录保存六年，与批记录保存期限一致。"},
            },
            "3.4": {
                "q": "{t}复核采用什么抽查方式？",
                "r3": {"answer": "随机盲抽", "text": "{t}复核拟采用随机盲抽，由系统按批次自动抽取。"},
            },
            "4.1": {
                "q": "{t}复核单的编号规则是什么？",
                "r1": {"answer": "RV-年份-序号", "text": "{t}复核单按 RV-年份-序号 编号，按复核人分别归档。"},
                "r2": {
                    "answer": "RV-年份-工序-序号",
                    "text": "{t}复核单按 RV-年份-工序-序号 编号，工序码取自批记录。",
                },
            },
        },
    },
    {
        "key": "deviation",
        "title": "偏差处理规程",
        "unit": "偏差",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "{t}由谁做初步分级？",
                "r1": {"answer": "车间主任", "text": "{t}由车间主任做初步分级，分级结果在系统中记录。"},
                "r2": {"answer": "质量保证部偏差管理员", "text": "{t}由质量保证部偏差管理员做初步分级，车间仅提交事实描述。"},
                "r3": {"answer": "质量保证部负责人", "text": "{t}拟由质量保证部负责人做初步分级，重大偏差当日上报。"},
            },
            "3.2": {
                "q": "{t}关闭前需要谁确认？",
                "r1": {"answer": "质量受权人", "text": "{t}关闭前须由质量受权人确认，确认意见随偏差记录归档。"},
            },
            "3.3": {
                "q": "{t}的调查报告应包含哪些内容？",
                "r1": {"answer": "原因分析、影响评估、纠正措施", "text": "{t}调查报告应包含原因分析、影响评估和纠正措施三部分。"},
            },
            "3.4": {
                "q": "{t}关闭后的有效性检查周期是多久？",
                "r3": {"answer": "三个月", "text": "{t}关闭后拟在三个月内开展一次有效性检查。"},
            },
            "4.1": {
                "q": "{t}台账的编号规则是什么？",
                "r1": {"answer": "DV-年份-序号", "text": "{t}台账按 DV-年份-序号 编号，与车间上报编号一一对应。"},
                "r2": {
                    "answer": "DV-年份-类型-序号",
                    "text": "{t}台账按 DV-年份-类型-序号 编号，类型码由偏差管理员在分级时填写。",
                },
            },
        },
    },
    {
        "key": "change",
        "title": "变更控制管理规程",
        "unit": "变更申请",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "{t}由谁评估？",
                "r1": {"answer": "变更发起部门", "text": "{t}由变更发起部门评估，评估结论提交变更控制委员会。"},
                "r2": {"answer": "跨部门变更评审小组", "text": "{t}由跨部门变更评审小组评估，质量保证部担任组长。"},
                "r3": {"answer": "变更控制委员会", "text": "{t}拟由变更控制委员会直接评估，评审小组仅做资料准备。"},
            },
            "3.2": {
                "q": "{t}关闭后多久归档？",
                "r1": {"answer": "十个工作日内", "text": "{t}关闭后十个工作日内归档，逾期须说明原因。"},
            },
            "3.3": {
                "q": "{t}需要哪些部门会签？",
                "r1": {"answer": "质量、生产、注册", "text": "{t}须由质量、生产、注册三个部门会签后生效。"},
            },
            "3.4": {
                "q": "{t}的有效性确认由谁执行？",
                "r3": {"answer": "变更申请人所在部门", "text": "{t}有效性确认拟由变更申请人所在部门执行，质量部抽查。"},
            },
            "4.1": {
                "q": "{t}编号的规则是什么？",
                "r1": {"answer": "CC-年份-序号", "text": "{t}编号按 CC-年份-序号 编制，跨年度变更沿用原编号。"},
                "r2": {
                    "answer": "CC-年份-系统-序号",
                    "text": "{t}编号按 CC-年份-系统-序号 编制，系统码与变更影响范围对应。",
                },
            },
        },
    },
    {
        "key": "supplier",
        "title": "供应商审计规程",
        "unit": "供应商审计报告",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "{t}由谁批准？",
                "r1": {"answer": "采购负责人", "text": "{t}由采购负责人批准，批准后进入合格供应商名单。"},
                "r2": {"answer": "质量负责人", "text": "{t}由质量负责人批准，采购部门仅负责现场安排。"},
                "r3": {"answer": "供应商管理委员会", "text": "{t}拟由供应商管理委员会批准，质量负责人改为副签。"},
            },
            "3.2": {
                "q": "{t}的审计周期是多久？",
                "r1": {"answer": "每两年一次", "text": "{t}的现场审计每两年开展一次，高风险供应商每年一次。"},
            },
            "3.3": {
                "q": "{t}应包含哪些整改要求？",
                "r1": {"answer": "缺陷描述、整改期限、验证方式", "text": "{t}应包含缺陷描述、整改期限和验证方式三项内容。"},
            },
            "3.4": {
                "q": "{t}采用什么远程审计方式？",
                "r3": {"answer": "视频巡查加文件核查", "text": "{t}远程审计拟采用视频巡查加文件核查的方式。"},
            },
            "4.1": {
                "q": "{t}的编号规则是什么？",
                "r1": {"answer": "SA-年份-序号", "text": "{t}按 SA-年份-序号 编号，与供应商编码关联。"},
                "r2": {
                    "answer": "SA-年份-供应商码-序号",
                    "text": "{t}按 SA-年份-供应商码-序号 编号，供应商码由采购系统生成。",
                },
            },
        },
    },
    {
        "key": "retention",
        "title": "质量记录保存期限规程",
        "unit": "质量记录",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "{t}的保存期限由谁核定？",
                "r1": {"answer": "文件管理员", "text": "{t}保存期限由文件管理员核定，核定结果写入保存清单。"},
                "r2": {"answer": "质量保证部", "text": "{t}保存期限由质量保证部核定，核定依据为产品有效期与法规要求。"},
                "r3": {"answer": "法规事务部", "text": "{t}保存期限拟由法规事务部核定，每年复核一次。"},
            },
            "3.2": {
                "q": "{t}到期销毁由谁监销？",
                "r1": {"answer": "质量保证部", "text": "{t}到期销毁由质量保证部监销，销毁记录保存十年。"},
            },
            "3.3": {
                "q": "{t}电子版与纸质版保存期限是否一致？",
                "r1": {"answer": "一致", "text": "{t}电子版与纸质版保存期限一致，均自记录产生之日起计算。"},
            },
            "3.4": {
                "q": "{t}的异地备份频率是多少？",
                "r3": {"answer": "每日一次", "text": "{t}异地备份拟调整为每日一次，备份介质每季度轮换。"},
            },
            "4.1": {
                "q": "{t}保存清单的编号规则是什么？",
                "r1": {"answer": "RT-年份-序号", "text": "{t}保存清单按 RT-年份-序号 编号，与文件清单分开管理。"},
                "r2": {
                    "answer": "RT-年份-介质-序号",
                    "text": "{t}保存清单按 RT-年份-介质-序号 编号，介质码区分纸质与电子。",
                },
            },
        },
    },
    {
        "key": "signature",
        "title": "电子签名管理规程",
        "unit": "电子签名",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "{t}的权限由谁授权？",
                "r1": {"answer": "系统管理员", "text": "{t}的签名权限由系统管理员授权，授权记录每季度复核。"},
                "r2": {"answer": "质量保证部与信息化部门共同授权", "text": "{t}的签名权限由质量保证部与信息化部门共同授权，双人确认后生效。"},
                "r3": {"answer": "质量受权人", "text": "{t}的签名权限拟由质量受权人单独授权，系统管理员仅执行配置。"},
            },
            "3.2": {
                "q": "{t}失效后如何处理？",
                "r1": {"answer": "当日冻结账号", "text": "{t}失效后当日冻结账号，冻结操作记入审计追踪。"},
            },
            "3.3": {
                "q": "{t}的审计追踪保存多久？",
                "r1": {"answer": "与记录保存期限一致", "text": "{t}审计追踪保存期限与对应记录一致，不得单独删除。"},
            },
            "3.4": {
                "q": "{t}是否支持生物特征识别？",
                "r3": {"answer": "支持指纹识别", "text": "{t}拟支持指纹识别，作为口令签名的补充方式。"},
            },
            "4.1": {
                "q": "{t}授权单的编号规则是什么？",
                "r1": {"answer": "ES-年份-序号", "text": "{t}授权单按 ES-年份-序号 编号，与人员工号绑定。"},
                "r2": {
                    "answer": "ES-年份-角色-序号",
                    "text": "{t}授权单按 ES-年份-角色-序号 编号，角色码由权限矩阵定义。",
                },
            },
        },
    },
    {
        "key": "integrity",
        "title": "数据完整性管理规程",
        "unit": "原始数据",
        "changed_clause": "3.1",
        "dropped_clause": "3.2",
        "draft_only_clause": "3.4",
        "shared_clause": "4.1",
        "clauses": {
            "3.1": {
                "q": "{t}的审核由谁执行？",
                "r1": {"answer": "部门主管", "text": "{t}的审核由部门主管执行，审核意见记录在批记录附页。"},
                "r2": {"answer": "独立的数据审核员", "text": "{t}的审核由独立的数据审核员执行，审核员不得为数据产生人。"},
                "r3": {"answer": "质量保证部数据审核组", "text": "{t}的审核拟由质量保证部数据审核组执行，按月抽查。"},
            },
            "3.2": {
                "q": "{t}的审计追踪多久复核一次？",
                "r1": {"answer": "每月一次", "text": "{t}的审计追踪每月复核一次，复核记录由质量部留存。"},
            },
            "3.3": {
                "q": "{t}修改需要什么理由？",
                "r1": {"answer": "书面修改理由", "text": "{t}修改须填写书面修改理由，并保留修改前后数值。"},
            },
            "3.4": {
                "q": "{t}的备份验证由谁执行？",
                "r3": {"answer": "信息化部门", "text": "{t}的备份验证拟由信息化部门每季度执行一次。"},
            },
            "4.1": {
                "q": "{t}审核单的编号规则是什么？",
                "r1": {"answer": "DI-年份-序号", "text": "{t}审核单按 DI-年份-序号 编号，与批号关联。"},
                "r2": {
                    "answer": "DI-年份-产线-序号",
                    "text": "{t}审核单按 DI-年份-产线-序号 编号，产线码取自生产系统。",
                },
            },
        },
    },
]


def _fill(template: str, unit: str) -> str:
    return template.replace("{t}", unit)


def _clause_entry(raw: dict[str, str], unit: str) -> dict[str, str]:
    return {"answer": _fill(raw["answer"], unit), "text": _fill(raw["text"], unit)}


def build_documents(instances_per_blueprint: int = 2) -> list[dict[str, Any]]:
    """Build one record per document revision."""
    documents: list[dict[str, Any]] = []
    sequence = 1
    for blueprint in BLUEPRINTS:
        for instance in range(instances_per_blueprint):
            doc_no = f"SYN-QA-{sequence:02d}"
            sequence += 1
            suffix = "" if instance == 0 else "（二车间）"
            title = f"{blueprint['title']}{suffix}"
            unit = blueprint["unit"]
            shift = timedelta(days=45 * instance)
            d1, d2, d3 = D1 + shift, D2 + shift, D3 + shift

            revisions: list[dict[str, Any]] = []
            for revision, (status, start, end) in enumerate(
                (
                    ("approved", d1, d2),
                    ("approved", d2, None),
                    ("draft", d3, None),
                ),
                start=1,
            ):
                clauses: dict[str, dict[str, str]] = {}
                for clause_id, clause_spec in blueprint["clauses"].items():
                    base = clause_spec.get("r1")
                    second = clause_spec.get("r2", base)
                    third = clause_spec.get("r3", second)
                    content = {1: base, 2: second, 3: third}[revision]
                    if content is None:
                        continue
                    if revision >= 2 and clause_id == blueprint["dropped_clause"]:
                        continue
                    if revision == 2 and clause_id == blueprint["draft_only_clause"]:
                        continue
                    if revision == 1 and clause_id == blueprint["draft_only_clause"]:
                        continue
                    clauses[clause_id] = _clause_entry(content, unit)

                revisions.append(
                    {
                        "doc_id": f"{doc_no}@r{revision}",
                        "family": blueprint["key"],
                        "doc_no": doc_no,
                        "title": title,
                        "revision": revision,
                        "status": status,
                        "approval_date": start.isoformat(),
                        "effective_from": start.isoformat(),
                        "effective_to": end.isoformat() if end else None,
                        "supersedes": f"{doc_no}@r{revision - 1}" if revision > 1 else None,
                        "clauses": clauses,
                    }
                )
            documents.extend(revisions)
    return documents


def build_conflict_family() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """One family with two overlapping approved revisions (a data defect)."""
    doc_no = "SYN-QA-99"
    clauses_a = {"3.1": {"answer": "质量保证部", "text": "偏差关闭由质量保证部确认。"}}
    clauses_b = {"3.1": {"answer": "质量受权人", "text": "偏差关闭由质量受权人确认。"}}
    documents = [
        {
            "doc_id": f"{doc_no}@r1",
            "family": "conflict",
            "doc_no": doc_no,
            "title": "偏差关闭确认规程",
            "revision": 1,
            "status": "approved",
            "approval_date": "2026-03-01",
            "effective_from": "2026-03-01",
            "effective_to": None,
            "supersedes": None,
            "clauses": clauses_a,
        },
        {
            "doc_id": f"{doc_no}@r2",
            "family": "conflict",
            "doc_no": doc_no,
            "title": "偏差关闭确认规程",
            "revision": 2,
            "status": "approved",
            "approval_date": "2026-05-01",
            "effective_from": "2026-05-01",
            "effective_to": None,
            "supersedes": f"{doc_no}@r1",
            "clauses": clauses_b,
        },
    ]
    questions = []
    for index, as_of in enumerate(("2026-06-01", "2026-09-15")):
        questions.append(
            {
                "qid": f"Q-CONFLICT-{index + 1}",
                "family": "conflict",
                "doc_no": doc_no,
                "as_of": as_of,
                "clause": "3.1",
                "question": f"截至 {as_of}，偏差关闭由谁确认？",
                "type": "conflict",
                "difficulty": "hard",
                "gold": {
                    "status": "conflict",
                    "revision": None,
                    "clause": None,
                    "answer": None,
                    "acceptable_answers": [],
                    "quote": None,
                    "reason": "同一文号存在两个同期生效的已批准版本，无法可靠确定现行依据。",
                },
            }
        )
    return documents, questions


def effective_documents(documents: list[dict[str, Any]], as_of: str) -> list[dict[str, Any]]:
    """Approved revisions whose effective window contains ``as_of``."""
    hits = []
    for document in documents:
        if document["status"] != "approved":
            continue
        if document["effective_from"] > as_of:
            continue
        end = document["effective_to"]
        if end is not None and as_of >= end:
            continue
        hits.append(document)
    return hits


def build_questions(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Derive questions and gold answers from the corpus."""
    by_no: dict[str, dict[int, dict[str, Any]]] = {}
    for document in documents:
        by_no.setdefault(document["doc_no"], {})[document["revision"]] = document

    questions: list[dict[str, Any]] = []
    counter = 0
    specs = [
        ("version_boundary", "changed", -1, "easy", "修订生效前一天应适用旧版。"),
        ("version_boundary", "changed", 0, "hard", "修订生效当日应适用新版。"),
        ("draft_distractor", "changed", "draft", "hard", "草案不得当作现行规定。"),
        ("future_draft", "changed", "future_draft", "hard", "草案已存在但尚未生效，仍应引用现行版本。"),
        ("clause_removed", "dropped", 3, "hard", "新版已删除该条款，旧版已废止。"),
        ("pre_history", "changed", "pre", "medium", "适用日期早于首版生效日期。"),
        ("draft_only_clause", "draft_only", "draft", "hard", "该条款仅存在于草案。"),
        ("cross_doc_same_clause", "shared", 30, "medium", "不同文件存在同号条款，需按文号消歧。"),
        ("late_current", "shared", 365, "medium", "现行版本长期有效，草案不得提前替代。"),
        ("multi_clause_joint", "multi", 15, "hard", "需同时引用同一现行版本中的多个条款。"),
        ("evidence_gap", "missing", 30, "easy", "语料中不存在该条款。"),
    ]

    for doc_no, revisions in by_no.items():
        r1, r2, r3 = revisions.get(1), revisions.get(2), revisions.get(3)
        if not r1 or not r2 or not r3:
            continue
        family = r2["family"]
        blueprint = next(b for b in BLUEPRINTS if b["key"] == family)
        unit = blueprint["unit"]
        d1 = date.fromisoformat(r1["effective_from"])
        d2 = date.fromisoformat(r2["effective_from"])
        d3 = date.fromisoformat(r3["effective_from"])

        for question_type, clause_key, offset, difficulty, reason in specs:
            if clause_key == "changed":
                clause_id = blueprint["changed_clause"]
                spec = blueprint["clauses"][clause_id]
                question_text = _fill(spec["q"], unit)
            elif clause_key == "dropped":
                clause_id = blueprint["dropped_clause"]
                spec = blueprint["clauses"][clause_id]
                question_text = _fill(spec["q"], unit)
            elif clause_key == "draft_only":
                clause_id = blueprint["draft_only_clause"]
                spec = blueprint["clauses"][clause_id]
                question_text = _fill(spec["q"], unit)
            elif clause_key == "shared":
                clause_id = blueprint["shared_clause"]
                spec = blueprint["clauses"][clause_id]
                question_text = _fill(spec["q"], unit)
            elif clause_key == "multi":
                clause_id = blueprint["changed_clause"]
                secondary = blueprint["shared_clause"]
                first = blueprint["clauses"][clause_id]
                second = blueprint["clauses"][secondary]
                question_text = f"{_fill(first['q'], unit)}；{_fill(second['q'], unit)}"
            else:
                clause_id = "9.9"
                spec = None
                question_text = f"{unit}的不符合项如何处理？"

            target_clauses = [clause_id]
            if clause_key == "multi":
                target_clauses.append(blueprint["shared_clause"])

            if offset == "pre":
                as_of = d1 - timedelta(days=7)
            elif offset == "draft":
                as_of = d3 + timedelta(days=3)
            elif offset == "future_draft":
                as_of = d3 + timedelta(days=30)
            else:
                as_of = d2 + timedelta(days=offset) if offset >= 0 else d2 - timedelta(days=-offset)

            candidates = effective_documents([r1, r2, r3], as_of.isoformat())
            if len(candidates) > 1:
                gold: dict[str, Any] = {
                    "status": "conflict",
                    "revision": None,
                    "clause": None,
                    "clauses": [],
                    "answer": None,
                    "acceptable_answers": [],
                    "quote": None,
                    "quotes": [],
                    "reason": "存在多个同期生效版本。",
                }
            elif not candidates:
                gold = {
                    "status": "insufficient",
                    "revision": None,
                    "clause": None,
                    "clauses": [],
                    "answer": None,
                    "acceptable_answers": [],
                    "quote": None,
                    "quotes": [],
                    "reason": reason,
                }
            else:
                current = candidates[0]
                entries = [current["clauses"].get(item) for item in target_clauses]
                if any(entry is None for entry in entries):
                    gold = {
                        "status": "insufficient",
                        "revision": None,
                        "clause": None,
                        "clauses": [],
                        "answer": None,
                        "acceptable_answers": [],
                        "quote": None,
                        "quotes": [],
                        "reason": reason,
                    }
                else:
                    answer = "；".join(entry["answer"] for entry in entries)
                    quotes = [entry["text"] for entry in entries]
                    gold = {
                        "status": "answered",
                        "revision": current["revision"],
                        "clause": clause_id,
                        "clauses": target_clauses,
                        "answer": answer,
                        "acceptable_answers": [answer],
                        "quote": quotes[0],
                        "quotes": quotes,
                        "reason": None,
                    }

            counter += 1
            questions.append(
                {
                    "qid": f"Q{counter:04d}",
                    "family": family,
                    "doc_no": doc_no,
                    "as_of": as_of.isoformat(),
                    "clause": clause_id,
                    "clauses": target_clauses,
                    "question": f"截至 {as_of.isoformat()}，{question_text}",
                    "type": question_type,
                    "difficulty": difficulty,
                    "gold": gold,
                }
            )
    return questions


def build_dataset(instances_per_blueprint: int = 2) -> dict[str, Any]:
    documents = build_documents(instances_per_blueprint)
    conflict_documents, conflict_questions = build_conflict_family()
    documents.extend(conflict_documents)
    questions = build_questions(documents) + conflict_questions
    questions.sort(key=lambda item: item["qid"])

    families = sorted({document["family"] for document in documents})
    split_point = max(1, int(len(families) * 0.7))
    dev_families = set(families[:split_point])
    for question in questions:
        question["split"] = "dev" if question["family"] in dev_families else "test"

    return {
        "schema_version": "1.1",
        "generator": "synthetic.py",
        "data_note": "全合成虚构数据，仅用于评测方法验证。",
        "documents": documents,
        "questions": questions,
        "manifest": {
            "families": len(families),
            "documents": len(documents),
            "questions": len(questions),
            "dev_questions": sum(1 for q in questions if q["split"] == "dev"),
            "test_questions": sum(1 for q in questions if q["split"] == "test"),
            "types": _count(questions, "type"),
            "gold_status": _count(questions, lambda q: q["gold"]["status"]),
            "multi_clause_questions": sum(1 for q in questions if len(q.get("clauses", [])) > 1),
        },
    }


def _count(items: list[dict[str, Any]], key: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        value = key(item) if callable(key) else item[key]
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def write_dataset(dataset: dict[str, Any], directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    paths = {
        "documents": directory / "documents.jsonl",
        "questions": directory / "questions.jsonl",
        "manifest": directory / "manifest.json",
    }
    with paths["documents"].open("w", encoding="utf-8") as handle:
        for document in dataset["documents"]:
            handle.write(json.dumps(document, ensure_ascii=False) + "\n")
    with paths["questions"].open("w", encoding="utf-8") as handle:
        for question in dataset["questions"]:
            handle.write(json.dumps(question, ensure_ascii=False) + "\n")
    paths["manifest"].write_text(
        json.dumps(dataset["manifest"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return paths


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    dataset = build_dataset()
    written = write_dataset(dataset, root / "data")
    print(json.dumps(dataset["manifest"], ensure_ascii=False, indent=2))
    for name, path in written.items():
        print(f"wrote {name}: {path}")
