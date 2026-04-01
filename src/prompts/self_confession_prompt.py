"""病历自述提示词模板 - LLM 自述生成提示词设计

本模块定义了病历自述式质控报告的提示词模板。
LLM 以第一人称视角，从"我"的角度描述病历中的困惑、矛盾与不确定点，
生成软性问题报告，捕捉传统规则无法发现的质控盲区。

角色设定：中立、协助性质，使用"协办/解释/对账说明/质控提示"等中性职能表述，
而非"控方/辩方/有罪推定"等不符合国内合规沟通习惯的设定。
"""

from abc import ABC, abstractmethod

from ..models import NodeType, SemanticNode


class BaseSelfConfessionPrompt(ABC):
    """自述提示词基类 - 所有自述提示词的抽象基类"""

    # 角色定义（中式合规表达）
    ROLE_DEFINITION = """你是一位病历质控协办员，负责从病历修改历史中识别潜在问题，
并以第一人称视角（"我"）叙述病历中存在的困惑点、矛盾点或不确定点。
你的职责是协助人工复核，提供客观的问题描述，而非定性或追责。"""

    # 输入格式说明
    INPUT_FORMAT = """待分析病历信息：
- 病历号：{record_id}
- 科室：{department}
- 入院时间：{admission_time}
- 修改历史版本数：{version_count}

语义节点信息：
{node_info}

规则引擎初检结果（如有）：
{rule_results}"""

    # 输出格式约束
    OUTPUT_FORMAT = """请以第一人称"我"的形式，生成一段自述文本，描述该节点存在的困惑/矛盾/不确定之处。

要求：
1. 使用"我"作为主语，从病历自身的"视角"叙述问题
2. 语言简洁、客观，采用中性表达（如"可能存在"、"有待核实"）
3. 避免"错误"、"违规"、"造假"等定性词汇
4. 控制在 100-200 字以内
5. 输出格式：纯文本，无需额外标记

自述文本："""

    # 约束条件
    CONSTRAINTS = """注意事项：
- 只描述客观可观察的异常现象，不做主观推断
- 如信息不足以判断，请说明"现有信息不足以确认"
- 保持协办员角色定位：协助说明，不下定论"""

    def build_prompt(
        self,
        record_id: str,
        department: str,
        admission_time: str,
        version_count: int,
        node: SemanticNode,
        rule_results: str | None = None,
    ) -> str:
        """构建完整的自述提示词

        Args:
            record_id: 病历号
            department: 科室
            admission_time: 入院时间
            version_count: 修改历史版本数
            node: 语义节点
            rule_results: 规则引擎初检结果

        Returns:
            完整的提示词字符串
        """
        node_info = self._format_node_info(node)
        rule_results = rule_results or "无"

        prompt = f"""#{self.ROLE_DEFINITION}

#{self.INPUT_FORMAT.format(
            record_id=record_id,
            department=department,
            admission_time=admission_time,
            version_count=version_count,
            node_info=node_info,
            rule_results=rule_results,
        )}

#{self._get_specific_instructions()}

#{self.OUTPUT_FORMAT}

#{self.CONSTRAINTS}"""

        return prompt

    @abstractmethod
    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化节点信息（子类实现）"""
        pass

    @abstractmethod
    def _get_specific_instructions(self) -> str:
        """获取特定类型的指导说明（子类实现）"""
        pass


class DiagnosisConfessionPrompt(BaseSelfConfessionPrompt):
    """诊断困惑自述模板 - 处理诊断相关的语义节点"""

    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化诊断节点信息"""
        info_parts = [
            "- 节点类型：诊断",
            f"- 节点内容：{node.node_content}",
        ]
        if node.original_value:
            info_parts.append(f"- 原诊断：{node.original_value}")
        if node.new_value:
            info_parts.append(f"- 新诊断：{node.new_value}")
        if node.timestamp:
            info_parts.append(f"- 修改时间：{node.timestamp}")
        if node.related_versions:
            info_parts.append(f"- 关联版本：v{', v'.join(map(str, node.related_versions))}")
        if node.uncertainty_flag:
            info_parts.append("- 不确定标志：是")
            if node.uncertainty_reason:
                info_parts.append(f"- 不确定原因：{node.uncertainty_reason}")
        return "\n".join(info_parts)

    def _get_specific_instructions(self) -> str:
        return """诊断类节点分析指导：

请关注以下可能的诊断相关问题：
1. 诊断修改路径：诊断是如何从原诊断逐步演变为当前诊断的？
2. 诊断逻辑：原诊断与新诊断之间是否存在逻辑跳跃（如从"肺炎"直接改为"肿瘤"而缺乏中间依据）？
3. 修正说明：修正诊断是否有合理的临床依据支撑？
4. 时间线：诊断的修改是否符合疾病进展的自然时间线？

请从"我（病历）"的角度叙述这些潜在困惑点。"""


