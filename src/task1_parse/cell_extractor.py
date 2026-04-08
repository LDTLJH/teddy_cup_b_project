"""
模板驱动的单元格级提取器。

1. 用 pdfplumber 提取表格
2. 智能识别行名列和数值列
3. 用模板 row_map 直接映射行名→字段（confidence=1.0）
4. 未命中的行尝试模糊匹配（confidence=0.9）
5. 每个提取值生成 CellProvenance
"""

from __future__ import annotations

import re
from typing import Optional

import pdfplumber

from src.task1_parse.template_library import TableTemplate
from src.task1_parse.provenance import CellProvenance
from src.task1_parse.section_locator import SectionRange


def _parse_number(text: str) -> Optional[float]:
    """解析财报中的数值，处理千分位逗号和负号。"""
    if not text or not isinstance(text, str):
        return None
    text = text.strip()
    if text in ("", "-", "—", "不适用", "N/A", "0"):
        return 0.0 if text == "0" else None
    text = text.replace(",", "").replace("，", "").replace(" ", "")
    # Handle parentheses as negative
    neg = False
    if text.startswith("(") or text.startswith("（"):
        neg = True
        text = text.replace("（", "").replace("）", "").replace("(", "").replace(")", "")
    if text.startswith("-"):
        neg = not neg
        text = text.lstrip("-")
    # Remove trailing %
    text = text.rstrip("%")
    try:
        val = float(text)
        return -val if neg else val
    except ValueError:
        return None


def _normalize_row_name(name: str) -> str:
    """标准化行名：去除前缀数字/符号、括号注释、空格、换行。"""
    if not name:
        return ""
    name = str(name).strip()
    name = name.replace("\n", "")
    # 去掉前缀编号 "一、", "1.", "(一)" 等
    name = re.sub(r"^[一二三四五六七八九十]+、\s*", "", name)
    name = re.sub(r"^\d+[.、．]\s*", "", name)
    name = re.sub(r"^（[一二三四五六七八九十\d]+）\s*", "", name)
    # 去掉后缀注释 （亏损以"－"号填列） 等
    name = re.sub(r"（[^）]*[损益填列号减增]+[^）]*）", "", name)
    name = re.sub(r"\(.*?[损益填列号减增].*?\)", "", name)
    name = re.sub(r"\s+", "", name)
    return name


def _find_row_name_and_values(row: list) -> tuple[str, list[str]]:
    """
    智能识别行中的行名和数值。
    处理不同PDF格式：行名可能在 col[0] 或 col[1]。
    """
    if not row:
        return "", []

    row_str = [str(c).strip() if c is not None else "" for c in row]

    # 找到第一个非空的文本列作为行名
    name_idx = -1
    for i, cell in enumerate(row_str):
        if cell and not _is_number_like(cell):
            name_idx = i
            break

    if name_idx == -1:
        return "", []

    row_name = row_str[name_idx]

    # 找到行名后的所有数值（跳过附注引用列）
    values = []
    for i in range(name_idx + 1, len(row_str)):
        cell = row_str[i]
        if not cell:
            continue
        if _is_note_reference(cell):
            continue
        if _is_number_like(cell):
            values.append(cell)

    return row_name, values


def _is_number_like(text: str) -> bool:
    """判断文本是否像数值。"""
    if not text:
        return False
    cleaned = text.replace(",", "").replace("，", "").replace(" ", "")
    cleaned = cleaned.replace("（", "").replace("）", "").replace("(", "").replace(")", "")
    cleaned = cleaned.rstrip("%")
    cleaned = cleaned.lstrip("-")
    try:
        float(cleaned)
        return True
    except ValueError:
        return False


def _is_note_reference(text: str) -> bool:
    """判断文本是否为附注引用（如 '七、61'）。"""
    if not text:
        return False
    text = text.strip()
    return bool(re.match(r"^[一二三四五六七八九十]+[、，]?\s*\d*$", text)) or \
           bool(re.match(r"^十?[一二三四五六七八九]?[、，]\s*\d+$", text))


