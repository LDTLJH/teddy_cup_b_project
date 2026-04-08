"""
增强版问答助手：整合 SQL + RAG + 多意图拆解 + claim-evidence 对齐。
"""

from __future__ import annotations

import json
from typing import Optional

from src.task2_assistant.llm_client import LLMClient, get_llm_client
from src.task2_assistant.assistant import FinancialAssistant
from src.task2_assistant.query_ir import build_ir
from src.task3_enhanced.query_router import route_query
from src.task3_enhanced.multi_intent import decompose_question, topological_sort
from src.task3_enhanced.index_builder import HybridIndex
from src.task3_enhanced.retriever import HybridRetriever
from src.task3_enhanced.reranker import Reranker
from src.task3_enhanced.claim_evidence_aligner import (
    align_claims_evidence, format_references, AlignmentResult,
)
from src.task2_assistant.visualizer import generate_chart
from src.task2_assistant.analyzer import generate_analysis


class EnhancedAssistant:
    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        index: Optional[HybridIndex] = None,
    ):
        self.llm = llm_client
        self.sql_assistant = FinancialAssistant(llm_client)
        self.index = index
        self.retriever = HybridRetriever(index) if index else None
        self.reranker = Reranker()

    def answer(
        self,
        question: str,
        question_id: str = "",
        use_db: bool = True,
    ) -> dict:
        """
        回答增强版问题。
        返回: {question_id, question, answer, analysis, chart_path, references, sql, data}
        """
        # 1. 路由
        route = route_query(question, self.llm)
        print(f"  [Router] {question_id}: route={route}")

        # 2. 多意图拆解
        subtasks = decompose_question(question, self.llm)
        subtasks = topological_sort(subtasks)
        print(f"  [MultiIntent] {len(subtasks)} 个子任务")

        # 3. 按拓扑序执行
        all_answers = []
        all_data = []
        all_rag_chunks = []
        all_sql = []

        context = {}
        for task in subtasks:
            print(f"    子任务 {task.id}: [{task.task_type}] {task.description[:50]}...")

            if task.task_type in ("sql", "auto") and route in ("sql", "hybrid"):
                result = self.sql_assistant.answer(
                    task.description, f"{question_id}_sub{task.id}", use_db=use_db,
                )
                all_answers.append(result.get("answer", ""))
                all_data.extend(result.get("data", []))
                all_sql.append(result.get("sql", ""))
                context[task.id] = result

            if task.task_type in ("rag", "auto") and route in ("rag", "hybrid"):
                rag_result = self._rag_answer(task.description, question_id)
                all_answers.append(rag_result.get("answer", ""))
                all_rag_chunks.extend(rag_result.get("rag_chunks", []))
                context[task.id] = rag_result

            if task.task_type == "compute":
                dep_results = [context.get(d, {}) for d in task.deps]
                compute_result = self._compute_answer(task.description, dep_results)
                all_answers.append(compute_result)

        # 4. 合并回答
        combined_answer = "\n".join(a for a in all_answers if a)
        combined_sql = "; ".join(s for s in all_sql if s)

        # 5. IR 用于图表
        ir = build_ir(question, self.llm)

        # 6. 图表
        chart_path = ""
        if all_data and ir.need_chart:
            metric_field = ir.resolved_metrics[0]["field"] if ir.resolved_metrics else ""
            metric_label = ir.resolved_metrics[0].get("canonical_name", "") if ir.resolved_metrics else ""
            title = f"{', '.join(ir.company)} - {metric_label}" if ir.company else metric_label
            chart_path = generate_chart(
                all_data, title=title,
                chart_type=ir.chart_type_hint,
                question_id=question_id,
                metric_field=metric_field,
                metric_label=metric_label,
            )

        # 7. 分析结论
        metric_field = ir.resolved_metrics[0]["field"] if ir.resolved_metrics else ""
        analysis = generate_analysis(all_data, question, metric_field, self.llm)

        # 8. Claim-Evidence 对齐
        alignment = align_claims_evidence(
            combined_answer,
            sql_results=all_data if all_data else None,
            sql_used=combined_sql,
            rag_chunks=all_rag_chunks if all_rag_chunks else None,
            llm_client=self.llm,
        )
        references = format_references(alignment)

        return {
            "question_id": question_id,
            "question": question,
            "answer": combined_answer,
            "analysis": analysis,
            "chart_path": chart_path,
            "references": references,
            "sql": combined_sql,
            "data": all_data,
            "claims": [{"claim_id": c.claim_id, "text": c.text, "type": c.claim_type}
                        for c in alignment.claims],
        }

    def _rag_answer(self, question: str, question_id: str) -> dict:
        """纯 RAG 回答。"""
        if not self.retriever:
            return {"answer": "RAG 索引未构建。", "rag_chunks": []}

        # 检索
        candidates = self.retriever.retrieve(question, top_k=10)

        # 重排
        reranked = self.reranker.rerank(question, candidates)

        if not reranked:
            return {"answer": "未检索到相关研报内容。", "rag_chunks": []}

        # 拼接上下文
        context_parts = []
        for chunk, score in reranked[:5]:
            source = f"[{chunk.title}] p{chunk.page}"
            context_parts.append(f"{source}: {chunk.text}")

        context_text = "\n\n".join(context_parts)

        # 生成回答
        if self.llm:
            prompt = f"""基于以下研报内容回答用户问题。请引用具体来源。

研报内容：
{context_text}

用户问题: {question}

请给出专业、准确的回答。"""
            answer = self.llm.chat(prompt)
        else:
            answer = f"基于研报检索结果：\n{context_text[:500]}"

        return {"answer": answer, "rag_chunks": reranked}

    def _compute_answer(self, description: str, dep_results: list[dict]) -> str:
        """基于前序结果做计算/汇总。"""
        if self.llm:
            dep_data = json.dumps(
                [r.get("data", r.get("answer", ""))[:500] for r in dep_results],
                ensure_ascii=False, default=str,
            )
            prompt = f"""基于以下前序查询结果，完成任务。

前序结果: {dep_data}
任务: {description}

请给出简洁的回答。"""
            return self.llm.chat(prompt)

        return f"[计算任务] {description}"

    def reset(self):
        self.sql_assistant.reset()
