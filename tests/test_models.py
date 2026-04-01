"""数据模型测试"""

from datetime import datetime, timedelta
import pytest
from pydantic import ValidationError

from src.models import (
    ModificationType,
    NodeType,
    EMRModification,
    EMRRecord,
    SemanticNode,
    ConfessionPoint,
    ConfessionReport,
)


class TestModificationType:
    """测试 ModificationType 枚举"""

    def test_modification_type_values(self):
        """测试修改类型枚举值"""
        assert ModificationType.CREATE.value == "create"
        assert ModificationType.UPDATE.value == "update"
        assert ModificationType.DELETE.value == "delete"
        assert ModificationType.CORRECT.value == "correct"
        assert ModificationType.UNKNOWN.value == "unknown"


class TestNodeType:
    """测试 NodeType 枚举"""

    def test_node_type_values(self):
        """测试节点类型枚举值"""
        assert NodeType.DIAGNOSIS.value == "diagnosis"
        assert NodeType.MEDICATION.value == "medication"
        assert NodeType.SURGERY.value == "surgery"
        assert NodeType.TIME.value == "time"
        assert NodeType.LAB.value == "lab"
        assert NodeType.OPERATION.value == "operation"
        assert NodeType.NURSING.value == "nursing"
        assert NodeType.OTHER.value == "other"


class TestEMRModification:
    """测试 EMRModification 模型"""

    def test_valid_modification(self):
        """测试有效的修改记录"""
        mod = EMRModification(
            version=1,
            timestamp=datetime(2024, 1, 15, 10, 0, 0),
            modifier="李医生",
            content="入院记录创建",
            modification_type=ModificationType.CREATE,
        )
        assert mod.version == 1
        assert mod.modifier == "李医生"
        assert mod.modification_type == ModificationType.CREATE

    def test_modification_with_old_new_values(self):
        """测试带旧值和新值的修改"""
        mod = EMRModification(
            version=2,
            timestamp=datetime(2024, 1, 15, 14, 0, 0),
            modifier="张医生",
            content="修改诊断",
            modification_type=ModificationType.UPDATE,
            field_name="diagnosis",
            old_value="肺炎",
            new_value="支气管肺炎",
        )
        assert mod.old_value == "肺炎"
        assert mod.new_value == "支气管肺炎"

    def test_timestamp_parsing_from_string(self):
        """测试从字符串解析时间戳"""
        mod = EMRModification(
            version=1,
            timestamp="2024-01-15T10:00:00",
            modifier="李医生",
            content="测试",
            modification_type=ModificationType.CREATE,
        )
        assert isinstance(mod.timestamp, datetime)
        assert mod.timestamp.year == 2024
        assert mod.timestamp.month == 1
        assert mod.timestamp.day == 15

    def test_timestamp_parsing_with_z_suffix(self):
        """测试带 Z 后缀的时间戳解析"""
        mod = EMRModification(
            version=1,
            timestamp="2024-01-15T10:00:00Z",
            modifier="李医生",
            content="测试",
            modification_type=ModificationType.CREATE,
        )
        assert isinstance(mod.timestamp, datetime)

    def test_optional_fields(self):
        """测试可选字段"""
        mod = EMRModification(
            version=1,
            timestamp=datetime.now(),
            modifier="李医生",
            content="测试",
            modification_type=ModificationType.CREATE,
        )
        assert mod.field_name is None
        assert mod.old_value is None
        assert mod.new_value is None


