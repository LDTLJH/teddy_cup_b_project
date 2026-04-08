"""
多意图拆解：将复合问题拆成子任务 DAG，按拓扑序执行。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SubTask:
    id: int
    task_type: str              # "sql" / "rag" / "compute"
    description: str
    deps: list[int] = field(default_factory=list)
    result: Optional[str] = None


def decompose_question(question: str, llm_client=None) -> list[SubTask]:
    """
    将复合问题拆为子任务。
    简单问题返回单个子任务，复杂问题用 LLM 拆解。
    """
    # 按 "？" 拆分多个子问题
    sub_questions = re.split(r"[？?]", question)
    sub_questions = [q.strip() for q in sub_questions if q.strip()]

    if len(sub_questions) <= 1 and not _is_multi_intent(question):
        return [SubTask(id=1, task_type="auto", description=question)]

    if llm_client:
        return _llm_decompose(question, llm_client)

    # 规则拆解
    tasks = []
    for i, sq in enumerate(sub_questions):
        task_type = _classify_subtask(sq)
        deps = [i] if i > 0 and "这些" in sq else []
        tasks.append(SubTask(id=i + 1, task_type=task_type, description=sq, deps=deps))

    return tasks if tasks else [SubTask(id=1, task_type="auto", description=question)]


def _is_multi_intent(question: str) -> bool:
    """检测是否为多意图问题。"""
    multi_markers = ["这些", "以上", "其中", "最大", "最小", "哪家", "前者", "后者"]
    q_count = question.count("？") + question.count("?")
    if q_count >= 2:
        return True
    return any(m in question for m in multi_markers)


def _classify_subtask(text: str) -> str:
    """分类子任务类型。"""
    if any(kw in text for kw in ["top", "TOP", "排名", "最高", "最大", "哪些", "哪家"]):
        return "sql"
    if any(kw in text for kw in ["为什么", "原因", "政策", "医保"]):
        return "rag"
    if any(kw in text for kw in ["利润", "收入", "同比", "数据"]):
        return "sql"
    return "auto"


def _llm_decompose(question: str, llm_client) -> list[SubTask]:
    """用 LLM 拆解多意图问题。"""
    prompt = f"""将以下复合问题拆解为子任务列表（JSON数组）。

问题: "{question}"

每个子任务包含:
- id: 序号
- type: "sql"(查数据库) / "rag"(查研报) / "compute"(基于前序结果计算)
- desc: 任务描述
- deps: 依赖的前序任务id列表

示例输出:
[
  {{"id": 1, "type": "sql", "desc": "查2024年利润TOP10", "deps": []}},
  {{"id": 2, "type": "sql", "desc": "查TOP10企业同比数据", "deps": [1]}},
  {{"id": 3, "type": "compute", "desc": "找最大同比涨幅", "deps": [2]}}
]

请返回JSON数组。"""

    result = llm_client.chat_json(prompt)
    if result and isinstance(result, list):
        tasks = []
        for item in result:
            tasks.append(SubTask(
                id=item.get("id", len(tasks) + 1),
                task_type=item.get("type", "auto"),
                description=item.get("desc", ""),
                deps=item.get("deps", []),
            ))
        return tasks

    return [SubTask(id=1, task_type="auto", description=question)]


def topological_sort(tasks: list[SubTask]) -> list[SubTask]:
    """拓扑排序，确保依赖先执行。"""
    id_map = {t.id: t for t in tasks}
    visited = set()
    order = []

    def dfs(task_id):
        if task_id in visited:
            return
        visited.add(task_id)
        task = id_map.get(task_id)
        if task:
            for dep in task.deps:
                dfs(dep)
            order.append(task)

    for t in tasks:
        dfs(t.id)

    return order
