"""
白盒测试：覆盖每个模块的核心逻辑 + 模块间数据流集成测试。

运行方式: python tests/test_pipeline.py
"""

from __future__ import annotations

import sys
import os
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


# ═══════════════════════════════════════════════════════════
#  1. Task1 单元测试
# ═══════════════════════════════════════════════════════════

class TestReportRegistry(unittest.TestCase):
    """测试报告注册与分类。"""

    def test_build_registry(self):
        from src.task1_parse.report_registry import build_registry
        registry = build_registry()
        self.assertEqual(len(registry), 36, "应有36份PDF")

    def test_primary_reports(self):
        from src.task1_parse.report_registry import build_registry, get_primary_reports
        registry = build_registry()
        primaries = get_primary_reports(registry)
        self.assertEqual(len(primaries), 24, "去重后应有24份主报告")

    def test_classification_sz(self):
        from src.task1_parse.report_registry import build_registry
        registry = build_registry()
        sz_reports = [r for r in registry if r.exchange == "深交所"]
        self.assertEqual(len(sz_reports), 18, "深交所应有18份")
        for r in sz_reports:
            self.assertEqual(r.stock_code, "000999")
            self.assertEqual(r.stock_abbr, "华润三九")

    def test_classification_sh(self):
        from src.task1_parse.report_registry import build_registry
        registry = build_registry()
        sh_reports = [r for r in registry if r.exchange == "上交所"]
        self.assertEqual(len(sh_reports), 18, "上交所应有18份")
        for r in sh_reports:
            self.assertEqual(r.stock_code, "600080")

    def test_period_format(self):
        from src.task1_parse.report_registry import build_registry
        import re
        registry = build_registry()
        for r in registry:
            self.assertRegex(r.report_period, r"^\d{4}(FY|HY|Q1|Q3)$",
                             f"非法report_period: {r.report_period}")

    def test_priority_full_over_summary(self):
        from src.task1_parse.report_registry import build_registry, deduplicate
        registry = build_registry()
        groups = deduplicate(registry)
        for key, entries in groups.items():
            if len(entries) > 1:
                self.assertGreaterEqual(entries[0].priority, entries[1].priority,
                                        f"{key} 优先级排序错误")


class TestTemplateLibrary(unittest.TestCase):
    """测试模板库。"""

    def test_find_template(self):
        from src.task1_parse.template_library import find_template
        tmpl = find_template("上交所", "quarterly", "balance_sheet")
        self.assertIsNotNone(tmpl)
        self.assertEqual(tmpl.target_table, "balance_sheet")

    def test_row_map_covers_key_fields(self):
        from src.task1_parse.template_library import find_template
        tmpl = find_template("深交所", "annual_full", "balance_sheet")
        self.assertIn("货币资金", tmpl.row_map)
        self.assertIn("应收账款", tmpl.row_map)
        self.assertIn("资产总计", tmpl.row_map)
        self.assertIn("负债合计", tmpl.row_map)

    def test_income_row_map(self):
        from src.task1_parse.template_library import find_template
        tmpl = find_template("上交所", "annual_full", "income_statement")
        self.assertIn("营业利润", tmpl.row_map)
        self.assertIn("利润总额", tmpl.row_map)
        self.assertIn("净利润", tmpl.row_map)
        self.assertEqual(tmpl.row_map["营业利润"], "operating_profit")

    def test_table_types_for_report(self):
        from src.task1_parse.template_library import get_table_types_for_report
        qtypes = get_table_types_for_report("quarterly")
        self.assertIn("key_indicators", qtypes)
        self.assertIn("balance_sheet", qtypes)
        self.assertIn("income_statement", qtypes)
        self.assertIn("cash_flow", qtypes)


