"""语义节点提取器 - 从病历修改历史中提取语义节点"""

from datetime import datetime, timedelta

from .models import (
    EMRModification,
    EMRRecord,
    ModificationType,
    NodeType,
    SemanticNode,
)


class SemanticNodeExtractor:
    """语义节点提取器 - 从病历修改历史中提取诊断、用药、手术、时间等语义节点"""

    # 时间倒置阈值（分钟）：超过此间隔标记为可疑
    TIME_GAP_THRESHOLD_HOURS: int = 24

    # 同一字段修改次数阈值：超过此次数标记为不确定
    MODIFICATION_COUNT_THRESHOLD: int = 3

    # 诊断关键词
    DIAGNOSIS_KEYWORDS = [
        "诊断", "出院诊断", "入院诊断", "修正诊断", "补充诊断",
        "冠心病", "心绞痛", "心肌梗死", "肺炎", "胃溃疡", "糖尿病",
        "高血压", "脑梗死", "肿瘤", "癌症", "炎症", "溃疡",
    ]

    # 用药关键词
    MEDICATION_KEYWORDS = [
        "药", "胰岛素", "降糖", "降压", "抗生素", "阿司匹林", "氯化钾",
        "葡萄糖", "医嘱", "用药", "服药", "注射", "静滴", "口服",
    ]

    # 手术关键词
    SURGERY_KEYWORDS = [
        "手术", "切除", "吻合", "切开", "缝合", "置管", "引流",
        "胃镜", "肠镜", "支气管镜", "穿刺", "活检", "介入",
    ]

    def __init__(self):
        self.diagnosis_nodes: list[SemanticNode] = []
        self.medication_nodes: list[SemanticNode] = []
        self.surgery_nodes: list[SemanticNode] = []
        self.time_nodes: list[SemanticNode] = []
        self.all_nodes: list[SemanticNode] = []

    def extract(self, record: EMRRecord) -> list[SemanticNode]:
        """从病历记录中提取所有语义节点"""
        nodes = []
        nodes.extend(self.extract_diagnosis_nodes(record))
        nodes.extend(self.extract_medication_nodes(record))
        nodes.extend(self.extract_surgery_nodes(record))
        nodes.extend(self.extract_time_nodes(record))

        # 标记不确定性
        nodes = self.mark_uncertainty(nodes, record)

        self.all_nodes = nodes
        return nodes

    def extract_diagnosis_nodes(self, record: EMRRecord) -> list[SemanticNode]:
        """从诊断修改历史中提取诊断变化节点"""
        nodes = []

        for mod in record.modification_history:
            # 检查是否是诊断相关字段或内容
            if self._is_diagnosis_related(mod):
                node = SemanticNode(
                    node_type=NodeType.DIAGNOSIS,
                    node_content=mod.content or "",
                    original_value=mod.old_value,
                    new_value=mod.new_value,
                    timestamp=mod.timestamp,
                    related_versions=[mod.version],
                )
                nodes.append(node)

        return nodes

    def extract_medication_nodes(self, record: EMRRecord) -> list[SemanticNode]:
        """从用药修改历史中提取用药变化节点"""
        nodes = []

        for mod in record.modification_history:
            # 检查是否是用药相关
            if self._is_medication_related(mod):
                node = SemanticNode(
                    node_type=NodeType.MEDICATION,
                    node_content=mod.content or "",
                    original_value=mod.old_value,
                    new_value=mod.new_value,
                    timestamp=mod.timestamp,
                    related_versions=[mod.version],
                )
                nodes.append(node)

        return nodes

    def extract_surgery_nodes(self, record: EMRRecord) -> list[SemanticNode]:
        """从手术记录中提取手术节点"""
        nodes = []

        for mod in record.modification_history:
            content = mod.content or ""

            # 检查是否包含手术关键词
            if self._contains_keywords(content, self.SURGERY_KEYWORDS):
                node = SemanticNode(
                    node_type=NodeType.SURGERY,
                    node_content=content,
                    original_value=mod.old_value,
                    new_value=mod.new_value,
                    timestamp=mod.timestamp,
                    related_versions=[mod.version],
                )
                nodes.append(node)

        return nodes

    def extract_time_nodes(self, record: EMRRecord) -> list[SemanticNode]:
        """从时间戳中提取时间异常节点（如倒填、突击补写）"""
        nodes = []

        # 检查时间倒置：修改时间早于入院时间
        for mod in record.modification_history:
            if mod.timestamp and record.admission_time:
                if mod.timestamp < record.admission_time:
                    node = SemanticNode(
                        node_type=NodeType.TIME,
                        node_content=f"修改时间早于入院时间：{mod.content}",
                        original_value=str(record.admission_time),
                        new_value=str(mod.timestamp),
                        timestamp=mod.timestamp,
                        related_versions=[mod.version],
                    )
                    nodes.append(node)

        # 检查修改时间间隔：突击补写（如深夜大量修改）
        mods_by_hour: dict[str, list[EMRModification]] = {}
        for mod in record.modification_history:
            if mod.timestamp:
                hour_key = mod.timestamp.strftime("%Y-%m-%d %H")
                if hour_key not in mods_by_hour:
                    mods_by_hour[hour_key] = []
                mods_by_hour[hour_key].append(mod)

        for _hour, mods in mods_by_hour.items():
            # 如果同一小时内修改超过3次，标记为可疑
            if len(mods) >= 3:
                for mod in mods:
                    node = SemanticNode(
                        node_type=NodeType.TIME,
                        node_content=f"短时内频繁修改（同一小时{len(mods)}次）：{mod.content}",
                        original_value=mod.old_value,
                        new_value=mod.new_value,
                        timestamp=mod.timestamp,
                        related_versions=[mod.version],
                    )
                    nodes.append(node)

        # 检查入院时间修正（retroactive correction）
        for mod in record.modification_history:
            is_admission_correction = False

            # 检查是否是入院时间修正
            if mod.field_name == "admission_time":
                # 检查 old_value 和 new_value 是否为日期，且 new_value 早于 old_value
                if mod.old_value and mod.new_value:
                    try:
                        old_dt = datetime.fromisoformat(mod.old_value.replace('Z', '+00:00'))
                        new_dt = datetime.fromisoformat(mod.new_value.replace('Z', '+00:00'))
                        if new_dt < old_dt:
                            is_admission_correction = True
                    except (ValueError, AttributeError):
                        pass

            # 检查是否包含修正入院时间的关键词
            content = mod.content or ""
            if any(kw in content for kw in ["修正入院", "入院时间"]):
                is_admission_correction = True

            # 检查突击补写（retroactive_create 被映射为 CORRECT）
            # 常见于补录病程记录等
            if mod.modification_type == ModificationType.CORRECT:
                if any(kw in content for kw in ["补录", "未及时", "应为"]):
                    node = SemanticNode(
                        node_type=NodeType.TIME,
                        node_content=f"突击补写/修正：{mod.content}",
                        original_value=mod.old_value,
                        new_value=mod.new_value,
                        timestamp=mod.timestamp,
                        related_versions=[mod.version],
                    )
                    nodes.append(node)
                    continue

            if is_admission_correction:
                node = SemanticNode(
                    node_type=NodeType.TIME,
                    node_content=f"入院时间修正：{mod.content}",
                    original_value=mod.old_value,
                    new_value=mod.new_value,
                    timestamp=mod.timestamp,
                    related_versions=[mod.version],
                )
                nodes.append(node)
                continue

        # 检查突击补写（时间差小于5分钟）
        sorted_mods = sorted(record.modification_history, key=lambda x: x.timestamp)
        for i in range(1, len(sorted_mods)):
            prev_mod = sorted_mods[i - 1]
            curr_mod = sorted_mods[i]
            if prev_mod.timestamp and curr_mod.timestamp:
                time_diff = (curr_mod.timestamp - prev_mod.timestamp).total_seconds()
                if 0 < time_diff < 300:
                    node = SemanticNode(
                        node_type=NodeType.TIME,
                        node_content=f"突击补写：距离上次修改仅 {time_diff:.0f} 秒",
                        original_value=str(prev_mod.timestamp),
                        new_value=str(curr_mod.timestamp),
                        timestamp=curr_mod.timestamp,
                        related_versions=[prev_mod.version, curr_mod.version],
                    )
                    nodes.append(node)

        return nodes

    def mark_uncertainty(self, nodes: list[SemanticNode], record: EMRRecord) -> list[SemanticNode]:
        """基于修改频率/时间间隔标记不确定节点"""
        # 按字段分组统计修改次数
        field_mod_count: dict[str, int] = {}
        field_versions: dict[str, list[int]] = {}
        field_timestamps: dict[str, list[datetime]] = {}

        for mod in record.modification_history:
            field = mod.field_name or "unknown"
            field_mod_count[field] = field_mod_count.get(field, 0) + 1

            if field not in field_versions:
                field_versions[field] = []
            field_versions[field].append(mod.version)

            if field not in field_timestamps:
                field_timestamps[field] = []
            if mod.timestamp:
                field_timestamps[field].append(mod.timestamp)

        # 标记不确定节点
        for node in nodes:
            # 查找该节点对应的修改记录的字段
            node_field: str | None = None
            for mod in record.modification_history:
                if mod.version in node.related_versions:
                    node_field = mod.field_name or "unknown"
                    break

            # 检查修改次数是否超过阈值
            if node_field and field_mod_count.get(node_field, 0) >= self.MODIFICATION_COUNT_THRESHOLD:
                node.uncertainty_flag = True
                node.uncertainty_reason = f"该字段已被修改{field_mod_count[node_field]}次，可能存在不确定内容"

            # 检查时间间隔
            if node_field and node_field in field_timestamps:
                timestamps = sorted(field_timestamps[node_field])
                if len(timestamps) >= 2:
                    last_gap = timestamps[-1] - timestamps[0]
                    if last_gap > timedelta(hours=self.TIME_GAP_THRESHOLD_HOURS):
                        if not node.uncertainty_flag:
                            node.uncertainty_flag = True
                            node.uncertainty_reason = f"修改时间跨度较大（{last_gap.days}天），内容可能过时"

        return nodes

    def _is_diagnosis_related(self, mod: EMRModification) -> bool:
        """判断修改是否与诊断相关"""
        if mod.field_name and "diagnosis" in mod.field_name.lower():
            return True
        content = mod.content or ""
        return self._contains_keywords(content, self.DIAGNOSIS_KEYWORDS)

    def _is_medication_related(self, mod: EMRModification) -> bool:
        """判断修改是否与用药相关"""
        if mod.field_name:
            field_lower = mod.field_name.lower()
            if any(k in field_lower for k in ["order", "medication", "drug", "医嘱", "用药", "long_term", "temp"]):
                return True
        content = mod.content or ""
        return self._contains_keywords(content, self.MEDICATION_KEYWORDS)

    def _contains_keywords(self, text: str, keywords: list[str]) -> bool:
        """检查文本是否包含关键词"""
        return any(kw in text for kw in keywords)

    def get_all_nodes(self, record: EMRRecord) -> list[SemanticNode]:
        """获取病历记录中的所有语义节点"""
        return self.extract(record)

    def get_nodes_by_type(self, record: EMRRecord, node_type: NodeType) -> list[SemanticNode]:
        """获取指定类型的语义节点"""
        nodes = self.extract(record)
        return [n for n in nodes if n.node_type == node_type]

    def has_time_anomalies(self, record: EMRRecord) -> bool:
        """检查是否存在时间异常"""
        time_nodes = self.get_nodes_by_type(record, NodeType.TIME)
        return len(time_nodes) > 0

    def has_diagnosis_conflicts(self, record: EMRRecord) -> list[tuple[str, str]]:
        """检测诊断冲突（同一字段多次修改为不同值）"""
        conflicts = []

        # 按字段分组修改
        field_mods: dict[str, list[EMRModification]] = {}
        for mod in record.modification_history:
            field = mod.field_name or "unknown"
            if field not in field_mods:
                field_mods[field] = []
            field_mods[field].append(mod)

        # 检查同一字段的修改是否存在矛盾
        for field, mods in field_mods.items():
            if len(mods) < 2:
                continue

            # 检查诊断相关字段
            if not self._is_diagnosis_related(mods[0]):
                continue

            # 收集所有值
            values = []
            for mod in mods:
                if mod.new_value:
                    values.append(mod.new_value)
                elif mod.content:
                    values.append(mod.content)

            # 简化的矛盾检测：记录修改路径
            if len(values) >= 2:
                conflict = (field, " -> ".join(values[:3]))
                conflicts.append(conflict)

        return conflicts

    def get_modification_summary(self, record: EMRRecord) -> dict:
        """获取修改历史摘要"""
        groups = self._group_by_field(record)
        return {
            "total_modifications": len(record.modification_history),
            "by_type": {
                mt.value: sum(1 for m in record.modification_history if m.modification_type == mt)
                for mt in ModificationType
            },
            "by_field": {
                field: len(mods)
                for field, mods in groups.items()
            },
        }

    def _group_by_field(self, record: EMRRecord) -> dict[str, list[EMRModification]]:
        """按字段分组修改记录"""
        groups: dict[str, list[EMRModification]] = {}
        for mod in record.modification_history:
            field = mod.field_name or "unknown"
            if field not in groups:
                groups[field] = []
            groups[field].append(mod)
        return groups
