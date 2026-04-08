"""
期间编译器：将自然语言时间表达编译为标准 report_period 列表。

规则引擎实现，不依赖 LLM。
"""

from __future__ import annotations

import re
from typing import Optional

from config import CURRENT_MAX_PERIOD

# 数据库中所有可能的 report_period 按时间顺序
_ALL_PERIODS = []
for y in range(2022, 2026):
    for suffix in ["Q1", "HY", "Q3", "FY"]:
        _ALL_PERIODS.append(f"{y}{suffix}")

_PERIOD_ORDER = {p: i for i, p in enumerate(_ALL_PERIODS)}

_SUFFIX_MAP = {
    "一季度": "Q1", "Q1": "Q1", "1季度": "Q1", "第一季度": "Q1", "一季报": "Q1",
    "半年度": "HY", "半年": "HY", "中期": "HY", "半年报": "HY",
    "三季度": "Q3", "Q3": "Q3", "3季度": "Q3", "第三季度": "Q3", "三季报": "Q3",
    "年度": "FY", "全年": "FY", "年报": "FY", "年": "FY",
}

_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _parse_cn_num(s: str) -> int:
    if s in _CN_NUM:
        return _CN_NUM[s]
    try:
        return int(s)
    except ValueError:
        return 3


def _current_year() -> int:
    return int(CURRENT_MAX_PERIOD[:4])


def _current_suffix() -> str:
    return CURRENT_MAX_PERIOD[4:]


def compile_period(expr: str, current_max: str = "") -> list[str]:
    """
    将自然语言时间表达编译为标准 report_period 列表。

    Examples:
        "2025年第三季度" → ["2025Q3"]
        "近三年" → ["2023FY", "2024FY", "2025FY"] (或到最新可用)
        "近几年" → 最近3-4年
        "2024年" → ["2024FY"]
        "2023年半年度" → ["2023HY"]
    """
    if not current_max:
        current_max = CURRENT_MAX_PERIOD
    max_year = int(current_max[:4])
    max_suffix = current_max[4:]

    expr = expr.strip()

    # "2025年第三季度"
    m = re.match(r"(\d{4})年?第?([一二三四五六七八九十\d]+季度|半年度?|年度?|全年|半年报|年报|一季度|三季度|一季报|三季报)", expr)
    if m:
        year = int(m.group(1))
        suffix_raw = m.group(2)
        for key, val in _SUFFIX_MAP.items():
            if key in suffix_raw:
                return [f"{year}{val}"]
        return [f"{year}FY"]

    # "2024年"
    m = re.match(r"^(\d{4})年?$", expr)
    if m:
        return [f"{int(m.group(1))}FY"]

    # "近N年"
    m = re.search(r"近([一二三四五六七八九十\d]+)年", expr)
    if m:
        n = _parse_cn_num(m.group(1))
        periods = []
        for y in range(max_year - n + 1, max_year + 1):
            fy = f"{y}FY"
            if _PERIOD_ORDER.get(fy, 999) <= _PERIOD_ORDER.get(current_max, 999):
                periods.append(fy)
            elif f"{y}{max_suffix}" in _PERIOD_ORDER:
                periods.append(f"{y}{max_suffix}")
        return periods if periods else [f"{max_year}FY"]

    # "近几年"
    if "近几年" in expr:
        n = 4
        periods = []
        for y in range(max_year - n + 1, max_year + 1):
            fy = f"{y}FY"
            if _PERIOD_ORDER.get(fy, 999) <= _PERIOD_ORDER.get(current_max, 999):
                periods.append(fy)
            elif f"{y}{max_suffix}" in _PERIOD_ORDER:
                periods.append(f"{y}{max_suffix}")
        return periods if periods else [f"{max_year}FY"]

    # "截至三季报" / "截至2025年三季度"
    if "截至" in expr:
        m2 = re.search(r"(\d{4})年?", expr)
        year = int(m2.group(1)) if m2 else max_year
        for key, val in _SUFFIX_MAP.items():
            if key in expr:
                target = f"{year}{val}"
                return [p for p in _ALL_PERIODS
                        if p.startswith(str(year)) and _PERIOD_ORDER.get(p, 999) <= _PERIOD_ORDER.get(target, 999)]
        return [f"{year}{max_suffix}"]

    # "每年" / "各年" → 全部FY
    if any(kw in expr for kw in ["每年", "各年", "历年", "所有年份"]):
        return [p for p in _ALL_PERIODS if p.endswith("FY") and _PERIOD_ORDER.get(p, 999) <= _PERIOD_ORDER.get(current_max, 999)]

    # 单独的季度/年份关键词
    for key, val in _SUFFIX_MAP.items():
        if key in expr:
            m2 = re.search(r"(\d{4})", expr)
            year = int(m2.group(1)) if m2 else max_year
            return [f"{year}{val}"]

    # 默认返回最新期间
    return [current_max]


def get_available_periods() -> list[str]:
    """返回数据库中可能存在的所有 report_period。"""
    return _ALL_PERIODS.copy()