class TestCellExtractor(unittest.TestCase):
    """测试单元格提取核心函数。"""

    def test_parse_number_normal(self):
        from src.task1_parse.cell_extractor import _parse_number
        self.assertEqual(_parse_number("1,234,567.89"), 1234567.89)
        self.assertEqual(_parse_number("-500.00"), -500.0)
        self.assertEqual(_parse_number("0"), 0.0)

    def test_parse_number_parentheses_negative(self):
        from src.task1_parse.cell_extractor import _parse_number
        val = _parse_number("（1,000.00）")
        self.assertAlmostEqual(val, -1000.0)

    def test_parse_number_edge_cases(self):
        from src.task1_parse.cell_extractor import _parse_number
        self.assertIsNone(_parse_number(""))
        self.assertIsNone(_parse_number("-"))
        self.assertIsNone(_parse_number("不适用"))
        self.assertIsNone(_parse_number(None))

    def test_normalize_row_name(self):
        from src.task1_parse.cell_extractor import _normalize_row_name
        self.assertEqual(_normalize_row_name("一、营业总收入"), "营业总收入")
        self.assertEqual(_normalize_row_name("（一）基本每股收益(元/股)"), "基本每股收益(元/股)")
        self.assertEqual(_normalize_row_name("货币\n资金"), "货币资金")

    def test_normalize_row_name_suffix_removal(self):
        from src.task1_parse.cell_extractor import _normalize_row_name
        raw = "\u4e09\u3001\u8425\u4e1a\u5229\u6da6\uff08\u4e8f\u635f\u4ee5\u201c\uff0d\u201d\u53f7\u586b\u5217\uff09"
        name = _normalize_row_name(raw)
        self.assertEqual(name, "\u8425\u4e1a\u5229\u6da6")

    def test_is_note_reference(self):
        from src.task1_parse.cell_extractor import _is_note_reference
        self.assertTrue(_is_note_reference("七、61"))
        self.assertTrue(_is_note_reference("十九、4"))
        self.assertFalse(_is_note_reference("1,234.56"))
        self.assertFalse(_is_note_reference("营业收入"))

    def test_find_row_name_and_values(self):
        from src.task1_parse.cell_extractor import _find_row_name_and_values
        row = ["", "货币资金", "", "5,623,226,187.03", None, None, "5,016,832,964.19", None]
        name, vals = _find_row_name_and_values(row)
        self.assertEqual(name, "货币资金")
        self.assertEqual(len(vals), 2)
        self.assertEqual(vals[0], "5,623,226,187.03")

    def test_find_row_with_note_ref(self):
        from src.task1_parse.cell_extractor import _find_row_name_and_values
        row = ["", "其中：营业成本", "七、61", "126,811,323.12"]
        name, vals = _find_row_name_and_values(row)
        self.assertIn("营业成本", name)
        self.assertEqual(vals, ["126,811,323.12"])

    def test_conversion_factor(self):
        from src.task1_parse.cell_extractor import _determine_conversion_factor
        from src.task1_parse.template_library import find_template
        tmpl = find_template("深交所", "quarterly", "balance_sheet")
        self.assertEqual(_determine_conversion_factor(tmpl, "asset_total_assets"), 10000.0)
        self.assertEqual(_determine_conversion_factor(tmpl, "asset_liability_ratio"), 1.0)

    def test_conversion_factor_yuan_fields(self):
        from src.task1_parse.cell_extractor import _determine_conversion_factor
        from src.task1_parse.template_library import find_template
        tmpl = find_template("深交所", "quarterly", "cash_flow")
        self.assertEqual(_determine_conversion_factor(tmpl, "net_cash_flow"), 1.0)
        self.assertEqual(_determine_conversion_factor(tmpl, "operating_cf_net_amount"), 10000.0)


class TestProvenance(unittest.TestCase):
    """测试溯源模型。"""

    def test_convert(self):
        from src.task1_parse.provenance import CellProvenance
        p = CellProvenance(
            raw_text="1,000,000", source_file="test.pdf", page_number=1,
            section_name="bs", row_label="货币资金", column_label="本期",
            unit_original="元", unit_target="万元", conversion_factor=10000.0,
            target_table="balance_sheet", target_field="asset_cash_and_cash_equivalents",
            value_parsed=1000000.0)
        result = p.convert()
        self.assertAlmostEqual(result, 100.0)
        self.assertAlmostEqual(p.value_converted, 100.0)


