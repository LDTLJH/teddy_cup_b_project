"""
评测主入口：运行各级评测 + 消融实验。
"""

from __future__ import annotations

import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import EVAL_DATA_DIR, RESULT_DIR
from src.eval.extract_eval import evaluate_extraction, batch_evaluate
from src.eval.sql_eval import evaluate_sql, batch_evaluate_sql
from src.eval.rag_eval import evaluate_retrieval
from src.eval.e2e_eval import batch_evaluate_e2e
from src.eval.ablation import ABLATION_MATRIX, format_ablation_report


def demo_extract_eval():
    """演示提取评测。"""
    print("\n=== 提取准确率评测 (Demo) ===")

    golden = {
        "total_operating_revenue": 58546.18,
        "net_profit": 7360.05,
        "operating_profit": 4901.91,
        "total_profit": 4203.93,
    }
    predicted = {
        "total_operating_revenue": 58546.18,
        "net_profit": 7360.05,
        "operating_profit": 4901.91,
        "total_profit": 4203.93,
        "operating_expense_selling_expenses": 35365.65,
    }

    result = evaluate_extraction(predicted, golden)
    print(f"  P={result['precision']:.4f}  R={result['recall']:.4f}  F1={result['f1']:.4f}")
    print(f"  TP={result['tp']}  FP={result['fp']}  FN={result['fn']}")


def demo_sql_eval():
    """演示 SQL 评测。"""
    print("\n=== SQL 正确率评测 (Demo) ===")

    eval_result = evaluate_sql(
        predicted_sql="SELECT total_profit FROM income_sheet WHERE stock_abbr='金花股份' AND report_period='2025Q3'",
        predicted_result=[{"total_profit": 3140.19}],
        golden_sql="SELECT total_profit FROM income_sheet WHERE stock_abbr='金花股份' AND report_period='2025Q3'",
        golden_result=[{"total_profit": 3140.19}],
    )
    print(f"  执行成功: {eval_result['execution_success']}")
    print(f"  结果一致性: {eval_result['result_consistency']:.4f}")


def demo_retrieval_eval():
    """演示检索评测。"""
    print("\n=== 检索质量评测 (Demo) ===")

    queries = [
        {
            "query": "华润三九收入增长原因",
            "retrieved": ["chunk_1", "chunk_5", "chunk_3", "chunk_2", "chunk_4"],
            "relevant": ["chunk_1", "chunk_3"],
        },
    ]
    result = evaluate_retrieval(queries, k=5)
    print(f"  Recall@5={result['recall@5']:.4f}")
    print(f"  MRR={result['mrr']:.4f}")
    print(f"  nDCG@5={result['ndcg@5']:.4f}")


def show_ablation_matrix():
    """展示消融矩阵。"""
    print("\n=== 消融实验矩阵 ===")
    for name, config in sorted(ABLATION_MATRIX.items()):
        features = ", ".join(f"{k}={v}" for k, v in config.enabled_features.items())
        print(f"  {name:30s} | {config.name:20s} | {features}")


def main():
    """主流程。"""
    print("=" * 60)
    print("评测与消融框架")
    print("=" * 60)

    demo_extract_eval()
    demo_sql_eval()
    demo_retrieval_eval()
    show_ablation_matrix()

    print(f"\n{'='*60}")
    print("评测框架就绪。")
    print("使用方法:")
    print("  1. 在 eval_data/ 下放置 golden data JSON")
    print("  2. 运行 python run_eval.py 执行评测")
    print("  3. 消融实验需要配合具体任务执行")


if __name__ == "__main__":
    main()
