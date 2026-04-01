"""数据加载器测试"""

import json
import tempfile
from pathlib import Path
from datetime import datetime

import pytest

from src.loader import EMRModificationHistoryLoader
from src.models import EMRRecord, EMRModification, ModificationType


class TestEMRModificationHistoryLoader:
    """测试 EMRModificationHistoryLoader 类"""

    @pytest.fixture
    def sample_jsonl_content(self):
        """示例 JSONL 数据"""
        return [
            json.dumps({
                "emr_id": "EMR20240115001",
                "patient_id": "P001",
                "patient_name": "王建国",
                "admission_time": "2024-01-15T08:30:00",
                "discharge_time": "2024-01-22T10:00:00",
                "department": "心内科",
                "modifications": [
                    {
                        "version": 1,
                        "timestamp": "2024-01-15T08:45:00",
                        "operator": "李护士",
                        "content": "入院记录：主诉'胸闷心悸3天'",
                        "field": "chief_complaint",
                        "operation": "create"
                    },
                    {
                        "version": 2,
                        "timestamp": "2024-01-15T14:20:00",
                        "operator": "张医生",
                        "content": "修改现病史",
                        "field": "history_of_present_illness",
                        "operation": "modify",
                        "old_value": "3天前",
                        "new_value": "5天前"
                    }
                ]
            }),
            json.dumps({
                "emr_id": "EMR20240116002",
                "patient_id": "P002",
                "admission_time": "2024-01-16T10:00:00",
                "discharge_time": "2024-01-23T09:00:00",
                "department": "内分泌科",
                "modifications": [
                    {
                        "version": 1,
                        "timestamp": "2024-01-16T10:30:00",
                        "operator": "赵护士",
                        "content": "入院记录",
                        "field": "chief_complaint",
                        "operation": "create"
                    }
                ]
            })
        ]

    @pytest.fixture
    def temp_jsonl_file(self, sample_jsonl_content):
        """创建临时 JSONL 文件"""
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".jsonl",
            encoding="utf-8",
            delete=False
        ) as f:
            for line in sample_jsonl_content:
                f.write(line + "\n")
            temp_path = f.name

        yield temp_path

        # 清理
        Path(temp_path).unlink(missing_ok=True)

    def test_load_from_jsonl(self, temp_jsonl_file):
        """测试从 JSONL 文件加载"""
        loader = EMRModificationHistoryLoader()
        records = loader.load_from_jsonl(temp_jsonl_file)

        assert len(records) == 2
        assert records[0].record_id == "EMR20240115001"
        assert records[0].patient_id == "P001"
        assert records[0].department == "心内科"
        assert len(records[0].modification_history) == 2

    def test_load_single_record_structure(self, temp_jsonl_file):
        """测试单条记录的结构正确性"""
        loader = EMRModificationHistoryLoader()
        records = loader.load_from_jsonl(temp_jsonl_file)

        record = records[0]
        assert isinstance(record, EMRRecord)
        assert record.record_id == "EMR20240115001"

        mod1 = record.modification_history[0]
        assert mod1.version == 1
        assert mod1.modifier == "李护士"
        assert mod1.content == "入院记录：主诉'胸闷心悸3天'"
        assert mod1.modification_type == ModificationType.CREATE
        assert mod1.field_name == "chief_complaint"

        mod2 = record.modification_history[1]
        assert mod2.version == 2
        assert mod2.modifier == "张医生"
        assert mod2.modification_type == ModificationType.UPDATE
        assert mod2.old_value == "3天前"
        assert mod2.new_value == "5天前"

    def test_operation_type_mapping(self, temp_jsonl_file):
        """测试操作类型映射"""
        loader = EMRModificationHistoryLoader()
        records = loader.load_from_jsonl(temp_jsonl_file)

        # create -> CREATE
        assert records[0].modification_history[0].modification_type == ModificationType.CREATE

    def test_iter_from_jsonl(self, temp_jsonl_file):
        """测试迭代器加载方式"""
        loader = EMRModificationHistoryLoader()

        records_list = list(loader.iter_from_jsonl(temp_jsonl_file))
        assert len(records_list) == 2

    def test_file_not_found(self):
        """测试文件不存在时的错误处理"""
        loader = EMRModificationHistoryLoader()

        with pytest.raises(FileNotFoundError):
            loader.load_from_jsonl("nonexistent_file.jsonl")

    def test_invalid_json_handling(self):
        """测试无效 JSON 的错误处理"""
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".jsonl",
            encoding="utf-8",
            delete=False
        ) as f:
            # 第一行完整有效，才能让解析继续到第二行
            f.write('{"emr_id": "TEST", "patient_id": "P001", "admission_time": "2024-01-15T08:30:00", "department": "心内科"}\n')
            f.write("invalid json line\n")
            temp_path = f.name

        try:
            loader = EMRModificationHistoryLoader()
            with pytest.raises(ValueError) as exc_info:
                loader.load_from_jsonl(temp_path)
            assert "JSON 解析错误" in str(exc_info.value)
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_get_record_by_id(self, temp_jsonl_file):
        """测试根据病历号获取记录"""
        loader = EMRModificationHistoryLoader()
        loader.load_from_jsonl(temp_jsonl_file)

        record = loader.get_record_by_id("EMR20240115001")
        assert record is not None
        assert record.record_id == "EMR20240115001"

        not_found = loader.get_record_by_id("NONEXISTENT")
        assert not_found is None

    def test_filter_by_department(self, temp_jsonl_file):
        """测试按科室筛选"""
        loader = EMRModificationHistoryLoader()
        loader.load_from_jsonl(temp_jsonl_file)

        cardiology_records = loader.filter_by_department("心内科")
        assert len(cardiology_records) == 1
        assert cardiology_records[0].record_id == "EMR20240115001"

        endocrinology_records = loader.filter_by_department("内分泌科")
        assert len(endocrinology_records) == 1
        assert endocrinology_records[0].record_id == "EMR20240116002"

        empty_result = loader.filter_by_department("不存在的科室")
        assert len(empty_result) == 0

    def test_filter_by_date_range(self, temp_jsonl_file):
        """测试按时间范围筛选"""
        loader = EMRModificationHistoryLoader()
        loader.load_from_jsonl(temp_jsonl_file)

        start = datetime(2024, 1, 15, 0, 0, 0)
        end = datetime(2024, 1, 15, 23, 59, 59)

        filtered = loader.filter_by_date_range(start_date=start, end_date=end)
        assert len(filtered) == 1
        assert filtered[0].record_id == "EMR20240115001"

    def test_validate_records(self, temp_jsonl_file):
        """测试记录验证功能"""
        loader = EMRModificationHistoryLoader()
        loader.load_from_jsonl(temp_jsonl_file)

        valid, errors = loader.validate_records()
        assert len(valid) == 2
        assert len(errors) == 0

    def test_get_modification_stats(self, temp_jsonl_file):
        """测试修改统计"""
        loader = EMRModificationHistoryLoader()
        loader.load_from_jsonl(temp_jsonl_file)

        stats = loader.get_modification_stats()

        assert stats["total_records"] == 2
        assert stats["total_modifications"] == 3
        assert stats["avg_modifications_per_record"] == 1.5
        assert "create" in stats["modification_type_counts"]
        assert stats["modification_type_counts"]["create"] == 2
        assert "update" in stats["modification_type_counts"]
        assert stats["modification_type_counts"]["update"] == 1

    def test_load_from_directory(self, sample_jsonl_content):
        """测试从目录批量加载"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建两个 JSONL 文件
            file1 = Path(tmpdir) / "file1.jsonl"
            file2 = Path(tmpdir) / "file2.jsonl"

            with open(file1, "w", encoding="utf-8") as f:
                f.write(sample_jsonl_content[0] + "\n")

            with open(file2, "w", encoding="utf-8") as f:
                f.write(sample_jsonl_content[1] + "\n")

            loader = EMRModificationHistoryLoader()
            records = loader.load_from_directory(tmpdir)

            assert len(records) == 2

    def test_retroactive_create_operation(self):
        """测试 retroactive_create 操作类型映射"""
        jsonl_content = json.dumps({
            "emr_id": "EMR_TEST_001",
            "patient_id": "P_TEST",
            "admission_time": "2024-01-20T09:00:00",
            "department": "呼吸内科",
            "modifications": [
                {
                    "version": 1,
                    "timestamp": "2024-01-26T09:00:00",
                    "operator": "郑医生",
                    "content": "补录1月24日病程",
                    "field": "progress_note",
                    "operation": "retroactive_create",
                    "retroactive_date": "2024-01-24T08:30:00"
                }
            ]
        })

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".jsonl",
            encoding="utf-8",
            delete=False
        ) as f:
            f.write(jsonl_content + "\n")
            temp_path = f.name

        try:
            loader = EMRModificationHistoryLoader()
            records = loader.load_from_jsonl(temp_path)

            assert len(records) == 1
            assert records[0].modification_history[0].modification_type == ModificationType.CORRECT
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_cancel_operation(self):
        """测试 cancel 操作类型映射"""
        jsonl_content = json.dumps({
            "emr_id": "EMR_TEST_002",
            "patient_id": "P_TEST2",
            "admission_time": "2024-01-22T11:00:00",
            "department": "消化内科",
            "modifications": [
                {
                    "version": 1,
                    "timestamp": "2024-01-23T15:00:00",
                    "operator": "徐医生",
                    "content": "输血医嘱撤销",
                    "field": "temp_order",
                    "operation": "cancel"
                }
            ]
        })

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".jsonl",
            encoding="utf-8",
            delete=False
        ) as f:
            f.write(jsonl_content + "\n")
            temp_path = f.name

        try:
            loader = EMRModificationHistoryLoader()
            records = loader.load_from_jsonl(temp_path)

            assert len(records) == 1
            assert records[0].modification_history[0].modification_type == ModificationType.DELETE
        finally:
            Path(temp_path).unlink(missing_ok=True)