class TestDataValidator(unittest.TestCase):
    """测试四层校验。"""

    def test_l1_low_confidence(self):
        from src.task1_parse.data_validator import validate_l1_extraction
        from src.task1_parse.provenance import CellProvenance
        cell = CellProvenance(
            raw_text="100", source_file="", page_number=1,
            section_name="", row_label="", column_label="",
            unit_original="元", unit_target="万元", conversion_factor=10000.0,
            target_table="", target_field="test_field",
            value_parsed=100, confidence=0.3)
        results = validate_l1_extraction([cell])
        self.assertTrue(any(not r.passed for r in results))

    def test_l2_missing_field(self):
        from src.task1_parse.data_validator import validate_l2_schema
        record = {"total_operating_revenue": 100.0}
        results = validate_l2_schema(record, "income_sheet")
        self.assertTrue(any("net_profit" in r.field_name for r in results))

    def test_l4_balance_identity(self):
        from src.task1_parse.data_validator import validate_l4_identities
        record = {
            "asset_total_assets": 1000.0,
            "liability_total_liabilities": 400.0,
            "equity_total_equity": 600.0,
        }
        results = validate_l4_identities(record, "balance_sheet")
        self.assertTrue(all(r.passed for r in results) or len(results) == 0)

    def test_l4_balance_fail(self):
        from src.task1_parse.data_validator import validate_l4_identities
        record = {
            "asset_total_assets": 1000.0,
            "liability_total_liabilities": 400.0,
            "equity_total_equity": 100.0,
        }
        results = validate_l4_identities(record, "balance_sheet")
        self.assertTrue(any(not r.passed for r in results))


class TestDbLoader(unittest.TestCase):
    """测试入库记录构建。"""

    def test_cells_to_record(self):
        from src.task1_parse.db_loader import cells_to_record
        from src.task1_parse.provenance import CellProvenance
        cells = [
            CellProvenance(
                raw_text="100000000", source_file="", page_number=1,
                section_name="", row_label="资产总计", column_label="",
                unit_original="元", unit_target="万元", conversion_factor=10000.0,
                target_table="balance_sheet", target_field="asset_total_assets",
                value_parsed=100000000.0, value_converted=10000.0, confidence=1.0),
        ]
        rec = cells_to_record(cells, "000999", "华润三九", "2024FY", 2024, 20244)
        self.assertEqual(rec["stock_code"], "000999")
        self.assertEqual(rec["report_period"], "2024FY")
        self.assertAlmostEqual(rec["asset_total_assets"], 10000.0)


# ═══════════════════════════════════════════════════════════
#  2. Task2 单元测试
# ═══════════════════════════════════════════════════════════

class TestMetricOntology(unittest.TestCase):
    """测试指标本体。"""

    def test_resolve_direct(self):
        from src.task2_assistant.metric_ontology import resolve_metric
        m = resolve_metric("营业总收入")
        self.assertIsNotNone(m)
        self.assertEqual(m.field_name, "total_operating_revenue")

    def test_resolve_alias(self):
        from src.task2_assistant.metric_ontology import resolve_metric
        m = resolve_metric("销售额")
        self.assertIsNotNone(m)
        self.assertEqual(m.field_name, "total_operating_revenue")

    def test_resolve_主营业务收入(self):
        from src.task2_assistant.metric_ontology import resolve_metric
        m = resolve_metric("主营业务收入")
        self.assertIsNotNone(m)
        self.assertEqual(m.field_name, "total_operating_revenue")

    def test_resolve_ratio(self):
        from src.task2_assistant.metric_ontology import resolve_metric
        m = resolve_metric("ROE")
        self.assertIsNotNone(m)
        self.assertTrue(m.is_ratio)
        self.assertEqual(m.unit, "%")

    def test_resolve_unknown(self):
        from src.task2_assistant.metric_ontology import resolve_metric
        m = resolve_metric("不存在的指标xyz")
        self.assertIsNone(m)


