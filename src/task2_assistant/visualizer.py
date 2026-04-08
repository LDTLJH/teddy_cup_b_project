"""
可视化模块：根据数据特征自动选图并生成图表。
"""

from __future__ import annotations

import os
from typing import Optional
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

from config import RESULT_DIR

# 尝试加载中文字体
_CN_FONTS = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
]
for fp in _CN_FONTS:
    if os.path.exists(fp):
        plt.rcParams["font.sans-serif"] = [fm.FontProperties(fname=fp).get_name()]
        break
else:
    plt.rcParams["font.sans-serif"] = ["SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def _detect_chart_type(
    data: list[dict],
    chart_hint: Optional[str] = None,
) -> str:
    """自动选择图表类型。"""
    if chart_hint:
        return chart_hint

    if not data:
        return "none"

    if len(data) == 1:
        return "none"

    has_period = "report_period" in data[0]
    has_company = "stock_abbr" in data[0]
    n_rows = len(data)

    if has_period and n_rows > 1:
        return "line"
    if has_company and n_rows >= 2:
        return "bar"
    if n_rows > 1:
        return "bar"
    return "none"


def generate_chart(
    data: list[dict],
    title: str = "",
    chart_type: Optional[str] = None,
    question_id: str = "",
    metric_field: str = "",
    metric_label: str = "",
) -> str:
    """
    生成图表并保存，返回文件路径。
    """
    if not data:
        return ""

    ct = _detect_chart_type(data, chart_type)
    if ct == "none":
        return ""

    fig, ax = plt.subplots(figsize=(10, 6))

    if ct == "line":
        _draw_line(ax, data, metric_field, metric_label)
    elif ct == "bar":
        _draw_bar(ax, data, metric_field, metric_label)
    elif ct == "pie":
        _draw_pie(ax, data, metric_field, metric_label)

    if title:
        ax.set_title(title, fontsize=14, fontweight="bold")

    plt.tight_layout()

    fname = f"{question_id}_{ct}.png" if question_id else f"chart_{ct}.png"
    out_path = RESULT_DIR / fname
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    return str(out_path)


def _draw_line(ax, data: list[dict], metric_field: str, metric_label: str):
    """画折线图。"""
    has_company = "stock_abbr" in data[0]

    if has_company:
        companies = list(dict.fromkeys(d["stock_abbr"] for d in data))
        for comp in companies:
            comp_data = [d for d in data if d["stock_abbr"] == comp]
            x = [d.get("report_period", str(i)) for i, d in enumerate(comp_data)]
            y = [float(d.get(metric_field, 0) or 0) for d in comp_data]
            ax.plot(x, y, marker="o", label=comp)
        ax.legend()
    else:
        x = [d.get("report_period", str(i)) for i, d in enumerate(data)]
        y = [float(d.get(metric_field, 0) or 0) for d in data]
        ax.plot(x, y, marker="o", color="#1f77b4")

    ax.set_xlabel("报告期")
    ax.set_ylabel(metric_label or metric_field)
    plt.xticks(rotation=45)


def _draw_bar(ax, data: list[dict], metric_field: str, metric_label: str):
    """画柱状图。"""
    if "stock_abbr" in data[0]:
        labels = [d["stock_abbr"] for d in data]
    elif "report_period" in data[0]:
        labels = [d["report_period"] for d in data]
    else:
        labels = [str(i) for i in range(len(data))]

    values = [float(d.get(metric_field, 0) or 0) for d in data]
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd"]

    bars = ax.bar(labels, values, color=colors[:len(labels)])

    for bar, val in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                f"{val:,.2f}", ha="center", va="bottom", fontsize=9)

    ax.set_ylabel(metric_label or metric_field)
    plt.xticks(rotation=45)


def _draw_pie(ax, data: list[dict], metric_field: str, metric_label: str):
    """画饼图。"""
    if "stock_abbr" in data[0]:
        labels = [d["stock_abbr"] for d in data]
    else:
        labels = [d.get("report_period", str(i)) for i, d in enumerate(data)]

    values = [abs(float(d.get(metric_field, 0) or 0)) for d in data]
    ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
