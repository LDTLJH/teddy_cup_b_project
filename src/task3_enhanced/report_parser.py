"""
研报解析器：提取文本和图表标题，构建元数据。
"""

from __future__ import annotations

import re
import os
from dataclasses import dataclass, field
from typing import Optional

import pdfplumber
import openpyxl

from config import ATTACHMENT_5


@dataclass
class ReportChunk:
    text: str
    source_file: str
    page: int
    chunk_idx: int = 0
    stock_name: str = ""
    stock_code: str = ""
    industry: str = ""
    org_name: str = ""
    publish_date: str = ""
    title: str = ""
    chunk_type: str = "text"       # "text" / "chart_caption"
    is_individual: bool = True      # 个股研报 vs 行业研报


@dataclass
class ResearchReport:
    file_path: str
    title: str
    stock_name: str = ""
    stock_code: str = ""
    org_name: str = ""
    publish_date: str = ""
    industry: str = ""
    is_individual: bool = True
    pages: list[str] = field(default_factory=list)
    chart_captions: list[tuple[int, str]] = field(default_factory=list)


def _load_report_metadata() -> dict[str, dict]:
    """从 Excel 加载研报元数据。"""
    metadata = {}

    # 个股研报
    path = ATTACHMENT_5 / "个股_研报信息.xlsx"
    if path.exists():
        wb = openpyxl.load_workbook(path)
        ws = wb.active
        headers = [cell.value for cell in ws[1]]
        for row in ws.iter_rows(min_row=2, values_only=True):
            data = dict(zip(headers, row))
            title = data.get("title", "")
            metadata[title] = {
                "stock_name": data.get("stockName", ""),
                "stock_code": str(data.get("stockCode", "")),
                "org_name": data.get("orgSName", ""),
                "publish_date": str(data.get("publishDate", ""))[:10],
                "industry": data.get("indvInduName", ""),
                "is_individual": True,
            }

    # 行业研报
    path = ATTACHMENT_5 / "行业_研报信息.xlsx"
    if path.exists():
        wb = openpyxl.load_workbook(path)
        ws = wb.active
        headers = [cell.value for cell in ws[1]]
        for row in ws.iter_rows(min_row=2, values_only=True):
            data = dict(zip(headers, row))
            title = data.get("title", "")
            metadata[title] = {
                "stock_name": "",
                "stock_code": "",
                "org_name": data.get("orgSName", ""),
                "publish_date": str(data.get("publishDate", ""))[:10],
                "industry": data.get("industryName", ""),
                "is_individual": False,
            }

    return metadata


def _match_metadata(file_title: str, metadata: dict[str, dict]) -> dict:
    """模糊匹配文件名到元数据。"""
    for meta_title, info in metadata.items():
        if meta_title in file_title or file_title in meta_title:
            return info
    return {}


def parse_research_reports() -> list[ResearchReport]:
    """解析所有研报PDF。"""
    reports = []
    metadata = _load_report_metadata()

    # 个股研报
    ind_dir = ATTACHMENT_5 / "个股研报"
    if ind_dir.exists():
        for fname in os.listdir(ind_dir):
            if not fname.endswith(".pdf"):
                continue
            fpath = str(ind_dir / fname)
            file_title = fname.replace(".pdf", "")
            meta = _match_metadata(file_title, metadata)

            report = _parse_single_report(fpath, file_title, meta, is_individual=True)
            reports.append(report)

    # 行业研报
    ind_dir = ATTACHMENT_5 / "行业研报"
    if ind_dir.exists():
        for fname in os.listdir(ind_dir):
            if not fname.endswith(".pdf"):
                continue
            fpath = str(ind_dir / fname)
            file_title = fname.replace(".pdf", "")
            meta = _match_metadata(file_title, metadata)

            report = _parse_single_report(fpath, file_title, meta, is_individual=False)
            reports.append(report)

    print(f"[ReportParser] 共解析 {len(reports)} 份研报")
    return reports


def _parse_single_report(
    file_path: str,
    title: str,
    meta: dict,
    is_individual: bool,
) -> ResearchReport:
    """解析单份研报。"""
    pages = []
    chart_captions = []

    with pdfplumber.open(file_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            pages.append(text)

            # 识别图表标题
            for m in re.finditer(r"(图表?\s*\d+[：:].+?)(?:\n|$)", text):
                chart_captions.append((i + 1, m.group(1).strip()))

    return ResearchReport(
        file_path=file_path,
        title=title,
        stock_name=meta.get("stock_name", ""),
        stock_code=meta.get("stock_code", ""),
        org_name=meta.get("org_name", ""),
        publish_date=meta.get("publish_date", ""),
        industry=meta.get("industry", "中药"),
        is_individual=is_individual,
        pages=pages,
        chart_captions=chart_captions,
    )


if __name__ == "__main__":
    reports = parse_research_reports()
    for r in reports:
        print(f"  {r.title[:40]}...  pages={len(r.pages)}  charts={len(r.chart_captions)}")
        for page_num, cap in r.chart_captions[:3]:
            print(f"    [p{page_num}] {cap}")
