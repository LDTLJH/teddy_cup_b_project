"""全局配置：API Key、数据库连接、模型路径、项目路径等。"""

from __future__ import annotations

import os
from pathlib import Path

# ── 项目根目录 ──
PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "示例数据"
RESULT_DIR = PROJECT_ROOT / "result"
TEMPLATE_DIR = PROJECT_ROOT / "templates"
FEW_SHOT_DIR = PROJECT_ROOT / "few_shots"
EVAL_DATA_DIR = PROJECT_ROOT / "eval_data"

RESULT_DIR.mkdir(exist_ok=True)

# ── MySQL ──
MYSQL_CONFIG = {
    "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
    "port": int(os.getenv("MYSQL_PORT", 3306)),
    "user": os.getenv("MYSQL_USER", "root"),
    "password": os.getenv("MYSQL_PASSWORD", "teddy2026"),
    "database": os.getenv("MYSQL_DATABASE", "financial_db"),
    "charset": "utf8mb4",
}

# ── 通义千问 API ──
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
QWEN_MAX_MODEL = "qwen-max"
QWEN_PLUS_MODEL = "qwen-plus"

# ── BGE 模型 ──
BGE_M3_MODEL = "BAAI/bge-m3"
BGE_RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"

# ── 附件路径 ──
ATTACHMENT_1 = DATA_DIR / "附件1：中药上市公司基本信息（截至到2025年12月22日）.xlsx"
ATTACHMENT_2_SH = DATA_DIR / "附件2：财务报告" / "reports-上交所"
ATTACHMENT_2_SZ = DATA_DIR / "附件2：财务报告" / "reports-深交所"
ATTACHMENT_3 = DATA_DIR / "附件3：数据库-表名及字段说明.xlsx"
ATTACHMENT_4 = DATA_DIR / "附件4：问题汇总.xlsx"
ATTACHMENT_5 = DATA_DIR / "附件5：研报数据"
ATTACHMENT_6 = DATA_DIR / "附件6：问题汇总.xlsx"

# ── 数据库中 report_period 的最大值（当前数据截止到2025年三季报）──
CURRENT_MAX_PERIOD = "2025Q3"

# ── LLM 调用参数 ──
LLM_TEMPERATURE = 0.1
LLM_MAX_RETRIES = 3
LLM_TIMEOUT = 60

# ── 检索参数 ──
RAG_CHUNK_SIZE = 400
RAG_CHUNK_OVERLAP = 80
RAG_TOP_K_DENSE = 15
RAG_TOP_K_BM25 = 15
RAG_TOP_K_RERANK = 5

# ── SQL 错误回灌最大轮数 ──
SQL_MAX_FIX_ROUNDS = 3
