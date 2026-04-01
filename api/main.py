"""FastAPI Web 服务 - 病历自述式质控报告生成器 API

提供 HTTP API 接口，支持病历分析请求。
"""

import sys
from pathlib import Path
from typing import Optional

# 添加项目根目录到 path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from datetime import datetime

from src.models import EMRRecord, EMRModification, ModificationType, SemanticNode, ConfessionPoint, ConfessionReport
from src.loader import EMRModificationHistoryLoader
from src.extractor import SemanticNodeExtractor
from src.rule_engine import RuleEngine
from src.llm_generator import LLMGenerator
from src.reporter import ConfessionReporter
from src.config import load_config

# 版本信息
__version__ = "0.1.0"

# 创建 FastAPI 应用
app = FastAPI(
    title="病历自述式质控报告生成器 API",
    description="""
## EMR Self-Confession QA Reporter API

提供病历自述式质控分析的 HTTP API 接口。

### 功能

- **POST /analyze** - 提交病历数据，获取自述式质控报告
- **GET /health** - 健康检查接口

### 注意事项

- API 接受 JSON 格式的病历数据
- 返回 JSON 格式的分析报告
- 支持 OpenAI 和 Anthropic LLM 提供商
    """,
    version=__version__,
    docs_url="/docs",
    redoc_url="/redoc",
)

# 添加 CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============== Pydantic Models ==============

class EMRModificationInput(BaseModel):
    """单次病历修改记录输入模型"""
    version: int = Field(..., description="版本号")
    timestamp: str = Field(..., description="修改时间（ISO 格式）")
    modifier: str = Field(..., description="修改人")
    content: str = Field(..., description="修改内容摘要")
    modification_type: str = Field(..., description="修改类型: create/update/delete/correct")
    field_name: Optional[str] = Field(None, description="被修改的字段名")
    old_value: Optional[str] = Field(None, description="原值")
    new_value: Optional[str] = Field(None, description="新值")


class EMRRecordInput(BaseModel):
    """病历记录输入模型"""
    record_id: str = Field(..., description="病历号")
    patient_id: str = Field(..., description="患者ID")
    admission_time: str = Field(..., description="入院时间（ISO 格式）")
    discharge_time: Optional[str] = Field(None, description="出院时间（ISO 格式）")
    department: str = Field(..., description="科室")
    diagnosis_list: list[str] = Field(default_factory=list, description="诊断列表")
    modification_history: list[EMRModificationInput] = Field(default_factory=list, description="修改历史")


class AnalyzeRequest(BaseModel):
    """分析请求模型"""
    record: EMRRecordInput = Field(..., description="病历记录")
    provider: Optional[str] = Field("openai", description="LLM 提供商: openai/anthropic")
    model: Optional[str] = Field("gpt-4o-mini", description="LLM 模型名称")
    style: Optional[str] = Field("default", description="自述风格")
    include_rule_violations: Optional[bool] = Field(True, description="是否包含规则引擎检测结果")


class AnalyzeResponse(BaseModel):
    """分析响应模型"""
    record_id: str = Field(..., description="病历号")
    report_time: str = Field(..., description="报告生成时间")
    confusion_points: list[dict] = Field(default_factory=list, description="困惑点列表")
    contradiction_points: list[dict] = Field(default_factory=list, description="矛盾点列表")
    uncertainty_points: list[dict] = Field(default_factory=list, description="不确定点列表")
    rule_violations: list[str] = Field(default_factory=list, description="规则引擎检测到的硬性问题")
    overall_summary: Optional[str] = Field(None, description="总体摘要")
    total_points: int = Field(..., description="自述点总数")
    has_issues: bool = Field(..., description="是否存在任何问题")


class HealthResponse(BaseModel):
    """健康检查响应模型"""
    status: str = Field(..., description="服务状态")
    version: str = Field(..., description="API 版本")
    timestamp: str = Field(..., description="当前时间")
    llm_providers_available: list[str] = Field(..., description="可用的 LLM 提供商")


class ErrorResponse(BaseModel):
    """错误响应模型"""
    error: str = Field(..., description="错误类型")
    message: str = Field(..., description="错误消息")
    timestamp: str = Field(..., description="错误发生时间")


# ============== 辅助函数 ==============

