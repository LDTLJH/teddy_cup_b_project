"""
元数据增强DDL：为LLM提供带中文注释和示例值的表结构。
"""

from __future__ import annotations


_DDL_TEMPLATES = {
    "core_performance_indicators_sheet": """
-- 核心业绩指标表 (每公司每报告期一条记录)
CREATE TABLE core_performance_indicators_sheet (
    stock_code VARCHAR(20) NOT NULL COMMENT '股票代码, e.g. "000999","600080"',
    stock_abbr VARCHAR(50) COMMENT '股票简称, e.g. "华润三九","金花股份"',
    eps DECIMAL(10,4) COMMENT '每股收益(元)',
    total_operating_revenue DECIMAL(20,2) COMMENT '营业总收入(万元)',
    operating_revenue_yoy_growth DECIMAL(10,4) COMMENT '营业总收入同比增长(%)',
    operating_revenue_qoq_growth DECIMAL(10,4) COMMENT '营业总收入季度环比增长(%)',
    net_profit_10k_yuan DECIMAL(20,2) COMMENT '净利润(万元)',
    net_profit_yoy_growth DECIMAL(10,4) COMMENT '净利润同比增长(%)',
    net_profit_qoq_growth DECIMAL(10,4) COMMENT '净利润季度环比增长(%)',
    net_asset_per_share DECIMAL(10,4) COMMENT '每股净资产(元)',
    roe DECIMAL(10,4) COMMENT '净资产收益率(%)',
    operating_cf_per_share DECIMAL(10,4) COMMENT '每股经营现金流量(元)',
    net_profit_excl_non_recurring DECIMAL(20,2) COMMENT '扣非净利润(万元)',
    net_profit_excl_non_recurring_yoy DECIMAL(10,4) COMMENT '扣非净利润同比增长(%)',
    gross_profit_margin DECIMAL(10,4) COMMENT '销售毛利率(%)',
    net_profit_margin DECIMAL(10,4) COMMENT '销售净利率(%)',
    roe_weighted_excl_non_recurring DECIMAL(10,4) COMMENT '加权平均净资产收益率(扣非)(%)',
    report_period VARCHAR(20) NOT NULL COMMENT '报告期, e.g. "2024FY","2025Q3","2025HY","2025Q1"',
    report_year INT COMMENT '报告期年份',
    PRIMARY KEY (stock_code, report_period)
);""",

    "balance_sheet": """
-- 资产负债表 (每公司每报告期一条记录)
CREATE TABLE balance_sheet (
    stock_code VARCHAR(20) NOT NULL COMMENT '股票代码',
    stock_abbr VARCHAR(50) COMMENT '股票简称',
    asset_cash_and_cash_equivalents DECIMAL(20,2) COMMENT '货币资金(万元)',
    asset_accounts_receivable DECIMAL(20,2) COMMENT '应收账款(万元)',
    asset_inventory DECIMAL(20,2) COMMENT '存货(万元)',
    asset_trading_financial_assets DECIMAL(20,2) COMMENT '交易性金融资产(万元)',
    asset_construction_in_progress DECIMAL(20,2) COMMENT '在建工程(万元)',
    asset_total_assets DECIMAL(20,2) COMMENT '总资产(万元)',
    asset_total_assets_yoy_growth DECIMAL(10,4) COMMENT '总资产同比(%)',
    liability_accounts_payable DECIMAL(20,2) COMMENT '应付账款(万元)',
    liability_advance_from_customers DECIMAL(20,2) COMMENT '预收账款(万元)',
    liability_total_liabilities DECIMAL(20,2) COMMENT '总负债(万元)',
    liability_total_liabilities_yoy_growth DECIMAL(10,4) COMMENT '总负债同比(%)',
    liability_contract_liabilities DECIMAL(20,2) COMMENT '合同负债(万元)',
    liability_short_term_loans DECIMAL(20,2) COMMENT '短期借款(万元)',
    asset_liability_ratio DECIMAL(10,4) COMMENT '资产负债率(%)',
    equity_unappropriated_profit DECIMAL(20,2) COMMENT '未分配利润(万元)',
    equity_total_equity DECIMAL(20,2) COMMENT '股东权益合计(万元)',
    report_period VARCHAR(20) NOT NULL COMMENT '报告期',
    report_year INT COMMENT '报告期年份',
    PRIMARY KEY (stock_code, report_period)
);""",

    "income_sheet": """
-- 利润表 (每公司每报告期一条记录)
CREATE TABLE income_sheet (
    stock_code VARCHAR(20) NOT NULL COMMENT '股票代码',
    stock_abbr VARCHAR(50) COMMENT '股票简称',
    net_profit DECIMAL(20,2) COMMENT '净利润(万元)',
    net_profit_yoy_growth DECIMAL(10,4) COMMENT '净利润同比(%)',
    other_income DECIMAL(20,2) COMMENT '其他收益(万元)',
    total_operating_revenue DECIMAL(20,2) COMMENT '营业总收入(万元)',
    operating_revenue_yoy_growth DECIMAL(10,4) COMMENT '营业总收入同比(%)',
    operating_expense_cost_of_sales DECIMAL(20,2) COMMENT '营业成本(万元)',
    operating_expense_selling_expenses DECIMAL(20,2) COMMENT '销售费用(万元)',
    operating_expense_administrative_expenses DECIMAL(20,2) COMMENT '管理费用(万元)',
    operating_expense_financial_expenses DECIMAL(20,2) COMMENT '财务费用(万元)',
    operating_expense_rnd_expenses DECIMAL(20,2) COMMENT '研发费用(万元)',
    operating_expense_taxes_and_surcharges DECIMAL(20,2) COMMENT '税金及附加(万元)',
    total_operating_expenses DECIMAL(20,2) COMMENT '营业总支出(万元)',
    operating_profit DECIMAL(20,2) COMMENT '营业利润(万元)',
    total_profit DECIMAL(20,2) COMMENT '利润总额(万元)',
    asset_impairment_loss DECIMAL(20,2) COMMENT '资产减值损失(万元)',
    credit_impairment_loss DECIMAL(20,2) COMMENT '信用减值损失(万元)',
    report_period VARCHAR(20) NOT NULL COMMENT '报告期',
    report_year INT COMMENT '报告期年份',
    PRIMARY KEY (stock_code, report_period)
);""",

    "cash_flow_sheet": """
-- 现金流量表 (每公司每报告期一条记录)
CREATE TABLE cash_flow_sheet (
    stock_code VARCHAR(20) NOT NULL COMMENT '股票代码',
    stock_abbr VARCHAR(50) COMMENT '股票简称',
    net_cash_flow DECIMAL(20,2) COMMENT '净现金流(元, 注意此字段单位为元)',
    net_cash_flow_yoy_growth DECIMAL(10,4) COMMENT '净现金流同比增长(%)',
    operating_cf_net_amount DECIMAL(20,2) COMMENT '经营性现金流净额(万元)',
    operating_cf_ratio_of_net_cf DECIMAL(10,4) COMMENT '经营性现金流占比(%)',
    operating_cf_cash_from_sales DECIMAL(20,2) COMMENT '销售商品收到的现金(万元)',
    investing_cf_net_amount DECIMAL(20,2) COMMENT '投资性现金流净额(万元)',
    investing_cf_ratio_of_net_cf DECIMAL(10,4) COMMENT '投资性现金流占比(%)',
    investing_cf_cash_for_investments DECIMAL(20,2) COMMENT '投资支付的现金(万元)',
    investing_cf_cash_from_investment_recovery DECIMAL(20,2) COMMENT '收回投资收到的现金(万元)',
    financing_cf_cash_from_borrowing DECIMAL(20,2) COMMENT '取得借款收到的现金(万元)',
    financing_cf_cash_for_debt_repayment DECIMAL(20,2) COMMENT '偿还债务支付的现金(万元)',
    financing_cf_net_amount DECIMAL(20,2) COMMENT '融资性现金流净额(万元)',
    financing_cf_ratio_of_net_cf DECIMAL(10,4) COMMENT '融资性现金流占比(%)',
    report_period VARCHAR(20) NOT NULL COMMENT '报告期',
    report_year INT COMMENT '报告期年份',
    PRIMARY KEY (stock_code, report_period)
);""",
}


def get_enriched_ddl(table_names: list[str]) -> str:
    """获取指定表的增强DDL。"""
    ddl_parts = []
    for t in table_names:
        if t in _DDL_TEMPLATES:
            ddl_parts.append(_DDL_TEMPLATES[t])
    return "\n".join(ddl_parts)


def get_all_ddl() -> str:
    """获取全部表的增强DDL。"""
    return "\n".join(_DDL_TEMPLATES.values())
