"""
槽位追踪器：管理多轮对话中的实体槽位继承。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class DialogSlots:
    company: list[str] = field(default_factory=list)
    metrics: list[str] = field(default_factory=list)
    period_expr: str = ""
    comparison_type: Optional[str] = None

    def is_complete(self) -> bool:
        return bool(self.company) and bool(self.metrics)

    def missing_slots(self) -> list[str]:
        missing = []
        if not self.company:
            missing.append("company")
        if not self.metrics:
            missing.append("metric")
        return missing


class SlotTracker:
    def __init__(self):
        self.current = DialogSlots()

    def update(self, new_slots: DialogSlots) -> DialogSlots:
        """用新提取的槽位更新当前状态（继承未更新的槽位）。"""
        if new_slots.company:
            self.current.company = new_slots.company
        if new_slots.metrics:
            self.current.metrics = new_slots.metrics
        if new_slots.period_expr:
            self.current.period_expr = new_slots.period_expr
        if new_slots.comparison_type:
            self.current.comparison_type = new_slots.comparison_type
        return self.current

    def reset(self):
        self.current = DialogSlots()
