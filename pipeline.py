"""
统一 Pipeline：串联 Task1(解析入库) → Task2(问答) → Task3(增强问答) 全流程。

数据流:
  PDF文件 ─→ [report_registry] ─→ [template_library + section_locator]
         ─→ [cell_extractor] ─→ CellProvenance列表
         ─→ [data_validator] ─→ ValidationReport
         ─→ [db_loader] ─→ MySQL
                                    ↓
  用户问题 ─→ [query_ir] ─→ QueryIR{company,metrics,periods}
          ─→ [sql_compiler] ─→ SQL字符串
          ─→ [sql_executor] ─→ list[dict] 查询结果
          ─→ [visualizer] ─→ chart_path
          ─→ [analyzer] ─→ 分析文本
          ─→ result_2.xlsx
                                    ↓
  研报PDF ─→ [report_parser] ─→ [chunker] ─→ [embedder + index_builder]
         ─→ HybridIndex{FAISS,BM25}
                                    ↓
  用户问题 ─→ [query_router] ─→ route(sql/rag/hybrid)
          ─→ [multi_intent] ─→ SubTask DAG
          ─→ [retriever + reranker] ─→ ranked chunks
          ─→ [claim_evidence_aligner] ─→ references
          ─→ result_3.xlsx

用法:
  python pipeline.py                    # 全流程 dry-run（不需要DB和LLM）
  python pipeline.py --db               # 含DB写入
  python pipeline.py --task1-only       # 仅任务一
  python pipeline.py --task2-only       # 仅任务二
  python pipeline.py --task3-only       # 仅任务三
"""

from __future__ import annotations

import sys
import os
import json
import time
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import PROJECT_ROOT, DATA_DIR, RESULT_DIR


# ═══════════════════════════════════════════════════════════
#  Pipeline 数据容器：各阶段的中间产物
# ═══════════════════════════════════════════════════════════

@dataclass
class Task1Result:
    """任务一产出：每份报告提取的记录和溯源信息。"""
    total_reports: int = 0
    processed_reports: int = 0
    records: list[dict] = field(default_factory=list)       # [{table, stock_code, period, record_dict, cells_count, warnings, errors}]
    errors: list[str] = field(default_factory=list)


@dataclass
class Task2Result:
    """任务二产出：问答结果列表。"""
    results: list[dict] = field(default_factory=list)       # [{question_id, question, answer, analysis, chart_path, sql, data}]
    excel_path: str = ""


@dataclass
class Task3Result:
    """任务三产出：增强问答结果列表。"""
    results: list[dict] = field(default_factory=list)       # [{question_id, question, answer, analysis, chart_path, references, claims}]
    excel_path: str = ""
    kb_chunk_count: int = 0


@dataclass
class PipelineResult:
    """Pipeline 总产出。"""
    task1: Optional[Task1Result] = None
    task2: Optional[Task2Result] = None
    task3: Optional[Task3Result] = None
    elapsed_seconds: float = 0


# ═══════════════════════════════════════════════════════════
#  Stage 1: 财报解析入库
# ═══════════════════════════════════════════════════════════

