"""
任务三主入口：回答 B2001-B2003 问题，生成 result_3.xlsx 和图表。
"""

from __future__ import annotations

import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import openpyxl
from pathlib import Path

from config import PROJECT_ROOT, DATA_DIR, RESULT_DIR
from src.task2_assistant.llm_client import LLMClient
from src.task3_enhanced.report_parser import parse_research_reports
from src.task3_enhanced.chunker import chunk_all_reports
from src.task3_enhanced.index_builder import HybridIndex
from src.task3_enhanced.enhanced_assistant import EnhancedAssistant
from src.utils.excel_export import export_task3_results


def load_questions() -> list[dict]:
    """加载附件6中的问题。"""
    path = DATA_DIR / "附件6：问题汇总.xlsx"
    wb = openpyxl.load_workbook(path)
    ws = wb.active

    questions = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        qid = str(row[0])
        qtype = str(row[1])
        q_json = json.loads(row[2])
        questions.append({
            "question_id": qid,
            "question_type": qtype,
            "turns": q_json,
        })
    return questions


def build_knowledge_base() -> HybridIndex:
    """构建研报知识库。"""
    print("=" * 40)
    print("构建研报知识库...")

    # 尝试从缓存加载
    index = HybridIndex()
    if index.load():
        return index

    # 从头构建
    reports = parse_research_reports()
    chunks = chunk_all_reports(reports)
    index.build(chunks)
    index.save()

    return index


def main(use_db: bool = False, skip_index: bool = False):
    """主流程。"""
    print("=" * 60)
    print("任务三：增强版智能问数助手 — 回答 B2001-B2003")
    print("=" * 60)

    llm_client = LLMClient() if os.getenv("DASHSCOPE_API_KEY") else None

    # 构建知识库
    if skip_index:
        index = None
        print("[SKIP] 跳过知识库构建")
    else:
        try:
            index = build_knowledge_base()
        except Exception as e:
            print(f"[WARN] 知识库构建失败: {e}, 继续无RAG模式")
            index = None

    assistant = EnhancedAssistant(llm_client, index)

    questions = load_questions()
    all_results = []

    for q in questions:
        print(f"\n{'='*40}")
        print(f"问题 {q['question_id']} ({q['question_type']})")
        assistant.reset()

        turn_results = []
        for ti, turn in enumerate(q["turns"]):
            question_text = turn["Q"]
            print(f"  轮次 {ti+1}: {question_text}")

            result = assistant.answer(
                question_text,
                question_id=f"{q['question_id']}_T{ti+1}",
                use_db=use_db,
            )

            print(f"    答案: {result['answer'][:100]}...")
            if result.get("references"):
                print(f"    引用: {len(result['references'])} 条")
            if result.get("claims"):
                print(f"    断言: {len(result['claims'])} 条")

            turn_results.append(result)

        # 合并多轮结果
        combined = {
            "question_id": q["question_id"],
            "question": " → ".join(t["Q"] for t in q["turns"]),
            "answer": "\n".join(r["answer"] for r in turn_results),
            "analysis": "\n".join(r.get("analysis", "") for r in turn_results if r.get("analysis")),
            "chart_path": next((r["chart_path"] for r in turn_results if r.get("chart_path")), ""),
            "references": [],
        }
        for r in turn_results:
            combined["references"].extend(r.get("references", []))

        all_results.append(combined)

    # 导出 Excel
    output_path = export_task3_results(all_results)
    print(f"\n结果已导出: {output_path}")


if __name__ == "__main__":
    db_mode = "--db" in sys.argv
    skip_idx = "--skip-index" in sys.argv
    main(use_db=db_mode, skip_index=skip_idx)
