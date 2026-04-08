"""
提取准确率评测：字段级 Precision / Recall / F1。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from config import EVAL_DATA_DIR


def load_golden_data(path: Optional[Path] = None) -> dict:
    """加载人工标注的 golden data。"""
    if path is None:
        path = EVAL_DATA_DIR / "extract_golden.json"
    if not path.exists():
        return {}
    with open(path) as f:
        return json.load(f)


def evaluate_extraction(
    predicted: dict[str, Optional[float]],
    golden: dict[str, Optional[float]],
    tolerance: float = 0.01,
) -> dict:
    """
    评测单条记录的提取准确率。
    predicted / golden: {field_name: value}
    """
    golden_fields = {k for k, v in golden.items() if v is not None}
    pred_fields = {k for k, v in predicted.items() if v is not None}

    # True positives: 预测字段存在且值正确
    tp = 0
    fp = 0
    fn = 0
    value_errors = []

    for field in golden_fields:
        if field in pred_fields:
            g_val = golden[field]
            p_val = predicted[field]
            if g_val is not None and p_val is not None:
                if abs(float(g_val) - float(p_val)) / max(abs(float(g_val)), 1e-6) <= tolerance:
                    tp += 1
                else:
                    fp += 1
                    value_errors.append({
                        "field": field,
                        "expected": g_val,
                        "actual": p_val,
                    })
            else:
                tp += 1
        else:
            fn += 1

    for field in pred_fields - golden_fields:
        fp += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "value_errors": value_errors,
    }


def batch_evaluate(
    predictions: list[dict],
    goldens: list[dict],
) -> dict:
    """批量评测。"""
    all_results = []
    total_tp, total_fp, total_fn = 0, 0, 0

    for pred, gold in zip(predictions, goldens):
        result = evaluate_extraction(pred, gold)
        all_results.append(result)
        total_tp += result["tp"]
        total_fp += result["fp"]
        total_fn += result["fn"]

    macro_p = sum(r["precision"] for r in all_results) / len(all_results) if all_results else 0
    macro_r = sum(r["recall"] for r in all_results) / len(all_results) if all_results else 0
    micro_p = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0
    micro_r = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0

    return {
        "macro_precision": round(macro_p, 4),
        "macro_recall": round(macro_r, 4),
        "micro_precision": round(micro_p, 4),
        "micro_recall": round(micro_r, 4),
        "micro_f1": round(2 * micro_p * micro_r / (micro_p + micro_r) if (micro_p + micro_r) > 0 else 0, 4),
        "total_records": len(all_results),
        "total_tp": total_tp,
        "total_fp": total_fp,
        "total_fn": total_fn,
    }
