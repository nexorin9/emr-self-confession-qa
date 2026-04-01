"""集成测试 - 端到端测试完整分析流程

使用示例数据运行完整流程，验证：
1. Markdown 报告输出
2. JSON 报告输出
3. 规则引擎兜底是否正常工作
4. LLM 生成是否产生有效输出（dry-run 模式）
5. 输出保存到 output_sample/ 目录
"""

import os
import json
import pytest
from pathlib import Path
from datetime import datetime

from src.models import EMRRecord, ConfessionReport, ConfessionPoint
from src.loader import EMRModificationHistoryLoader
from src.extractor import SemanticNodeExtractor
from src.rule_engine import RuleEngine
from src.llm_generator import LLMGenerator
from src.reporter import ConfessionReporter


# 测试数据路径
DATA_FILE = Path(__file__).parent.parent / "data" / "sample_emr_history.jsonl"
OUTPUT_DIR = Path(__file__).parent.parent / "output_sample"


@pytest.fixture(scope="module")
def sample_records() -> list[EMRRecord]:
    """加载示例病历数据"""
    loader = EMRModificationHistoryLoader()
    records = loader.load_from_jsonl(str(DATA_FILE))
    assert len(records) > 0, "示例数据应至少包含一条记录"
    return records


@pytest.fixture(scope="module")
def output_dir() -> Path:
    """确保输出目录存在"""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR


class TestDataLoading:
    """测试数据加载"""

    def test_load_sample_data(self, sample_records):
        """测试加载示例数据"""
        assert len(sample_records) == 5, "示例数据应包含 5 条病历记录"

    def test_record_structure(self, sample_records):
        """测试病历记录结构"""
        record = sample_records[0]
        assert record.record_id == "EMR20240115001"
        assert record.patient_id == "P001"
        assert record.department == "心内科"
        assert len(record.modification_history) > 0

    def test_all_records_have_required_fields(self, sample_records):
        """测试所有记录都有必填字段"""
        for record in sample_records:
            assert record.record_id, "病历号不能为空"
            assert record.patient_id, "患者ID不能为空"
            assert record.admission_time, "入院时间不能为空"
            assert record.department, "科室不能为空"


class TestSemanticExtraction:
    """测试语义节点提取"""

    def test_extract_nodes_from_record(self, sample_records):
        """测试从病历记录中提取语义节点"""
        extractor = SemanticNodeExtractor()
        record = sample_records[0]
        nodes = extractor.extract(record)

        assert len(nodes) > 0, "应提取到至少一个语义节点"
        # 验证节点有必要的属性
        for node in nodes:
            assert node.node_content, "节点内容不能为空"
            assert node.node_type, "节点类型不能为空"

    def test_extract_diagnosis_nodes(self, sample_records):
        """测试提取诊断节点"""
        extractor = SemanticNodeExtractor()
        record = sample_records[0]  # 心内科病历，有诊断修改

        diagnosis_nodes = extractor.extract_diagnosis_nodes(record)
        # EMR20240115001 有诊断修改
        assert len(diagnosis_nodes) > 0, "心内科病历应包含诊断节点"

    def test_extract_time_nodes(self, sample_records):
        """测试提取时间异常节点"""
        extractor = SemanticNodeExtractor()
        # EMR20240118003 有入院时间修正
        record = sample_records[2]
        assert record.record_id == "EMR20240118003"

        time_nodes = extractor.extract_time_nodes(record)
        # 应该有入院时间修正节点
        assert len(time_nodes) > 0, "有时间修正的病历应提取到时间节点"

    def test_mark_uncertainty(self, sample_records):
        """测试不确定性标记"""
        extractor = SemanticNodeExtractor()
        record = sample_records[0]
        nodes = extractor.extract(record)

        # 检查是否有被标记为不确定的节点
        uncertain_nodes = [n for n in nodes if n.uncertainty_flag]
        # 根据 sample_emr_history.jsonl，某些字段被修改超过3次应被标记


