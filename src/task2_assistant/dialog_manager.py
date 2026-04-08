"""
多轮对话管理器：维护对话历史和上下文。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class DialogTurn:
    role: str                    # "user" / "assistant"
    content: str
    question_id: str = ""
    sql: str = ""
    data: Optional[list] = None
    chart_path: str = ""


class DialogManager:
    def __init__(self):
        self.history: list[DialogTurn] = []
        self.current_question_id: str = ""

    def add_user_turn(self, content: str, question_id: str = ""):
        self.history.append(DialogTurn(role="user", content=content, question_id=question_id))
        self.current_question_id = question_id

    def add_assistant_turn(
        self,
        content: str,
        sql: str = "",
        data: Optional[list] = None,
        chart_path: str = "",
    ):
        self.history.append(DialogTurn(
            role="assistant", content=content,
            question_id=self.current_question_id,
            sql=sql, data=data, chart_path=chart_path,
        ))

    def get_context_for_llm(self, max_turns: int = 6) -> list[dict]:
        """获取最近的对话历史用于LLM上下文。"""
        recent = self.history[-max_turns:]
        messages = [{"role": "system", "content": "你是一个专业的上市公司财务分析助手。"}]
        for turn in recent:
            messages.append({"role": turn.role, "content": turn.content})
        return messages

    def get_last_data(self) -> Optional[list]:
        """获取上一轮查询结果。"""
        for turn in reversed(self.history):
            if turn.role == "assistant" and turn.data is not None:
                return turn.data
        return None

    def reset(self):
        self.history.clear()
        self.current_question_id = ""
