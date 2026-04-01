"""病历修改历史数据加载器 - 支持 JSONL 格式读取"""

import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from .models import (
    EMRModification,
    EMRRecord,
    ModificationType,
)


class EMRModificationHistoryLoader:
    """病历修改历史加载器"""

    def __init__(self):
        self.records: list[EMRRecord] = []

    def _map_operation_to_modification_type(self, operation: str) -> ModificationType:
        """将 JSONL 中的 operation 字段映射到 ModificationType 枚举"""
        operation_mapping = {
            "create": ModificationType.CREATE,
            "modify": ModificationType.UPDATE,
            "update": ModificationType.UPDATE,
            "delete": ModificationType.DELETE,
            "cancel": ModificationType.DELETE,
            "retroactive_create": ModificationType.CORRECT,
            "correct": ModificationType.CORRECT,
        }
        return operation_mapping.get(operation.lower(), ModificationType.UNKNOWN)

    def _parse_modification(self, mod_data: dict) -> EMRModification:
        """将 JSONL 中的 modification 对象转换为 EMRModification 模型"""
        operation = mod_data.get("operation", "unknown")
        modification_type = self._map_operation_to_modification_type(operation)

        return EMRModification(
            version=mod_data.get("version", 1),
            timestamp=mod_data.get("timestamp"),  # type: ignore[arg-type]  # Pydantic validator handles string -> datetime conversion
            modifier=mod_data.get("operator", "未知操作者"),
            content=mod_data.get("content", ""),
            modification_type=modification_type,
            field_name=mod_data.get("field"),
            old_value=mod_data.get("old_value"),
            new_value=mod_data.get("new_value"),
        )

    def _parse_record(self, record_data: dict) -> EMRRecord:
        """将 JSONL 行转换为 EMRRecord 模型"""
        modifications = [
            self._parse_modification(mod)
            for mod in record_data.get("modifications", [])
        ]

        return EMRRecord(
            record_id=record_data.get("emr_id", ""),
            patient_id=record_data.get("patient_id", ""),
            admission_time=record_data.get("admission_time"),  # type: ignore[arg-type]  # Pydantic validator handles string -> datetime conversion
            discharge_time=record_data.get("discharge_time"),
            department=record_data.get("department", ""),
            diagnosis_list=record_data.get("diagnosis_list", []),
            modification_history=modifications,
        )

    def load_from_jsonl(self, file_path: str) -> list[EMRRecord]:
        """从 JSONL 文件加载病历修改历史"""
        records = []
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        with open(path, encoding="utf-8") as f:
            for line_num, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue

                try:
                    record_data = json.loads(line)
                    record = self._parse_record(record_data)
                    records.append(record)
                except json.JSONDecodeError as e:
                    raise ValueError(f"JSON 解析错误 (第 {line_num} 行): {e}") from None
                except Exception as e:
                    raise ValueError(f"数据验证错误 (第 {line_num} 行): {e}") from None

        self.records = records
        return records

    def load_from_directory(self, dir_path: str, pattern: str = "*.jsonl") -> list[EMRRecord]:
        """批量加载目录下所有匹配的 JSONL 文件"""
        all_records = []
        path = Path(dir_path)

        if not path.exists() or not path.is_dir():
            raise NotADirectoryError(f"目录不存在或不是有效目录: {dir_path}")

        jsonl_files = list(path.glob(pattern))
        if not jsonl_files:
            raise FileNotFoundError(f"在 {dir_path} 中未找到匹配 {pattern} 的文件")

        for jsonl_file in jsonl_files:
            try:
                file_records = self.load_from_jsonl(str(jsonl_file))
                all_records.extend(file_records)
            except Exception as e:
                raise RuntimeError(f"加载文件 {jsonl_file} 失败: {e}") from None

        self.records = all_records
        return all_records

    def iter_from_jsonl(self, file_path: str) -> Iterator[EMRRecord]:
        """迭代器方式加载 JSONL 文件，适合大文件流式处理"""
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        with open(path, encoding="utf-8") as f:
            for line_num, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue

                try:
                    record_data = json.loads(line)
                    record = self._parse_record(record_data)
                    yield record
                except json.JSONDecodeError as e:
                    raise ValueError(f"JSON 解析错误 (第 {line_num} 行): {e}") from None
                except Exception as e:
                    raise ValueError(f"数据验证错误 (第 {line_num} 行): {e}") from None

    def validate_records(self) -> tuple[list[EMRRecord], list[str]]:
        """验证加载的病历记录，返回有效记录和错误列表"""
        valid_records = []
        errors = []

        for record in self.records:
            try:
                # 验证必要字段
                if not record.record_id:
                    errors.append("病历记录缺少 record_id")
                    continue
                if not record.patient_id:
                    errors.append(f"病历 {record.record_id} 缺少 patient_id")
                    continue
                if not record.admission_time:
                    errors.append(f"病历 {record.record_id} 缺少 admission_time")
                    continue
                if not record.department:
                    errors.append(f"病历 {record.record_id} 缺少 department")
                    continue

                # 验证修改历史
                for mod in record.modification_history:
                    if not mod.timestamp:
                        errors.append(f"病历 {record.record_id} 的修改记录 {mod.version} 缺少 timestamp")
                        continue
                    if not mod.modifier:
                        errors.append(f"病历 {record.record_id} 的修改记录 {mod.version} 缺少 modifier")
                        continue

                valid_records.append(record)
            except Exception as e:
                errors.append(f"病历 {record.record_id} 验证失败: {e}")

        return valid_records, errors

    def get_record_by_id(self, record_id: str) -> EMRRecord | None:
        """根据病历号获取记录"""
        for record in self.records:
            if record.record_id == record_id:
                return record
        return None

    def filter_by_department(self, department: str) -> list[EMRRecord]:
        """根据科室筛选病历记录"""
        return [
            record for record in self.records
            if record.department == department
        ]

    def filter_by_date_range(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None
    ) -> list[EMRRecord]:
        """根据时间范围筛选病历记录"""
        filtered = self.records

        if start_date:
            filtered = [
                record for record in filtered
                if record.admission_time >= start_date
            ]

        if end_date:
            filtered = [
                record for record in filtered
                if record.admission_time <= end_date
            ]

        return filtered

    def get_modification_stats(self) -> dict:
        """获取修改历史统计信息"""
        if not self.records:
            return {
                "total_records": 0,
                "total_modifications": 0,
                "avg_modifications_per_record": 0.0,
                "modification_type_counts": {},
            }

        total_modifications = sum(
            len(record.modification_history)
            for record in self.records
        )

        type_counts: dict[str, int] = {}
        for record in self.records:
            for mod in record.modification_history:
                mod_type = mod.modification_type.value
                type_counts[mod_type] = type_counts.get(mod_type, 0) + 1

        return {
            "total_records": len(self.records),
            "total_modifications": total_modifications,
            "avg_modifications_per_record": total_modifications / len(self.records),
            "modification_type_counts": type_counts,
        }
