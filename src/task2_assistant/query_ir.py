"""
Semantic Query IR 生成器：将用户问题编译为结构化 JSON 中间表示。

先用 metric_ontology 和 period_compiler 做确定性解析，
再由 LLM (qwen-plus + JSON Mode) 补充其余字段。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from typing import Optional

from src.task2_assistant.metric_ontology import resolve_metric, MetricDef
from src.task2_assistant.period_compiler import compile_period


@dataclass
class QueryIR:
    company: list[str] = field(default_factory=list)
    metric_ids: list[str] = field(default_factory=list)
    period_scope: str = ""
    periods: list[str] = field(default_factory=list)
    comparison_type: Optional[str] = None   # "trend" / "compare" / "rank" / None
    aggregation: Optional[str] = None       # "sum" / "avg" / "max" / "min" / None
    ranking: Optional[str] = None           # "top_n" / "bottom_n" / None
    ranking_n: int = 0
    need_chart: bool = False
    chart_type_hint: Optional[str] = None   # "line" / "bar" / "pie" / None
    need_clarification: bool = False
    clarification_target: Optional[str] = None
    resolved_metrics: list[dict] = field(default_factory=list)
    raw_question: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


_COMPANY_ALIASES = {
    "华润三九": ("000999", "华润三九"),
    "华润": ("000999", "华润三九"),
    "三九": ("000999", "华润三九"),
    "000999": ("000999", "华润三九"),
    "金花股份": ("600080", "金花股份"),
    "金花": ("600080", "金花股份"),
    "600080": ("600080", "金花股份"),
}


def _extract_companies(question: str) -> list[str]:
    """从问题中提取公司名。"""
    found = []
    for alias, (code, name) in _COMPANY_ALIASES.items():
        if alias in question and name not in found:
            found.append(name)
    return found


def _extract_period_expr(question: str) -> str:
    """从问题中提取时间表达。"""
    patterns = [
        r"\d{4}年第?[一二三四五六七八九十\d]+季度",
        r"\d{4}年半年度?",
        r"\d{4}年年度?",
        r"\d{4}年",
        r"近[一二三四五六七八九十\d]+年",
        r"近几年",
        r"截至.{2,10}",
        r"每年|各年|历年",
    ]
    for pat in patterns:
        m = re.search(pat, question)
        if m:
            return m.group(0)
    return ""


def _extract_metrics(question: str) -> list[str]:
    """从问题中提取指标关键词。"""
    # 常见指标关键词
    keywords = [
        "营业总收入", "营业收入", "销售额", "营收",
        "净利润", "利润", "净利",
        "毛利率", "净利率", "净资产收益率", "ROE",
        "总资产", "总负债", "资产负债率",
        "现金流", "经营现金流", "净现金流",
        "每股收益", "每股净资产", "EPS",
        "应收账款", "存货", "在建工程",
        "销售费用", "管理费用", "研发费用", "财务费用",
        "利润总额", "营业利润", "营业成本",
        "扣非净利润", "同比", "环比",
        "短期借款", "合同负债", "应付账款",
        "其他收益", "资产减值", "信用减值",
        "货币资金", "股东权益", "未分配利润",
        "主营业务收入",
    ]
    found = []
    for kw in keywords:
        if kw in question and kw not in found:
            found.append(kw)
    return found


def _detect_comparison(question: str) -> Optional[str]:
    """检测比较类型。"""
    if any(kw in question for kw in ["趋势", "变化", "走势", "近几年", "近三年", "近五年", "历年"]):
        return "trend"
    if any(kw in question for kw in ["对比", "比较", "vs", "相比"]):
        return "compare"
    if any(kw in question for kw in ["排名", "排序", "TOP", "top", "Top", "前几", "前十"]):
        return "rank"
    if "同比" in question or "环比" in question:
        return "compare"
    return None


def _detect_chart_need(question: str, comparison_type: Optional[str]) -> tuple[bool, Optional[str]]:
    """检测是否需要图表及图表类型。"""
    if any(kw in question for kw in ["图", "图表", "可视化", "画", "展示"]):
        need = True
    elif comparison_type in ("trend", "compare"):
        need = True
    else:
        need = False

    if comparison_type == "trend":
        return need, "line"
    elif comparison_type == "compare":
        return need, "bar"
    elif "占比" in question or "比重" in question or "构成" in question:
        return need, "pie"
    return need, "bar" if need else None


def build_ir(question: str, llm_client=None, prev_ir: QueryIR = None) -> QueryIR:
    """
    从用户问题构建 Semantic Query IR。
    优先用规则解析，复杂问题用 LLM 补充。
    prev_ir: 上一轮的 IR，用于多轮对话的槽位继承。
    """
    ir = QueryIR(raw_question=question)

    # 1. 提取公司
    ir.company = _extract_companies(question)

    # 2. 提取指标
    metric_texts = _extract_metrics(question)
    ir.metric_ids = metric_texts

    # 解析为标准定义
    for mt in metric_texts:
        m = resolve_metric(mt)
        if m:
            ir.resolved_metrics.append({
                "canonical_name": m.canonical_name,
                "table": m.table,
                "field": m.field_name,
                "unit": m.unit,
            })

    # 3. 提取期间
    period_expr = _extract_period_expr(question)
    ir.period_scope = period_expr
    if period_expr:
        ir.periods = compile_period(period_expr)

    # 4. 检测比较类型
    ir.comparison_type = _detect_comparison(question)

    # 5. 检测排名
    m = re.search(r"(?:top|TOP|Top|前)\s*(\d+)", question)
    if m:
        ir.ranking = "top_n"
        ir.ranking_n = int(m.group(1))

    # 6. 检测图表需求
    ir.need_chart, ir.chart_type_hint = _detect_chart_need(question, ir.comparison_type)

    # 7. 多轮对话继承
    if prev_ir:
        if not ir.company and prev_ir.company:
            ir.company = prev_ir.company
        if not ir.metric_ids and prev_ir.metric_ids:
            ir.metric_ids = prev_ir.metric_ids
            ir.resolved_metrics = prev_ir.resolved_metrics
        if not ir.periods and ir.period_scope and not prev_ir.periods:
            pass
        elif not ir.periods and prev_ir.periods:
            ir.periods = prev_ir.periods

    # 8. 判断是否需要澄清
    if not ir.company:
        ir.need_clarification = True
        ir.clarification_target = "company"
    elif not ir.metric_ids:
        ir.need_clarification = True
        ir.clarification_target = "metric"

    # 8. 复杂问题用 LLM 补充（如有 client）
    if llm_client and (not ir.resolved_metrics or not ir.periods):
        _enrich_with_llm(ir, question, llm_client)

    return ir


def _enrich_with_llm(ir: QueryIR, question: str, llm_client):
    """用 LLM 补充规则未解析到的信息。"""
    prompt = f"""分析以下财务问题，提取结构化信息。

问题: "{question}"

已知公司: {ir.company}
已知指标: {ir.metric_ids}
已知期间: {ir.period_scope}

请补充以下JSON字段（如果问题中包含但尚未提取到的信息）：
{{
  "additional_companies": [],
  "additional_metrics": [],
  "period_scope": "",
  "comparison_type": null,
  "aggregation": null,
  "ranking": null,
  "ranking_n": 0
}}

只返回需要补充的信息，已提取的不要重复。"""

    result = llm_client.chat_json(prompt)
    if result:
        if result.get("additional_companies"):
            for c in result["additional_companies"]:
                if c not in ir.company:
                    ir.company.append(c)
        if result.get("period_scope") and not ir.periods:
            ir.period_scope = result["period_scope"]
            ir.periods = compile_period(result["period_scope"])
        if result.get("comparison_type") and not ir.comparison_type:
            ir.comparison_type = result["comparison_type"]
