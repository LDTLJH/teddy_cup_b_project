"""
SQL 编译器：消费已解析的 Semantic IR，编译为 SQL。

简单查询用规则直接拼 SQL（零幻觉），
复杂查询调 LLM + 增强DDL + few-shot。
"""

from __future__ import annotations

import re
from typing import Optional

from src.task2_assistant.query_ir import QueryIR
from src.task2_assistant.table_selector import select_tables
from src.task2_assistant.ddl_enricher import get_enriched_ddl
from src.task2_assistant.few_shot_selector import select_few_shots, format_few_shots


_COMPANY_CODE_MAP = {
    "华润三九": "000999",
    "金花股份": "600080",
}


def _is_simple_query(ir: QueryIR) -> bool:
    """判断是否为简单查询（可规则编译）。"""
    if len(ir.resolved_metrics) == 0:
        return False
    tables = set(m["table"] for m in ir.resolved_metrics)
    if len(tables) > 1:
        return False
    if ir.ranking or ir.aggregation:
        return False
    return True


def _compile_simple(ir: QueryIR) -> str:
    """规则编译简单查询。"""
    table = ir.resolved_metrics[0]["table"]
    fields = list(dict.fromkeys(m["field"] for m in ir.resolved_metrics))

    select_parts = ["report_period"] + fields
    if len(ir.company) > 1:
        select_parts = ["stock_abbr"] + select_parts

    where_parts = []
    if ir.company:
        if len(ir.company) == 1:
            where_parts.append(f"stock_abbr='{ir.company[0]}'")
        else:
            names = ",".join(f"'{c}'" for c in ir.company)
            where_parts.append(f"stock_abbr IN ({names})")

    if ir.periods:
        if len(ir.periods) == 1:
            where_parts.append(f"report_period='{ir.periods[0]}'")
        else:
            periods = ",".join(f"'{p}'" for p in ir.periods)
            where_parts.append(f"report_period IN ({periods})")

    sql = f"SELECT {', '.join(select_parts)} FROM {table}"
    if where_parts:
        sql += " WHERE " + " AND ".join(where_parts)
    sql += " ORDER BY report_period"

    return sql


def compile_sql(ir: QueryIR, llm_client=None) -> str:
    """
    编译 SQL。
    简单查询: 规则编译。
    复杂查询: LLM + DDL + few-shot。
    """
    if _is_simple_query(ir):
        return _compile_simple(ir)

    # 复杂查询：调 LLM
    if llm_client is None:
        return _compile_simple(ir) if ir.resolved_metrics else ""

    tables = select_tables(ir)
    ddl = get_enriched_ddl(tables)

    tags = []
    if ir.comparison_type:
        tags.append(ir.comparison_type)
    if ir.resolved_metrics:
        tags.append(ir.resolved_metrics[0]["table"].split("_")[0])

    shots = select_few_shots(ir.raw_question, ir_tags=tags)
    shots_text = format_few_shots(shots)

    prompt = f"""你是SQL专家。根据以下信息生成MySQL查询。

数据库表结构：
{ddl}

参考示例：
{shots_text}

用户问题: "{ir.raw_question}"
已解析信息:
- 公司: {ir.company}
- 指标: {[m['field'] for m in ir.resolved_metrics]}
- 期间: {ir.periods}
- 比较类型: {ir.comparison_type}
- 排名: {ir.ranking} {ir.ranking_n if ir.ranking else ''}

注意事项：
1. stock_abbr 用中文（"华润三九"或"金花股份"）
2. report_period 格式为 "2024FY"/"2025Q3"/"2025HY"/"2025Q1"
3. 大部分金额字段单位为万元，net_cash_flow 单位为元
4. 只生成 SELECT 语句，不要 INSERT/UPDATE/DELETE

请只返回SQL语句，不要额外解释。"""

    sql = llm_client.chat(prompt, system="你是SQL专家。只返回SQL语句，不要markdown格式。")
    sql = _clean_sql(sql)
    return sql


def _clean_sql(sql: str) -> str:
    """清理LLM输出的SQL。"""
    sql = sql.strip()
    if sql.startswith("```"):
        sql = sql.split("\n", 1)[-1]
    if sql.endswith("```"):
        sql = sql.rsplit("```", 1)[0]
    sql = sql.strip().rstrip(";")
    sql = re.sub(r"^(sql|SQL)\s*\n?", "", sql)
    return sql.strip()
