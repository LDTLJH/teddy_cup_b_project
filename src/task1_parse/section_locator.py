"""章节定位器：在PDF中定位各财务报表的起止页。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import pdfplumber

from src.task1_parse.template_library import TableTemplate


@dataclass
class SectionRange:
    section_name: str
    start_page: int       # 0-based
    end_page: int         # 0-based, inclusive
    anchor_found: str     # 实际匹配到的锚点词


def locate_sections(
    pdf_path: str,
    templates: list[TableTemplate],
    page_range: tuple[int, int] | None = None,
) -> dict[str, SectionRange]:
    """
    在 PDF 中搜索模板中的锚点词，返回每种表类型的页码范围。

    对于季报(~11页)，直接全文扫描。
    对于年报，可指定 page_range 缩小搜索范围。
    """
    results: dict[str, SectionRange] = {}

    with pdfplumber.open(pdf_path) as pdf:
        n_pages = len(pdf.pages)
        start_p = page_range[0] if page_range else 0
        end_p = page_range[1] if page_range else n_pages - 1

        page_texts: list[tuple[int, str]] = []
        for i in range(start_p, min(end_p + 1, n_pages)):
            text = pdf.pages[i].extract_text() or ""
            page_texts.append((i, text))

    # 对每种表类型，找到首次出现锚点词的页码
    anchor_hits: list[tuple[str, str, int]] = []   # (table_type, anchor, page_idx)

    for tmpl in templates:
        for anchor in tmpl.anchor_keywords:
            for page_idx, text in page_texts:
                if anchor in text:
                    anchor_hits.append((tmpl.table_type, anchor, page_idx))
                    break
            else:
                continue
            break

    anchor_hits.sort(key=lambda x: x[2])

    for idx, (ttype, anchor, start) in enumerate(anchor_hits):
        if idx + 1 < len(anchor_hits):
            end = anchor_hits[idx + 1][2] - 1
        else:
            end = end_p
        end = max(end, start)

        results[ttype] = SectionRange(
            section_name=ttype,
            start_page=start,
            end_page=end,
            anchor_found=anchor,
        )

    return results


def find_financial_section_start(pdf_path: str) -> int:
    """
    对年报/半年报，找到"财务报告"或"财务报表"章节的起始页。
    用于缩小搜索范围避免扫描全部 200+ 页。
    """
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            if re.search(r"第.{1,3}节\s*财务报告", text) or "财务报表" in text[:100]:
                return i
            if "合并资产负债表" in text:
                return max(0, i - 1)
    return 0
