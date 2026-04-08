"""
消融实验管理器：系统化对比各设计选择的影响。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from config import EVAL_DATA_DIR


@dataclass
class AblationConfig:
    name: str
    description: str
    enabled_features: dict[str, bool]


@dataclass
class AblationResult:
    config_name: str
    metrics: dict
    duration_ms: float = 0


# 消融矩阵定义
ABLATION_MATRIX = {
    "A1_template_only": AblationConfig(
        "A1: 纯规则模板", "不使用LLM兜底的纯模板提取",
        {"template_rules": True, "llm_fallback": False},
    ),
    "A1_template_llm": AblationConfig(
        "A1: 模板+LLM", "模板规则+LLM兜底",
        {"template_rules": True, "llm_fallback": True},
    ),
    "A2_full_schema": AblationConfig(
        "A2: 全Schema", "不做领域缩小，全schema送入LLM",
        {"domain_narrowing": False},
    ),
    "A2_narrow_schema": AblationConfig(
        "A2: 领域缩小", "先缩小到相关表再生成SQL",
        {"domain_narrowing": True},
    ),
    "A3_no_few_shot": AblationConfig(
        "A3: 无few-shot", "不使用few-shot示例",
        {"few_shot": False},
    ),
    "A3_with_few_shot": AblationConfig(
        "A3: 有few-shot", "使用动态few-shot",
        {"few_shot": True},
    ),
    "A4_no_error_fix": AblationConfig(
        "A4: 无错误回灌", "SQL出错不修复",
        {"error_feedback": False},
    ),
    "A4_with_error_fix": AblationConfig(
        "A4: 3轮回灌", "SQL出错回灌修复最多3轮",
        {"error_feedback": True},
    ),
    "A5_dense_only": AblationConfig(
        "A5: 纯Dense", "仅用FAISS dense检索",
        {"dense": True, "bm25": False, "rrf": False},
    ),
    "A5_bm25_only": AblationConfig(
        "A5: 纯BM25", "仅用BM25检索",
        {"dense": False, "bm25": True, "rrf": False},
    ),
    "A5_rrf": AblationConfig(
        "A5: Dense+BM25+RRF", "混合检索+RRF融合",
        {"dense": True, "bm25": True, "rrf": True},
    ),
    "A6_no_reranker": AblationConfig(
        "A6: 无Reranker", "不使用BGE-Reranker精排",
        {"reranker": False},
    ),
    "A6_with_reranker": AblationConfig(
        "A6: BGE-Reranker", "使用BGE-Reranker精排",
        {"reranker": True},
    ),
    "A8_direct_nl2sql": AblationConfig(
        "A8: 直接NL→SQL", "不使用Semantic IR中间表示",
        {"semantic_ir": False},
    ),
    "A8_semantic_ir": AblationConfig(
        "A8: Semantic IR", "使用Semantic IR编译式SQL生成",
        {"semantic_ir": True},
    ),
    "A9_no_ontology": AblationConfig(
        "A9: 无指标本体", "不使用metric_ontology",
        {"metric_ontology": False},
    ),
    "A9_with_ontology": AblationConfig(
        "A9: 有指标本体", "使用metric_ontology做别名映射",
        {"metric_ontology": True},
    ),
    "A10_no_period_compiler": AblationConfig(
        "A10: 无期间编译器", "不使用period_compiler",
        {"period_compiler": False},
    ),
    "A10_with_period_compiler": AblationConfig(
        "A10: 有期间编译器", "使用period_compiler编译时间",
        {"period_compiler": True},
    ),
}


def run_ablation(
    config_name: str,
    eval_func: Callable[[AblationConfig], dict],
) -> AblationResult:
    """运行单个消融实验。"""
    config = ABLATION_MATRIX.get(config_name)
    if config is None:
        return AblationResult(config_name, {"error": "unknown config"})

    start = time.time()
    metrics = eval_func(config)
    duration = (time.time() - start) * 1000

    return AblationResult(
        config_name=config.name,
        metrics=metrics,
        duration_ms=round(duration, 1),
    )


def run_ablation_group(
    group_prefix: str,
    eval_func: Callable[[AblationConfig], dict],
) -> list[AblationResult]:
    """运行一组消融实验（如 A5 的三种检索方式）。"""
    results = []
    for name, config in ABLATION_MATRIX.items():
        if name.startswith(group_prefix):
            result = run_ablation(name, eval_func)
            results.append(result)
    return results


def format_ablation_report(results: list[AblationResult]) -> str:
    """格式化消融实验报告。"""
    lines = ["消融实验结果", "=" * 60]
    for r in results:
        lines.append(f"\n{r.config_name} ({r.duration_ms:.0f}ms):")
        for k, v in r.metrics.items():
            if isinstance(v, float):
                lines.append(f"  {k}: {v:.4f}")
            else:
                lines.append(f"  {k}: {v}")
    return "\n".join(lines)
