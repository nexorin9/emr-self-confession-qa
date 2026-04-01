"""测试提示词模板模块"""

import pytest
from datetime import datetime
from src.models import SemanticNode, NodeType
from src.prompts.self_confession_prompt import (
    DiagnosisConfessionPrompt,
    MedicationConfessionPrompt,
    TimeConfessionPrompt,
    UncertaintyConfessionPrompt,
    PromptFactory,
)


class TestDiagnosisConfessionPrompt:
    """测试诊断自述提示词"""

    def test_build_prompt_basic(self):
        """测试基本提示词构建"""
        prompt_handler = DiagnosisConfessionPrompt()
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="修正出院诊断",
            original_value="肺炎",
            new_value="肺结核",
            timestamp=datetime(2024, 1, 15, 10, 30),
            related_versions=[1, 2, 3],
        )

        result = prompt_handler.build_prompt(
            record_id="EMR001",
            department="呼吸内科",
            admission_time="2024-01-10 08:00",
            version_count=5,
            node=node,
        )

        assert "EMR001" in result
        assert "呼吸内科" in result
        assert "肺炎" in result
        assert "肺结核" in result
        assert "我" in result

    def test_build_prompt_with_uncertainty(self):
        """测试带不确定标志的提示词"""
        prompt_handler = DiagnosisConfessionPrompt()
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="诊断修改",
            original_value="待查",
            new_value="确诊",
            uncertainty_flag=True,
            uncertainty_reason="该字段已被修改4次，可能存在不确定内容",
            timestamp=datetime(2024, 1, 15),
            related_versions=[1, 2, 3, 4],
        )

        result = prompt_handler.build_prompt(
            record_id="EMR002",
            department="心内科",
            admission_time="2024-01-01",
            version_count=10,
            node=node,
        )

        assert "不确定标志：是" in result
        assert "修改4次" in result


class TestMedicationConfessionPrompt:
    """测试用药自述提示词"""

    def test_build_prompt(self):
        """测试用药提示词构建"""
        prompt_handler = MedicationConfessionPrompt()
        node = SemanticNode(
            node_type=NodeType.MEDICATION,
            node_content="长期医嘱修改",
            original_value="胰岛素 早8u 晚8u",
            new_value="胰岛素 早10u 晚10u",
            timestamp=datetime(2024, 1, 15),
            related_versions=[1, 2],
        )

        result = prompt_handler.build_prompt(
            record_id="EMR003",
            department="内分泌科",
            admission_time="2024-01-10",
            version_count=3,
            node=node,
        )

        assert "EMR003" in result
        assert "内分泌科" in result
        assert "胰岛素" in result
        assert "用药" in result


class TestTimeConfessionPrompt:
    """测试时间异常自述提示词"""

    def test_build_prompt(self):
        """测试时间异常提示词构建"""
        prompt_handler = TimeConfessionPrompt()
        node = SemanticNode(
            node_type=NodeType.TIME,
            node_content="修改时间早于入院时间",
            original_value="2024-01-10 08:00",
            new_value="2024-01-08 10:00",
            timestamp=datetime(2024, 1, 15),
            related_versions=[1],
        )

        result = prompt_handler.build_prompt(
            record_id="EMR004",
            department="急诊科",
            admission_time="2024-01-10",
            version_count=2,
            node=node,
        )

        assert "EMR004" in result
        assert "时间" in result
        assert "早于" in result


class TestUncertaintyConfessionPrompt:
    """测试不确定性自述提示词"""

    def test_build_prompt(self):
        """测试不确定性提示词构建"""
        prompt_handler = UncertaintyConfessionPrompt()
        node = SemanticNode(
            node_type=NodeType.OTHER,
            node_content="其他字段修改",
            uncertainty_flag=True,
            uncertainty_reason="修改时间跨度较大（15天），内容可能过时",
            timestamp=datetime(2024, 1, 25),
            related_versions=[1, 2, 3],
        )

        result = prompt_handler.build_prompt(
            record_id="EMR005",
            department="神经内科",
            admission_time="2024-01-10",
            version_count=5,
            node=node,
        )

        assert "EMR005" in result
        assert "不确定" in result
        assert "15天" in result


class TestPromptFactory:
    """测试提示词工厂"""

    def test_get_diagnosis_handler(self):
        """测试获取诊断处理器"""
        handler = PromptFactory.get_prompt_handler(NodeType.DIAGNOSIS)
        assert isinstance(handler, DiagnosisConfessionPrompt)

    def test_get_medication_handler(self):
        """测试获取用药处理器"""
        handler = PromptFactory.get_prompt_handler(NodeType.MEDICATION)
        assert isinstance(handler, MedicationConfessionPrompt)

    def test_get_time_handler(self):
        """测试获取时间处理器"""
        handler = PromptFactory.get_prompt_handler(NodeType.TIME)
        assert isinstance(handler, TimeConfessionPrompt)

    def test_get_unknown_handler(self):
        """测试获取未知类型处理器（回退到通用）"""
        handler = PromptFactory.get_prompt_handler(NodeType.OTHER)
        # OTHER 类型应该使用通用处理器
        assert handler is not None

    def test_build_prompt_factory(self):
        """测试工厂构建提示词"""
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="诊断测试",
            original_value="A",
            new_value="B",
            timestamp=datetime(2024, 1, 15),
            related_versions=[1],
        )

        result = PromptFactory.build_prompt(
            node=node,
            record_id="EMR006",
            department="测试科",
            admission_time="2024-01-10",
            version_count=1,
        )

        assert "EMR006" in result
        assert "测试科" in result
        assert "诊断测试" in result

    def test_build_prompt_with_rule_results(self):
        """测试带规则引擎结果的提示词"""
        node = SemanticNode(
            node_type=NodeType.TIME,
            node_content="时间测试",
            timestamp=datetime(2024, 1, 15),
            related_versions=[1],
        )

        rule_results = "规则引擎检测到：时间倒置"

        result = PromptFactory.build_prompt(
            node=node,
            record_id="EMR007",
            department="测试科",
            admission_time="2024-01-10",
            version_count=1,
            rule_results=rule_results,
        )

        assert "EMR007" in result
        assert "时间倒置" in result