class TestPeriodCompiler(unittest.TestCase):
    """测试期间编译器。"""

    def test_specific_quarter(self):
        from src.task2_assistant.period_compiler import compile_period
        self.assertEqual(compile_period("2025年第三季度"), ["2025Q3"])

    def test_specific_year(self):
        from src.task2_assistant.period_compiler import compile_period
        self.assertEqual(compile_period("2024年"), ["2024FY"])

    def test_recent_years(self):
        from src.task2_assistant.period_compiler import compile_period
        result = compile_period("近三年")
        self.assertEqual(len(result), 3)
        self.assertIn("2023FY", result)
        self.assertIn("2024FY", result)

    def test_recent_few_years(self):
        from src.task2_assistant.period_compiler import compile_period
        result = compile_period("近几年")
        self.assertGreaterEqual(len(result), 3)
        self.assertIn("2024FY", result)

    def test_half_year(self):
        from src.task2_assistant.period_compiler import compile_period
        self.assertEqual(compile_period("2023年半年度"), ["2023HY"])

    def test_empty_defaults_to_current(self):
        from src.task2_assistant.period_compiler import compile_period
        from config import CURRENT_MAX_PERIOD
        result = compile_period("")
        self.assertEqual(result, [CURRENT_MAX_PERIOD])


class TestQueryIR(unittest.TestCase):
    """测试语义中间表示。"""

    def test_basic_query(self):
        from src.task2_assistant.query_ir import build_ir
        ir = build_ir("金花股份2025年第三季度利润总额是多少？")
        self.assertIn("金花股份", ir.company)
        self.assertIn("利润总额", ir.metric_ids)
        self.assertEqual(ir.periods, ["2025Q3"])

    def test_trend_detection(self):
        from src.task2_assistant.query_ir import build_ir
        ir = build_ir("华润三九近几年的营业总收入变化趋势如何？")
        self.assertEqual(ir.comparison_type, "trend")
        self.assertTrue(ir.need_chart)
        self.assertEqual(ir.chart_type_hint, "line")

    def test_compare_detection(self):
        from src.task2_assistant.query_ir import build_ir
        ir = build_ir("华润三九和金花股份2024年的净利润对比")
        self.assertEqual(len(ir.company), 2)
        self.assertEqual(ir.comparison_type, "compare")

    def test_multi_turn_inheritance(self):
        from src.task2_assistant.query_ir import build_ir
        ir1 = build_ir("金花股份利润总额是多少")
        ir2 = build_ir("2025年第三季度的", prev_ir=ir1)
        self.assertIn("金花股份", ir2.company)
        self.assertIn("利润总额", ir2.metric_ids)
        self.assertEqual(ir2.periods, ["2025Q3"])

    def test_resolved_metrics_populated(self):
        from src.task2_assistant.query_ir import build_ir
        ir = build_ir("金花股份2024年利润总额")
        self.assertTrue(len(ir.resolved_metrics) > 0)
        fields = [m["field"] for m in ir.resolved_metrics]
        self.assertTrue("total_profit" in fields or "net_profit_10k_yuan" in fields)

    def test_ranking_detection(self):
        from src.task2_assistant.query_ir import build_ir
        ir = build_ir("利润最高的top10企业是哪些")
        self.assertEqual(ir.ranking, "top_n")
        self.assertEqual(ir.ranking_n, 10)

    def test_chart_need_for_visualization(self):
        from src.task2_assistant.query_ir import build_ir
        ir = build_ir("华润三九近三年主营业务收入情况做可视化绘图")
        self.assertTrue(ir.need_chart)