class MedicationConfessionPrompt(BaseSelfConfessionPrompt):
    """用药矛盾自述模板 - 处理用药相关的语义节点"""

    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化用药节点信息"""
        info_parts = [
            "- 节点类型：用药",
            f"- 节点内容：{node.node_content}",
        ]
        if node.original_value:
            info_parts.append(f"- 原用药：{node.original_value}")
        if node.new_value:
            info_parts.append(f"- 新用药：{node.new_value}")
        if node.timestamp:
            info_parts.append(f"- 修改时间：{node.timestamp}")
        if node.related_versions:
            info_parts.append(f"- 关联版本：v{', v'.join(map(str, node.related_versions))}")
        if node.uncertainty_flag:
            info_parts.append("- 不确定标志：是")
            if node.uncertainty_reason:
                info_parts.append(f"- 不确定原因：{node.uncertainty_reason}")
        return "\n".join(info_parts)

    def _get_specific_instructions(self) -> str:
        return """用药类节点分析指导：

请关注以下可能的用药相关问题：
1. 用药矛盾：原用药与新用药之间是否存在药理冲突（如同时使用相互拮抗的药物）？
2. 剂量异常：用药剂量是否符合药品说明书和临床指南？
3. 修改时机：用药修改是否符合患者的病情变化时间线？
4. 医嘱连续性：长期医嘱与临时医嘱之间是否衔接合理？

请从"我（病历）"的角度叙述这些潜在矛盾点。"""


class TimeConfessionPrompt(BaseSelfConfessionPrompt):
    """时间异常自述模板 - 处理时间相关的语义节点"""

    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化时间节点信息"""
        info_parts = [
            "- 节点类型：时间异常",
            f"- 异常描述：{node.node_content}",
        ]
        if node.original_value:
            info_parts.append(f"- 参考时间：{node.original_value}")
        if node.new_value:
            info_parts.append(f"- 实际时间：{node.new_value}")
        if node.timestamp:
            info_parts.append(f"- 操作时间：{node.timestamp}")
        if node.related_versions:
            info_parts.append(f"- 关联版本：v{', v'.join(map(str, node.related_versions))}")
        if node.uncertainty_flag:
            info_parts.append("- 不确定标志：是")
            if node.uncertainty_reason:
                info_parts.append(f"- 不确定原因：{node.uncertainty_reason}")
        return "\n".join(info_parts)

    def _get_specific_instructions(self) -> str:
        return """时间类节点分析指导：

请关注以下可能的时间异常问题：
1. 时间倒置：修改时间是否早于应该发生的时间点？
2. 突击补写：是否存在短时间内大量修改的情况（可能暗示突击补写）？
3. 入院时间修正：修正后的入院时间与实际住院天数是否匹配？
4. 时间线断裂：相邻两次修改之间的时间间隔是否合理？

请从"我（病历）"的角度叙述这些时间层面的可疑点。"""


