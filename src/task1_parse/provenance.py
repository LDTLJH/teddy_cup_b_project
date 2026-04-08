"""溯源数据模型：每个提取值附带完整来源信息。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class CellProvenance:
    raw_text: str
    source_file: str
    page_number: int
    section_name: str
    row_label: str
    column_label: str
    unit_original: str          # 原始单位 "元" 等
    unit_target: str            # 目标单位 "万元" 等
    conversion_factor: float    # 除以该值做单位转换
    target_table: str
    target_field: str
    value_parsed: Optional[float] = None
    value_converted: Optional[float] = None
    confidence: float = 1.0
    mapping_method: str = "rule"  # "rule" / "llm" / "manual"

    def convert(self) -> Optional[float]:
        """执行单位转换并缓存。"""
        if self.value_parsed is not None and self.conversion_factor != 0:
            self.value_converted = round(self.value_parsed / self.conversion_factor, 2)
        return self.value_converted
