"""
指标本体：维护业务别名→标准字段映射，以及派生指标公式。

用户说"销售额"，系统确定性地知道是 income_sheet.total_operating_revenue。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

from config import PROJECT_ROOT


@dataclass
class MetricDef:
    canonical_name: str         # 标准名称
    table: str                  # 目标表名
    field_name: str             # 目标字段名
    aliases: list[str]          # 别名列表
    unit: str = "万元"          # 单位
    derived_from: Optional[str] = None  # 派生公式（如有）
    is_ratio: bool = False      # 是否为比率型指标


_METRIC_REGISTRY: list[MetricDef] = [
    # ========= 核心业绩指标表 =========
    MetricDef("每股收益", "core_performance_indicators_sheet", "eps",
              ["EPS", "每股收益", "每股盈利", "每股利润"], unit="元"),
    MetricDef("营业总收入", "core_performance_indicators_sheet", "total_operating_revenue",
              ["营业总收入", "营业收入", "销售额", "主营业务收入", "收入", "营收"]),
    MetricDef("营业总收入同比", "core_performance_indicators_sheet", "operating_revenue_yoy_growth",
              ["营业总收入同比增长", "营收同比", "收入同比", "销售额同比", "销售额年同比", "营业收入同比增长"],
              unit="%", is_ratio=True),
    MetricDef("营业总收入环比", "core_performance_indicators_sheet", "operating_revenue_qoq_growth",
              ["营收环比", "收入环比", "营业收入环比增长"],
              unit="%", is_ratio=True),
    MetricDef("净利润(业绩指标)", "core_performance_indicators_sheet", "net_profit_10k_yuan",
              ["净利润", "净利", "利润"]),
    MetricDef("净利润同比", "core_performance_indicators_sheet", "net_profit_yoy_growth",
              ["净利润同比增长", "利润同比", "净利同比"],
              unit="%", is_ratio=True),
    MetricDef("净利润环比", "core_performance_indicators_sheet", "net_profit_qoq_growth",
              ["净利润环比增长", "利润环比"],
              unit="%", is_ratio=True),
    MetricDef("每股净资产", "core_performance_indicators_sheet", "net_asset_per_share",
              ["每股净资产", "每股账面价值"], unit="元"),
    MetricDef("ROE", "core_performance_indicators_sheet", "roe",
              ["净资产收益率", "ROE", "roe", "权益回报率"],
              unit="%", is_ratio=True),
    MetricDef("每股经营现金流", "core_performance_indicators_sheet", "operating_cf_per_share",
              ["每股经营现金流", "每股经营现金流量"], unit="元"),
    MetricDef("扣非净利润", "core_performance_indicators_sheet", "net_profit_excl_non_recurring",
              ["扣非净利润", "扣除非经常性损益净利润", "扣非后净利润"]),
    MetricDef("扣非净利润同比", "core_performance_indicators_sheet", "net_profit_excl_non_recurring_yoy",
              ["扣非净利润同比增长", "扣非同比"],
              unit="%", is_ratio=True),
    MetricDef("毛利率", "core_performance_indicators_sheet", "gross_profit_margin",
              ["销售毛利率", "毛利率", "毛利"],
              unit="%", is_ratio=True),
    MetricDef("净利率", "core_performance_indicators_sheet", "net_profit_margin",
              ["销售净利率", "净利率"],
              unit="%", is_ratio=True),

    # ========= 资产负债表 =========
    MetricDef("货币资金", "balance_sheet", "asset_cash_and_cash_equivalents",
              ["货币资金", "现金", "银行存款"]),
    MetricDef("应收账款", "balance_sheet", "asset_accounts_receivable",
              ["应收账款", "应收"]),
    MetricDef("存货", "balance_sheet", "asset_inventory",
              ["存货", "库存"]),
    MetricDef("交易性金融资产", "balance_sheet", "asset_trading_financial_assets",
              ["交易性金融资产", "金融资产"]),
    MetricDef("在建工程", "balance_sheet", "asset_construction_in_progress",
              ["在建工程"]),
    MetricDef("总资产", "balance_sheet", "asset_total_assets",
              ["总资产", "资产总计", "资产总额"]),
    MetricDef("总资产同比", "balance_sheet", "asset_total_assets_yoy_growth",
              ["总资产同比", "资产同比增长"],
              unit="%", is_ratio=True),
    MetricDef("应付账款", "balance_sheet", "liability_accounts_payable",
              ["应付账款", "应付"]),
    MetricDef("预收账款", "balance_sheet", "liability_advance_from_customers",
              ["预收账款", "预收款项"]),
    MetricDef("总负债", "balance_sheet", "liability_total_liabilities",
              ["总负债", "负债合计", "负债总额"]),
    MetricDef("总负债同比", "balance_sheet", "liability_total_liabilities_yoy_growth",
              ["总负债同比", "负债同比增长"],
              unit="%", is_ratio=True),
    MetricDef("合同负债", "balance_sheet", "liability_contract_liabilities",
              ["合同负债"]),
    MetricDef("短期借款", "balance_sheet", "liability_short_term_loans",
              ["短期借款"]),
    MetricDef("资产负债率", "balance_sheet", "asset_liability_ratio",
              ["资产负债率", "负债率", "杠杆率"],
              unit="%", is_ratio=True),
    MetricDef("未分配利润", "balance_sheet", "equity_unappropriated_profit",
              ["未分配利润"]),
    MetricDef("股东权益", "balance_sheet", "equity_total_equity",
              ["股东权益合计", "所有者权益合计", "净资产", "股东权益"]),

    # ========= 利润表 =========
    MetricDef("净利润(利润表)", "income_sheet", "net_profit",
              []),  # 避免和业绩指标表冲突，通过上下文选择
    MetricDef("营业总收入(利润表)", "income_sheet", "total_operating_revenue",
              []),
    MetricDef("营业支出", "income_sheet", "operating_expense_cost_of_sales",
              ["营业成本", "营业支出", "成本"]),
    MetricDef("销售费用", "income_sheet", "operating_expense_selling_expenses",
              ["销售费用", "营销费用"]),
    MetricDef("管理费用", "income_sheet", "operating_expense_administrative_expenses",
              ["管理费用", "行政费用"]),
    MetricDef("财务费用", "income_sheet", "operating_expense_financial_expenses",
              ["财务费用", "利息费用"]),
    MetricDef("研发费用", "income_sheet", "operating_expense_rnd_expenses",
              ["研发费用", "研发支出", "R&D"]),
    MetricDef("税金及附加", "income_sheet", "operating_expense_taxes_and_surcharges",
              ["税金及附加", "税费"]),
    MetricDef("营业总支出", "income_sheet", "total_operating_expenses",
              ["营业总支出", "总成本", "营业总成本"]),
    MetricDef("营业利润", "income_sheet", "operating_profit",
              ["营业利润"]),
    MetricDef("利润总额", "income_sheet", "total_profit",
              ["利润总额", "税前利润"]),
    MetricDef("其他收益", "income_sheet", "other_income",
              ["其他收益"]),
    MetricDef("资产减值损失", "income_sheet", "asset_impairment_loss",
              ["资产减值损失", "资产减值"]),
    MetricDef("信用减值损失", "income_sheet", "credit_impairment_loss",
              ["信用减值损失", "信用减值"]),

    # ========= 现金流量表 =========
    MetricDef("净现金流", "cash_flow_sheet", "net_cash_flow",
              ["净现金流", "现金净增加额", "现金及现金等价物净增加额"], unit="元"),
    MetricDef("净现金流同比", "cash_flow_sheet", "net_cash_flow_yoy_growth",
              ["净现金流同比增长"],
              unit="%", is_ratio=True),
    MetricDef("经营现金流净额", "cash_flow_sheet", "operating_cf_net_amount",
              ["经营性现金流净额", "经营活动现金流", "经营现金流"]),
    MetricDef("销售商品收到现金", "cash_flow_sheet", "operating_cf_cash_from_sales",
              ["销售商品收到的现金", "销售回款"]),
    MetricDef("投资现金流净额", "cash_flow_sheet", "investing_cf_net_amount",
              ["投资性现金流净额", "投资活动现金流", "投资现金流"]),
    MetricDef("投资支付现金", "cash_flow_sheet", "investing_cf_cash_for_investments",
              ["投资支付的现金"]),
    MetricDef("收回投资现金", "cash_flow_sheet", "investing_cf_cash_from_investment_recovery",
              ["收回投资收到的现金"]),
    MetricDef("取得借款现金", "cash_flow_sheet", "financing_cf_cash_from_borrowing",
              ["取得借款收到的现金", "借款"]),
    MetricDef("偿还债务现金", "cash_flow_sheet", "financing_cf_cash_for_debt_repayment",
              ["偿还债务支付的现金", "还款"]),
    MetricDef("筹资现金流净额", "cash_flow_sheet", "financing_cf_net_amount",
              ["融资性现金流净额", "筹资活动现金流", "筹资现金流"]),
]

# 构建别名索引
_ALIAS_INDEX: dict[str, MetricDef] = {}
for _m in _METRIC_REGISTRY:
    _ALIAS_INDEX[_m.canonical_name] = _m
    for _a in _m.aliases:
        _ALIAS_INDEX[_a] = _m
        _ALIAS_INDEX[_a.lower()] = _m


def resolve_metric(text: str) -> Optional[MetricDef]:
    """将用户提到的指标名称解析为标准定义。"""
    text = text.strip()
    if text in _ALIAS_INDEX:
        return _ALIAS_INDEX[text]
    if text.lower() in _ALIAS_INDEX:
        return _ALIAS_INDEX[text.lower()]
    # 部分匹配
    for alias, metric in _ALIAS_INDEX.items():
        if alias in text or text in alias:
            return metric
    return None


def resolve_metrics(texts: list[str]) -> list[MetricDef]:
    """批量解析指标。"""
    results = []
    for t in texts:
        m = resolve_metric(t)
        if m:
            results.append(m)
    return results


def get_all_metric_names() -> list[str]:
    """获取所有可识别的指标名称。"""
    return list(_ALIAS_INDEX.keys())
