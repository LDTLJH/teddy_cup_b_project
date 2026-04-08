"""
BGE-Reranker 精排模块。
"""

from __future__ import annotations

from typing import Optional

from src.task3_enhanced.report_parser import ReportChunk
from config import BGE_RERANKER_MODEL, RAG_TOP_K_RERANK


class Reranker:
    def __init__(self, model_name: str = BGE_RERANKER_MODEL):
        self.model_name = model_name
        self._model = None

    def _load_model(self):
        if self._model is None:
            try:
                from FlagEmbedding import FlagReranker
                self._model = FlagReranker(self.model_name, use_fp16=True)
                print(f"[Reranker] 已加载 {self.model_name}")
            except Exception as e:
                print(f"[Reranker] 加载失败: {e}, 使用pass-through")
                self._model = "fallback"

    def rerank(
        self,
        query: str,
        candidates: list[tuple[ReportChunk, float]],
        top_k: int = RAG_TOP_K_RERANK,
    ) -> list[tuple[ReportChunk, float]]:
        """对候选 chunk 精排。"""
        if not candidates:
            return []

        self._load_model()

        if self._model == "fallback":
            return candidates[:top_k]

        pairs = [[query, c.text] for c, _ in candidates]
        scores = self._model.compute_score(pairs)
        if isinstance(scores, float):
            scores = [scores]

        scored = list(zip(candidates, scores))
        scored.sort(key=lambda x: x[1], reverse=True)

        results = []
        for (chunk, orig_score), rerank_score in scored[:top_k]:
            results.append((chunk, float(rerank_score)))

        return results
