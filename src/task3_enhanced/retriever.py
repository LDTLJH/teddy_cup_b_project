"""
混合检索器：metadata filter + dense + BM25 + RRF 融合。
"""

from __future__ import annotations

from typing import Optional

from src.task3_enhanced.index_builder import HybridIndex
from src.task3_enhanced.report_parser import ReportChunk
from config import RAG_TOP_K_DENSE, RAG_TOP_K_BM25


def _rrf_fuse(
    dense_results: list[tuple[int, float]],
    bm25_results: list[tuple[int, float]],
    k: int = 60,
) -> list[tuple[int, float]]:
    """
    Reciprocal Rank Fusion：合并两路检索结果。
    RRF_score(d) = sum( 1 / (k + rank_i(d)) )
    """
    scores: dict[int, float] = {}

    for rank, (idx, _) in enumerate(dense_results):
        scores[idx] = scores.get(idx, 0) + 1.0 / (k + rank + 1)

    for rank, (idx, _) in enumerate(bm25_results):
        scores[idx] = scores.get(idx, 0) + 1.0 / (k + rank + 1)

    sorted_items = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return sorted_items


def _metadata_filter(
    chunks: list[ReportChunk],
    stock_name: str = "",
    is_individual: Optional[bool] = None,
) -> set[int]:
    """元数据预过滤，返回符合条件的 chunk 索引集合。"""
    valid_indices = set()
    for i, chunk in enumerate(chunks):
        if stock_name and chunk.stock_name and stock_name not in chunk.stock_name:
            continue
        if is_individual is not None and chunk.is_individual != is_individual:
            continue
        valid_indices.add(i)
    return valid_indices


class HybridRetriever:
    def __init__(self, index: HybridIndex):
        self.index = index

    def retrieve(
        self,
        query: str,
        top_k: int = 10,
        stock_name: str = "",
        is_individual: Optional[bool] = None,
    ) -> list[tuple[ReportChunk, float]]:
        """
        混合检索：metadata filter → dense + BM25 → RRF 融合。
        """
        # 1. 元数据预过滤
        valid_indices = None
        if stock_name or is_individual is not None:
            valid_indices = _metadata_filter(
                self.index.chunks, stock_name, is_individual,
            )

        # 2. Dense 检索
        dense_results = self.index.search_dense(query, RAG_TOP_K_DENSE)
        if valid_indices is not None:
            dense_results = [(i, s) for i, s in dense_results if i in valid_indices]

        # 3. BM25 检索
        bm25_results = self.index.search_bm25(query, RAG_TOP_K_BM25)
        if valid_indices is not None:
            bm25_results = [(i, s) for i, s in bm25_results if i in valid_indices]

        # 4. RRF 融合
        fused = _rrf_fuse(dense_results, bm25_results)

        # 5. 取 top-k
        results = []
        for idx, score in fused[:top_k]:
            chunk = self.index.get_chunk(idx)
            if chunk:
                results.append((chunk, score))

        return results