class TestSQLCompiler(unittest.TestCase):
    """测试SQL编译器。"""

    def test_simple_compile(self):
        from src.task2_assistant.query_ir import build_ir
        from src.task2_assistant.sql_compiler import compile_sql
        ir = build_ir("金花股份2025年第三季度利润总额是多少？")
        sql = compile_sql(ir)
        self.assertIn("金花股份", sql)
        self.assertIn("2025Q3", sql)
        self.assertTrue("total_profit" in sql or "net_profit" in sql)
        self.assertTrue(sql.upper().startswith("SELECT"))

    def test_trend_compile(self):
        from src.task2_assistant.query_ir import build_ir
        from src.task2_assistant.sql_compiler import compile_sql
        ir = build_ir("华润三九近几年的营业总收入变化趋势")
        sql = compile_sql(ir)
        self.assertIn("华润三九", sql)
        self.assertIn("total_operating_revenue", sql)
        self.assertIn("ORDER BY", sql)

    def test_compare_compile(self):
        from src.task2_assistant.query_ir import build_ir
        from src.task2_assistant.sql_compiler import compile_sql
        ir = build_ir("华润三九和金花股份2024年的净利润对比")
        sql = compile_sql(ir)
        self.assertIn("华润三九", sql)
        self.assertIn("金花股份", sql)
        self.assertIn("stock_abbr", sql)

    def test_sql_is_select_only(self):
        from src.task2_assistant.query_ir import build_ir
        from src.task2_assistant.sql_compiler import compile_sql
        ir = build_ir("金花股份2024年利润总额")
        sql = compile_sql(ir)
        self.assertTrue(sql.upper().startswith("SELECT"))

    def test_empty_ir_returns_empty(self):
        from src.task2_assistant.query_ir import QueryIR
        from src.task2_assistant.sql_compiler import compile_sql
        ir = QueryIR()
        sql = compile_sql(ir)
        self.assertEqual(sql, "")


class TestSQLExecutor(unittest.TestCase):
    """测试SQL执行器校验。"""

    def test_validate_select(self):
        from src.task2_assistant.sql_executor import validate_sql
        ok, msg = validate_sql("SELECT * FROM income_sheet")
        self.assertTrue(ok)

    def test_reject_insert(self):
        from src.task2_assistant.sql_executor import validate_sql
        ok, msg = validate_sql("INSERT INTO income_sheet VALUES (1)")
        self.assertFalse(ok)

    def test_reject_drop(self):
        from src.task2_assistant.sql_executor import validate_sql
        ok, msg = validate_sql("DROP TABLE income_sheet")
        self.assertFalse(ok)

    def test_reject_empty(self):
        from src.task2_assistant.sql_executor import validate_sql
        ok, msg = validate_sql("")
        self.assertFalse(ok)


class TestSlotTracker(unittest.TestCase):
    """测试槽位追踪。"""

    def test_slot_inheritance(self):
        from src.task2_assistant.slot_tracker import SlotTracker, DialogSlots
        tracker = SlotTracker()
        s1 = DialogSlots(company=["华润三九"], metrics=["利润总额"])
        tracker.update(s1)
        s2 = DialogSlots(period_expr="2025年第三季度")
        merged = tracker.update(s2)
        self.assertEqual(merged.company, ["华润三九"])
        self.assertEqual(merged.metrics, ["利润总额"])
        self.assertEqual(merged.period_expr, "2025年第三季度")


class TestAnalyzer(unittest.TestCase):
    """测试分析结论生成。"""

    def test_empty_data(self):
        from src.task2_assistant.analyzer import generate_analysis
        result = generate_analysis([], "test")
        self.assertIn("未查询到", result)

    def test_trend_analysis(self):
        from src.task2_assistant.analyzer import generate_analysis
        data = [
            {"report_period": "2022FY", "total_profit": 100},
            {"report_period": "2023FY", "total_profit": 120},
            {"report_period": "2024FY", "total_profit": 150},
        ]
        result = generate_analysis(data, "趋势", "total_profit")
        self.assertIn("趋势", result)


# ═══════════════════════════════════════════════════════════
#  3. Task3 单元测试
# ═══════════════════════════════════════════════════════════

class TestReportParser(unittest.TestCase):
    """测试研报解析。"""

    def test_parse_reports(self):
        from src.task3_enhanced.report_parser import parse_research_reports
        reports = parse_research_reports()
        self.assertEqual(len(reports), 3, "应有3份研报")
        for r in reports:
            self.assertTrue(len(r.pages) > 0)
            self.assertTrue(r.title)


