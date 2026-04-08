"""
任务二主编排器：问答助手核心流程。

流程: 用户输入 → 槽位追踪 → IR生成 → SQL编译 → 执行 → 可视化 → 分析
"""

from __future__ import annotations

import json
from typing import Optional

from src.task2_assistant.llm_client import LLMClient, get_llm_client
from src.task2_assistant.query_ir import build_ir, QueryIR
from src.task2_assistant.slot_tracker import SlotTracker, DialogSlots
from src.task2_assistant.clarifier import needs_clarification, generate_clarification
from src.task2_assistant.sql_compiler import compile_sql
from src.task2_assistant.sql_executor import execute_with_retry
from src.task2_assistant.dialog_manager import DialogManager
from src.task2_assistant.visualizer import generate_chart
from src.task2_assistant.analyzer import generate_analysis


class FinancialAssistant:
    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client
        self.slot_tracker = SlotTracker()
        self.dialog_manager = DialogManager()
        self._prev_ir: Optional[QueryIR] = None

    def answer(
        self,
        question: str,
        question_id: str = "",
        use_db: bool = True,
    ) -> dict:
        """
        回答单个问题。
        返回: {question_id, question, answer, analysis, chart_path, sql, data}
        """
        self.dialog_manager.add_user_turn(question, question_id)

        # 1. 构建 IR (传入上轮 IR 做槽位继承)
        ir = build_ir(question, self.llm, prev_ir=self._prev_ir)

        # 2. 槽位追踪
        new_slots = DialogSlots(
            company=ir.company,
            metrics=ir.metric_ids,
            period_expr=ir.period_scope,
            comparison_type=ir.comparison_type,
        )
        merged = self.slot_tracker.update(new_slots)

        # 3. 检查是否需要澄清
        if ir.need_clarification and not merged.is_complete():
            clarify_msg = generate_clarification(merged)
            self.dialog_manager.add_assistant_turn(clarify_msg)
            return {
                "question_id": question_id,
                "question": question,
                "answer": clarify_msg,
                "analysis": "",
                "chart_path": "",
                "sql": "",
                "data": [],
            }

        # 4. 编译 SQL
        sql = compile_sql(ir, self.llm)
        if not sql:
            msg = "抱歉，无法理解您的问题，请尝试重新描述。"
            self.dialog_manager.add_assistant_turn(msg)
            return {
                "question_id": question_id,
                "question": question,
                "answer": msg,
                "analysis": "",
                "chart_path": "",
                "sql": "",
                "data": [],
            }

        # 5. 执行 SQL
        if use_db:
            success, result, final_sql = execute_with_retry(sql, ir, self.llm)
            if not success:
                msg = f"查询执行失败: {result}"
                self.dialog_manager.add_assistant_turn(msg, sql=final_sql)
                return {
                    "question_id": question_id,
                    "question": question,
                    "answer": msg,
                    "analysis": "",
                    "chart_path": "",
                    "sql": final_sql,
                    "data": [],
                }
            data = result
        else:
            data = []
            final_sql = sql

        # 6. 确定指标字段
        metric_field = ""
        metric_label = ""
        if ir.resolved_metrics:
            metric_field = ir.resolved_metrics[0]["field"]
            metric_label = ir.resolved_metrics[0].get("canonical_name", metric_field)

        # 7. 生成答案文本
        if data:
            if len(data) == 1 and metric_field:
                val = data[0].get(metric_field)
                company = data[0].get("stock_abbr", "")
                period = data[0].get("report_period", "")
                unit = ir.resolved_metrics[0].get("unit", "") if ir.resolved_metrics else ""
                if val is not None:
                    answer = f"{company}{period}的{metric_label}为{val:,.2f}{unit}。"
                else:
                    answer = f"查询到数据但{metric_label}字段为空。"
            else:
                answer = self._format_table_answer(data, metric_field, metric_label)
        else:
            answer = f"查询未返回结果。\nSQL: {final_sql}"

        # 8. 生成图表
        chart_path = ""
        if data and ir.need_chart:
            title = f"{', '.join(ir.company)} - {metric_label}" if ir.company else metric_label
            chart_path = generate_chart(
                data, title=title,
                chart_type=ir.chart_type_hint,
                question_id=question_id,
                metric_field=metric_field,
                metric_label=metric_label,
            )

        # 9. 生成分析结论
        analysis = generate_analysis(data, question, metric_field, self.llm)

        self.dialog_manager.add_assistant_turn(
            answer, sql=final_sql, data=data, chart_path=chart_path,
        )
        self._prev_ir = ir

        return {
            "question_id": question_id,
            "question": question,
            "answer": answer,
            "analysis": analysis,
            "chart_path": chart_path,
            "sql": final_sql,
            "data": data,
        }

    def _format_table_answer(self, data: list[dict], metric_field: str, metric_label: str) -> str:
        """将多行数据格式化为表格形式的答案。"""
        if not data:
            return "无数据"

        lines = []
        for row in data:
            parts = []
            if "stock_abbr" in row:
                parts.append(row["stock_abbr"])
            if "report_period" in row:
                parts.append(row["report_period"])
            if metric_field and metric_field in row:
                val = row[metric_field]
                if val is not None:
                    parts.append(f"{metric_label}: {float(val):,.2f}")
            lines.append(" | ".join(parts))

        return "\n".join(lines)

    def reset(self):
        self.slot_tracker.reset()
        self.dialog_manager.reset()
