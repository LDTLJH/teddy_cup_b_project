"""
检索质量评测：Recall@K, MRR, nDCG。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Optional

from config import EVAL_DATA_DIR


def load_rag_golden(path: Optional[Path] = None) -> list[dict]:
    """加载 RAG 评测基准。"""
    if path is None:
        path = EVAL_DATA_DIR / "rag_golden.json"
    if not path.exists():
        return []
    with open(path) as f:
        return json.load(f)


def recall_at_k(
    retrieved_ids: list[str],
    relevant_ids: set[str],
    k: int = 5,
) -> float:
    """Recall@K。"""
    if not relevant_ids:
        return 0.0
    top_k = set(retrieved_ids[:k])
    return len(top_k & relevant_ids) / len(relevant_ids)


def mrr(
    retrieved_ids: list[str],
    relevant_ids: set[str],
) -> float:
    """Mean Reciprocal Rank。"""
    for i, rid in enumerate(retrieved_ids):
        if rid in relevant_ids:
            return 1.0 / (i + 1)
    return 0.0


def ndcg_at_k(
    retrieved_ids: list[str],
    relevant_ids: set[str],
    k: int = 5,
) -> float:
    """Normalized Discounted Cumulative Gain @ K。"""
    dcg = 0.0
    for i, rid in enumerate(retrieved_ids[:k]):
        rel = 1.0 if rid in relevant_ids else 0.0
        dcg += rel / math.log2(i + 2)

    # Ideal DCG
    ideal_rels = sorted([1.0] * min(len(relevant_ids), k) + [0.0] * max(0, k - len(relevant_ids)), reverse=True)
    idcg = sum(r / math.log2(i + 2) for i, r in enumerate(ideal_rels))

    return dcg / idcg if idcg > 0 else 0.0


def evaluate_retrieval(
    queries: list[dict],
    k: int = 5,
) -> dict:
    """
    批量评测检索质量。
    queries: [{"query": str, "retrieved": [chunk_id], "relevant": [chunk_id]}]
    """
    recalls = []
    mrrs = []
    ndcgs = []

    for q in queries:
        relevant = set(q.get("relevant", []))
        retrieved = q.get("retrieved", [])

        recalls.append(recall_at_k(retrieved, relevant, k))
        mrrs.append(mrr(retrieved, relevant))
        ndcgs.append(ndcg_at_k(retrieved, relevant, k))

    n = len(queries) or 1
    return {
        f"recall@{k}": round(sum(recalls) / n, 4),
        "mrr": round(sum(mrrs) / n, 4),
        f"ndcg@{k}": round(sum(ndcgs) / n, 4),
        "total_queries": len(queries),
    }