def run_stage1(use_db: bool = False) -> Task1Result:
    """
    Stage 1: PDF → 报告注册 → 模板定位 → 单元格提取 → 校验 → (入库)
    """
    from src.task1_parse.report_registry import build_registry, get_primary_reports
    from src.task1_parse.template_library import find_template, get_table_types_for_report
    from src.task1_parse.section_locator import locate_sections, find_financial_section_start
    from src.task1_parse.cell_extractor import extract_from_pages, extract_key_indicators_from_text
    from src.task1_parse.data_validator import run_full_validation
    from src.task1_parse.db_loader import cells_to_record, insert_record, insert_provenance

    print("\n" + "═" * 60)
    print("  Stage 1: 财报PDF解析 → 结构化数据")
    print("═" * 60)

    result = Task1Result()

    registry = build_registry()
    primaries = get_primary_reports(registry)
    primaries.sort(key=lambda x: (x.stock_code, x.report_period))
    result.total_reports = len(primaries)

    for entry in primaries:
        table_types = get_table_types_for_report(entry.report_type)
        templates = [find_template(entry.exchange, entry.report_type, tt) for tt in table_types]
        templates = [t for t in templates if t is not None]

        if not templates:
            result.errors.append(f"无模板: {entry.stock_code}/{entry.report_period}")
            continue

        if entry.report_type in ("annual_full", "semi_annual_full"):
            fin_start = find_financial_section_start(entry.file_path)
            page_range = (fin_start, entry.page_count - 1)
        else:
            page_range = None

        sections = locate_sections(entry.file_path, templates, page_range)
        year = int(entry.report_period[:4])
        suffix_order = {"Q1": 1, "HY": 2, "Q3": 3, "FY": 4}
        serial = year * 10 + suffix_order.get(entry.report_period[4:], 0)

        report_ok = False
        for tmpl in templates:
            section = sections.get(tmpl.table_type)
            if section is None:
                continue

            if tmpl.table_type == "key_indicators":
                cells = extract_key_indicators_from_text(
                    entry.file_path, tmpl, section, entry.stock_code, entry.report_period)
            else:
                cells = extract_from_pages(
                    entry.file_path, tmpl, section, entry.stock_code, entry.report_period)

            if not cells:
                continue

            record = cells_to_record(cells, entry.stock_code, entry.stock_abbr,
                                     entry.report_period, year, serial)

            vr = run_full_validation(cells, record, tmpl.target_table)

            result.records.append({
                "table": tmpl.target_table,
                "stock_code": entry.stock_code,
                "period": entry.report_period,
                "fields_count": len([k for k, v in record.items() if v is not None
                                     and k not in ("serial_number", "stock_code", "stock_abbr",
                                                    "report_period", "report_year")]),
                "cells_count": len(cells),
                "warnings": len(vr.warnings),
                "errors": len(vr.errors),
                "record": record,
            })

            if use_db:
                insert_record(tmpl.target_table, record)
                insert_provenance(cells, tmpl.target_table, entry.stock_code, entry.report_period)

            report_ok = True

        if report_ok:
            result.processed_reports += 1

    print(f"  完成: {result.processed_reports}/{result.total_reports} 份报告, "
          f"{len(result.records)} 条表记录")
    return result


# ═══════════════════════════════════════════════════════════
#  Stage 2: 智能问答 (Task2)
# ═══════════════════════════════════════════════════════════

def run_stage2(use_db: bool = False) -> Task2Result:
    """
    Stage 2: 加载问题 → IR构建 → SQL编译 → 执行 → 可视化 → 导出
    """
    import openpyxl
    from src.task2_assistant.llm_client import LLMClient
    from src.task2_assistant.assistant import FinancialAssistant
    from src.utils.excel_export import export_task2_results

    print("\n" + "═" * 60)
    print("  Stage 2: 智能问答助手 (B1001/B1002)")
    print("═" * 60)

    result = Task2Result()
    llm_client = LLMClient() if os.getenv("DASHSCOPE_API_KEY") else None
    assistant = FinancialAssistant(llm_client)

    path = DATA_DIR / "附件4：问题汇总.xlsx"
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    questions = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        questions.append({
            "question_id": str(row[0]),
            "question_type": str(row[1]),
            "turns": json.loads(row[2]),
        })

    for q in questions:
        assistant.reset()
        turn_results = []
        for ti, turn in enumerate(q["turns"]):
            r = assistant.answer(turn["Q"], f"{q['question_id']}_T{ti+1}", use_db=use_db)
            turn_results.append(r)

        combined = {
            "question_id": q["question_id"],
            "question": " → ".join(t["Q"] for t in q["turns"]),
            "answer": "\n".join(r["answer"] for r in turn_results),
            "analysis": "\n".join(r["analysis"] for r in turn_results if r["analysis"]),
            "chart_path": next((r["chart_path"] for r in turn_results if r["chart_path"]), ""),
            "sql": "; ".join(r["sql"] for r in turn_results if r["sql"]),
            "data": [r["data"] for r in turn_results],
        }
        result.results.append(combined)
        print(f"  {q['question_id']}: {len(turn_results)} 轮 → SQL={bool(combined['sql'])}")

    result.excel_path = str(export_task2_results(result.results))
    print(f"  导出: {result.excel_path}")
    return result


# ═══════════════════════════════════════════════════════════
#  Stage 3: 增强问答 (Task3)
# ═══════════════════════════════════════════════════════════