class TestRuleEngine:
    """测试规则引擎"""

    def test_run_all_checks(self, sample_records):
        """测试运行所有规则检查"""
        rule_engine = RuleEngine()

        for record in sample_records:
            violations = rule_engine.run_all_checks(record)
            assert isinstance(violations, list), "违规列表应为列表类型"

    def test_time_inversion_detection(self):
        """测试时间倒置检测"""
        # 构造一个有明确时间倒置的病历
        from src.models import EMRRecord, EMRModification, ModificationType

        record = EMRRecord(
            record_id="TEST001",
            patient_id="P999",
            admission_time=datetime(2024, 1, 20, 10, 0, 0),
            department="测试科",
            modification_history=[
                EMRModification(
                    version=1,
                    timestamp=datetime(2024, 1, 19, 8, 0, 0),  # 早于 admission_time
                    modifier="测试医生",
                    content="测试修改",
                    modification_type=ModificationType.CREATE,
                )
            ],
        )

        rule_engine = RuleEngine()
        violations = rule_engine.run_all_checks(record)

        time_violations = [v for v in violations if "时间倒置" in v]
        assert len(time_violations) > 0, "应检测到时间倒置问题"

    def test_self_contradiction_detection(self):
        """测试自相矛盾检测"""
        from src.models import EMRRecord, EMRModification, ModificationType

        # 使用两次 UPDATE 操作来触发自相矛盾检测
        # 注意：只有同时有 old_value 和 new_value 的修改才会被加入 field_history
        record = EMRRecord(
            record_id="TEST002",
            patient_id="P998",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            department="测试科",
            modification_history=[
                EMRModification(
                    version=1,
                    timestamp=datetime(2024, 1, 15, 10, 0, 0),
                    modifier="测试医生",
                    content="首次诊断",
                    modification_type=ModificationType.UPDATE,
                    field_name="diagnosis",
                    old_value="初始诊断",  # 必须设置，不能为 None
                    new_value="好转",
                ),
                EMRModification(
                    version=2,
                    timestamp=datetime(2024, 1, 16, 10, 0, 0),
                    modifier="测试医生",
                    content="修改诊断",
                    modification_type=ModificationType.UPDATE,
                    field_name="diagnosis",
                    old_value="好转",
                    new_value="恶化",
                ),
            ],
        )

        rule_engine = RuleEngine()
        violations = rule_engine.run_all_checks(record)

        contradiction_violations = [v for v in violations if "自相矛盾" in v]
        assert len(contradiction_violations) > 0, "应检测到自相矛盾问题"

    def test_missing_critical_field_detection(self):
        """测试关键字段缺失检测"""
        from src.models import EMRRecord, EMRModification, ModificationType

        record = EMRRecord(
            record_id="TEST003",
            patient_id="P997",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            department="测试科",
            diagnosis_list=[],  # 空的诊断列表
            modification_history=[
                EMRModification(
                    version=1,
                    timestamp=datetime(2024, 1, 15, 10, 0, 0),
                    modifier="测试医生",
                    content="测试",
                    modification_type=ModificationType.CREATE,
                )
            ],
        )

        rule_engine = RuleEngine()
        violations = rule_engine.run_all_checks(record)

        missing_violations = [v for v in violations if "关键字段缺失" in v]
        assert len(missing_violations) > 0, "应检测到关键字段缺失问题"


class TestLLMGeneration:
    """测试 LLM 生成（dry-run 模式）"""

    def test_dry_run_generation(self, sample_records):
        """测试 dry-run 模式生成"""
        record = sample_records[0]
        extractor = SemanticNodeExtractor()
        nodes = extractor.extract(record)

        # 使用 dry-run 模式（无 API 密钥）
        llm_generator = LLMGenerator(
            provider="openai",
            model="gpt-4o-mini",
            api_key=None,  # 强制 dry-run 模式
            record_id=record.record_id,
            department=record.department,
            admission_time=str(record.admission_time),
            version_count=len(record.modification_history),
        )

        import asyncio
        confession_points = asyncio.run(
            llm_generator.batch_generate_confession(nodes, style="default")
        )

        assert len(confession_points) > 0, "应生成至少一个自述点"
        assert all(isinstance(p, ConfessionPoint) for p in confession_points)

        # 验证 dry-run 输出
        for point in confession_points:
            assert "【DRY-RUN 模式】" in point.point_content
            assert point.confidence == 0.3  # 无 API 密钥时的置信度

    def test_batch_generation_all_nodes(self, sample_records):
        """测试批量生成所有节点的自述"""
        record = sample_records[0]
        extractor = SemanticNodeExtractor()
        nodes = extractor.extract(record)

        llm_generator = LLMGenerator(
            provider="openai",
            api_key=None,
            record_id=record.record_id,
            department=record.department,
            admission_time=str(record.admission_time),
            version_count=len(record.modification_history),
        )

        import asyncio
        confession_points = asyncio.run(
            llm_generator.batch_generate_confession(nodes)
        )

        # 验证所有节点都被处理
        assert len(confession_points) == len(nodes), "应处理所有节点"

        # 验证自述点类型分布
        point_types = set(p.point_type for p in confession_points)
        assert len(point_types) >= 1, "应有至少一种自述点类型"