class TestChunker(unittest.TestCase):
    """测试分块。"""

    def test_chunk_count(self):
        from src.task3_enhanced.report_parser import parse_research_reports
        from src.task3_enhanced.chunker import chunk_all_reports
        reports = parse_research_reports()
        chunks = chunk_all_reports(reports)
        self.assertGreater(len(chunks), 40, "应有至少40个chunk")
        self.assertLess(len(chunks), 200, "不应超过200个chunk")

    def test_chunk_metadata(self):
        from src.task3_enhanced.report_parser import parse_research_reports
        from src.task3_enhanced.chunker import chunk_all_reports
        reports = parse_research_reports()
        chunks = chunk_all_reports(reports)
        for c in chunks:
            self.assertTrue(c.text)
            self.assertTrue(c.source_file)
            self.assertGreater(c.page, 0)
            self.assertIn(c.chunk_type, ("text", "chart_caption"))


class TestQueryRouter(unittest.TestCase):
    """测试查询路由。"""

    def test_route_sql(self):
        from src.task3_enhanced.query_router import route_query
        self.assertEqual(route_query("金花股份2024年利润总额是多少"), "sql")

    def test_route_rag(self):
        from src.task3_enhanced.query_router import route_query
        self.assertEqual(route_query("国家医保目录新增的中药产品有哪些"), "rag")

    def test_route_hybrid(self):
        from src.task3_enhanced.query_router import route_query
        result = route_query("华润三九收入增长的原因是什么")
        self.assertIn(result, ("hybrid", "rag"))


class TestMultiIntent(unittest.TestCase):
    """测试多意图拆解。"""

    def test_single_intent(self):
        from src.task3_enhanced.multi_intent import decompose_question
        tasks = decompose_question("金花股份2024年利润总额是多少")
        self.assertEqual(len(tasks), 1)

    def test_multi_intent_by_question_marks(self):
        from src.task3_enhanced.multi_intent import decompose_question
        q = "2024年利润最高的top10企业是哪些？这些企业的利润同比是多少？年同比涨幅最大的是哪家？"
        tasks = decompose_question(q)
        self.assertGreaterEqual(len(tasks), 2)

    def test_topological_sort(self):
        from src.task3_enhanced.multi_intent import SubTask, topological_sort
        tasks = [
            SubTask(id=1, task_type="sql", description="t1"),
            SubTask(id=2, task_type="sql", description="t2", deps=[1]),
            SubTask(id=3, task_type="compute", description="t3", deps=[2]),
        ]
        sorted_tasks = topological_sort(tasks)
        ids = [t.id for t in sorted_tasks]
        self.assertLess(ids.index(1), ids.index(2))
        self.assertLess(ids.index(2), ids.index(3))


class TestClaimEvidenceAligner(unittest.TestCase):
    """测试归因对齐器。"""

    def test_split_claims(self):
        from src.task3_enhanced.claim_evidence_aligner import align_claims_evidence
        result = align_claims_evidence(
            "华润三九2024年收入持续增长。主要得益于CHC业务扩张。",
            sql_results=[{"total_operating_revenue": 1000}],
            sql_used="SELECT ...",
        )
        self.assertGreaterEqual(len(result.claims), 1)
        types_found = {c.claim_type for c in result.claims}
        self.assertTrue(types_found)

    def test_references_from_rag(self):
        from src.task3_enhanced.claim_evidence_aligner import align_claims_evidence
        from src.task3_enhanced.report_parser import ReportChunk
        mock_chunk = ReportChunk(
            text="CHC业务增长迅速", source_file="test.pdf",
            page=1, stock_name="华润三九")
        result = align_claims_evidence(
            "收入增长原因是CHC业务。",
            rag_chunks=[(mock_chunk, 0.9)],
        )
        self.assertTrue(len(result.references) > 0)
        self.assertEqual(result.references[0]["paper_path"], "test.pdf")


# ═══════════════════════════════════════════════════════════
#  4. 集成测试：模块间数据流
# ═══════════════════════════════════════════════════════════

