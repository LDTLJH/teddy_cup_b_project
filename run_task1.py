"""
任务一主入口：解析36份PDF财报 → 结构化提取 → 校验 → 入MySQL。
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pathlib import Path
from src.task1_parse.report_registry import build_registry, get_primary_reports, ReportEntry
from src.task1_parse.template_library import find_template, get_table_types_for_report
from src.task1_parse.section_locator import locate_sections, find_financial_section_start, SectionRange
from src.task1_parse.cell_extractor import extract_from_pages, extract_key_indicators_from_text
from src.task1_parse.data_validator import run_full_validation
from src.task1_parse.db_loader import cells_to_record, insert_record, insert_provenance


def _extract_year_from_period(period: str) -> int:
    """从 '2022FY' / '2023Q1' 等提取年份。"""
    return int(period[:4])


def _make_serial(stock_code: str, period: str) -> int:
    """生成排序序号。"""
    year = int(period[:4])
    suffix_order = {"Q1": 1, "HY": 2, "Q3": 3, "FY": 4}
    suffix = period[4:]
    return year * 10 + suffix_order.get(suffix, 0)


def process_report(entry: ReportEntry, use_db: bool = True):
    """处理单份报告，提取所有表的数据。"""
    print(f"\n{'='*60}")
    print(f"处理: {entry.stock_code} {entry.report_period} ({entry.report_type})")
    print(f"  文件: {Path(entry.file_path).name}  ({entry.page_count}页)")

    table_types = get_table_types_for_report(entry.report_type)
    templates = []
    for tt in table_types:
        tmpl = find_template(entry.exchange, entry.report_type, tt)
        if tmpl:
            templates.append(tmpl)
        else:
            print(f"  [WARN] 未找到模板: {entry.exchange}/{entry.report_type}/{tt}")

    if not templates:
        print("  [ERROR] 无可用模板，跳过")
        return

    # 对年报/半年报完整版，先定位财务报表章节
    if entry.report_type in ("annual_full", "semi_annual_full"):
        fin_start = find_financial_section_start(entry.file_path)
        page_range = (fin_start, entry.page_count - 1)
        print(f"  财务报表章节从第 {fin_start+1} 页开始")
    else:
        page_range = None

    # 定位各表在PDF中的位置
    sections = locate_sections(entry.file_path, templates, page_range)
    print(f"  定位到 {len(sections)} 个表: {list(sections.keys())}")

    year = _extract_year_from_period(entry.report_period)
    serial = _make_serial(entry.stock_code, entry.report_period)

    for tmpl in templates:
        section = sections.get(tmpl.table_type)
        if section is None:
            print(f"  [SKIP] 未定位到: {tmpl.table_type}")
            continue

        print(f"  提取 {tmpl.table_type} (页 {section.start_page+1}-{section.end_page+1})...")

        if tmpl.table_type == "key_indicators":
            cells = extract_key_indicators_from_text(
                entry.file_path, tmpl, section,
                entry.stock_code, entry.report_period,
            )
        else:
            cells = extract_from_pages(
                entry.file_path, tmpl, section,
                entry.stock_code, entry.report_period,
            )

        if not cells:
            print(f"    提取到 0 个字段")
            continue

        print(f"    提取到 {len(cells)} 个字段值")

        # 构建记录
        record = cells_to_record(
            cells, entry.stock_code, entry.stock_abbr,
            entry.report_period, year, serial,
        )

        # 校验
        vr = run_full_validation(cells, record, tmpl.target_table)
        if vr.errors:
            print(f"    [ERRORS] {len(vr.errors)} 个错误:")
            for e in vr.errors:
                print(f"      - {e.message}")
        if vr.warnings:
            print(f"    [WARNINGS] {len(vr.warnings)} 个警告")

        # 入库
        if use_db:
            ok = insert_record(tmpl.target_table, record)
            if ok:
                print(f"    ✓ 入库成功: {tmpl.target_table}")
                insert_provenance(cells, tmpl.target_table, entry.stock_code, entry.report_period)
            else:
                print(f"    ✗ 入库失败: {tmpl.target_table}")
        else:
            print(f"    [DRY-RUN] 记录字段: {[k for k,v in record.items() if v is not None and k not in ('serial_number','stock_code','stock_abbr','report_period','report_year')]}")


def main(use_db: bool = False):
    """主流程。"""
    print("=" * 60)
    print("任务一：财报PDF解析 → 结构化数据入库")
    print("=" * 60)

    registry = build_registry()
    primaries = get_primary_reports(registry)
    primaries.sort(key=lambda x: (x.stock_code, x.report_period))

    print(f"\n共 {len(primaries)} 份主报告待处理")

    for entry in primaries:
        process_report(entry, use_db=use_db)

    print(f"\n{'='*60}")
    print("任务一处理完成")


if __name__ == "__main__":
    db_mode = "--db" in sys.argv
    main(use_db=db_mode)
