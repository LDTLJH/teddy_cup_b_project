"""结果导出到 Excel (result_2.xlsx / result_3.xlsx)。"""

from __future__ import annotations

import json
import pandas as pd
from pathlib import Path
from typing import Optional
from config import PROJECT_ROOT


def export_task2_results(results: list[dict], output_path: Path | None = None):
    """
    导出任务二结果到 result_2.xlsx。
    每条 result 包含: question_id, question, answer, analysis, chart_path
    """
    if output_path is None:
        output_path = PROJECT_ROOT / "result_2.xlsx"

    rows = []
    for r in results:
        rows.append({
            "问题编号": r.get("question_id", ""),
            "问题": r.get("question", ""),
            "答案": r.get("answer", ""),
            "分析结论": r.get("analysis", ""),
            "可视化路径": r.get("chart_path", ""),
        })

    df = pd.DataFrame(rows)
    df.to_excel(output_path, index=False, engine="openpyxl")
    return output_path


def export_task3_results(results: list[dict], output_path: Path | None = None):
    """
    导出任务三结果到 result_3.xlsx。
    每条 result 包含: question_id, question, answer, analysis, chart_path, references
    """
    if output_path is None:
        output_path = PROJECT_ROOT / "result_3.xlsx"

    rows = []
    for r in results:
        refs = r.get("references", [])
        refs_str = json.dumps(refs, ensure_ascii=False) if refs else ""
        rows.append({
            "问题编号": r.get("question_id", ""),
            "问题": r.get("question", ""),
            "答案": r.get("answer", ""),
            "分析结论": r.get("analysis", ""),
            "可视化路径": r.get("chart_path", ""),
            "references": refs_str,
        })

    df = pd.DataFrame(rows)
    df.to_excel(output_path, index=False, engine="openpyxl")
    return output_path
