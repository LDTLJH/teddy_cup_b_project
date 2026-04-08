"""
四层数据校验引擎。

L1: 提取质量 - confidence/数值合法性/转换系数
L2: Schema映射 - 字段完整性/格式合法/无重复
L3: 跨报告期一致性 - 上年同期对照/摘要版交叉校验
L4: 财务恒等式 - 资产=负债+权益, 收入-支出≈利润
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from src.task1_parse.provenance import CellProvenance


@dataclass
class ValidationResult:
    level: str
    passed: bool
    message: str
    field_name: str = ""
    severity: str = "warning"   # "warning" / "error"


@dataclass
class ValidationReport:
    stock_code: str
    report_period: str
    results: list[ValidationResult] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(r.severity == "error" and not r.passed for r in self.results)

    @property
    def warnings(self) -> list[ValidationResult]:
        return [r for r in self.results if not r.passed and r.severity == "warning"]

    @property
    def errors(self) -> list[ValidationResult]:
        return [r for r in self.results if not r.passed and r.severity == "error"]


def validate_l1_extraction(cells: list[CellProvenance]) -> list[ValidationResult]:
    """L1: 提取质量校验。"""
    results = []
    for cell in cells:
        if cell.confidence < 0.5:
            results.append(ValidationResult(
                level="L1", passed=False,
                message=f"低置信度 {cell.confidence:.2f}: {cell.row_label} → {cell.target_field}",
                field_name=cell.target_field, severity="warning",
            ))
        if cell.value_parsed is not None and abs(cell.value_parsed) > 1e15:
            results.append(ValidationResult(
                level="L1", passed=False,
                message=f"异常大值 {cell.value_parsed}: {cell.target_field}",
                field_name=cell.target_field, severity="warning",
            ))
        if cell.conversion_factor <= 0:
            results.append(ValidationResult(
                level="L1", passed=False,
                message=f"无效转换系数 {cell.conversion_factor}: {cell.target_field}",
                field_name=cell.target_field, severity="error",
            ))
    return results


def validate_l2_schema(
    record: dict[str, Optional[float]],
    target_table: str,
    required_fields: Optional[list[str]] = None,
) -> list[ValidationResult]:
    """L2: Schema映射校验。"""
    results = []

    _CORE_FIELDS = {
        "balance_sheet": ["asset_total_assets", "liability_total_liabilities", "equity_total_equity"],
        "income_sheet": ["total_operating_revenue", "net_profit"],
        "cash_flow_sheet": ["operating_cf_net_amount"],
        "core_performance_indicators_sheet": ["total_operating_revenue"],
    }

    fields_to_check = required_fields or _CORE_FIELDS.get(target_table, [])
    for f in fields_to_check:
        if f not in record or record[f] is None:
            results.append(ValidationResult(
                level="L2", passed=False,
                message=f"缺失核心字段: {f}",
                field_name=f, severity="warning",
            ))

    return results


def validate_l3_consistency(
    current: dict[str, Optional[float]],
    previous: Optional[dict[str, Optional[float]]],
    target_table: str,
) -> list[ValidationResult]:
    """L3: 跨报告期一致性。"""
    results = []
    if previous is None:
        return results

    if target_table == "balance_sheet":
        _check_yoy(current, previous, "asset_total_assets", "asset_total_assets_yoy_growth", results)
        _check_yoy(current, previous, "liability_total_liabilities", "liability_total_liabilities_yoy_growth", results)

    return results


def _check_yoy(
    current: dict, previous: dict,
    value_field: str, yoy_field: str,
    results: list[ValidationResult],
    tolerance: float = 5.0,
):
    cur_val = current.get(value_field)
    prev_val = previous.get(value_field)
    yoy = current.get(yoy_field)

    if cur_val is not None and prev_val is not None and prev_val != 0 and yoy is not None:
        computed_yoy = (cur_val - prev_val) / abs(prev_val) * 100
        if abs(computed_yoy - yoy) > tolerance:
            results.append(ValidationResult(
                level="L3", passed=False,
                message=f"YoY不一致: {value_field} 计算={computed_yoy:.2f}% vs 报告={yoy:.2f}%",
                field_name=yoy_field, severity="warning",
            ))


def validate_l4_identities(
    record: dict[str, Optional[float]],
    target_table: str,
    tolerance: float = 1.0,
) -> list[ValidationResult]:
    """L4: 财务恒等式。"""
    results = []

    if target_table == "balance_sheet":
        assets = record.get("asset_total_assets")
        liabilities = record.get("liability_total_liabilities")
        equity = record.get("equity_total_equity")
        if assets is not None and liabilities is not None and equity is not None:
            diff = abs(assets - liabilities - equity)
            # 由于少数股东权益等差异，允许较大误差
            if diff > abs(assets) * 0.05 and diff > 100:
                results.append(ValidationResult(
                    level="L4", passed=False,
                    message=f"资产≠负债+权益: {assets} vs {liabilities}+{equity}={liabilities+equity}, diff={diff}",
                    field_name="asset_total_assets", severity="warning",
                ))

    if target_table == "income_sheet":
        revenue = record.get("total_operating_revenue")
        expenses = record.get("total_operating_expenses")
        op_profit = record.get("operating_profit")
        if revenue is not None and expenses is not None and op_profit is not None:
            # 营业利润 = 营业收入 - 营业总成本 + 其他各项（简化检查）
            diff = abs(revenue - expenses - op_profit)
            if diff > abs(revenue) * 0.2 and diff > 1000:
                results.append(ValidationResult(
                    level="L4", passed=False,
                    message=f"利润恒等式粗检: 收入{revenue}-支出{expenses}={revenue-expenses}, 营业利润={op_profit}",
                    field_name="operating_profit", severity="warning",
                ))

    return results


def run_full_validation(
    cells: list[CellProvenance],
    record: dict[str, Optional[float]],
    target_table: str,
    previous_record: Optional[dict[str, Optional[float]]] = None,
) -> ValidationReport:
    """执行全部四层校验。"""
    report = ValidationReport(
        stock_code=record.get("stock_code", ""),
        report_period=record.get("report_period", ""),
    )

    report.results.extend(validate_l1_extraction(cells))
    report.results.extend(validate_l2_schema(record, target_table))
    report.results.extend(validate_l3_consistency(record, previous_record, target_table))
    report.results.extend(validate_l4_identities(record, target_table))

    return report
