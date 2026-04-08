"""
数据入库模块：将提取并校验后的数据写入 MySQL。

- 使用 ON DUPLICATE KEY UPDATE 处理冲突
- 同时记录溯源日志到 provenance_log 表
"""

from __future__ import annotations

from typing import Optional

from src.task1_parse.provenance import CellProvenance
from src.utils.db import get_connection


_TABLE_FIELDS = {
    "core_performance_indicators_sheet": [
        "serial_number", "stock_code", "stock_abbr", "eps",
        "total_operating_revenue", "operating_revenue_yoy_growth",
        "operating_revenue_qoq_growth", "net_profit_10k_yuan",
        "net_profit_yoy_growth", "net_profit_qoq_growth",
        "net_asset_per_share", "roe", "operating_cf_per_share",
        "net_profit_excl_non_recurring", "net_profit_excl_non_recurring_yoy",
        "gross_profit_margin", "net_profit_margin",
        "roe_weighted_excl_non_recurring", "report_period", "report_year",
    ],
    "balance_sheet": [
        "serial_number", "stock_code", "stock_abbr",
        "asset_cash_and_cash_equivalents", "asset_accounts_receivable",
        "asset_inventory", "asset_trading_financial_assets",
        "asset_construction_in_progress", "asset_total_assets",
        "asset_total_assets_yoy_growth", "liability_accounts_payable",
        "liability_advance_from_customers", "liability_total_liabilities",
        "liability_total_liabilities_yoy_growth", "liability_contract_liabilities",
        "liability_short_term_loans", "asset_liability_ratio",
        "equity_unappropriated_profit", "equity_total_equity",
        "report_period", "report_year",
    ],
    "income_sheet": [
        "serial_number", "stock_code", "stock_abbr",
        "net_profit", "net_profit_yoy_growth", "other_income",
        "total_operating_revenue", "operating_revenue_yoy_growth",
        "operating_expense_cost_of_sales", "operating_expense_selling_expenses",
        "operating_expense_administrative_expenses",
        "operating_expense_financial_expenses", "operating_expense_rnd_expenses",
        "operating_expense_taxes_and_surcharges", "total_operating_expenses",
        "operating_profit", "total_profit",
        "asset_impairment_loss", "credit_impairment_loss",
        "report_period", "report_year",
    ],
    "cash_flow_sheet": [
        "serial_number", "stock_code", "stock_abbr",
        "net_cash_flow", "net_cash_flow_yoy_growth",
        "operating_cf_net_amount", "operating_cf_ratio_of_net_cf",
        "operating_cf_cash_from_sales",
        "investing_cf_net_amount", "investing_cf_ratio_of_net_cf",
        "investing_cf_cash_for_investments",
        "investing_cf_cash_from_investment_recovery",
        "financing_cf_cash_from_borrowing",
        "financing_cf_cash_for_debt_repayment",
        "financing_cf_net_amount", "financing_cf_ratio_of_net_cf",
        "report_period", "report_year",
    ],
}


def cells_to_record(
    cells: list[CellProvenance],
    stock_code: str,
    stock_abbr: str,
    report_period: str,
    report_year: int,
    serial_number: int = 0,
) -> dict:
    """将 CellProvenance 列表合并为一条数据库记录。"""
    record = {
        "serial_number": serial_number,
        "stock_code": stock_code,
        "stock_abbr": stock_abbr,
        "report_period": report_period,
        "report_year": report_year,
    }

    for cell in cells:
        val = cell.value_converted if cell.value_converted is not None else cell.value_parsed
        if val is not None:
            if cell.target_field in record and record[cell.target_field] is not None:
                if cell.confidence > 0.9:
                    record[cell.target_field] = val
            else:
                record[cell.target_field] = val

    return record


def insert_record(table_name: str, record: dict) -> bool:
    """插入或更新一条记录到数据库。"""
    fields = _TABLE_FIELDS.get(table_name, [])
    if not fields:
        print(f"  [ERROR] 未知表名: {table_name}")
        return False

    present_fields = [f for f in fields if f in record]
    placeholders = ", ".join(["%s"] * len(present_fields))
    col_names = ", ".join(present_fields)
    updates = ", ".join(
        f"{f}=VALUES({f})" for f in present_fields
        if f not in ("stock_code", "report_period")
    )

    sql = f"""
        INSERT INTO {table_name} ({col_names})
        VALUES ({placeholders})
        ON DUPLICATE KEY UPDATE {updates}
    """

    values = tuple(record.get(f) for f in present_fields)

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, values)
        conn.commit()
        return True
    except Exception as e:
        print(f"  [DB ERROR] {table_name} {record.get('stock_code')} {record.get('report_period')}: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


def insert_provenance(cells: list[CellProvenance], table_name: str, stock_code: str, report_period: str):
    """记录溯源日志。"""
    sql = """
        INSERT INTO provenance_log
        (table_name, stock_code, report_period, field_name, value_stored,
         raw_text, source_file, page_number, section_name, row_label,
         unit_original, unit_target, conversion_factor, confidence, mapping_method)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """

    conn = get_connection()
    try:
        cursor = conn.cursor()
        for cell in cells:
            val = cell.value_converted if cell.value_converted is not None else cell.value_parsed
            cursor.execute(sql, (
                table_name, stock_code, report_period,
                cell.target_field, val,
                cell.raw_text[:200], cell.source_file,
                cell.page_number, cell.section_name, cell.row_label[:200],
                cell.unit_original, cell.unit_target, cell.conversion_factor,
                cell.confidence, cell.mapping_method,
            ))
        conn.commit()
    except Exception as e:
        print(f"  [PROV ERROR] {e}")
        conn.rollback()
    finally:
        conn.close()
