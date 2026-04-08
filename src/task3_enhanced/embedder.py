"""
BGE-M3 embedding 模块：生成 dense 向量。

对于小数据集（50-80 个chunk），直接用 FAISS IndexFlatIP 精确搜索。
"""

from __future__ import annotations

import os
import numpy as np
from typing import Optional

from config import BGE_M3_MODEL


class Embedder:
    def __init__(self, model_name: str = BGE_M3_MODEL):
        self.model_name = model_name
        self._model = None

    def _load_model(self):
        """延迟加载模型。"""
        if self._model is None:
            try:
                from FlagEmbedding import BGEM3FlagModel
                self._model = BGEM3FlagModel(self.model_name, use_fp16=True)
                print(f"[Embedder] 已加载 {self.model_name}")
            except Exception as e:
                print(f"[Embedder] BGE-M3 加载失败: {e}")
                print("[Embedder] 回退到简单词向量方案")
                self._model = "fallback"

    def encode(self, texts: list[str]) -> np.ndarray:
        """批量编码文本为 dense 向量。"""
        self._load_model()

        if self._model == "fallback":
            return self._fallback_encode(texts)

        output = self._model.encode(
            texts,
            batch_size=16,
            max_length=512,
            return_dense=True,
            return_sparse=False,
            return_colbert_vecs=False,
        )
        vectors = output["dense_vecs"]
        if isinstance(vectors, list):
            vectors = np.array(vectors)
        # L2 归一化，用于 inner product 近似余弦相似度
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1
        vectors = vectors / norms
        return vectors.astype(np.float32)

    def encode_query(self, query: str) -> np.ndarray:
        """编码查询。"""
        return self.encode([query])[0]

    @staticmethod
    def _fallback_encode(texts: list[str]) -> np.ndarray:
        """简单的词袋向量化，作为没有 BGE-M3 时的后备方案。"""
        dim = 256
        vectors = np.zeros((len(texts), dim), dtype=np.float32)
        for i, text in enumerate(texts):
            for j, ch in enumerate(text[:dim]):
                vectors[i][j % dim] += ord(ch) / 65536.0
            norm = np.linalg.norm(vectors[i])
            if norm > 0:
                vectors[i] /= norm
        return vectors
