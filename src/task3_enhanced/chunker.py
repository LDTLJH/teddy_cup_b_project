"""
语义分块器：将研报文本按语义分块，附加元数据标签。
"""

from __future__ import annotations

from src.task3_enhanced.report_parser import ResearchReport, ReportChunk
from config import RAG_CHUNK_SIZE, RAG_CHUNK_OVERLAP


def chunk_report(report: ResearchReport) -> list[ReportChunk]:
    """将研报分块，每个 chunk 带元数据。"""
    chunks = []
    chunk_idx = 0

    for page_idx, page_text in enumerate(report.pages):
        page_text = page_text.strip()
        if not page_text or len(page_text) < 20:
            continue

        page_chunks = _split_text(page_text, RAG_CHUNK_SIZE, RAG_CHUNK_OVERLAP)
        for text in page_chunks:
            if len(text.strip()) < 20:
                continue

            chunks.append(ReportChunk(
                text=text.strip(),
                source_file=report.file_path,
                page=page_idx + 1,
                chunk_idx=chunk_idx,
                stock_name=report.stock_name,
                stock_code=report.stock_code,
                industry=report.industry,
                org_name=report.org_name,
                publish_date=report.publish_date,
                title=report.title,
                chunk_type="text",
                is_individual=report.is_individual,
            ))
            chunk_idx += 1

    # 图表标题作为独立 chunk
    for page_num, caption in report.chart_captions:
        chunks.append(ReportChunk(
            text=caption,
            source_file=report.file_path,
            page=page_num,
            chunk_idx=chunk_idx,
            stock_name=report.stock_name,
            stock_code=report.stock_code,
            industry=report.industry,
            org_name=report.org_name,
            publish_date=report.publish_date,
            title=report.title,
            chunk_type="chart_caption",
            is_individual=report.is_individual,
        ))
        chunk_idx += 1

    return chunks


def _split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """按字符数分块，尽量在句子边界切分。"""
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        if end >= len(text):
            chunks.append(text[start:])
            break

        # 找最近的句子边界
        best_end = end
        for sep in ["。", "；", "\n", "，", "、"]:
            pos = text.rfind(sep, start + chunk_size // 2, end + 50)
            if pos > start:
                best_end = pos + 1
                break

        chunks.append(text[start:best_end])
        start = best_end - overlap

    return chunks


def chunk_all_reports(reports: list[ResearchReport]) -> list[ReportChunk]:
    """批量分块所有研报。"""
    all_chunks = []
    for report in reports:
        all_chunks.extend(chunk_report(report))
    print(f"[Chunker] 共生成 {len(all_chunks)} 个chunk")
    return all_chunks
