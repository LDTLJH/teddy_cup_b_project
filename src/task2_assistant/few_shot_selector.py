"""
动态 few-shot 选择器：根据问题相似度选择最匹配的示例。
"""

from __future__ import annotations

import json
from typing import Optional
from pathlib import Path

from config import FEW_SHOT_DIR


_BUILTIN_FEW_SHOTS = [
    {
        "question": "金花股份2025年第三季度利润总额是多少？",
        "ir": {"company": ["金花股份"], "metrics": ["利润总额"], "periods": ["2025Q3"]},
        "sql": "SELECT total_profit FROM income_sheet WHERE stock_abbr='金花股份' AND report_period='2025Q3'",
        "tags": ["single_value", "income"],
    },
    {
        "question": "华润三九近几年的营业总收入变化趋势",
        "ir": {"company": ["华润三九"], "metrics": ["营业总收入"], "periods": ["2022FY", "2023FY", "2024FY"]},
        "sql": "SELECT report_period, total_operating_revenue FROM income_sheet WHERE stock_abbr='华润三九' AND report_period IN ('2022FY','2023FY','2024FY') ORDER BY report_period",
        "tags": ["trend", "income"],
    },
    {
        "question": "华润三九和金花股份2024年的净利润对比",
        "ir": {"company": ["华润三九", "金花股份"], "metrics": ["净利润"], "periods": ["2024FY"]},
        "sql": "SELECT stock_abbr, net_profit FROM income_sheet WHERE stock_abbr IN ('华润三九','金花股份') AND report_period='2024FY'",
        "tags": ["compare", "income"],
    },
    {
        "question": "金花股份2024年的资产负债率是多少？",
        "ir": {"company": ["金花股份"], "metrics": ["资产负债率"], "periods": ["2024FY"]},
        "sql": "SELECT asset_liability_ratio FROM balance_sheet WHERE stock_abbr='金花股份' AND report_period='2024FY'",
        "tags": ["single_value", "balance"],
    },
    {
        "question": "华润三九近三年经营活动现金流净额",
        "ir": {"company": ["华润三九"], "metrics": ["经营现金流净额"], "periods": ["2022FY", "2023FY", "2024FY"]},
        "sql": "SELECT report_period, operating_cf_net_amount FROM cash_flow_sheet WHERE stock_abbr='华润三九' AND report_period IN ('2022FY','2023FY','2024FY') ORDER BY report_period",
        "tags": ["trend", "cash_flow"],
    },
    {
        "question": "两家公司2024年的每股收益对比",
        "ir": {"company": ["华润三九", "金花股份"], "metrics": ["每股收益"], "periods": ["2024FY"]},
        "sql": "SELECT stock_abbr, eps FROM core_performance_indicators_sheet WHERE report_period='2024FY' ORDER BY eps DESC",
        "tags": ["compare", "indicators"],
    },
    {
        "question": "华润三九2023年至2025年三季度的销售费用变化",
        "ir": {"company": ["华润三九"], "metrics": ["销售费用"], "periods": ["2023FY", "2024FY", "2025Q3"]},
        "sql": "SELECT report_period, operating_expense_selling_expenses FROM income_sheet WHERE stock_abbr='华润三九' AND report_period IN ('2023FY','2024FY','2025Q3') ORDER BY report_period",
        "tags": ["trend", "income"],
    },
]


def select_few_shots(
    question: str,
    ir_tags: Optional[list[str]] = None,
    max_shots: int = 3,
) -> list[dict]:
    """
    根据问题选择最相关的 few-shot 示例。
    简单的关键词匹配策略，可扩展为向量相似度。
    """
    scored: list[tuple[float, dict]] = []

    for fs in _BUILTIN_FEW_SHOTS:
        score = 0.0
        # 关键词重叠
        q_chars = set(question)
        fs_chars = set(fs["question"])
        overlap = len(q_chars & fs_chars) / max(len(q_chars | fs_chars), 1)
        score += overlap * 5.0

        # tag 匹配
        if ir_tags:
            for tag in ir_tags:
                if tag in fs.get("tags", []):
                    score += 2.0

        scored.append((score, fs))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [fs for _, fs in scored[:max_shots]]


def format_few_shots(shots: list[dict]) -> str:
    """将 few-shot 格式化为 prompt 文本。"""
    parts = []
    for i, fs in enumerate(shots):
        parts.append(f"示例{i+1}:")
        parts.append(f"  问题: {fs['question']}")
        parts.append(f"  SQL: {fs['sql']}")
        parts.append("")
    return "\n".join(parts)