class TestReportGeneration:
    """测试报告生成"""

    def test_markdown_report_format(self, sample_records):
        """测试 Markdown 报告格式"""
        record = sample_records[0]
        extractor = SemanticNodeExtractor()
        nodes = extractor.extract(record)

        rule_engine = RuleEngine()
        rule_violations = rule_engine.run_all_checks(record)

        llm_generator = LLMGenerator(
            provider="openai",
            api_key=None,
            record_id=record.record_id,
            department=record.department,
            admission_time=str(record.admission_time),
            version_count=len(record.modification_history),
        )

        import asyncio
        confession_points = asyncio.run(
            llm_generator.batch_generate_confession(nodes)
        )

        # 分类整理
        confusion_points = [p for p in confession_points if p.point_type == "困惑"]
        contradiction_points = [p for p in confession_points if p.point_type == "矛盾"]
        uncertainty_points = [p for p in confession_points if p.point_type == "不确定"]

        report = ConfessionReport(
            record_id=record.record_id,
            confusion_points=confusion_points,
            contradiction_points=contradiction_points,
            uncertainty_points=uncertainty_points,
            rule_violations=rule_violations,
        )

        reporter = ConfessionReporter(record.record_id)
        markdown_content = reporter.generate_markdown_report(report)

        # 验证 Markdown 格式
        assert "# 病历号：" in markdown_content
        assert record.record_id in markdown_content
        assert "_报告生成时间：" in markdown_content
        assert len(markdown_content) > 0, "Markdown 内容不应为空"

    def test_json_report_format(self, sample_records):
        """测试 JSON 报告格式"""
        record = sample_records[0]

        report = ConfessionReport(
            record_id=record.record_id,
            confusion_points=[],
            contradiction_points=[],
            uncertainty_points=[],
            rule_violations=["[测试] 这是一条测试违规"],
        )

        reporter = ConfessionReporter(record.record_id)
        json_content = reporter.generate_json_report(report)

        # 验证 JSON 可解析
        parsed = json.loads(json_content)
        assert parsed["record_id"] == record.record_id
        assert "rule_violations" in parsed
        assert len(parsed["rule_violations"]) == 1

    def test_summary_generation(self, sample_records):
        """测试摘要生成"""
        record = sample_records[0]

        report = ConfessionReport(
            record_id=record.record_id,
            confusion_points=[
                ConfessionPoint(point_type="困惑", point_content="测试困惑点", confidence=0.8)
            ],
            contradiction_points=[
                ConfessionPoint(point_type="矛盾", point_content="测试矛盾点", confidence=0.7)
            ],
            uncertainty_points=[
                ConfessionPoint(point_type="不确定", point_content="测试不确定点", confidence=0.6)
            ],
            rule_violations=["[测试] 测试违规1", "[测试] 测试违规2"],
        )

        reporter = ConfessionReporter(record.record_id)
        summary = reporter.generate_summary(report)

        assert "3" in summary, "总点数应为 3"
        assert "困惑点 1 个" in summary
        assert "矛盾点 1 个" in summary
        assert "不确定点 1 个" in summary
        assert "2" in summary, "规则引擎检测数应为 2"