def convert_input_to_record(input_data: EMRRecordInput) -> EMRRecord:
    """将输入模型转换为 EMRRecord

    Args:
        input_data: 输入的病历记录

    Returns:
        EMRRecord 对象
    """
    modifications = []
    for mod_input in input_data.modification_history:
        # 转换 modification_type
        try:
            mod_type = ModificationType(mod_input.modification_type)
        except ValueError:
            mod_type = ModificationType.UNKNOWN

        mod = EMRModification(
            version=mod_input.version,
            timestamp=datetime.fromisoformat(mod_input.timestamp.replace('Z', '+00:00')),
            modifier=mod_input.modifier,
            content=mod_input.content,
            modification_type=mod_type,
            field_name=mod_input.field_name,
            old_value=mod_input.old_value,
            new_value=mod_input.new_value,
        )
        modifications.append(mod)

    record = EMRRecord(
        record_id=input_data.record_id,
        patient_id=input_data.patient_id,
        admission_time=datetime.fromisoformat(input_data.admission_time.replace('Z', '+00:00')),
        discharge_time=datetime.fromisoformat(input_data.discharge_time.replace('Z', '+00:00')) if input_data.discharge_time else None,
        department=input_data.department,
        diagnosis_list=input_data.diagnosis_list,
        modification_history=modifications,
    )
    return record


def generate_report(
    record: EMRRecord,
    provider: str = "openai",
    model: str = "gpt-4o-mini",
    style: str = "default",
) -> ConfessionReport:
    """生成自述报告

    Args:
        record: 病历记录
        provider: LLM 提供商
        model: LLM 模型
        style: 自述风格

    Returns:
        自述报告
    """
    # 规则引擎检查
    rule_engine = RuleEngine()
    rule_violations = rule_engine.run_all_checks(record)

    # 提取语义节点
    extractor = SemanticNodeExtractor()
    nodes = extractor.extract(record)

    # LLM 生成自述
    confession_points: list[ConfessionPoint] = []
    if nodes:
        llm_generator = LLMGenerator(provider=provider, model=model)
        import asyncio
        confession_points = asyncio.run(
            llm_generator.batch_generate_confession(nodes, style=style)
        )

    # 分类整理
    confusion_points = [p for p in confession_points if p.point_type == "困惑"]
    contradiction_points = [p for p in confession_points if p.point_type == "矛盾"]
    uncertainty_points = [p for p in confession_points if p.point_type == "不确定"]

    report = ConfessionReport(
        record_id=record.record_id,
        confusion_points=confusion_points,
        contradiction_points=contradiction_points,
        uncertainty_points=uncertainty_points,
        rule_violations=rule_violations,
    )
    return report


# ============== API 路由 ==============

@app.get("/health", response_model=HealthResponse, tags=["健康检查"])
async def health_check():
    """健康检查接口

    返回服务状态和可用信息。
    """
    providers = []
    from dotenv import load_dotenv
    load_dotenv()
    import os

    if os.getenv("OPENAI_API_KEY"):
        providers.append("openai")
    if os.getenv("ANTHROPIC_API_KEY"):
        providers.append("anthropic")

    return HealthResponse(
        status="healthy",
        version=__version__,
        timestamp=datetime.now().isoformat(),
        llm_providers_available=providers,
    )


@app.post("/analyze", response_model=AnalyzeResponse, tags=["病历分析"])
async def analyze_emr(request: AnalyzeRequest):
    """分析病历，生成自述式质控报告

    接收病历数据，返回包含困惑点、矛盾点、不确定点和规则引擎检测结果的完整报告。
    """
    try:
        # 转换输入数据
        record = convert_input_to_record(request.record)

        # 生成报告
        report = generate_report(
            record=record,
            provider=request.provider or "openai",
            model=request.model or "gpt-4o-mini",
            style=request.style or "default",
        )

        # 构建响应
        def point_to_dict(p: ConfessionPoint) -> dict:
            return {
                "type": p.point_type,
                "content": p.point_content,
                "confidence": p.confidence,
                "related_node": p.related_node.node_content if p.related_node else None,
            }

        response = AnalyzeResponse(
            record_id=report.record_id,
            report_time=report.report_time.isoformat(),
            confusion_points=[point_to_dict(p) for p in report.confusion_points],
            contradiction_points=[point_to_dict(p) for p in report.contradiction_points],
            uncertainty_points=[point_to_dict(p) for p in report.uncertainty_points],
            rule_violations=report.rule_violations,
            overall_summary=report.overall_summary,
            total_points=report.total_points(),
            has_issues=report.has_issues(),
        )
        return response

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """全局异常处理器"""
    return JSONResponse(
        status_code=500,
        content={
            "error": type(exc).__name__,
            "message": str(exc),
            "timestamp": datetime.now().isoformat(),
        }
    )


# ============== 主入口 ==============

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)