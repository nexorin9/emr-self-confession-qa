"""规则引擎 - 确定性规则检测硬性问题"""

from datetime import datetime

from .models import EMRRecord


class RuleEngine:
    """规则引擎 - 检测硬性问题"""

    def __init__(self):
        """初始化规则引擎"""
        self.violations: list[str] = []

    def run_all_checks(self, record: EMRRecord) -> list[str]:
        """
        运行所有规则检查

        Args:
            record: 病历记录

        Returns:
            问题列表
        """
        self.violations = []

        self.check_time_inversion(record)
        self.check_self_contradiction(record)
        self.check_logical_exclusion(record)
        self.check_missing_critical_field(record)

        return self.violations

    def check_time_inversion(self, record: EMRRecord) -> None:
        """
        检测时间倒置（修改时间早于创建时间）

        Args:
            record: 病历记录
        """
        if not record.admission_time:
            return

        for mod in record.modification_history:
            if mod.timestamp < record.admission_time:
                self.violations.append(
                    f"[时间倒置] 版本 {mod.version} 的修改时间 {mod.timestamp} 早于入院时间 {record.admission_time}"
                )

        sorted_mods = sorted(record.modification_history, key=lambda x: x.timestamp)
        for i in range(1, len(sorted_mods)):
            if sorted_mods[i].timestamp < sorted_mods[i - 1].timestamp:
                self.violations.append(
                    f"[时间倒置] 版本 {sorted_mods[i].version} 的修改时间早于版本 {sorted_mods[i - 1].version}"
                )

    def check_self_contradiction(self, record: EMRRecord) -> None:
        """
        检测自相矛盾（同一字段前后值互斥）

        Args:
            record: 病历记录
        """
        field_history: dict[str, list[tuple[int, str, datetime]]] = {}

        for mod in sorted(record.modification_history, key=lambda x: x.timestamp):
            if mod.field_name and mod.old_value and mod.new_value:
                if mod.field_name not in field_history:
                    field_history[mod.field_name] = []
                field_history[mod.field_name].append((mod.version, mod.new_value, mod.timestamp))

        contradictory_pairs = [
            ("好转", "恶化"),
            ("稳定", "不稳定"),
            ("治愈", "未愈"),
            ("死亡", "存活"),
            ("有", "无"),
            ("阳性", "阴性"),
            ("正常", "异常"),
        ]

        for field, history in field_history.items():
            values = [h[1] for h in history]
            for val1, val2 in contradictory_pairs:
                if val1 in values and val2 in values:
                    self.violations.append(
                        f"[自相矛盾] 字段 '{field}' 同时出现矛盾值：'{val1}' 和 '{val2}'"
                    )

    def check_logical_exclusion(self, record: EMRRecord) -> None:
        """
        检测逻辑互斥诊断

        Args:
            record: 病历记录
        """
        diagnosis_set = set(record.diagnosis_list)

        exclusion_groups = [
            {"好转", "恶化"},
            {"治愈", "未愈", "死亡"},
            {"稳定", "不稳定", "危重"},
            {"入院", "出院"},
        ]

        for group in exclusion_groups:
            found = diagnosis_set & group
            if len(found) > 1:
                self.violations.append(
                    f"[逻辑互斥] 诊断列表中出现互斥状态：{found}"
                )

    def check_missing_critical_field(self, record: EMRRecord) -> None:
        """
        检测关键字段缺失

        Args:
            record: 病历记录
        """
        critical_fields = {
            "病历号": record.record_id,
            "患者ID": record.patient_id,
            "入院时间": record.admission_time,
            "科室": record.department,
        }

        for field_name, field_value in critical_fields.items():
            if not field_value:
                self.violations.append(f"[关键字段缺失] {field_name} 未填写")

        if not record.diagnosis_list:
            self.violations.append("[关键字段缺失] 诊断列表为空")

        if record.discharge_time:
            if record.discharge_time < record.admission_time:
                self.violations.append(
                    f"[时间逻辑错误] 出院时间 {record.discharge_time} 早于入院时间 {record.admission_time}"
                )
