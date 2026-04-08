# 上市公司财报"智能问数"助手

> 2026 年（第 14 届）"泰迪杯"数据挖掘挑战赛 B 题

针对 **华润三九 (000999)** 和 **金花股份 (600080)** 共 36 份财报 PDF + 3 份研报，构建从 PDF 解析入库到自然语言问答再到 RAG 增强归因的全链路系统。

## 架构总览

```
PDF 财报 (36份)                   用户自然语言问题                  研报 (3份)
      │                                  │                              │
      ▼                                  ▼                              ▼
┌─────────────────┐          ┌───────────────────────┐       ┌──────────────────┐
│   Task 1        │          │      Task 2           │       │    Task 3        │
│  模板驱动解析    │          │  Semantic IR 编译式     │       │  RAG + 归因对齐   │
│                 │          │      NL2SQL           │       │                  │
│ · 报告注册/去重  │          │ · 指标本体(别名映射)    │       │ · 研报解析+分块    │
│ · 模板库(行→字段)│          │ · 期间编译器(规则引擎)  │       │ · BGE-M3 向量化   │
│ · 单元格溯源     │    ┌────▶│ · QueryIR 中间表示     │◀──┐  │ · BM25 + RRF 融合 │
│ · 四层校验       │    │    │ · 规则/LLM SQL编译     │   │  │ · BGE-Reranker   │
│ · MySQL 入库    │────┘    │ · 3轮错误回灌          │   └──│ · 查询路由        │
└─────────────────┘          │ · 多轮对话+可视化       │       │ · 多意图 DAG 拆解  │
                             └───────────────────────┘       │ · Claim-Evidence │
                                                             │   对齐器          │
                                                             └──────────────────┘
```

## 核心设计决策

| 决策点 | 方案 | 理由 |
|--------|------|------|
| PDF 解析 | 模板规则 + LLM 兜底 | 封闭集(2公司×有限报告类型)，规则准确率高，LLM 只处理残缺行 |
| NL2SQL | Semantic IR 编译式 | 问题先编译为结构化 JSON，简单查询零 LLM 调用，复杂查询用已解析 IR 喂 LLM |
| 指标识别 | metric_ontology 本体 | "销售额/营收/主营业务收入" 确定性映射到 `total_operating_revenue`，不让 LLM 猜 |
| 时间解析 | period_compiler 规则引擎 | "近三年/2025年第三季度" 规则编译为 report_period 列表，不依赖 LLM |
| 检索 | dense + BM25 + RRF + rerank | 3份研报约 79 个 chunk，FAISS IndexFlatIP 精确搜索 |
| 归因 | Claim-Evidence 对齐器 | 回答拆为 claim 列表，每条绑定 SQL 溯源或研报页码，可展开证据链 |

## 项目结构

