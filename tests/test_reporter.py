"""报告生成器测试"""

from datetime import datetime
import json
import pytest

from src.reporter import ConfessionReporter
from src.models import (
    ConfessionReport,
    ConfessionPoint,
    SemanticNode,
    NodeType,
)


class TestConfessionReporter:
    """测试 ConfessionReporter 类"""

    @pytest.fixture
    def reporter(self):
        """创建报告生成器实例"""
        return ConfessionReporter(record_id="EMR20240115001")

    @pytest.fixture
    def sample_report(self):
        """创建示例报告"""
        return ConfessionReport(
            record_id="EMR20240115001",
            confusion_points=[
                ConfessionPoint(
                    point_type="困惑",
                    point_content="我对诊断从'不稳定性心绞痛'改为'急性冠脉综合征'感到困惑...",
                    confidence=0.9,
                ),
            ],
            contradiction_points=[
                ConfessionPoint(
                    point_type="矛盾",
                    point_content="病程记录说我'病情稳定'，但同时又有'心脏增大'的补充诊断...",
                    confidence=0.85,
                ),
            ],
            uncertainty_points=[
                ConfessionPoint(
                    point_type="不确定",
                    point_content="既往史补充'父亲有冠心病史'，这对诊断有什么影响我不确定...",
                    confidence=0.7,
                ),
            ],
            rule_violations=[
                "[时间倒置] 版本 3 的修改时间早于入院时间",
            ],
            overall_summary="本病历共发现 3 个问题，需要进一步核实。",
        )

    @pytest.fixture
    def empty_report(self):
        """创建空报告"""
        return ConfessionReport(record_id="EMR_EMPTY001")

    # ===== Markdown 报告生成测试 =====

    def test_generate_markdown_report_basic(self, reporter, sample_report):
        """测试生成基本 Markdown 报告"""
        md = reporter.generate_markdown_report(sample_report)

        assert "# 病历号：EMR20240115001" in md
        assert "## 我的困惑" in md
        assert "## 我的矛盾" in md
        assert "## 我的不确定点" in md
        assert "## 规则引擎检测结果" in md

    def test_generate_markdown_report_contains_content(self, reporter, sample_report):
        """测试 Markdown 报告包含自述内容"""
        md = reporter.generate_markdown_report(sample_report)

        assert "不稳定性心绞痛" in md
        assert "病情稳定" in md
        assert "父亲有冠心病史" in md

    def test_generate_markdown_report_confidence(self, reporter, sample_report):
        """测试 Markdown 报告包含置信度"""
        md = reporter.generate_markdown_report(sample_report)

        assert "置信度" in md
        assert "90%" in md or "9" in md

    def test_generate_markdown_report_rule_violations(self, reporter, sample_report):
        """测试 Markdown 报告包含规则违规"""
        md = reporter.generate_markdown_report(sample_report)

        assert "[时间倒置]" in md
        assert "版本 3" in md

    def test_generate_markdown_report_overall_summary(self, reporter, sample_report):
        """测试 Markdown 报告包含总体摘要"""
        md = reporter.generate_markdown_report(sample_report)

        assert "## 总体摘要" in md
        assert "3 个问题" in md

    def test_generate_markdown_report_without_rule_violations(self, reporter, sample_report):
        """测试不包含规则违规的 Markdown 报告"""
        report_no_rules = ConfessionReport(
            record_id="EMR20240115001",
            confusion_points=sample_report.confusion_points,
            rule_violations=[],
        )

        md = reporter.generate_markdown_report(report_no_rules, include_rule_violations=True)
        assert "## 规则引擎检测结果" not in md

    def test_generate_markdown_report_exclude_rule_violations_flag(
        self, reporter, sample_report
    ):
        """测试 exclude_rule_violations 参数"""
        md = reporter.generate_markdown_report(
            sample_report, include_rule_violations=False
        )
        assert "## 规则引擎检测结果" not in md
        assert "[时间倒置]" not in md

    def test_generate_markdown_report_empty_sections(self, reporter, empty_report):
        """测试空部分的 Markdown 报告"""
        md = reporter.generate_markdown_report(empty_report)

        # 空报告不应有困惑/矛盾/不确定点部分
        assert "## 我的困惑" not in md
        assert "## 我的矛盾" not in md
        assert "## 我的不确定点" not in md
        assert "## 规则引擎检测结果" not in md
        assert "## 总体摘要" not in md

    def test_generate_markdown_report_only_confusion(self, reporter):
        """测试只有困惑点的报告"""
        report = ConfessionReport(
            record_id="EMR_CONFUSION",
            confusion_points=[
                ConfessionPoint(point_type="困惑", point_content="困惑内容"),
            ],
        )

        md = reporter.generate_markdown_report(report)
        assert "## 我的困惑" in md
        assert "## 我的矛盾" not in md
        assert "## 我的不确定点" not in md

    def test_generate_markdown_report_multiple_points(self, reporter):
        """测试多个自述点"""
        report = ConfessionReport(
            record_id="EMR_MULTI",
            confusion_points=[
                ConfessionPoint(point_type="困惑", point_content="困惑1"),
                ConfessionPoint(point_type="困惑", point_content="困惑2"),
                ConfessionPoint(point_type="困惑", point_content="困惑3"),
            ],
        )

        md = reporter.generate_markdown_report(report)
        assert "困惑点 1" in md
        assert "困惑点 2" in md
        assert "困惑点 3" in md

    def test_generate_markdown_report_with_related_node(self, reporter):
        """测试带关联节点的报告"""
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="诊断修改：从肺炎到支气管肺炎",
        )
        report = ConfessionReport(
            record_id="EMR_NODE",
            confusion_points=[
                ConfessionPoint(
                    point_type="困惑",
                    point_content="诊断变化让我困惑",
                    related_node=node,
                ),
            ],
        )

        md = reporter.generate_markdown_report(report)
        assert "关联节点" in md
        assert "诊断修改" in md

    # ===== JSON 报告生成测试 =====

    def test_generate_json_report_basic(self, reporter, sample_report):
        """测试生成基本 JSON 报告"""
        json_str = reporter.generate_json_report(sample_report)
        data = json.loads(json_str)

        assert data["record_id"] == "EMR20240115001"
        assert "report_time" in data

    def test_generate_json_report_confusion_points(self, reporter, sample_report):
        """测试 JSON 报告包含困惑点"""
        json_str = reporter.generate_json_report(sample_report)
        data = json.loads(json_str)

        assert len(data["confusion_points"]) == 1
        assert data["confusion_points"][0]["type"] == "困惑"
        assert "不稳定性心绞痛" in data["confusion_points"][0]["content"]

    def test_generate_json_report_contradiction_points(self, reporter, sample_report):
        """测试 JSON 报告包含矛盾点"""
        json_str = reporter.generate_json_report(sample_report)
        data = json.loads(json_str)

        assert len(data["contradiction_points"]) == 1
        assert data["contradiction_points"][0]["type"] == "矛盾"

    def test_generate_json_report_uncertainty_points(self, reporter, sample_report):
        """测试 JSON 报告包含不确定点"""
        json_str = reporter.generate_json_report(sample_report)
        data = json.loads(json_str)

        assert len(data["uncertainty_points"]) == 1
        assert data["uncertainty_points"][0]["type"] == "不确定"

    def test_generate_json_report_rule_violations(self, reporter, sample_report):
        """测试 JSON 报告包含规则违规"""
        json_str = reporter.generate_json_report(sample_report)
        data = json.loads(json_str)

        assert len(data["rule_violations"]) == 1
        assert "[时间倒置]" in data["rule_violations"][0]

    def test_generate_json_report_overall_summary(self, reporter, sample_report):
        """测试 JSON 报告包含总体摘要"""
        json_str = reporter.generate_json_report(sample_report)
        data = json.loads(json_str)

        assert data["overall_summary"] is not None
        assert "3 个问题" in data["overall_summary"]

    def test_generate_json_report_empty(self, reporter, empty_report):
        """测试空报告的 JSON"""
        json_str = reporter.generate_json_report(empty_report)
        data = json.loads(json_str)

        # reporter 使用自身的 record_id，而非 report 中的 record_id
        assert data["record_id"] == "EMR20240115001"
        assert data["confusion_points"] == []
        assert data["contradiction_points"] == []
        assert data["uncertainty_points"] == []
        assert data["rule_violations"] == []

    def test_generate_json_report_confidence(self, reporter, sample_report):
        """测试 JSON 报告包含置信度"""
        json_str = reporter.generate_json_report(sample_report)
        data = json.loads(json_str)

        assert data["confusion_points"][0]["confidence"] == 0.9

    def test_generate_json_report_related_node(self, reporter):
        """测试 JSON 报告中关联节点序列化"""
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="测试节点内容",
        )
        report = ConfessionReport(
            record_id="EMR_JSON_NODE",
            confusion_points=[
                ConfessionPoint(
                    point_type="困惑",
                    point_content="测试",
                    related_node=node,
                ),
            ],
        )

        json_str = reporter.generate_json_report(report)
        data = json.loads(json_str)

        assert data["confusion_points"][0]["related_node"] == "测试节点内容"

    def test_generate_json_report_related_node_none(self, reporter):
        """测试 JSON 报告中关联节点为空"""
        report = ConfessionReport(
            record_id="EMR_JSON_NONE",
            confusion_points=[
                ConfessionPoint(
                    point_type="困惑",
                    point_content="测试",
                    related_node=None,
                ),
            ],
        )

        json_str = reporter.generate_json_report(report)
        data = json.loads(json_str)

        assert data["confusion_points"][0]["related_node"] is None

    # ===== 摘要生成测试 =====

    def test_generate_summary_with_issues(self, reporter, sample_report):
        """测试生成有问题的摘要"""
        summary = reporter.generate_summary(sample_report)

        assert "3" in summary
        assert "困惑点" in summary
        assert "矛盾点" in summary
        assert "不确定点" in summary
        assert "规则引擎" in summary

    def test_generate_summary_no_issues(self, reporter, empty_report):
        """测试生成无问题的摘要"""
        summary = reporter.generate_summary(empty_report)

        assert "未发现明显问题" in summary

    def test_generate_summary_only_confusion(self, reporter):
        """测试只有困惑点的摘要"""
        report = ConfessionReport(
            record_id="EMR_SUM_CONF",
            confusion_points=[
                ConfessionPoint(point_type="困惑", point_content="测试"),
            ],
        )

        summary = reporter.generate_summary(report)
        assert "困惑点" in summary
        assert "矛盾点" not in summary

    def test_generate_summary_only_contradiction(self, reporter):
        """测试只有矛盾点的摘要"""
        report = ConfessionReport(
            record_id="EMR_SUM_CONT",
            contradiction_points=[
                ConfessionPoint(point_type="矛盾", point_content="测试"),
            ],
        )

        summary = reporter.generate_summary(report)
        assert "矛盾点" in summary
        assert "困惑点" not in summary

    def test_generate_summary_only_uncertainty(self, reporter):
        """测试只有不确定点的摘要"""
        report = ConfessionReport(
            record_id="EMR_SUM_UNCERT",
            uncertainty_points=[
                ConfessionPoint(point_type="不确定", point_content="测试"),
            ],
        )

        summary = reporter.generate_summary(report)
        assert "不确定点" in summary

    def test_generate_summary_only_rule_violations(self, reporter):
        """测试只有规则违规的摘要"""
        report = ConfessionReport(
            record_id="EMR_SUM_RULE",
            rule_violations=["[时间倒置] 测试"],
        )

        summary = reporter.generate_summary(report)
        assert "规则引擎检测到" in summary

    # ===== 报告时间测试 =====

    def test_report_time_is_set(self, reporter):
        """测试报告时间被设置"""
        before = datetime.now()
        new_reporter = ConfessionReporter(record_id="TEST_TIME")
        after = datetime.now()

        assert before <= new_reporter.report_time <= after

    # ===== 边界情况测试 =====

    def test_report_with_very_long_content(self, reporter):
        """测试超长内容的报告"""
        long_content = "x" * 10000
        report = ConfessionReport(
            record_id="EMR_LONG",
            confusion_points=[
                ConfessionPoint(point_type="困惑", point_content=long_content),
            ],
        )

        md = reporter.generate_markdown_report(report)
        assert long_content in md

    def test_report_with_special_characters(self, reporter):
        """测试包含特殊字符的报告"""
        special_content = "测试 <>&\"' 特殊字符 & 测试"
        report = ConfessionReport(
            record_id="EMR_SPECIAL",
            confusion_points=[
                ConfessionPoint(point_type="困惑", point_content=special_content),
            ],
        )

        md = reporter.generate_markdown_report(report)
        assert special_content in md

        json_str = reporter.generate_json_report(report)
        data = json.loads(json_str)
        assert data["confusion_points"][0]["content"] == special_content

    def test_report_with_chinese_content(self, reporter):
        """测试中文内容的报告"""
        chinese_content = "这是一个中文测试内容"
        report = ConfessionReport(
            record_id="EMR_CHINESE",
            confusion_points=[
                ConfessionPoint(point_type="困惑", point_content=chinese_content),
            ],
        )

        md = reporter.generate_markdown_report(report)
        assert chinese_content in md

        json_str = reporter.generate_json_report(report)
        data = json.loads(json_str)
        assert data["confusion_points"][0]["content"] == chinese_content