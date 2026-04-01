"""数据模型定义 - 病历修改历史与自述报告数据结构"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class ModificationType(str, Enum):
    """修改类型枚举"""
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    CORRECT = "correct"
    UNKNOWN = "unknown"


class NodeType(str, Enum):
    """语义节点类型"""
    DIAGNOSIS = "diagnosis"
    MEDICATION = "medication"
    SURGERY = "surgery"
    TIME = "time"
    LAB = "lab"
    OPERATION = "operation"
    NURSING = "nursing"
    OTHER = "other"


class EMRModification(BaseModel):
    """单次病历修改记录"""
    version: int = Field(..., description="版本号")
    timestamp: datetime = Field(..., description="修改时间")
    modifier: str = Field(..., description="修改人")
    content: str = Field(..., description="修改内容摘要")
    modification_type: ModificationType = Field(..., description="修改类型")
    field_name: str | None = Field(None, description="被修改的字段名")
    old_value: str | None = Field(None, description="原值")
    new_value: str | None = Field(None, description="新值")

    @field_validator('timestamp', mode='before')
    @classmethod
    def parse_timestamp(cls, v):
        if isinstance(v, str):
            return datetime.fromisoformat(v.replace('Z', '+00:00'))
        return v


class EMRRecord(BaseModel):
    """病历记录"""
    record_id: str = Field(..., description="病历号")
    patient_id: str = Field(..., description="患者ID")
    admission_time: datetime = Field(..., description="入院时间")
    discharge_time: datetime | None = Field(None, description="出院时间")
    department: str = Field(..., description="科室")
    diagnosis_list: list[str] = Field(default_factory=list, description="诊断列表")
    modification_history: list[EMRModification] = Field(default_factory=list, description="修改历史")

    @field_validator('admission_time', mode='before')
    @classmethod
    def parse_admission_time(cls, v):
        if isinstance(v, str):
            return datetime.fromisoformat(v.replace('Z', '+00:00'))
        return v

    @field_validator('discharge_time', mode='before')
    @classmethod
    def parse_discharge_time(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            return datetime.fromisoformat(v.replace('Z', '+00:00'))
        return v


class SemanticNode(BaseModel):
    """语义节点 - 从病历修改历史中提取的关键节点"""
    node_type: NodeType = Field(..., description="节点类型")
    node_content: str = Field(..., description="节点内容")
    original_value: str | None = Field(default=None, description="原始值")
    new_value: str | None = Field(default=None, description="新值")
    uncertainty_flag: bool = Field(default=False, description="不确定标志")
    uncertainty_reason: str | None = Field(default=None, description="不确定原因")
    timestamp: datetime | None = Field(default=None, description="关联时间戳")
    related_versions: list[int] = Field(default_factory=list, description="关联版本号")

    def is_uncertain(self) -> bool:
        """判断节点是否不确定"""
        return self.uncertainty_flag


class ConfessionPoint(BaseModel):
    """自述点 - LLM 生成的自述内容"""
    point_type: str = Field(..., description="自述点类型：困惑/矛盾/不确定")
    point_content: str = Field(..., description="自述内容")
    related_node: SemanticNode | None = Field(None, description="关联的语义节点")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="置信度")


class ConfessionReport(BaseModel):
    """自述报告 - 完整的病历自述质控报告"""
    record_id: str = Field(..., description="病历号")
    report_time: datetime = Field(default_factory=datetime.now, description="报告生成时间")
    confusion_points: list[ConfessionPoint] = Field(default_factory=list, description="困惑点列表")
    contradiction_points: list[ConfessionPoint] = Field(default_factory=list, description="矛盾点列表")
    uncertainty_points: list[ConfessionPoint] = Field(default_factory=list, description="不确定点列表")
    rule_violations: list[str] = Field(default_factory=list, description="规则引擎检测到的硬性问题")
    overall_summary: str | None = Field(default=None, description="总体摘要")

    def total_points(self) -> int:
        """计算自述点总数"""
        return len(self.confusion_points) + len(self.contradiction_points) + len(self.uncertainty_points)

    def has_issues(self) -> bool:
        """判断是否存在任何问题"""
        return self.total_points() > 0 or len(self.rule_violations) > 0