def _fuzzy_match_row(row_name: str, row_map: dict[str, str]) -> Optional[str]:
    """模糊匹配行名。"""
    cleaned = re.sub(r"[（()）：:\s]", "", row_name)
    for key, field_name in row_map.items():
        key_cleaned = re.sub(r"[（()）：:\s]", "", key)
        if cleaned == key_cleaned:
            return field_name
        if len(cleaned) > 3 and len(key_cleaned) > 3:
            if cleaned.startswith(key_cleaned) or key_cleaned.startswith(cleaned):
                if abs(len(cleaned) - len(key_cleaned)) < 5:
                    return field_name
    return None


def _determine_conversion_factor(template: TableTemplate, target_field: str) -> float:
    """
    确定从源单位到目标单位的转换系数。
    PDF中通常是"元"，目标库大部分字段是"万元"。
    """
    fields_in_yuan = {
        "eps", "net_asset_per_share", "operating_cf_per_share", "net_cash_flow",
    }
    fields_in_percent = {
        "operating_revenue_yoy_growth", "operating_revenue_qoq_growth",
        "net_profit_yoy_growth", "net_profit_qoq_growth",
        "asset_total_assets_yoy_growth", "liability_total_liabilities_yoy_growth",
        "net_cash_flow_yoy_growth", "operating_cf_ratio_of_net_cf",
        "investing_cf_ratio_of_net_cf", "financing_cf_ratio_of_net_cf",
        "roe", "gross_profit_margin", "net_profit_margin",
        "roe_weighted_excl_non_recurring", "asset_liability_ratio",
        "net_profit_excl_non_recurring_yoy",
    }

    if target_field in fields_in_percent:
        return 1.0
    if target_field in fields_in_yuan:
        return 1.0
    if template.unit == "元":
        return 10000.0
    return 1.0


def extract_from_pages(
    pdf_path: str,
    template: TableTemplate,
    section: SectionRange,
    stock_code: str,
    report_period: str,
) -> list[CellProvenance]:
    """从指定页范围中，按模板提取数据并生成溯源记录。"""
    results: list[CellProvenance] = []
    seen_fields: set[str] = set()

    with pdfplumber.open(pdf_path) as pdf:
        for page_idx in range(section.start_page, min(section.end_page + 1, len(pdf.pages))):
            page = pdf.pages[page_idx]
            tables = page.extract_tables()
            if not tables:
                continue

            for table in tables:
                if not table or len(table) < 2:
                    continue

                for row in table:
                    row_name, values = _find_row_name_and_values(row)
                    row_name = _normalize_row_name(row_name)
                    if not row_name or not values:
                        continue

                    if row_name in template.skip_rows:
                        continue

                    # 模板直接映射
                    target_field = template.row_map.get(row_name)
                    confidence = 1.0
                    method = "rule"

                    if target_field is None:
                        target_field = _fuzzy_match_row(row_name, template.row_map)
                        if target_field:
                            confidence = 0.9
                            method = "fuzzy"

                    if target_field is None or target_field.startswith("_"):
                        continue

                    # 避免重复
                    if target_field in seen_fields:
                        continue

                    value_text = values[0]
                    parsed = _parse_number(value_text)
                    if parsed is None:
                        continue

                    conv_factor = _determine_conversion_factor(template, target_field)

                    prov = CellProvenance(
                        raw_text=value_text,
                        source_file=pdf_path,
                        page_number=page_idx + 1,
                        section_name=section.section_name,
                        row_label=row_name,
                        column_label="本期",
                        unit_original=template.unit,
                        unit_target="万元" if conv_factor == 10000.0 else template.unit,
                        conversion_factor=conv_factor,
                        target_table=template.target_table,
                        target_field=target_field,
                        value_parsed=parsed,
                        confidence=confidence,
                        mapping_method=method,
                    )
                    prov.convert()
                    results.append(prov)
                    seen_fields.add(target_field)

    return results


def extract_key_indicators_from_text(
    pdf_path: str,
    template: TableTemplate,
    section: SectionRange,
    stock_code: str,
    report_period: str,
) -> list[CellProvenance]:
    """季报/摘要版的"主要会计数据和财务指标"提取。"""
    return extract_from_pages(pdf_path, template, section, stock_code, report_period)
