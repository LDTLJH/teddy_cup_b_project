"""
Claim-Evidence 对齐器：将回答拆为独立断言，每条绑定证据来源。

这是系统的核心创新点：用户问"你凭什么这么说"，可以直接展开证据链。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional

from src.task3_enhanced.report_parser import ReportChunk


@dataclass
class Evidence:
    evidence_type: str          # "sql_result" / "research_report"
    sql: str = ""
    data_provenance: str = ""
    paper_path: str = ""
    page: int = 0
    text: str = ""
    paper_image: Optional[str] = None


@dataclass
class Claim:
    claim_id: str
    text: str
    claim_type: str             # "financial_fact" / "causal_explanation" / "industry_context" / "prediction"
    evidence: list[Evidence] = field(default_factory=list)


@dataclass
class AlignmentResult:
    claims: list[Claim] = field(default_factory=list)
    references: list[dict] = field(default_factory=list)


def align_claims_evidence(
    answer: str,
    sql_results: Optional[list[dict]] = None,
    sql_used: str = "",
    rag_chunks: Optional[list[tuple[ReportChunk, float]]] = None,
    llm_client=None,
) -> AlignmentResult:
    """
    将回答拆为 claim，绑定证据。
    """
    result = AlignmentResult()

    # 1. 拆 claim（用 LLM 或规则）
    claims_raw = _split_claims(answer, llm_client)

    # 2. 对每条 claim 绑定证据
    for i, (text, ctype) in enumerate(claims_raw):
        claim = Claim(
            claim_id=f"C{i+1}",
            text=text,
            claim_type=ctype,
        )

        # 绑定 SQL 证据
        if ctype == "financial_fact" and sql_results and sql_used:
            claim.evidence.append(Evidence(
                evidence_type="sql_result",
                sql=sql_used,
                data_provenance=_summarize_sql_provenance(sql_results),
            ))

        # 绑定 RAG 证据
        if ctype in ("causal_explanation", "industry_context", "prediction") and rag_chunks:
            for chunk, score in rag_chunks[:3]:
                claim.evidence.append(Evidence(
                    evidence_type="research_report",
                    paper_path=chunk.source_file,
                    page=chunk.page,
                    text=chunk.text[:200],
                    paper_image=None,
                ))

        result.claims.append(claim)

    # 3. 生成 references（从 RAG 证据提取）
    if rag_chunks:
        seen_refs = set()
        for chunk, _ in rag_chunks:
            ref_key = f"{chunk.source_file}:{chunk.page}"
            if ref_key not in seen_refs:
                seen_refs.add(ref_key)
                result.references.append({
                    "paper_path": chunk.source_file,
                    "text": chunk.text[:200],
                    "paper_image": None,
                })

    return result


def _split_claims(answer: str, llm_client=None) -> list[tuple[str, str]]:
    """
    将回答拆为 (claim_text, claim_type) 列表。
    """
    if llm_client:
        return _llm_split_claims(answer, llm_client)

    # 规则拆分：按句子
    import re
    sentences = re.split(r"[。；\n]", answer)
    sentences = [s.strip() for s in sentences if s.strip() and len(s.strip()) > 5]

    claims = []
    for sent in sentences:
        ctype = _classify_claim_type(sent)
        claims.append((sent, ctype))

    return claims if claims else [(answer, "financial_fact")]


def _classify_claim_type(text: str) -> str:
    """分类 claim 类型。"""
    if any(kw in text for kw in ["原因", "因为", "由于", "得益于", "主要是", "导致"]):
        return "causal_explanation"
    if any(kw in text for kw in ["行业", "政策", "医保", "市场"]):
        return "industry_context"
    if any(kw in text for kw in ["预计", "预测", "有望", "预期"]):
        return "prediction"
    return "financial_fact"


def _summarize_sql_provenance(sql_results: list[dict]) -> str:
    """概括 SQL 查询结果的溯源信息。"""
    if not sql_results:
        return ""
    keys = list(sql_results[0].keys())
    n = len(sql_results)
    return f"来自{n}条记录, 字段: {', '.join(keys[:5])}"


def _llm_split_claims(answer: str, llm_client) -> list[tuple[str, str]]:
    """用 LLM 拆分 claim。"""
    prompt = f"""将以下回答拆为独立断言（claim），每条标注类型。

回答: "{answer}"

类型说明:
- financial_fact: 具体的财务数据事实
- causal_explanation: 原因解释
- industry_context: 行业/政策背景
- prediction: 预测性结论

返回JSON数组: [{{"text": "...", "type": "..."}}]"""

    result = llm_client.chat_json(prompt)
    if result and isinstance(result, list):
        return [(item["text"], item["type"]) for item in result if "text" in item and "type" in item]

    return [(answer, "financial_fact")]


def format_references(alignment: AlignmentResult) -> list[dict]:
    """将对齐结果转换为附件7要求的 references 格式。"""
    return alignment.references