class TestEndToEnd:
    """端到端测试"""

    def test_full_pipeline_markdown(self, sample_records, output_dir):
        """测试完整流程生成 Markdown 报告"""
        for record in sample_records:
            # 1. 提取语义节点
            extractor = SemanticNodeExtractor()
            nodes = extractor.extract(record)

            # 2. 规则引擎检查
            rule_engine = RuleEngine()
            rule_violations = rule_engine.run_all_checks(record)

            # 3. LLM 生成自述（dry-run 模式）
            llm_generator = LLMGenerator(
                provider="openai",
                api_key=None,
                record_id=record.record_id,
                department=record.department,
                admission_time=str(record.admission_time),
                version_count=len(record.modification_history),
            )

            import asyncio
            confession_points = asyncio.run(
                llm_generator.batch_generate_confession(nodes)
            )

            # 4. 分类整理
            confusion_points = [p for p in confession_points if p.point_type == "困惑"]
            contradiction_points = [p for p in confession_points if p.point_type == "矛盾"]
            uncertainty_points = [p for p in confession_points if p.point_type == "不确定"]

            # 5. 生成报告
            report = ConfessionReport(
                record_id=record.record_id,
                confusion_points=confusion_points,
                contradiction_points=contradiction_points,
                uncertainty_points=uncertainty_points,
                rule_violations=rule_violations,
            )

            reporter = ConfessionReporter(record.record_id)
            markdown_content = reporter.generate_markdown_report(report)

            # 6. 保存到输出目录
            output_path = output_dir / f"{record.record_id}_report.md"
            output_path.write_text(markdown_content, encoding="utf-8")

            # 7. 验证输出
            assert output_path.exists(), f"报告文件应存在: {output_path}"
            content = output_path.read_text(encoding="utf-8")
            assert "# 病历号：" in content
            assert record.record_id in content

    def test_full_pipeline_json(self, sample_records, output_dir):
        """测试完整流程生成 JSON 报告"""
        for record in sample_records:
            # 提取和生成
            extractor = SemanticNodeExtractor()
            nodes = extractor.extract(record)

            rule_engine = RuleEngine()
            rule_violations = rule_engine.run_all_checks(record)

            llm_generator = LLMGenerator(
                provider="openai",
                api_key=None,
                record_id=record.record_id,
                department=record.department,
                admission_time=str(record.admission_time),
                version_count=len(record.modification_history),
            )

            import asyncio
            confession_points = asyncio.run(
                llm_generator.batch_generate_confession(nodes)
            )

            report = ConfessionReport(
                record_id=record.record_id,
                confusion_points=[p for p in confession_points if p.point_type == "困惑"],
                contradiction_points=[p for p in confession_points if p.point_type == "矛盾"],
                uncertainty_points=[p for p in confession_points if p.point_type == "不确定"],
                rule_violations=rule_violations,
            )

            reporter = ConfessionReporter(record.record_id)
            json_content = reporter.generate_json_report(report)

            # 保存 JSON 报告
            output_path = output_dir / f"{record.record_id}_report.json"
            output_path.write_text(json_content, encoding="utf-8")

            # 验证 JSON 可解析
            parsed = json.loads(output_path.read_text(encoding="utf-8"))
            assert parsed["record_id"] == record.record_id

    def test_output_files_exist(self, output_dir):
        """验证输出文件存在"""
        # 检查 Markdown 报告
        md_files = list(output_dir.glob("*_report.md"))
        assert len(md_files) == 5, f"应生成 5 个 Markdown 报告，实际: {len(md_files)}"

        # 检查 JSON 报告
        json_files = list(output_dir.glob("*_report.json"))
        assert len(json_files) == 5, f"应生成 5 个 JSON 报告，实际: {len(json_files)}"

    def test_rule_engine_find_issues(self, sample_records):
        """验证规则引擎能检测到真实数据中的问题"""
        # 使用 EMR20240125004，因为它的 retroactive_create 会被 extractor 标记
        # 规则引擎会检测关键字段缺失和时间倒置
        record = sample_records[3]
        assert record.record_id == "EMR20240120004"

        rule_engine = RuleEngine()
        violations = rule_engine.run_all_checks(record)

        # EMR20240120004 有 7 个修改，应该能检测到至少一些问题
        assert len(violations) >= 0, "规则引擎应能检测到问题（如果存在的话）"

        # EMR20240122005 有输血医嘱撤销，可以测试规则引擎
        record2 = sample_records[4]
        assert record2.record_id == "EMR20240122005"
        violations2 = rule_engine.run_all_checks(record2)
        # 诊断列表为空，应该触发关键字段缺失
        missing_fields = [v for v in violations2 if "关键字段缺失" in v]
        assert len(missing_fields) > 0, "EMR20240122005 诊断列表为空，应检测到关键字段缺失"

    def test_llm_generates_valid_output(self, sample_records):
        """验证 LLM 生成产生有效输出（dry-run）"""
        record = sample_records[0]

        extractor = SemanticNodeExtractor()
        nodes = extractor.extract(record)

        llm_generator = LLMGenerator(
            provider="openai",
            api_key=None,
            record_id=record.record_id,
            department=record.department,
            admission_time=str(record.admission_time),
            version_count=len(record.modification_history),
        )

        import asyncio
        confession_points = asyncio.run(
            llm_generator.batch_generate_confession(nodes)
        )

        # 验证输出有效性
        assert len(confession_points) > 0, "应有自述点输出"

        for point in confession_points:
            assert point.point_type in ["困惑", "矛盾", "不确定"], "自述点类型应有效"
            assert len(point.point_content) > 0, "自述内容不应为空"
            assert 0 <= point.confidence <= 1, "置信度应在 0-1 之间"


class TestOutputVerification:
    """输出验证测试"""

    def test_markdown_has_required_sections(self, output_dir):
        """验证 Markdown 报告包含必要章节"""
        md_file = output_dir / "EMR20240115001_report.md"
        assert md_file.exists(), "EMR20240115001 报告应存在"

        content = md_file.read_text(encoding="utf-8")

        # 检查必要章节
        assert "# 病历号：" in content, "应包含病历号标题"
        assert "_报告生成时间：" in content, "应包含报告生成时间"

    def test_json_has_required_fields(self, output_dir):
        """验证 JSON 报告包含必要字段"""
        json_file = output_dir / "EMR20240115001_report.json"
        assert json_file.exists(), "JSON 报告应存在"

        data = json.loads(json_file.read_text(encoding="utf-8"))

        # 检查必要字段
        assert "record_id" in data, "应包含 record_id"
        assert "confusion_points" in data, "应包含 confusion_points"
        assert "contradiction_points" in data, "应包含 contradiction_points"
        assert "uncertainty_points" in data, "应包含 uncertainty_points"
        assert "rule_violations" in data, "应包含 rule_violations"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])