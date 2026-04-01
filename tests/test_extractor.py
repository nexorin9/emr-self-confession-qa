"""语义节点提取器测试"""

import json
import tempfile
from pathlib import Path
from datetime import datetime, timedelta

import pytest

from src.extractor import SemanticNodeExtractor
from src.loader import EMRModificationHistoryLoader
from src.models import NodeType, ModificationType


class TestSemanticNodeExtractor:
    """测试 SemanticNodeExtractor 类"""

    @pytest.fixture
    def extractor(self):
        """创建提取器实例"""
        return SemanticNodeExtractor()

    @pytest.fixture
    def loader(self):
        """创建加载器实例"""
        return EMRModificationHistoryLoader()

    @pytest.fixture
    def sample_jsonl_path(self):
        """使用示例数据文件"""
        return Path(__file__).parent.parent / "data" / "sample_emr_history.jsonl"

    def test_extract_diagnosis_nodes(self, extractor, loader, sample_jsonl_path):
        """测试诊断节点提取"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))

        # EMR20240115001 有诊断修改
        record = loader.get_record_by_id("EMR20240115001")
        assert record is not None

        nodes = extractor.extract_diagnosis_nodes(record)
        assert len(nodes) > 0

        # 检查节点内容
        diagnosis_nodes = [n for n in nodes if n.node_type == NodeType.DIAGNOSIS]
        assert len(diagnosis_nodes) > 0

    def test_extract_medication_nodes(self, extractor, loader, sample_jsonl_path):
        """测试用药节点提取"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))

        # EMR20240116002 有用药修改
        record = loader.get_record_by_id("EMR20240116002")
        assert record is not None

        nodes = extractor.extract_medication_nodes(record)
        # 应该提取到胰岛素调整、低血糖处理等用药相关内容
        assert len(nodes) > 0

        medication_nodes = [n for n in nodes if n.node_type == NodeType.MEDICATION]
        assert len(medication_nodes) > 0

    def test_extract_surgery_nodes(self, extractor, loader, sample_jsonl_path):
        """测试手术节点提取"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))

        # EMR20240122005 有胃镜检查
        record = loader.get_record_by_id("EMR20240122005")
        assert record is not None

        nodes = extractor.extract_surgery_nodes(record)
        # 胃镜检查应该被提取为手术节点
        surgery_nodes = [n for n in nodes if n.node_type == NodeType.SURGERY]
        assert len(surgery_nodes) > 0

    def test_extract_time_nodes_admission_correction(self, extractor, loader, sample_jsonl_path):
        """测试入院时间修正检测"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))

        # EMR20240118003 有入院时间修正
        record = loader.get_record_by_id("EMR20240118003")
        assert record is not None

        nodes = extractor.extract_time_nodes(record)
        time_nodes = [n for n in nodes if n.node_type == NodeType.TIME]

        # 应该有入院时间修正节点
        assert len(time_nodes) > 0

    def test_extract_time_nodes_burst_modifications(self, extractor):
        """测试短时频繁修改检测"""
        from src.models import EMRRecord, EMRModification

        # 创建一个有多次短时修改的病历
        base_time = datetime(2024, 1, 15, 10, 0, 0)
        record = EMRRecord(
            record_id="TEST001",
            patient_id="P001",
            admission_time=base_time,
            department="心内科",
            modification_history=[
                EMRModification(
                    version=1,
                    timestamp=base_time,
                    modifier="医生A",
                    content="第一次修改",
                    modification_type=ModificationType.CREATE,
                    field_name="progress_note",
                ),
                EMRModification(
                    version=2,
                    timestamp=base_time + timedelta(seconds=30),
                    modifier="医生A",
                    content="第二次修改",
                    modification_type=ModificationType.UPDATE,
                    field_name="progress_note",
                ),
                EMRModification(
                    version=3,
                    timestamp=base_time + timedelta(seconds=60),
                    modifier="医生A",
                    content="第三次修改",
                    modification_type=ModificationType.UPDATE,
                    field_name="progress_note",
                ),
                EMRModification(
                    version=4,
                    timestamp=base_time + timedelta(seconds=90),
                    modifier="医生A",
                    content="第四次修改",
                    modification_type=ModificationType.UPDATE,
                    field_name="progress_note",
                ),
            ],
        )

        nodes = extractor.extract_time_nodes(record)
        time_nodes = [n for n in nodes if n.node_type == NodeType.TIME]

        # 同一小时4次修改应该被检测为可疑
        assert len(time_nodes) > 0

    def test_extract_all_nodes(self, extractor, loader, sample_jsonl_path):
        """测试提取所有类型节点"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))

        for record in records:
            nodes = extractor.extract(record)
            # 每个病历都应该能提取到一些节点
            assert isinstance(nodes, list)

    def test_mark_uncertainty_by_frequency(self, extractor):
        """测试基于修改频率的不确定标记"""
        from src.models import EMRRecord, EMRModification

        base_time = datetime(2024, 1, 15, 10, 0, 0)
        record = EMRRecord(
            record_id="TEST002",
            patient_id="P002",
            admission_time=base_time,
            discharge_time=base_time + timedelta(days=7),
            department="心内科",
            modification_history=[
                EMRModification(
                    version=i,
                    timestamp=base_time + timedelta(hours=i),
                    modifier="医生A",
                    content=f"诊断修改 {i}",
                    modification_type=ModificationType.UPDATE,
                    field_name="diagnosis",
                    new_value=f"诊断状态{i}",
                )
                for i in range(1, 5)  # 4次修改，超过阈值3
            ],
        )

        nodes = extractor.extract(record)
        uncertain_nodes = [n for n in nodes if n.uncertainty_flag]

        # 超过3次修改的字段应该被标记为不确定
        assert len(uncertain_nodes) > 0

    def test_mark_uncertainty_by_time_gap(self, extractor):
        """测试基于时间跨度的不确定标记"""
        from src.models import EMRRecord, EMRModification

        base_time = datetime(2024, 1, 15, 10, 0, 0)
        # 使用同一字段包含关键词的多次修改，确保能提取到节点
        # 并且时间跨度超过24小时，触发时间间隔不确定标记
        record = EMRRecord(
            record_id="TEST003",
            patient_id="P003",
            admission_time=base_time,
            discharge_time=base_time + timedelta(days=7),
            department="心内科",
            modification_history=[
                EMRModification(
                    version=1,
                    timestamp=base_time,
                    modifier="医生A",
                    content="首次病程记录：入院诊断为肺炎",
                    modification_type=ModificationType.CREATE,
                    field_name="diagnosis",
                ),
                EMRModification(
                    version=2,
                    timestamp=base_time + timedelta(days=1),
                    modifier="医生A",
                    content="病程记录：补充诊断依据",
                    modification_type=ModificationType.UPDATE,
                    field_name="diagnosis",
                    old_value="肺炎",
                    new_value="肺炎",
                ),
                EMRModification(
                    version=3,
                    timestamp=base_time + timedelta(days=3),
                    modifier="医生A",
                    content="修正诊断相关内容",
                    modification_type=ModificationType.UPDATE,
                    field_name="diagnosis",
                    old_value="肺炎",
                    new_value="支气管肺炎",
                ),
                EMRModification(
                    version=4,
                    timestamp=base_time + timedelta(days=6),
                    modifier="医生A",
                    content="最终诊断：支气管肺炎合并感染",
                    modification_type=ModificationType.UPDATE,
                    field_name="diagnosis",
                    old_value="支气管肺炎",
                    new_value="支气管肺炎合并感染",
                ),
            ],
        )

        nodes = extractor.extract(record)
        uncertain_nodes = [n for n in nodes if n.uncertainty_flag]

        # 4次修改超过阈值3，且时间跨度超过24小时，应该被标记为不确定
        assert len(uncertain_nodes) > 0

    def test_has_time_anomalies(self, extractor, loader, sample_jsonl_path):
        """测试时间异常检测"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))

        # EMR20240118003 有入院时间修正
        record = loader.get_record_by_id("EMR20240118003")
        assert record is not None

        has_anomalies = extractor.has_time_anomalies(record)
        assert has_anomalies is True

    def test_has_diagnosis_conflicts(self, extractor):
        """测试诊断冲突检测"""
        from src.models import EMRRecord, EMRModification

        base_time = datetime(2024, 1, 15, 10, 0, 0)
        # 创建有多个诊断修改的病历记录
        record = EMRRecord(
            record_id="TEST_CONFLICT",
            patient_id="P_CONFLICT",
            admission_time=base_time,
            discharge_time=base_time + timedelta(days=7),
            department="心内科",
            modification_history=[
                EMRModification(
                    version=1,
                    timestamp=base_time,
                    modifier="医生A",
                    content="诊断：肺炎",
                    modification_type=ModificationType.CREATE,
                    field_name="diagnosis",
                    new_value="肺炎",
                ),
                EMRModification(
                    version=2,
                    timestamp=base_time + timedelta(days=1),
                    modifier="医生A",
                    content="修正诊断：肺炎改为支气管炎",
                    modification_type=ModificationType.UPDATE,
                    field_name="diagnosis",
                    old_value="肺炎",
                    new_value="支气管炎",
                ),
                EMRModification(
                    version=3,
                    timestamp=base_time + timedelta(days=2),
                    modifier="医生A",
                    content="再次修正诊断：支气管炎改为肺炎合并支气管炎",
                    modification_type=ModificationType.UPDATE,
                    field_name="diagnosis",
                    old_value="支气管炎",
                    new_value="肺炎合并支气管炎",
                ),
            ],
        )

        conflicts = extractor.has_diagnosis_conflicts(record)
        # 应该有诊断冲突记录（同一字段多次修改）
        assert len(conflicts) > 0

    def test_get_modification_summary(self, extractor, loader, sample_jsonl_path):
        """测试修改历史摘要"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))
        record = records[0]

        summary = extractor.get_modification_summary(record)

        assert "total_modifications" in summary
        assert "by_type" in summary
        assert "by_field" in summary
        assert summary["total_modifications"] == len(record.modification_history)

    def test_get_nodes_by_type(self, extractor, loader, sample_jsonl_path):
        """测试按类型获取节点"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))

        for record in records:
            all_nodes = extractor.extract(record)

            for node_type in [NodeType.DIAGNOSIS, NodeType.MEDICATION, NodeType.SURGERY, NodeType.TIME]:
                type_nodes = extractor.get_nodes_by_type(record, node_type)
                assert isinstance(type_nodes, list)

    def test_empty_modification_history(self, extractor):
        """测试空修改历史"""
        from src.models import EMRRecord

        record = EMRRecord(
            record_id="TEST_EMPTY",
            patient_id="P_EMPTY",
            admission_time=datetime(2024, 1, 15, 10, 0, 0),
            department="心内科",
            modification_history=[],
        )

        nodes = extractor.extract(record)
        assert len(nodes) == 0

    def test_retroactive_create_detection(self, extractor, loader, sample_jsonl_path):
        """测试突击补写检测（retroactive_create）"""
        records = loader.load_from_jsonl(str(sample_jsonl_path))

        # EMR20240120004 有 retroactive_create
        record = loader.get_record_by_id("EMR20240120004")
        assert record is not None

        time_nodes = extractor.get_nodes_by_type(record, NodeType.TIME)
        # 应该有与 retroactive 相关的节点
        assert len(time_nodes) > 0
