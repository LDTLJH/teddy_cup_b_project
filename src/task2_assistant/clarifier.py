"""
意图澄清器：检测缺失槽位并生成澄清问题。
"""

from __future__ import annotations

from src.task2_assistant.slot_tracker import DialogSlots


_CLARIFICATION_TEMPLATES = {
    "company": "请问您想查询哪家公司的数据？目前数据库中有：华润三九(000999)和金花股份(600080)。",
    "metric": "请问您想查询哪个财务指标？例如：营业总收入、净利润、每股收益、资产负债率等。",
    "period": "请问您想查询哪个时间段的数据？例如：2024年、2025年第三季度、近三年等。",
}


def needs_clarification(slots: DialogSlots) -> bool:
    return bool(slots.missing_slots())


def generate_clarification(slots: DialogSlots) -> str:
    """生成澄清提示。"""
    missing = slots.missing_slots()
    if not missing:
        return ""

    parts = []
    for slot in missing:
        if slot in _CLARIFICATION_TEMPLATES:
            parts.append(_CLARIFICATION_TEMPLATES[slot])

    return "\n".join(parts)
