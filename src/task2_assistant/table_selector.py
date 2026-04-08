"""
领域缩小：根据 QueryIR 中的指标确定相关表。
"""

from __future__ import annotations

from src.task2_assistant.query_ir import QueryIR


_TABLE_DISPLAY_NAMES = {
    "core_performance_indicators_sheet": "核心业绩指标表",
    "balance_sheet": "资产负债表",
    "income_sheet": "利润表",
    "cash_flow_sheet": "现金流量表",
}


def select_tables(ir: QueryIR) -> list[str]:
    """根据 IR 中已解析的指标确定需要查询的表。"""
    tables = set()
    for m in ir.resolved_metrics:
        tables.add(m["table"])

    if not tables:
        tables = set(_TABLE_DISPLAY_NAMES.keys())

    return sorted(tables)
