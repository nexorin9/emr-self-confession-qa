"""LLM 自述生成器测试 - 使用 Mock 测试"""

import pytest
import anyio
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime

from src.models import SemanticNode, NodeType, ConfessionPoint
from src.llm_generator import LLMGenerator, LLMProvider


@pytest.fixture
def sample_node() -> SemanticNode:
    """创建示例语义节点"""
    return SemanticNode(
        node_type=NodeType.DIAGNOSIS,
        node_content="修正诊断：从肺炎修正为肺结核",
        original_value="肺炎",
        new_value="肺结核",
        uncertainty_flag=False,
        uncertainty_reason=None,
        timestamp=datetime(2024, 1, 15, 10, 30, 0),
        related_versions=[2, 3],
    )


@pytest.fixture
def llm_generator_dry_run() -> LLMGenerator:
    """创建 dry-run 模式的 LLM 生成器（无 API 密钥）"""
    return LLMGenerator(
        provider="openai",
        model="gpt-4o-mini",
        api_key=None,
        record_id="EMR001",
        department="呼吸内科",
        admission_time="2024-01-10 09:00:00",
        version_count=5,
        rule_results=None,
    )


@pytest.fixture
def llm_generator_with_mock() -> LLMGenerator:
    """创建带 mock API 密钥的 LLM 生成器"""
    return LLMGenerator(
        provider="openai",
        model="gpt-4o-mini",
        api_key="mock-api-key",
        record_id="EMR001",
        department="呼吸内科",
        admission_time="2024-01-10 09:00:00",
        version_count=5,
        rule_results=None,
    )


class TestLLMGeneratorInit:
    """测试 LLMGenerator 初始化"""

    def test_init_with_defaults(self):
        """测试默认初始化"""
        gen = LLMGenerator()

        assert gen.provider == LLMProvider.OPENAI
        assert gen.model == "gpt-4o-mini"

    def test_init_with_custom_params(self):
        """测试自定义参数初始化"""
        gen = LLMGenerator(
            provider="anthropic",
            model="claude-3-5-sonnet",
            api_key="test-key",
            base_url="https://custom.api.com",
            record_id="EMR002",
            department="心内科",
            admission_time="2024-02-01",
            version_count=3,
            rule_results="无规则违规",
        )

        assert gen.provider == LLMProvider.ANTHROPIC
        assert gen.model == "claude-3-5-sonnet"
        assert gen.api_key == "test-key"
        assert gen.base_url == "https://custom.api.com"
        assert gen.record_id == "EMR002"
        assert gen.department == "心内科"
        assert gen.admission_time == "2024-02-01"
        assert gen.version_count == 3
        assert gen.rule_results == "无规则违规"

    def test_provider_case_insensitive(self):
        """测试提供商名称大小写不敏感"""
        gen1 = LLMGenerator(provider="OPENAI")
        gen2 = LLMGenerator(provider="OpenAI")
        gen3 = LLMGenerator(provider="openai")

        assert gen1.provider == LLMProvider.OPENAI
        assert gen2.provider == LLMProvider.OPENAI
        assert gen3.provider == LLMProvider.OPENAI


class TestBuildPrompt:
    """测试提示词构建"""

    def test_build_prompt_includes_context(self, llm_generator_dry_run, sample_node):
        """测试提示词包含上下文信息"""
        prompt = llm_generator_dry_run._build_prompt(sample_node)

        assert "EMR001" in prompt
        assert "呼吸内科" in prompt
        assert "2024-01-10 09:00:00" in prompt
        assert "5" in prompt  # version_count

    def test_build_prompt_includes_node_info(self, llm_generator_dry_run, sample_node):
        """测试提示词包含节点信息"""
        prompt = llm_generator_dry_run._build_prompt(sample_node)

        assert "诊断" in prompt
        assert "修正诊断：从肺炎修正为肺结核" in prompt
        assert "肺炎" in prompt
        assert "肺结核" in prompt

    def test_build_prompt_uncertainty_node(self, llm_generator_dry_run):
        """测试不确定节点的提示词"""
        uncertain_node = SemanticNode(
            node_type=NodeType.MEDICATION,
            node_content="用药剂量修改",
            original_value="10mg",
            new_value="20mg",
            uncertainty_flag=True,
            uncertainty_reason="该字段已被修改5次，可能存在不确定内容",
            timestamp=datetime(2024, 1, 15, 14, 0, 0),
            related_versions=[1, 2, 3, 4, 5],
        )

        prompt = llm_generator_dry_run._build_prompt(uncertain_node)

        assert "用药" in prompt
        assert "不确定标志：是" in prompt
        assert "该字段已被修改5次" in prompt


