"""
字段映射器：规则+LLM双通道，将PDF行名映射到数据库字段。

规则通道直接使用模板 row_map，高置信度。
LLM通道处理规则未覆盖的行名，较低置信度。
"""

from __future__ import annotations

import json
from typing import Optional

from src.task1_parse.template_library import TableTemplate


def rule_based_map(row_name: str, template: TableTemplate) -> Optional[tuple[str, float]]:
    """规则映射，返回 (field_name, confidence)。"""
    field = template.row_map.get(row_name)
    if field and not field.startswith("_"):
        return field, 1.0
    return None


def llm_based_map(
    row_name: str,
    template: TableTemplate,
    llm_client=None,
) -> Optional[tuple[str, float]]:
    """
    LLM兜底映射。将未匹配的行名和可选字段列表发给LLM判断。
    """
    if llm_client is None:
        return None

    available_fields = [f for f in template.row_map.values() if not f.startswith("_")]
    prompt = f"""你是财务报表解析专家。请将以下PDF行名映射到最匹配的数据库字段。

PDF行名: "{row_name}"
目标表: {template.target_table}
可选字段: {json.dumps(available_fields, ensure_ascii=False)}

如果没有匹配的字段，返回 null。
请直接返回JSON: {{"field": "字段名或null", "confidence": 0.0-1.0}}"""

    try:
        response = llm_client.chat_json(prompt)
        if response and response.get("field"):
            return response["field"], min(response.get("confidence", 0.5), 0.8)
    except Exception:
        pass

    return None


def map_field(
    row_name: str,
    template: TableTemplate,
    llm_client=None,
) -> Optional[tuple[str, float, str]]:
    """
    双通道映射。返回 (field_name, confidence, method)。
    """
    result = rule_based_map(row_name, template)
    if result:
        return result[0], result[1], "rule"

    result = llm_based_map(row_name, template, llm_client)
    if result:
        return result[0], result[1], "llm"

    return None