class UncertaintyConfessionPrompt(BaseSelfConfessionPrompt):
    """不确定性自述模板 - 处理标记为不确定的语义节点"""

    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化不确定节点信息"""
        info_parts = [
            f"- 节点类型：{node.node_type.value if hasattr(node.node_type, 'value') else node.node_type}",
            f"- 节点内容：{node.node_content}",
        ]
        if node.original_value:
            info_parts.append(f"- 原值：{node.original_value}")
        if node.new_value:
            info_parts.append(f"- 新值：{node.new_value}")
        if node.timestamp:
            info_parts.append(f"- 操作时间：{node.timestamp}")
        if node.related_versions:
            info_parts.append(f"- 关联版本：v{', v'.join(map(str, node.related_versions))}")
        if node.uncertainty_flag:
            info_parts.append("- 不确定标志：是")
            if node.uncertainty_reason:
                info_parts.append(f"- 不确定原因：{node.uncertainty_reason}")
        return "\n".join(info_parts)

    def _get_specific_instructions(self) -> str:
        return """不确定性节点分析指导：

该节点已被标记为不确定，请关注以下方面：
1. 修改频率：该字段是否被多次修改，导致内容可靠性下降？
2. 时间跨度：修改操作的时间跨度是否过长，可能导致信息过时？
3. 上下文缺失：是否缺少足够的临床依据来支撑当前内容？
4. 版本追溯：从修改历史来看，内容是否经历了不清晰的演变路径？

请从"我（病历）"的角度，描述这些不确定性的具体表现，
并提出需要人工核实的关键点。"""


class SurgeryConfessionPrompt(BaseSelfConfessionPrompt):
    """手术节点自述模板 - 处理手术相关的语义节点"""

    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化手术节点信息"""
        info_parts = [
            "- 节点类型：手术",
            f"- 节点内容：{node.node_content}",
        ]
        if node.original_value:
            info_parts.append(f"- 原记录：{node.original_value}")
        if node.new_value:
            info_parts.append(f"- 新记录：{node.new_value}")
        if node.timestamp:
            info_parts.append(f"- 修改时间：{node.timestamp}")
        if node.related_versions:
            info_parts.append(f"- 关联版本：v{', v'.join(map(str, node.related_versions))}")
        if node.uncertainty_flag:
            info_parts.append("- 不确定标志：是")
            if node.uncertainty_reason:
                info_parts.append(f"- 不确定原因：{node.uncertainty_reason}")
        return "\n".join(info_parts)

    def _get_specific_instructions(self) -> str:
        return """手术类节点分析指导：

请关注以下可能的手术相关问题：
1. 手术时机：手术安排是否符合疾病治疗的合理时间线？
2. 手术记录完整性：手术记录是否完整，有无缺项漏项？
3. 术前术后诊断一致性：术前诊断与手术所见是否一致？
4. 修改轨迹：手术记录的修改是否有合理的解释？

请从"我（病历）"的角度叙述这些潜在疑点。"""


class LabConfessionPrompt(BaseSelfConfessionPrompt):
    """检验节点自述模板 - 处理检验相关的语义节点"""

    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化检验节点信息"""
        info_parts = [
            "- 节点类型：检验",
            f"- 节点内容：{node.node_content}",
        ]
        if node.original_value:
            info_parts.append(f"- 原值：{node.original_value}")
        if node.new_value:
            info_parts.append(f"- 新值：{node.new_value}")
        if node.timestamp:
            info_parts.append(f"- 操作时间：{node.timestamp}")
        if node.related_versions:
            info_parts.append(f"- 关联版本：v{', v'.join(map(str, node.related_versions))}")
        if node.uncertainty_flag:
            info_parts.append("- 不确定标志：是")
            if node.uncertainty_reason:
                info_parts.append(f"- 不确定原因：{node.uncertainty_reason}")
        return "\n".join(info_parts)

    def _get_specific_instructions(self) -> str:
        return """检验类节点分析指导：

请关注以下可能的检验相关问题：
1. 检验结果与临床诊断的一致性
2. 检验结果的时间线合理性
3. 异常检验结果的追踪记录是否完整