class TestDryRunMode:
    """测试 Dry-run 模式"""

    @pytest.mark.anyio
    async def test_dry_run_returns_mock_output(self, llm_generator_dry_run, sample_node):
        """测试 dry-run 模式返回模拟输出"""
        result = await llm_generator_dry_run.generate_confession(sample_node)

        assert isinstance(result, ConfessionPoint)
        assert "【DRY-RUN 模式】" in result.point_content
        assert result.confidence == 0.3  # 无 API 密钥时置信度较低

    @pytest.mark.anyio
    async def test_dry_run_batch(self, llm_generator_dry_run, sample_node):
        """测试 dry-run 模式批量生成"""
        nodes = [sample_node, sample_node]
        results = await llm_generator_dry_run.batch_generate_confession(nodes)

        assert len(results) == 2
        assert all(isinstance(r, ConfessionPoint) for r in results)


class TestClassifyPointType:
    """测试自述点类型分类"""

    def test_diagnosis_type(self, llm_generator_dry_run):
        """测试诊断节点分类为困惑"""
        node = SemanticNode(
            node_type=NodeType.DIAGNOSIS,
            node_content="诊断修改",
            original_value="A",
            new_value="B",
        )
        assert llm_generator_dry_run._classify_point_type(node) == "困惑"

    def test_medication_type(self, llm_generator_dry_run):
        """测试用药节点分类为困惑"""
        node = SemanticNode(
            node_type=NodeType.MEDICATION,
            node_content="用药修改",
            original_value="A",
            new_value="B",
        )
        assert llm_generator_dry_run._classify_point_type(node) == "困惑"

    def test_surgery_type(self, llm_generator_dry_run):
        """测试手术节点分类为困惑"""
        node = SemanticNode(
            node_type=NodeType.SURGERY,
            node_content="手术修改",
            original_value="A",
            new_value="B",
        )
        assert llm_generator_dry_run._classify_point_type(node) == "困惑"

    def test_uncertainty_flag(self, llm_generator_dry_run):
        """测试带不确定标志的节点"""
        node = SemanticNode(
            node_type=NodeType.TIME,
            node_content="时间异常",
            original_value="A",
            new_value="B",
            uncertainty_flag=True,
            uncertainty_reason="时间跨度大",
        )
        assert llm_generator_dry_run._classify_point_type(node) == "不确定"

    def test_contradiction_default(self, llm_generator_dry_run):
        """测试默认分类为矛盾"""
        node = SemanticNode(
            node_type=NodeType.TIME,
            node_content="时间倒置",
            original_value="A",
            new_value="B",
            uncertainty_flag=False,
        )
        assert llm_generator_dry_run._classify_point_type(node) == "矛盾"


class TestGenerateConfession:
    """测试生成自述"""

    @pytest.mark.anyio
    async def test_generate_confession_dry_run(self, llm_generator_dry_run, sample_node):
        """测试 dry-run 模式生成自述"""
        result = await llm_generator_dry_run.generate_confession(sample_node)

        assert isinstance(result, ConfessionPoint)
        assert result.point_type == "困惑"  # diagnosis 节点
        assert result.related_node == sample_node
        assert result.confidence == 0.3

    @pytest.mark.anyio
    async def test_generate_confession_with_mock_openai(self, llm_generator_with_mock, sample_node):
        """测试使用 mock OpenAI API 生成自述"""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="这是模拟的自述内容"))]

        with patch.object(
            llm_generator_with_mock,
            '_call_openai_with_retry',
            new_callable=AsyncMock,
            return_value="这是模拟的自述内容"
        ):
            result = await llm_generator_with_mock.generate_confession(sample_node)

        assert isinstance(result, ConfessionPoint)
        assert result.point_type == "困惑"
        assert result.confidence == 0.8  # 有 API 密钥时置信度较高


