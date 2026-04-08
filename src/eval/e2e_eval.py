"""
端到端评测：LLM-as-Judge。
"""

from __future__ import annotations

import json
from typing import Optional


def llm_judge(
    question: str,
    answer: str,
    references: Optional[str] = None,
    llm_client=None,
) -> dict:
    """
    用 LLM 评测回答质量。
    返回各维度 0-5 分。
    """
    if llm_client is None:
        return {
            "accuracy": 0, "completeness": 0,
            "readability": 0, "citation_accuracy": 0,
            "overall": 0, "comment": "无LLM评测"
        }

    ref_section = f"\n参考信息: {references}" if references else ""

    prompt = f"""你是财务报告问答系统的评测专家。请从以下维度评估回答质量（0-5分）。

问题: {question}
回答: {answer}{ref_section}

评分维度:
1. accuracy (准确性): 数据是否正确
2. completeness (完整性): 是否完整回答了问题
3. readability (可读性): 表达是否清晰专业
4. citation_accuracy (引用准确性): 引用来源是否可靠

请返回JSON:
{{"accuracy": 0-5, "completeness": 0-5, "readability": 0-5, "citation_accuracy": 0-5, "overall": 0-5, "comment": "简短评语"}}"""

    result = llm_client.chat_json(prompt)
    if result:
        return result

    return {
        "accuracy": 0, "completeness": 0,
        "readability": 0, "citation_accuracy": 0,
        "overall": 0, "comment": "评测失败"
    }


def batch_evaluate_e2e(
    evaluations: list[dict],
) -> dict:
    """批量端到端评测汇总。"""
    n = len(evaluations)
    if n == 0:
        return {}

    dims = ["accuracy", "completeness", "readability", "citation_accuracy", "overall"]
    averages = {}
    for dim in dims:
        vals = [e.get(dim, 0) for e in evaluations]
        averages[f"avg_{dim}"] = round(sum(vals) / n, 2)

    averages["total_evaluated"] = n
    return averages