class TestEMRRecord:
    """测试 EMRRecord 模型"""

    @pytest.fixture
    def valid_record(self):
        """创建有效病历记录"""
        return EMRRecord(
            record_id="EMR001",
            patient_id="P001",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            department="心内科",
        )

    def test_valid_record(self, valid_record):
        """测试有效病历记录"""
        assert valid_record.record_id == "EMR001"
        assert valid_record.patient_id == "P001"
        assert valid_record.department == "心内科"
        assert valid_record.discharge_time is None
        assert valid_record.diagnosis_list == []
        assert valid_record.modification_history == []

    def test_record_with_discharge_time(self):
        """测试带出院时间的病历"""
        record = EMRRecord(
            record_id="EMR002",
            patient_id="P002",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            discharge_time=datetime(2024, 1, 22, 10, 0, 0),
            department="心内科",
        )
        assert record.discharge_time is not None
        assert record.discharge_time > record.admission_time

    def test_record_with_diagnosis_list(self):
        """测试带诊断列表的病历"""
        record = EMRRecord(
            record_id="EMR003",
            patient_id="P003",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            department="呼吸内科",
            diagnosis_list=["肺炎", "支气管炎"],
        )
        assert len(record.diagnosis_list) == 2
        assert "肺炎" in record.diagnosis_list

    def test_record_with_modification_history(self):
        """测试带修改历史的病历"""
        mods = [
            EMRModification(
                version=1,
                timestamp=datetime(2024, 1, 15, 10, 0, 0),
                modifier="李医生",
                content="入院记录",
                modification_type=ModificationType.CREATE,
            ),
            EMRModification(
                version=2,
                timestamp=datetime(2024, 1, 15, 14, 0, 0),
                modifier="张医生",
                content="修改诊断",
                modification_type=ModificationType.UPDATE,
            ),
        ]
        record = EMRRecord(
            record_id="EMR004",
            patient_id="P004",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            department="心内科",
            modification_history=mods,
        )
        assert len(record.modification_history) == 2

    def test_admission_time_parsing(self):
        """测试入院时间解析"""
        record = EMRRecord(
            record_id="EMR005",
            patient_id="P005",
            admission_time="2024-01-15T10:00:00",
            department="心内科",
        )
        assert isinstance(record.admission_time, datetime)

    def test_discharge_time_parsing(self):
        """测试出院时间解析"""
        record = EMRRecord(
            record_id="EMR006",
            patient_id="P006",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            discharge_time="2024-01-22T10:00:00",
            department="心内科",
        )
        assert isinstance(record.discharge_time, datetime)

    def test_discharge_time_none(self):
        """测试出院时间为 None"""
        record = EMRRecord(
            record_id="EMR007",
            patient_id="P007",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            discharge_time=None,
            department="心内科",
        )
        assert record.discharge_time is None

    def test_missing_required_field(self):
        """测试缺少必需字段"""
        with pytest.raises(ValidationError):
            EMRRecord(
                record_id="EMR008",
                patient_id="P008",
                # 缺少 admission_time
                department="心内科",
            )


class TestSemanticNode:
    """测试 SemanticNode 模型"""

    def test_valid_node(self):
        """测试有效节点"""
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="诊断修改：从肺炎改为支气管肺炎",
        )
        assert node.node_type == NodeType.DIAGNOSIS
        assert node.uncertainty_flag is False

    def test_node_with_values(self):
        """测试带旧值新值的节点"""
        node = SemanticNode(
            node_type=NodeType.MEDICATION,
            node_content="用药调整",
            original_value="胰岛素 18U",
            new_value="胰岛素 14U",
        )
        assert node.original_value == "胰岛素 18U"
        assert node.new_value == "胰岛素 14U"

    def test_uncertain_node(self):
        """测试不确定节点"""
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="诊断频繁修改",
            uncertainty_flag=True,
            uncertainty_reason="同一字段修改超过3次",
        )
        assert node.uncertainty_flag is True
        assert node.is_uncertain() is True

    def test_node_with_timestamp(self):
        """测试带时间戳的节点"""
        ts = datetime(2024, 1, 15, 14, 0, 0)
        node = SemanticNode(
            node_type=NodeType.TIME,
            node_content="时间修正",
            timestamp=ts,
        )
        assert node.timestamp == ts

    def test_node_with_related_versions(self):
        """测试带关联版本的节点"""
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="诊断修改",
            related_versions=[1, 2, 3],
        )
        assert len(node.related_versions) == 3
        assert 1 in node.related_versions

    def test_is_uncertain_method(self):
        """测试 is_uncertain 方法"""
        node = SemanticNode(
            node_type=NodeType.MEDICATION,
            node_content="用药修改",
            uncertainty_flag=False,
        )
        assert node.is_uncertain() is False


