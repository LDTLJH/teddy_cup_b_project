"""
查询路由器：将问题路由到 SQL / RAG / 混合 管线。
"""

from __future__ import annotations

import re
from typing import Optional


def route_query(question: str, llm_client=None) -> str:
    """
    规则优先路由。
    返回: "sql" / "rag" / "hybrid"
    """
    # RAG 关键词
    rag_keywords = [
        "为什么", "原因", "政策", "医保", "目录", "新增",
        "行业", "研报", "分析师", "评级", "预测",
        "品牌", "竞争", "市场", "战略",
        "并购", "整合", "天士力", "CHC",
    ]

    # SQL 关键词
    sql_keywords = [
        "是多少", "多少钱", "查询", "数据",
        "利润", "收入", "营业", "资产", "负债",
        "现金流", "每股", "增长", "同比", "环比",
        "top", "TOP", "排名", "最高", "最低",
    ]

    has_rag = any(kw in question for kw in rag_keywords)
    has_sql = any(kw in question for kw in sql_keywords)

    if has_rag and has_sql:
        return "hybrid"
    elif has_rag:
        return "rag"
    elif has_sql:
        return "sql"

    # 含数值查询特征
    if re.search(r"\d{4}年|近\d+年|近几年", question):
        if has_rag:
            return "hybrid"
        return "sql"

    # 不确定时用 LLM 分类
    if llm_client:
        return _llm_route(question, llm_client)

    return "hybrid"


def _llm_route(question: str, llm_client) -> str:
    """用 LLM 分类路由。"""
    prompt = f"""将以下问题分类为三种类型之一：
- "sql": 需要查询数据库中的具体财务数据
- "rag": 需要从研报中检索信息（原因分析、政策解读、行业趋势）
- "hybrid": 同时需要数据库数据和研报信息

问题: "{question}"

只返回一个词: sql / rag / hybrid"""

    result = llm_client.chat(prompt, system="只返回 sql/rag/hybrid 之一。")
    result = result.strip().lower()
    if result in ("sql", "rag", "hybrid"):
        return result
    return "hybrid"
