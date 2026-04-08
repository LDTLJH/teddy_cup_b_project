"""
分析结论生成器：基于查询结果生成自然语言分析。
"""

from __future__ import annotations

from typing import Optional


def generate_analysis(
    data: list[dict],
    question: str,
    metric_field: str = "",
    llm_client=None,
) -> str:
    """
    基于数据生成分析结论。
    简单场景用规则，复杂场景用LLM。
    """
    if not data:
        return "未查询到相关数据。"

    if len(data) == 1:
        return _single_value_analysis(data[0], metric_field)

    if _is_trend_data(data):
        analysis = _trend_analysis(data, metric_field)
        if llm_client:
            analysis = _enrich_with_llm(analysis, data, question, llm_client)
        return analysis

    if _is_compare_data(data):
        return _compare_analysis(data, metric_field)

    return _generic_analysis(data, metric_field)


def _single_value_analysis(row: dict, metric_field: str) -> str:
    """单值分析。"""
    val = row.get(metric_field)
    company = row.get("stock_abbr", "")
    period = row.get("report_period", "")
    if val is not None:
        return f"{company}{period}的{metric_field}为{val:,.2f}。"
    return f"查询到{len(row)}个字段的数据。"


def _is_trend_data(data: list[dict]) -> bool:
    return len(data) > 1 and "report_period" in data[0]


def _is_compare_data(data: list[dict]) -> bool:
    return len(data) > 1 and "stock_abbr" in data[0]


def _trend_analysis(data: list[dict], metric_field: str) -> str:
    """趋势分析。"""
    values = [(d.get("report_period", ""), float(d.get(metric_field, 0) or 0)) for d in data]
    values.sort(key=lambda x: x[0])

    if len(values) < 2:
        return ""

    first_v = values[0][1]
    last_v = values[-1][1]

    if first_v == 0:
        change_pct = 0
    else:
        change_pct = (last_v - first_v) / abs(first_v) * 100

    if change_pct > 5:
        trend = "呈上升趋势"
    elif change_pct < -5:
        trend = "呈下降趋势"
    else:
        trend = "基本持平"

    period_range = f"{values[0][0]}至{values[-1][0]}"
    parts = [f"在{period_range}期间，该指标{trend}。"]

    # 找最大值和最小值
    max_v = max(values, key=lambda x: x[1])
    min_v = min(values, key=lambda x: x[1])
    parts.append(f"最高值出现在{max_v[0]}（{max_v[1]:,.2f}），最低值出现在{min_v[0]}（{min_v[1]:,.2f}）。")

    if abs(change_pct) > 1:
        parts.append(f"整体变化幅度为{change_pct:+.1f}%。")

    return "".join(parts)


def _compare_analysis(data: list[dict], metric_field: str) -> str:
    """对比分析。"""
    items = [(d.get("stock_abbr", ""), float(d.get(metric_field, 0) or 0)) for d in data]
    items.sort(key=lambda x: x[1], reverse=True)

    parts = []
    for name, val in items:
        parts.append(f"{name}: {val:,.2f}")

    if len(items) >= 2:
        diff = items[0][1] - items[-1][1]
        return f"对比结果: {'; '.join(parts)}。{items[0][0]}高于{items[-1][0]}，差额为{diff:,.2f}。"

    return f"对比结果: {'; '.join(parts)}。"


def _generic_analysis(data: list[dict], metric_field: str) -> str:
    """通用分析。"""
    return f"共查询到{len(data)}条数据记录。"


def _enrich_with_llm(base_analysis: str, data: list[dict], question: str, llm_client) -> str:
    """用LLM丰富分析结论。"""
    import json
    data_str = json.dumps(data[:10], ensure_ascii=False, default=str)
    prompt = f"""基于以下查询结果，为用户问题生成专业的财务分析结论。

用户问题: {question}
查询数据: {data_str}
基础分析: {base_analysis}

请生成2-3句专业的分析结论，包含趋势判断和可能的原因分析。简洁明了。"""

    result = llm_client.chat(prompt)
    return result if result else base_analysis