class TestConfessionPoint:
    """测试 ConfessionPoint 模型"""

    def test_valid_point(self):
        """测试有效的自述点"""
        point = ConfessionPoint(
            point_type="困惑",
            point_content="我对诊断的演变有些困惑...",
        )
        assert point.point_type == "困惑"
        assert point.confidence == 1.0

    def test_point_with_confidence(self):
        """测试带置信度的自述点"""
        point = ConfessionPoint(
            point_type="矛盾",
            point_content="我发现了矛盾...",
            confidence=0.85,
        )
        assert point.confidence == 0.85

    def test_point_with_related_node(self):
        """测试带关联节点的自述点"""
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="测试节点",
        )
        point = ConfessionPoint(
            point_type="不确定",
            point_content="这个诊断让我不确定",
            related_node=node,
        )
        assert point.related_node is not None
        assert point.related_node.node_content == "测试节点"

    def test_confidence_bounds(self):
        """测试置信度边界"""
        # 置信度为 0
        point = ConfessionPoint(
            point_type="困惑",
            point_content="测试",
            confidence=0.0,
        )
        assert point.confidence == 0.0

        # 置信度为 1
        point = ConfessionPoint(
            point_type="困惑",
            point_content="测试",
            confidence=1.0,
        )
        assert point.confidence == 1.0

        # 置信度超出范围应该失败
        with pytest.raises(ValidationError):
            ConfessionPoint(
                point_type="困惑",
                point_content="测试",
                confidence=1.5,
            )


class TestConfessionReport:
    """测试 ConfessionReport 模型"""

    @pytest.fixture
    def empty_report(self):
        """创建空报告"""
        return ConfessionReport(record_id="EMR001")

    def test_empty_report(self, empty_report):
        """测试空报告"""
        assert empty_report.record_id == "EMR001"
        assert empty_report.confusion_points == []
        assert empty_report.contradiction_points == []
        assert empty_report.uncertainty_points == []
        assert empty_report.rule_violations == []
        assert empty_report.overall_summary is None

    def test_report_with_points(self):
        """测试带自述点的报告"""
        report = ConfessionReport(
            record_id="EMR002",
            confusion_points=[
                ConfessionPoint(point_type="困惑", point_content="困惑点1"),
                ConfessionPoint(point_type="困惑", point_content="困惑点2"),
            ],
            contradiction_points=[
                ConfessionPoint(point_type="矛盾", point_content="矛盾点1"),
            ],
        )
        assert len(report.confusion_points) == 2
        assert len(report.contradiction_points) == 1

    def test_report_with_rule_violations(self):
        """测试带规则违规的报告"""
        report = ConfessionReport(
            record_id="EMR003",
            rule_violations=[
                "[时间倒置] 版本 2 的修改时间早于入院时间",
                "[自相矛盾] 字段 '诊断' 同时出现矛盾值",
            ],
        )
        assert len(report.rule_violations) == 2

    def test_total_points(self, empty_report):
        """测试 total_points 方法"""
        assert empty_report.total_points() == 0

        empty_report.confusion_points.append(
            ConfessionPoint(point_type="困惑", point_content="测试")
        )
        assert empty_report.total_points() == 1

        empty_report.contradiction_points.append(
            ConfessionPoint(point_type="矛盾", point_content="测试")
        )
        empty_report.uncertainty_points.append(
            ConfessionPoint(point_type="不确定", point_content="测试")
        )
        assert empty_report.total_points() == 3

    def test_has_issues_no_issues(self, empty_report):
        """测试 has_issues 方法 - 无问题"""
        assert empty_report.has_issues() is False

    def test_has_issues_with_points(self, empty_report):
        """测试 has_issues 方法 - 有自述点"""
        empty_report.confusion_points.append(
            ConfessionPoint(point_type="困惑", point_content="测试")
        )
        assert empty_report.has_issues() is True

    def test_has_issues_with_rule_violations(self, empty_report):
        """测试 has_issues 方法 - 有规则违规"""
        empty_report.rule_violations.append("[时间倒置] 测试")
        assert empty_report.has_issues() is True

    def test_report_time_default(self):
        """测试报告时间默认值"""
        before = datetime.now()
        report = ConfessionReport(record_id="EMR004")
        after = datetime.now()
        assert before <= report.report_time <= after

    def test_report_with_summary(self):
        """测试带摘要的报告"""
        report = ConfessionReport(
            record_id="EMR005",
            overall_summary="本病历共发现3个问题，需要关注。",
        )
        assert report.overall_summary is not None
        assert "3个问题" in report.overall_summary