class TestBatchGenerateConfession:
    """测试批量生成自述"""

    @pytest.mark.anyio
    async def test_batch_generate_dry_run(self, llm_generator_dry_run):
        """测试 dry-run 模式批量生成"""
        nodes = [
            SemanticNode(
                node_type=NodeType.DIAGNOSIS,
                node_content="诊断修改1",
                original_value="A",
                new_value="B",
            ),
            SemanticNode(
                node_type=NodeType.MEDICATION,
                node_content="用药修改2",
                original_value="C",
                new_value="D",
            ),
            SemanticNode(
                node_type=NodeType.TIME,
                node_content="时间异常3",
                original_value="E",
                new_value="F",
                uncertainty_flag=True,
                uncertainty_reason="测试",
            ),
        ]

        results = await llm_generator_dry_run.batch_generate_confession(nodes)

        assert len(results) == 3
        assert all(isinstance(r, ConfessionPoint) for r in results)
        assert results[0].point_type == "困惑"
        assert results[1].point_type == "困惑"
        assert results[2].point_type == "不确定"

    @pytest.mark.anyio
    async def test_batch_generate_with_concurrency(self, llm_generator_dry_run):
        """测试批量生成并发控制"""
        nodes = [
            SemanticNode(
                node_type=NodeType.DIAGNOSIS,
                node_content=f"诊断修改{i}",
                original_value=f"A{i}",
                new_value=f"B{i}",
            )
            for i in range(5)
        ]

        results = await llm_generator_dry_run.batch_generate_confession(
            nodes, max_concurrent=2
        )

        assert len(results) == 5

    @pytest.mark.anyio
    async def test_batch_generate_handles_exceptions(self, llm_generator_with_mock):
        """测试批量生成时异常处理"""
        nodes = [
            SemanticNode(
                node_type=NodeType.DIAGNOSIS,
                node_content="正常节点",
                original_value="A",
                new_value="B",
            ),
            SemanticNode(
                node_type=NodeType.DIAGNOSIS,
                node_content="异常节点",
                original_value="C",
                new_value="D",
            ),
        ]

        async def mock_call_with_error(prompt: str) -> str:
            if "异常节点" in prompt:
                raise Exception("模拟的 API 错误")
            return "正常输出"

        with patch.object(
            llm_generator_with_mock,
            '_call_llm',
            new_callable=AsyncMock,
            side_effect=mock_call_with_error
        ):
            results = await llm_generator_with_mock.batch_generate_confession(nodes)

        # 应该只返回成功的结果
        assert len(results) == 1
        assert "正常输出" in results[0].point_content


class TestSyncGenerate:
    """测试同步生成"""

    def test_generate_sync(self, llm_generator_dry_run, sample_node):
        """测试同步版本生成"""
        result = llm_generator_dry_run.generate_sync(sample_node)

        assert isinstance(result, ConfessionPoint)
        assert "【DRY-RUN 模式】" in result.point_content


class TestLLMProvider:
    """测试 LLM 提供商枚举"""

    def test_openai_provider(self):
        """测试 OpenAI 提供商"""
        gen = LLMGenerator(provider="openai")
        assert gen.provider == LLMProvider.OPENAI

    def test_anthropic_provider(self):
        """测试 Anthropic 提供商"""
        gen = LLMGenerator(provider="anthropic")
        assert gen.provider == LLMProvider.ANTHROPIC

    def test_invalid_provider(self, sample_node):
        """测试无效提供商"""
        gen = LLMGenerator(provider="invalid")
        gen.api_key = "fake-key"

        import asyncio
        with pytest.raises(ValueError, match="不支持的 LLM 提供商"):
            asyncio.run(gen._call_llm("test prompt"))