class TestDataFlowTask1(unittest.TestCase):
    """集成测试：Task1 全链路数据流。"""

    def test_registry_to_extractor_to_record(self):
        """注册表→模板→提取→记录 全链路。"""
        from src.task1_parse.report_registry import build_registry, get_primary_reports
        from src.task1_parse.template_library import find_template, get_table_types_for_report
        from src.task1_parse.section_locator import locate_sections, find_financial_section_start
        from src.task1_parse.cell_extractor import extract_from_pages
        from src.task1_parse.db_loader import cells_to_record
        from src.task1_parse.data_validator import run_full_validation

        registry = build_registry()
        primaries = get_primary_reports(registry)

        # 选取一个季报做端到端测试
        entry = next(e for e in primaries if e.report_period == "2025Q3" and e.stock_code == "600080")

        table_types = get_table_types_for_report(entry.report_type)
        tmpl = find_template(entry.exchange, entry.report_type, "balance_sheet")
        self.assertIsNotNone(tmpl)

        sections = locate_sections(entry.file_path, [tmpl])
        self.assertIn("balance_sheet", sections)

        cells = extract_from_pages(entry.file_path, tmpl, sections["balance_sheet"],
                                   entry.stock_code, entry.report_period)
        self.assertGreater(len(cells), 5, "应提取到至少5个字段")

        # 每个 cell 的溯源完整
        for c in cells:
            self.assertTrue(c.source_file)
            self.assertGreater(c.page_number, 0)
            self.assertTrue(c.target_field)
            self.assertIsNotNone(c.value_converted)

        record = cells_to_record(cells, entry.stock_code, entry.stock_abbr,
                                 entry.report_period, 2025, 20253)
        self.assertEqual(record["stock_code"], "600080")
        self.assertEqual(record["report_period"], "2025Q3")
        self.assertIsNotNone(record.get("asset_total_assets"))

        vr = run_full_validation(cells, record, "balance_sheet")
        self.assertFalse(vr.has_errors, f"校验不应有硬错误: {[e.message for e in vr.errors]}")


class TestDataFlowTask2(unittest.TestCase):
    """集成测试：Task2 问题→IR→SQL 数据流。"""

    def test_question_to_sql(self):
        """问题→IR→SQL 全链路。"""
        from src.task2_assistant.query_ir import build_ir
        from src.task2_assistant.sql_compiler import compile_sql

        ir = build_ir("金花股份2025年第三季度利润总额是多少？")
        self.assertIn("金花股份", ir.company)
        self.assertTrue(ir.resolved_metrics)
        self.assertEqual(ir.periods, ["2025Q3"])

        sql = compile_sql(ir)
        self.assertIn("SELECT", sql.upper())
        self.assertTrue("total_profit" in sql or "net_profit" in sql)
        self.assertIn("金花股份", sql)
        self.assertIn("2025Q3", sql)

    def test_multi_turn_flow(self):
        """多轮对话数据流完整性。"""
        from src.task2_assistant.query_ir import build_ir
        from src.task2_assistant.sql_compiler import compile_sql

        ir1 = build_ir("金花股份利润总额是多少")
        # 第二轮 "2025年第三季度的" 继承上轮
        ir2 = build_ir("2025年第三季度的", prev_ir=ir1)
        self.assertIn("金花股份", ir2.company)
        self.assertIn("利润总额", ir2.metric_ids)
        self.assertEqual(ir2.periods, ["2025Q3"])

        sql = compile_sql(ir2)
        self.assertIn("2025Q3", sql)
        self.assertIn("金花股份", sql)

    def test_trend_generates_chart_flag(self):
        """趋势查询自动需要图表。"""
        from src.task2_assistant.query_ir import build_ir
        ir = build_ir("金花股份近几年的利润总额变化趋势是什么样的")
        self.assertTrue(ir.need_chart)
        self.assertEqual(ir.chart_type_hint, "line")
        self.assertGreater(len(ir.periods), 1)


