"""
SQL 评测：执行正确率 + 结果一致性。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from config import EVAL_DATA_DIR


def load_sql_golden(path: Optional[Path] = None) -> list[dict]:
    """加载 SQL 评测基准。"""
    if path is None:
        path = EVAL_DATA_DIR / "sql_golden.json"
    if not path.exists():
        return []
    with open(path) as f:
        return json.load(f)


def evaluate_sql(
    predicted_sql: str,
    predicted_result: list[dict],
    golden_sql: str,
    golden_result: list[dict],
) -> dict:
    """评测单条 SQL 查询。"""
    # 执行正确性（结果非空）
    execution_success = len(predicted_result) > 0

    # 结果一致性
    if golden_result and predicted_result:
        consistency = _compare_results(predicted_result, golden_result)
    elif not golden_result and not predicted_result:
        consistency = 1.0
    else:
        consistency = 0.0

    return {
        "execution_success": execution_success,
        "result_consistency": round(consistency, 4),
        "predicted_sql": predicted_sql,
        "predicted_rows": len(predicted_result),
        "golden_rows": len(golden_result),
    }


def _compare_results(
    predicted: list[dict],
    golden: list[dict],
    tolerance: float = 0.01,
) -> float:
    """比较两个查询结果集的一致性。"""
    if not predicted or not golden:
        return 0.0

    common_keys = set(predicted[0].keys()) & set(golden[0].keys())
    if not common_keys:
        return 0.0

    matches = 0
    total = 0
    for g_row in golden:
        for p_row in predicted:
            row_match = True
            for key in common_keys:
                g_val = g_row.get(key)
                p_val = p_row.get(key)
                if g_val is None and p_val is None:
                    continue
                if g_val is None or p_val is None:
                    row_match = False
                    break
                try:
                    if abs(float(g_val) - float(p_val)) / max(abs(float(g_val)), 1e-6) > tolerance:
                        row_match = False
                        break
                except (ValueError, TypeError):
                    if str(g_val) != str(p_val):
                        row_match = False
                        break
            if row_match:
                matches += 1
                break
        total += 1

    return matches / total if total > 0 else 0.0


def batch_evaluate_sql(
    evaluations: list[dict],
) -> dict:
    """批量 SQL 评测汇总。"""
    n = len(evaluations)
    if n == 0:
        return {}

    exec_rate = sum(1 for e in evaluations if e["execution_success"]) / n
    avg_consistency = sum(e["result_consistency"] for e in evaluations) / n

    return {
        "execution_success_rate": round(exec_rate, 4),
        "avg_result_consistency": round(avg_consistency, 4),
        "total_queries": n,
    }