def run_stage3(use_db: bool = False, skip_index: bool = False) -> Task3Result:
    """
    Stage 3: 研报知识库 → 路由 → 多意图 → 检索+精排 → 归因 → 导出
    """
    import openpyxl
    from src.task2_assistant.llm_client import LLMClient
    from src.task3_enhanced.report_parser import parse_research_reports
    from src.task3_enhanced.chunker import chunk_all_reports
    from src.task3_enhanced.index_builder import HybridIndex
    from src.task3_enhanced.enhanced_assistant import EnhancedAssistant
    from src.utils.excel_export import export_task3_results

    print("\n" + "═" * 60)
    print("  Stage 3: 增强问答助手 (B2001-B2003)")
    print("═" * 60)

    result = Task3Result()
    llm_client = LLMClient() if os.getenv("DASHSCOPE_API_KEY") else None

    index = None
    if not skip_index:
        try:
            index = HybridIndex()
            if not index.load():
                reports = parse_research_reports()
                chunks = chunk_all_reports(reports)
                result.kb_chunk_count = len(chunks)
                index.build(chunks)
                index.save()
            else:
                result.kb_chunk_count = len(index.chunks)
        except Exception as e:
            print(f"  [WARN] 知识库构建失败: {e}")
            index = None

    assistant = EnhancedAssistant(llm_client, index)

    path = DATA_DIR / "附件6：问题汇总.xlsx"
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    questions = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        questions.append({
            "question_id": str(row[0]),
            "question_type": str(row[1]),
            "turns": json.loads(row[2]),
        })

    for q in questions:
        assistant.reset()
        turn_results = []
        for ti, turn in enumerate(q["turns"]):
            r = assistant.answer(turn["Q"], f"{q['question_id']}_T{ti+1}", use_db=use_db)
            turn_results.append(r)

        combined = {
            "question_id": q["question_id"],
            "question": " → ".join(t["Q"] for t in q["turns"]),
            "answer": "\n".join(r["answer"] for r in turn_results),
            "analysis": "\n".join(r.get("analysis", "") for r in turn_results if r.get("analysis")),
            "chart_path": next((r["chart_path"] for r in turn_results if r.get("chart_path")), ""),
            "references": sum((r.get("references", []) for r in turn_results), []),
            "claims": sum((r.get("claims", []) for r in turn_results), []),
        }
        result.results.append(combined)
        print(f"  {q['question_id']}: {len(turn_results)} 轮, "
              f"refs={len(combined['references'])}, claims={len(combined['claims'])}")

    result.excel_path = str(export_task3_results(result.results))
    print(f"  导出: {result.excel_path}")
    return result


# ═══════════════════════════════════════════════════════════
#  Pipeline 主入口
# ═══════════════════════════════════════════════════════════

def run_pipeline(
    use_db: bool = False,
    skip_index: bool = False,
    task1_only: bool = False,
    task2_only: bool = False,
    task3_only: bool = False,
) -> PipelineResult:
    """运行完整 Pipeline 或单独 Stage。"""
    t0 = time.time()
    result = PipelineResult()

    run_all = not (task1_only or task2_only or task3_only)

    if run_all or task1_only:
        result.task1 = run_stage1(use_db=use_db)

    if run_all or task2_only:
        result.task2 = run_stage2(use_db=use_db)

    if run_all or task3_only:
        result.task3 = run_stage3(use_db=use_db, skip_index=skip_index)

    result.elapsed_seconds = round(time.time() - t0, 1)

    # 汇总报告
    print("\n" + "═" * 60)
    print("  Pipeline 执行汇总")
    print("═" * 60)
    if result.task1:
        t1 = result.task1
        print(f"  Task1: {t1.processed_reports}/{t1.total_reports} 报告, "
              f"{len(t1.records)} 表记录, {len(t1.errors)} 错误")
    if result.task2:
        t2 = result.task2
        print(f"  Task2: {len(t2.results)} 个问题 → {t2.excel_path}")
    if result.task3:
        t3 = result.task3
        print(f"  Task3: {len(t3.results)} 个问题, "
              f"KB={t3.kb_chunk_count} chunks → {t3.excel_path}")
    print(f"  总耗时: {result.elapsed_seconds}s")

    return result


if __name__ == "__main__":
    args = sys.argv[1:]
    run_pipeline(
        use_db="--db" in args,
        skip_index="--skip-index" in args,
        task1_only="--task1-only" in args,
        task2_only="--task2-only" in args,
        task3_only="--task3-only" in args,
    )
