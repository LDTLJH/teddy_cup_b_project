"""
索引构建器：FAISS IndexFlatIP (dense) + BM25 (sparse)。

50-80 个向量用精确搜索即可，无需 IVF-PQ。
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Optional

import numpy as np
from rank_bm25 import BM25Okapi

from config import PROJECT_ROOT
from src.task3_enhanced.report_parser import ReportChunk
from src.task3_enhanced.embedder import Embedder

_INDEX_DIR = PROJECT_ROOT / ".index_cache"
_INDEX_DIR.mkdir(exist_ok=True)


class HybridIndex:
    def __init__(self):
        self.faiss_index = None
        self.bm25_index: Optional[BM25Okapi] = None
        self.chunks: list[ReportChunk] = []
        self.embedder = Embedder()

    def build(self, chunks: list[ReportChunk]):
        """构建双索引。"""
        self.chunks = chunks

        # Dense index (FAISS)
        texts = [c.text for c in chunks]
        print(f"[IndexBuilder] 向量化 {len(texts)} 个 chunk...")
        vectors = self.embedder.encode(texts)

        import faiss
        dim = vectors.shape[1]
        self.faiss_index = faiss.IndexFlatIP(dim)
        self.faiss_index.add(vectors)
        print(f"[IndexBuilder] FAISS IndexFlatIP 已构建, dim={dim}, n={self.faiss_index.ntotal}")

        # BM25 index
        tokenized = [list(text) for text in texts]  # 简单字符级分词
        self.bm25_index = BM25Okapi(tokenized)
        print(f"[IndexBuilder] BM25 索引已构建")

    def search_dense(self, query: str, top_k: int = 15) -> list[tuple[int, float]]:
        """Dense 检索。返回 [(chunk_idx, score)]。"""
        if self.faiss_index is None:
            return []
        qvec = self.embedder.encode_query(query).reshape(1, -1)
        scores, indices = self.faiss_index.search(qvec, top_k)
        results = []
        for idx, score in zip(indices[0], scores[0]):
            if idx >= 0:
                results.append((int(idx), float(score)))
        return results

    def search_bm25(self, query: str, top_k: int = 15) -> list[tuple[int, float]]:
        """BM25 检索。返回 [(chunk_idx, score)]。"""
        if self.bm25_index is None:
            return []
        tokenized_query = list(query)
        scores = self.bm25_index.get_scores(tokenized_query)
        top_indices = np.argsort(scores)[::-1][:top_k]
        return [(int(i), float(scores[i])) for i in top_indices if scores[i] > 0]

    def get_chunk(self, idx: int) -> Optional[ReportChunk]:
        """获取指定索引的 chunk。"""
        if 0 <= idx < len(self.chunks):
            return self.chunks[idx]
        return None

    def save(self, path: Path = _INDEX_DIR):
        """保存索引到磁盘。"""
        import faiss
        if self.faiss_index:
            faiss.write_index(self.faiss_index, str(path / "faiss.index"))
        with open(path / "chunks.pkl", "wb") as f:
            pickle.dump(self.chunks, f)
        if self.bm25_index:
            with open(path / "bm25.pkl", "wb") as f:
                pickle.dump(self.bm25_index, f)
        print(f"[IndexBuilder] 索引已保存到 {path}")

    def load(self, path: Path = _INDEX_DIR) -> bool:
        """从磁盘加载索引。"""
        try:
            import faiss
            self.faiss_index = faiss.read_index(str(path / "faiss.index"))
            with open(path / "chunks.pkl", "rb") as f:
                self.chunks = pickle.load(f)
            with open(path / "bm25.pkl", "rb") as f:
                self.bm25_index = pickle.load(f)
            print(f"[IndexBuilder] 已从 {path} 加载索引, n={len(self.chunks)}")
            return True
        except Exception as e:
            print(f"[IndexBuilder] 加载失败: {e}")
            return False
