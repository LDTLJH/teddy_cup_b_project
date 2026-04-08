"""
模板库：按 交易所 x 报告类型 x 表类型 定义解析规则。

对这两家公司的固定格式财报，通过模板规则直接映射行名→目标字段，
无需 LLM 猜测。LLM 仅在规则映射失败时兜底。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class TableTemplate:
    exchange: str
    report_type: str            # "quarterly" / "annual_full" / "annual_summary" / "semi_annual_full" / "semi_annual_summary"
    table_type: str             # "balance_sheet" / "income_statement" / "cash_flow" / "key_indicators"
    target_table: str           # 目标数据库表名
    anchor_keywords: list[str]
    unit_declaration: str       # 单位声明匹配模式
    unit: str                   # 源数据单位 "元" / "万元"
    row_map: dict[str, str]     # {PDF行名: 数据库字段名}
    multi_line_rows: list[str] = field(default_factory=list)
    skip_rows: list[str] = field(default_factory=list)
    column_semantics: str = ""
    has_adjusted_columns: bool = False


# ========================================================================
# 行名 → 字段名 映射字典（共享）
# ========================================================================

# --- 资产负债表 ---
_BALANCE_SHEET_ROW_MAP = {
    "货币资金": "asset_cash_and_cash_equivalents",
    "应收账款": "asset_accounts_receivable",
    "存货": "asset_inventory",
    "交易性金融资产": "asset_trading_financial_assets",
    "在建工程": "asset_construction_in_progress",
    "资产总计": "asset_total_assets",
    "资产总额": "asset_total_assets",
    "总资产": "asset_total_assets",
    "应付账款": "liability_accounts_payable",
    "预收款项": "liability_advance_from_customers",
    "预收账款": "liability_advance_from_customers",
    "负债合计": "liability_total_liabilities",
    "负债总计": "liability_total_liabilities",
    "负债总额": "liability_total_liabilities",
    "合同负债": "liability_contract_liabilities",
    "短期借款": "liability_short_term_loans",
    "未分配利润": "equity_unappropriated_profit",
    "所有者权益合计": "equity_total_equity",
    "所有者权益（或股东权益）合计": "equity_total_equity",
    "股东权益合计": "equity_total_equity",
    "负债和所有者权益总计": "_check_total",
    "负债和所有者权益（或股东权益）总计": "_check_total",
}

# --- 利润表 ---
_INCOME_SHEET_ROW_MAP = {
    "营业总收入": "total_operating_revenue",
    "营业收入": "total_operating_revenue",
    "一、营业总收入": "total_operating_revenue",
    "营业成本": "operating_expense_cost_of_sales",
    "营业支出": "operating_expense_cost_of_sales",
    "销售费用": "operating_expense_selling_expenses",
    "管理费用": "operating_expense_administrative_expenses",
    "财务费用": "operating_expense_financial_expenses",
    "研发费用": "operating_expense_rnd_expenses",
    "税金及附加": "operating_expense_taxes_and_surcharges",
    "营业总成本": "total_operating_expenses",
    "二、营业总成本": "total_operating_expenses",
    "营业利润": "operating_profit",
    "三、营业利润": "operating_profit",
    "利润总额": "total_profit",
    "四、利润总额": "total_profit",
    "净利润": "net_profit",
    "五、净利润": "net_profit",
    "其他收益": "other_income",
    "加：其他收益": "other_income",
    "资产减值损失": "asset_impairment_loss",
    "信用减值损失": "credit_impairment_loss",
    "其中：营业成本": "operating_expense_cost_of_sales",
    "其中：营业收入": "total_operating_revenue",
    "减：营业成本": "operating_expense_cost_of_sales",
}

# --- 现金流量表 ---
_CASH_FLOW_ROW_MAP = {
    "销售商品、提供劳务收到的现金": "operating_cf_cash_from_sales",
    "经营活动产生的现金流量净额": "operating_cf_net_amount",
    "投资活动产生的现金流量净额": "investing_cf_net_amount",
    "投资支付的现金": "investing_cf_cash_for_investments",
    "收回投资收到的现金": "investing_cf_cash_from_investment_recovery",
    "取得借款收到的现金": "financing_cf_cash_from_borrowing",
    "偿还债务支付的现金": "financing_cf_cash_for_debt_repayment",
    "筹资活动产生的现金流量净额": "financing_cf_net_amount",
    "现金及现金等价物净增加额": "net_cash_flow",
    "五、现金及现金等价物净增加额": "net_cash_flow",
    "六、现金及现金等价物净增加额": "net_cash_flow",
    "期末现金及现金等价物余额": "_cash_ending",
}

# --- 核心业绩指标表 (来自季报/半年报/年报摘要的"主要会计数据和财务指标"）---
_KEY_INDICATORS_ROW_MAP = {
    "营业收入": "total_operating_revenue",
    "营业总收入": "total_operating_revenue",
    "基本每股收益（元/股）": "eps",
    "基本每股收益(元/股)": "eps",
    "基本每股收益": "eps",
    "稀释每股收益（元/股）": "eps",
    "稀释每股收益(元/股)": "eps",
    "加权平均净资产收益率（%）": "roe",
    "加权平均净资产收益率(%)": "roe",
    "加权平均净资产收益率": "roe",
    "归属于上市公司股东的净利润": "net_profit_10k_yuan",
    "归属于上市公司股东的扣除非经常性损益的净利润": "net_profit_excl_non_recurring",
    "经营活动产生的现金流量净额": "operating_cf_per_share",
    "总资产": "asset_total_assets",
    "归属于上市公司股东的所有者权益": "equity_total_equity",
    "归属于母公司所有者权益（或股东权益）合计": "equity_total_equity",
    "每股净资产（元）": "net_asset_per_share",
    "每股净资产": "net_asset_per_share",
}

# 金融行业特有的空值行
_FINANCIAL_SKIP_ROWS = [
    "结算备付金", "拆出资金", "衍生金融资产", "应收保费",
    "应收分保账款", "应收分保合同准备金", "买入返售金融资产",
    "客户存款和同业存放款项净增加额", "向中央银行借款净增加额",
    "向其他金融机构拆入资金净增加额", "收到原保险合同保费取得的现金",
    "收到再保业务现金净额", "保户储金及投资款净增加额",
    "收取利息、手续费及佣金的现金", "拆入资金净增加额",
    "回购业务资金净增加额", "代理买卖证券收到的现金净额",
    "客户贷款及垫款净增加额", "存放中央银行和同业款项净增加额",
    "支付原保险合同赔付款项的现金", "拆出资金净增加额",
    "退保金", "赔付支出净额", "提取保险责任准备金净额",
    "保单红利支出", "分保费用", "手续费及佣金支出",
    "利息支出", "利息收入", "已赚保费", "手续费及佣金收入",
]


def _build_templates() -> list[TableTemplate]:
    """构建全部模板。"""
    templates = []

    # 通用参数
    for exchange in ["上交所", "深交所"]:
        for rtype in ["quarterly", "annual_full", "annual_summary", "semi_annual_full", "semi_annual_summary"]:
            has_adj = (exchange == "深交所" and rtype in ("annual_full", "semi_annual_full"))

            # --- 资产负债表 ---
            templates.append(TableTemplate(
                exchange=exchange,
                report_type=rtype,
                table_type="balance_sheet",
                target_table="balance_sheet",
                anchor_keywords=["合并资产负债表", "资产负债表"],
                unit_declaration="单位：元",
                unit="元",
                row_map=_BALANCE_SHEET_ROW_MAP.copy(),
                skip_rows=_FINANCIAL_SKIP_ROWS.copy(),
                multi_line_rows=["归属于母公司所有者权益", "少数股东权益"],
                column_semantics="期末余额(本期) | 期初余额(上期)" if rtype != "annual_summary" else "本期 | 上期",
                has_adjusted_columns=has_adj,
            ))

            # --- 利润表 ---
            templates.append(TableTemplate(
                exchange=exchange,
                report_type=rtype,
                table_type="income_statement",
                target_table="income_sheet",
                anchor_keywords=["合并利润表", "利润表"],
                unit_declaration="单位：元",
                unit="元",
                row_map=_INCOME_SHEET_ROW_MAP.copy(),
                skip_rows=_FINANCIAL_SKIP_ROWS.copy(),
                multi_line_rows=["归属于母公司所有者的净利润", "少数股东损益"],
                column_semantics="本期(1-N月) | 上年同期",
                has_adjusted_columns=has_adj,
            ))

            # --- 现金流量表 ---
            templates.append(TableTemplate(
                exchange=exchange,
                report_type=rtype,
                table_type="cash_flow",
                target_table="cash_flow_sheet",
                anchor_keywords=["合并现金流量表", "现金流量表"],
                unit_declaration="单位：元",
                unit="元",
                row_map=_CASH_FLOW_ROW_MAP.copy(),
                skip_rows=_FINANCIAL_SKIP_ROWS.copy(),
                multi_line_rows=[],
                column_semantics="本期(1-N月) | 上年同期",
                has_adjusted_columns=has_adj,
            ))

            # --- 核心业绩指标（仅季报和摘要有独立表）---
            if rtype in ("quarterly", "annual_summary", "semi_annual_summary"):
                templates.append(TableTemplate(
                    exchange=exchange,
                    report_type=rtype,
                    table_type="key_indicators",
                    target_table="core_performance_indicators_sheet",
                    anchor_keywords=["主要会计数据和财务指标", "主要会计数据", "主要财务指标"],
                    unit_declaration="单位：元",
                    unit="元",
                    row_map=_KEY_INDICATORS_ROW_MAP.copy(),
                    skip_rows=[],
                    multi_line_rows=["归属于上市公司股东的扣除非经常性损益的净利润"],
                    column_semantics="本期 | 上年同期 | 变动比例",
                    has_adjusted_columns=has_adj,
                ))

    return templates


_TEMPLATE_CACHE: list[TableTemplate] | None = None


def get_all_templates() -> list[TableTemplate]:
    global _TEMPLATE_CACHE
    if _TEMPLATE_CACHE is None:
        _TEMPLATE_CACHE = _build_templates()
    return _TEMPLATE_CACHE


def find_template(exchange: str, report_type: str, table_type: str) -> TableTemplate | None:
    """查找匹配的模板。"""
    for t in get_all_templates():
        if t.exchange == exchange and t.report_type == report_type and t.table_type == table_type:
            return t
    return None


def get_table_types_for_report(report_type: str) -> list[str]:
    """获取某种报告类型应解析的表类型列表。"""
    if report_type in ("quarterly",):
        return ["key_indicators", "balance_sheet", "income_statement", "cash_flow"]
    elif report_type in ("annual_summary", "semi_annual_summary"):
        return ["key_indicators", "balance_sheet", "income_statement", "cash_flow"]
    else:
        return ["balance_sheet", "income_statement", "cash_flow"]