class TestDataFlowTask3(unittest.TestCase):
    """集成测试：Task3 知识库构建+检索 数据流。"""

    def test_parse_to_chunk_flow(self):
        """研报解析→分块 数据流。"""
        from src.task3_enhanced.report_parser import parse_research_reports
        from src.task3_enhanced.chunker import chunk_all_reports

        reports = parse_research_reports()
        self.assertEqual(len(reports), 3)

        chunks = chunk_all_reports(reports)
        self.assertGreater(len(chunks), 0)

        # 每个 chunk 保留元数据
        for c in chunks:
            self.assertTrue(c.text)
            self.assertTrue(c.source_file)
            self.assertIn(c.chunk_type, ("text", "chart_caption"))

        # 个股研报有 stock_name
        ind_chunks = [c for c in chunks if c.is_individual]
        self.assertTrue(any(c.stock_name == "华润三九" for c in ind_chunks))

    def test_router_determines_path(self):
        """路由器决定正确的处理路径。"""
        from src.task3_enhanced.query_router import route_query
        self.assertEqual(route_query("金花股份2024年利润总额是多少"), "sql")
        self.assertEqual(route_query("国家医保目录新增的中药产品有哪些"), "rag")
        self.assertIn(route_query("华润三九收入上升的原因是什么"), ("hybrid", "rag"))

    def test_multi_intent_preserves_deps(self):
        """多意图拆解的依赖关系正确。"""
        from src.task3_enhanced.multi_intent import decompose_question, topological_sort
        q = "2024年利润最高的top10企业是哪些？这些企业的利润同比是多少？涨幅最大的是哪家？"
        tasks = decompose_question(q)
        sorted_tasks = topological_sort(tasks)
        # 拓扑序中，无依赖的任务在前
        for t in sorted_tasks:
            for dep_id in t.deps:
                dep_pos = next(i for i, st in enumerate(sorted_tasks) if st.id == dep_id)
                cur_pos = next(i for i, st in enumerate(sorted_tasks) if st.id == t.id)
                self.assertLess(dep_pos, cur_pos)


class TestPipelineEndToEnd(unittest.TestCase):
    """Pipeline 端到端 dry-run 测试。"""

    def test_full_pipeline_dryrun(self):
        """完整Pipeline dry-run 不崩溃。"""
        from pipeline import run_pipeline
        result = run_pipeline(use_db=False, skip_index=True)

        self.assertIsNotNone(result.task1)
        self.assertIsNotNone(result.task2)
        self.assertIsNotNone(result.task3)

        self.assertGreater(result.task1.processed_reports, 0)
        self.assertGreater(len(result.task1.records), 0)

        self.assertGreater(len(result.task2.results), 0)
        self.assertTrue(result.task2.excel_path)

        self.assertGreater(len(result.task3.results), 0)
        self.assertTrue(result.task3.excel_path)


# ═══════════════════════════════════════════════════════════
#  5. 评测框架自测
# ═══════════════════════════════════════════════════════════

class TestEvalFramework(unittest.TestCase):
    """测试评测模块自身正确性。"""

    def test_extract_eval_perfect(self):
        from src.eval.extract_eval import evaluate_extraction
        golden = {"f1": 100.0, "f2": 200.0}
        pred = {"f1": 100.0, "f2": 200.0}
        r = evaluate_extraction(pred, golden)
        self.assertEqual(r["f1"], 1.0)

    def test_extract_eval_partial(self):
        from src.eval.extract_eval import evaluate_extraction
        golden = {"f1": 100.0, "f2": 200.0}
        pred = {"f1": 100.0}
        r = evaluate_extraction(pred, golden)
        self.assertEqual(r["tp"], 1)
        self.assertEqual(r["fn"], 1)

    def test_rag_recall_at_k(self):
        from src.eval.rag_eval import recall_at_k
        self.assertAlmostEqual(recall_at_k(["a", "b", "c"], {"a", "c"}, k=3), 1.0)
        self.assertAlmostEqual(recall_at_k(["a", "b", "c"], {"a", "d"}, k=3), 0.5)

    def test_rag_mrr(self):
        from src.eval.rag_eval import mrr
        self.assertAlmostEqual(mrr(["a", "b", "c"], {"b"}), 0.5)
        self.assertAlmostEqual(mrr(["x", "y"], {"z"}), 0.0)

    def test_sql_eval(self):
        from src.eval.sql_eval import evaluate_sql
        r = evaluate_sql("SELECT 1", [{"v": 1}], "SELECT 1", [{"v": 1}])
        self.assertTrue(r["execution_success"])
        self.assertAlmostEqual(r["result_consistency"], 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
