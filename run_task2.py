"""
任务二主入口：回答 B1001/B1002 问题，生成 result_2.xlsx 和图表。
"""

from __future__ import annotations

import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import openpyxl
import pandas as pd
from pathlib import Path

from config import PROJECT_ROOT, DATA_DIR, RESULT_DIR
from src.task2_assistant.assistant import FinancialAssistant
from src.task2_assistant.llm_client import LLMClient
from src.utils.excel_export import export_task2_results


def load_questions() -> list[dict]:
    """加载附件4中的问题。"""
    path = DATA_DIR / "附件4：问题汇总.xlsx"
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


def main(use_db: bool = False):
    """主流程。"""
    print("=" * 60)
    print("任务二：智能问数助手 — 回答 B1001/B1002")
    print("=" * 60)

    llm_client = LLMClient() if os.getenv("DASHSCOPE_API_KEY") else None
    assistant = FinancialAssistant(llm_client)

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

            print(f"    SQL: {result['sql'][:100]}..." if result['sql'] else "    SQL: (无)")
            print(f"    答案: {result['answer'][:100]}...")
            if result['chart_path']:
                print(f"    图表: {result['chart_path']}")

            turn_results.append(result)

        # 合并多轮结果
        combined = {
            "question_id": q["question_id"],
            "question": " → ".join(t["Q"] for t in q["turns"]),
            "answer": "\n".join(r["answer"] for r in turn_results),
            "analysis": "\n".join(r["analysis"] for r in turn_results if r["analysis"]),
            "chart_path": next((r["chart_path"] for r in turn_results if r["chart_path"]), ""),
        }
        all_results.append(combined)

    # 导出 Excel
    output_path = export_task2_results(all_results)
    print(f"\n结果已导出: {output_path}")


if __name__ == "__main__":
    db_mode = "--db" in sys.argv
    main(use_db=db_mode)
