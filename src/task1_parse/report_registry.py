"""报告注册表：扫描PDF目录，对每份报告分类、建立优先级、去重。"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pdfplumber

from config import ATTACHMENT_2_SH, ATTACHMENT_2_SZ


@dataclass
class ReportEntry:
    file_path: str
    stock_code: str
    stock_abbr: str
    report_year: int
    report_period: str          # "2022FY", "2023Q1", "2023HY", "2023Q3" 等
    report_type: str            # "annual_full" / "annual_summary" / "semi_annual_full" / "semi_annual_summary" / "quarterly"
    exchange: str               # "上交所" / "深交所"
    page_count: int = 0
    file_size: int = 0
    priority: int = 0           # 数值越大优先级越高


_SZ_PATTERNS = [
    (r"(\d{4})年年度报告摘要", "annual_summary", "FY"),
    (r"(\d{4})年年度报告", "annual_full", "FY"),
    (r"(\d{4})年半年度报告摘要", "semi_annual_summary", "HY"),
    (r"(\d{4})年半年度报告", "semi_annual_full", "HY"),
    (r"(\d{4})年一季度报告", "quarterly", "Q1"),
    (r"(\d{4})年三季度报告", "quarterly", "Q3"),
]

_SH_TITLE_PATTERNS = [
    (r"(\d{4})\s*年年度报告摘要", "annual_summary", "FY"),
    (r"(\d{4})\s*年年度报告", "annual_full", "FY"),
    (r"(\d{4})\s*年半年度报告摘要", "semi_annual_summary", "HY"),
    (r"(\d{4})\s*年半年度报告", "semi_annual_full", "HY"),
    (r"(\d{4})\s*年第一季度报告", "quarterly", "Q1"),
    (r"(\d{4})\s*年第三季度报告", "quarterly", "Q3"),
]

_TYPE_PRIORITY = {
    "annual_full": 100,
    "semi_annual_full": 90,
    "quarterly": 80,
    "annual_summary": 50,
    "semi_annual_summary": 40,
}


def _classify_sz(filename: str) -> tuple[int, str, str] | None:
    """从深交所文件名中提取年份、报告类型、报告期后缀。"""
    for pat, rtype, suffix in _SZ_PATTERNS:
        m = re.search(pat, filename)
        if m:
            return int(m.group(1)), rtype, suffix
    return None


def _classify_sh(file_path: str) -> tuple[int, str, str] | None:
    """读取上交所PDF首页标题，提取年份、报告类型、报告期后缀。"""
    try:
        with pdfplumber.open(file_path) as pdf:
            text = (pdf.pages[0].extract_text() or "")[:500]
    except Exception:
        return None

    for pat, rtype, suffix in _SH_TITLE_PATTERNS:
        m = re.search(pat, text)
        if m:
            return int(m.group(1)), rtype, suffix
    return None


def _make_period(year: int, suffix: str) -> str:
    return f"{year}{suffix}"


def scan_directory(directory: Path, exchange: str, stock_code: str, stock_abbr: str) -> list[ReportEntry]:
    """扫描一个交易所目录，返回所有报告条目。"""
    entries = []
    for fname in sorted(os.listdir(directory)):
        if not fname.endswith(".pdf"):
            continue
        fpath = str(directory / fname)
        fsize = os.path.getsize(fpath)

        if exchange == "深交所":
            result = _classify_sz(fname)
        else:
            result = _classify_sh(fpath)

        if result is None:
            print(f"  [WARN] 无法分类: {fname}")
            continue

        year, rtype, suffix = result
        period = _make_period(year, suffix)

        try:
            with pdfplumber.open(fpath) as pdf:
                page_count = len(pdf.pages)
        except Exception:
            page_count = 0

        priority = _TYPE_PRIORITY.get(rtype, 0) + (fsize // 100000)

        entries.append(ReportEntry(
            file_path=fpath,
            stock_code=stock_code,
            stock_abbr=stock_abbr,
            report_year=year,
            report_period=period,
            report_type=rtype,
            exchange=exchange,
            page_count=page_count,
            file_size=fsize,
            priority=priority,
        ))

    return entries


def build_registry() -> list[ReportEntry]:
    """构建完整的报告注册表。"""
    all_entries: list[ReportEntry] = []

    # 上交所 - 金花股份
    if ATTACHMENT_2_SH.exists():
        all_entries.extend(scan_directory(ATTACHMENT_2_SH, "上交所", "600080", "金花股份"))

    # 深交所 - 华润三九
    if ATTACHMENT_2_SZ.exists():
        all_entries.extend(scan_directory(ATTACHMENT_2_SZ, "深交所", "000999", "华润三九"))

    print(f"[Registry] 共注册 {len(all_entries)} 份报告")
    return all_entries


def deduplicate(entries: list[ReportEntry]) -> dict[str, list[ReportEntry]]:
    """
    按 (stock_code, report_period) 分组，每组取最高优先级用于入库，
    保留摘要版用于 L3 交叉校验。
    返回: {period_key: [primary, *secondaries]}
    """
    groups: dict[str, list[ReportEntry]] = {}
    for e in entries:
        key = f"{e.stock_code}_{e.report_period}"
        groups.setdefault(key, []).append(e)

    for key in groups:
        groups[key].sort(key=lambda x: x.priority, reverse=True)

    return groups


def get_primary_reports(entries: list[ReportEntry]) -> list[ReportEntry]:
    """获取每个 (stock_code, report_period) 最高优先级的报告。"""
    groups = deduplicate(entries)
    return [group[0] for group in groups.values()]


if __name__ == "__main__":
    registry = build_registry()
    for e in sorted(registry, key=lambda x: (x.stock_code, x.report_period)):
        print(f"  {e.stock_code} {e.report_period:8s} {e.report_type:25s} pages={e.page_count:4d}  pri={e.priority:4d}  {Path(e.file_path).name}")

    print(f"\n--- 去重后主报告 ---")
    primaries = get_primary_reports(registry)
    for e in sorted(primaries, key=lambda x: (x.stock_code, x.report_period)):
        print(f"  {e.stock_code} {e.report_period:8s} {e.report_type:25s} {Path(e.file_path).name}")
