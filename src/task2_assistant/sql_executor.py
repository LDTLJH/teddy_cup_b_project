"""
SQL 执行器：执行 SQL、校验结果、错误回灌 3 轮修复。
"""

from __future__ import annotations

import sqlparse
from typing import Optional

from src.utils.db import execute_query
from src.task2_assistant.query_ir import QueryIR
from config import SQL_MAX_FIX_ROUNDS


def validate_sql(sql: str) -> tuple[bool, str]:
    """校验SQL安全性和基本合法性。"""
    if not sql:
        return False, "空SQL"

    upper = sql.upper().strip()
    for danger in ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE"]:
        if upper.startswith(danger):
            return False, f"不允许的操作: {danger}"

    if not upper.startswith("SELECT"):
        return False, "必须是 SELECT 语句"

    try:
        parsed = sqlparse.parse(sql)
        if not parsed:
            return False, "SQL解析失败"
    except Exception as e:
        return False, f"SQL解析异常: {e}"

    return True, "OK"


def execute_sql(sql: str) -> tuple[bool, list[dict] | str]:
    """执行SQL并返回结果。成功返回 (True, rows), 失败返回 (False, error_msg)。"""
    valid, msg = validate_sql(sql)
    if not valid:
        return False, msg

    try:
        rows = execute_query(sql)
        return True, rows
    except Exception as e:
        return False, str(e)


def execute_with_retry(
    sql: str,
    ir: QueryIR,
    llm_client=None,
    max_rounds: int = SQL_MAX_FIX_ROUNDS,
) -> tuple[bool, list[dict] | str, str]:
    """
    执行SQL，失败时回灌错误信息让LLM修复。
    返回: (success, result_or_error, final_sql)
    """
    current_sql = sql
    for attempt in range(max_rounds):
        success, result = execute_sql(current_sql)
        if success:
            # 检查结果是否为空
            if not result:
                if llm_client and attempt < max_rounds - 1:
                    current_sql = _fix_empty_result(current_sql, ir, llm_client)
                    continue
                return True, result, current_sql
            return True, result, current_sql

        if llm_client and attempt < max_rounds - 1:
            current_sql = _fix_sql_error(current_sql, str(result), ir, llm_client)
        else:
            return False, result, current_sql

    return False, "达到最大修复轮数", current_sql


def _fix_sql_error(sql: str, error: str, ir: QueryIR, llm_client) -> str:
    """回灌错误让LLM修复SQL。"""
    # 提供数据库中实际存在的 period 和 company 列表
    prompt = f"""SQL执行失败，请修复。

原SQL: {sql}
错误: {error}

数据库信息:
- stock_abbr 值: "华润三九", "金花股份"
- stock_code 值: "000999", "600080"
- report_period 值: "2022FY","2023Q1","2023HY","2023Q3","2023FY","2024Q1","2024HY","2024Q3","2024FY","2025Q1","2025HY","2025Q3"
- 表名: core_performance_indicators_sheet, balance_sheet, income_sheet, cash_flow_sheet

请修复SQL，只返回SQL语句。"""

    fixed = llm_client.chat(prompt, system="你是SQL修复专家。只返回修复后的SQL，不要解释。")
    fixed = fixed.strip()
    if fixed.startswith("```"):
        fixed = fixed.split("\n", 1)[-1]
    if fixed.endswith("```"):
        fixed = fixed.rsplit("```", 1)[0]
    return fixed.strip().rstrip(";")


def _fix_empty_result(sql: str, ir: QueryIR, llm_client) -> str:
    """查询结果为空时尝试放宽条件。"""
    prompt = f"""SQL查询返回空结果，请调整WHERE条件。

原SQL: {sql}
用户问题: {ir.raw_question}

可能的原因:
1. report_period 拼写不对 (正确格式: "2024FY", "2025Q3" 等)
2. stock_abbr 名称不对 (正确值: "华润三九", "金花股份")
3. 数据库中可能没有该期间的数据

请调整SQL，只返回SQL语句。"""

    fixed = llm_client.chat(prompt, system="你是SQL修复专家。只返回修复后的SQL，不要解释。")
    fixed = fixed.strip()
    if fixed.startswith("```"):
        fixed = fixed.split("\n", 1)[-1]
    if fixed.endswith("```"):
        fixed = fixed.rsplit("```", 1)[0]
    return fixed.strip().rstrip(";")