```
├── pipeline.py                     # 统一 Pipeline 入口
├── config.py                       # 全局配置
├── docker-compose.yml              # MySQL 8.0
├── init_db.sql                     # 4 张业务表 + 溯源日志表
├── requirements.txt
│
├── src/
│   ├── task1_parse/                # 任务一：PDF 解析入库
│   │   ├── report_registry.py      # 36份PDF分类/去重/优先级
│   │   ├── template_library.py     # 交易所×报告类型×表类型 模板
│   │   ├── section_locator.py      # 锚点词定位财务报表章节
│   │   ├── cell_extractor.py       # 模板驱动提取 + 模糊匹配
│   │   ├── provenance.py           # 单元格级溯源模型
│   │   ├── field_mapper.py         # 规则+LLM 双通道字段映射
│   │   ├── data_validator.py       # L1-L4 四层校验
│   │   └── db_loader.py            # ON DUPLICATE KEY UPDATE 入库
│   │
│   ├── task2_assistant/            # 任务二：智能问答
│   │   ├── llm_client.py           # 通义千问封装(重试/缓存/JSON Mode)
│   │   ├── metric_ontology.py      # 50+ 指标别名→标准字段
│   │   ├── period_compiler.py      # 自然语言时间→report_period
│   │   ├── query_ir.py             # Semantic Query IR 生成
│   │   ├── sql_compiler.py         # IR→SQL (规则编译/LLM编译)
│   │   ├── sql_executor.py         # 执行 + 3轮错误回灌
│   │   ├── slot_tracker.py         # 多轮对话槽位继承
│   │   ├── clarifier.py            # 意图澄清
│   │   ├── visualizer.py           # 折线/柱状/饼图自动选择
│   │   ├── analyzer.py             # 分析结论生成
│   │   └── assistant.py            # 任务二主编排
│   │
│   ├── task3_enhanced/             # 任务三：增强问答 + RAG
│   │   ├── report_parser.py        # 研报 PDF 解析 + 图表标题识别
│   │   ├── chunker.py              # 语义分块(400字/80重叠)
│   │   ├── embedder.py             # BGE-M3 dense 向量化
│   │   ├── index_builder.py        # FAISS IndexFlatIP + BM25 索引
│   │   ├── retriever.py            # metadata filter + dense + BM25 + RRF
│   │   ├── reranker.py             # BGE-Reranker 精排
│   │   ├── query_router.py         # SQL / RAG / 混合 路由
│   │   ├── multi_intent.py         # 多意图拆解 + DAG 拓扑排序
│   │   ├── claim_evidence_aligner.py  # Claim-Evidence 对齐器
│   │   └── enhanced_assistant.py   # 任务三主编排
│   │
│   ├── eval/                       # 评测与消融
│   │   ├── extract_eval.py         # 提取 P/R/F1
│   │   ├── sql_eval.py             # SQL 执行正确率
│   │   ├── rag_eval.py             # Recall@K / MRR / nDCG
│   │   ├── e2e_eval.py             # LLM-as-Judge
│   │   └── ablation.py             # 19 组消融实验
│   │
│   └── utils/
│       ├── db.py                   # MySQL 连接池
│       └── excel_export.py         # result_2/3.xlsx 导出
│
├── run_task1.py                    # 任务一入口
├── run_task2.py                    # 任务二入口
├── run_task3.py                    # 任务三入口
├── run_eval.py                     # 评测入口
└── tests/
    └── test_pipeline.py            # 80 个白盒测试 (全部通过)
```

## 快速开始

### 环境

```bash
# Python 3.9+
pip install -r requirements.txt

# MySQL (可选，dry-run 模式不需要)
docker-compose up -d
```

### 运行

```bash
# 全流程 dry-run（不需要数据库和 LLM API）
python pipeline.py

# 单独任务
python pipeline.py --task1-only      # 仅 PDF 解析
python pipeline.py --task2-only      # 仅智能问答
python pipeline.py --task3-only      # 仅增强问答

# 含数据库写入
python pipeline.py --db

# 含 LLM（需设置环境变量）
export DASHSCOPE_API_KEY="your-key"
python pipeline.py --db
```

### 测试

```bash
python -m pytest tests/test_pipeline.py -v
# 80 passed, 0 failed
```

## 技术栈

| 组件 | 技术 |
|------|------|
| LLM | 通义千问 qwen-max / qwen-plus |
| 数据库 | MySQL 8.0 (Docker) |
| PDF 解析 | pdfplumber + 模板规则库 |
| Embedding | BGE-M3 (BAAI/bge-m3) dense |
| 稀疏检索 | rank_bm25 |
| 向量检索 | FAISS IndexFlatIP |
| Reranker | BGE-Reranker-v2-m3 |
| 可视化 | matplotlib |

## 消融实验矩阵

| 编号 | 对比项 | 评测指标 |
|------|--------|---------|
| A1 | 纯规则模板 vs 模板+LLM | 提取 F1 |
| A2-A4 | DDL增强 / few-shot / 错误回灌 | SQL 正确率 |
| A5-A7 | dense / BM25 / RRF / reranker / 元数据过滤 | Recall@5, MRR |
| A8-A10 | Semantic IR / 指标本体 / 期间编译器 | SQL 正确率 |

## 数据说明

- **华润三九 (000999)**: 深交所，18 份报告 (2022FY ~ 2025Q3)
- **金花股份 (600080)**: 上交所，18 份报告 (2022FY ~ 2025Q3)
- **研报**: 2 份个股研报 (华润三九) + 1 份行业研报
- **数据库**: 4 张表 × ~19 字段 = 75 字段

> 注意：`示例数据/` 目录包含原始 PDF 和 Excel 文件，不包含在仓库中。