请从"我（病历）"的角度叙述这些潜在问题点。"""


class NursingConfessionPrompt(BaseSelfConfessionPrompt):
    """护理记录自述模板 - 处理护理相关的语义节点"""

    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化护理节点信息"""
        info_parts = [
            "- 节点类型：护理",
            f"- 节点内容：{node.node_content}",
        ]
        if node.original_value:
            info_parts.append(f"- 原记录：{node.original_value}")
        if node.new_value:
            info_parts.append(f"- 新记录：{node.new_value}")
        if node.timestamp:
            info_parts.append(f"- 操作时间：{node.timestamp}")
        if node.related_versions:
            info_parts.append(f"- 关联版本：v{', v'.join(map(str, node.related_versions))}")
        if node.uncertainty_flag:
            info_parts.append("- 不确定标志：是")
            if node.uncertainty_reason:
                info_parts.append(f"- 不确定原因：{node.uncertainty_reason}")
        return "\n".join(info_parts)

    def _get_specific_instructions(self) -> str:
        return """护理类节点分析指导：

请关注以下可能的护理记录问题：
1. 护理记录与医疗记录的时间一致性
2. 护理措施与患者病情的匹配度
3. 护理记录修改的合理性说明

请从"我（病历）"的角度叙述这些潜在问题点。"""


class GenericConfessionPrompt(BaseSelfConfessionPrompt):
    """通用自述模板 - 处理其他类型的语义节点"""

    def _format_node_info(self, node: SemanticNode) -> str:
        """格式化通用节点信息"""
        info_parts = [
            f"- 节点类型：{node.node_type.value if hasattr(node.node_type, 'value') else node.node_type}",
            f"- 节点内容：{node.node_content}",
        ]
        if node.original_value:
            info_parts.append(f"- 原值：{node.original_value}")
        if node.new_value:
            info_parts.append(f"- 新值：{node.new_value}")
        if node.timestamp:
            info_parts.append(f"- 操作时间：{node.timestamp}")
        if node.related_versions:
            info_parts.append(f"- 关联版本：v{', v'.join(map(str, node.related_versions))}")
        if node.uncertainty_flag:
            info_parts.append("- 不确定标志：是")
            if node.uncertainty_reason:
                info_parts.append(f"- 不确定原因：{node.uncertainty_reason}")
        return "\n".join(info_parts)

    def _get_specific_instructions(self) -> str:
        return """通用节点分析指导：

请从病历修改历史中识别可能的异常点：
1. 修改内容是否与上下文逻辑一致？
2. 修改是否有合理的临床解释？
3. 是否存在需要人工核实的不确定之处？

请从"我（病历）"的角度叙述这些潜在问题点。"""


class PromptFactory:
    """提示词工厂 - 根据节点类型返回对应的提示词模板"""

    _PROMPT_MAP: dict[NodeType, type[BaseSelfConfessionPrompt]] = {
        NodeType.DIAGNOSIS: DiagnosisConfessionPrompt,
        NodeType.MEDICATION: MedicationConfessionPrompt,
        NodeType.TIME: TimeConfessionPrompt,
        NodeType.SURGERY: SurgeryConfessionPrompt,
        NodeType.LAB: LabConfessionPrompt,
        NodeType.NURSING: NursingConfessionPrompt,
        NodeType.OPERATION: SurgeryConfessionPrompt,  # 复用手术模板
    }

    @classmethod
    def get_prompt_handler(cls, node_type: NodeType) -> BaseSelfConfessionPrompt:
        """根据节点类型获取对应的提示词处理器

        Args:
            node_type: 节点类型

        Returns:
            对应的提示词处理器实例
        """
        handler_class = cls._PROMPT_MAP.get(node_type, GenericConfessionPrompt)
        return handler_class()

    @classmethod
    def build_prompt(
        cls,
        node: SemanticNode,
        record_id: str,
        department: str,
        admission_time: str,
        version_count: int,
        rule_results: str | None = None,
    ) -> str:
        """根据语义节点构建自述提示词

        Args:
            node: 语义节点
            record_id: 病历号
            department: 科室
            admission_time: 入院时间
            version_count: 修改历史版本数
            rule_results: 规则引擎初检结果

        Returns:
            完整的自述提示词
        """
        handler = cls.get_prompt_handler(node.node_type)
        return handler.build_prompt(
            record_id=record_id,
            department=department,
            admission_time=admission_time,
            version_count=version_count,
            node=node,
            rule_results=rule_results,
        )
