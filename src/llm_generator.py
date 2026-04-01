"""LLM 自述生成器 - 调用 LLM API 生成病历自述报告"""

import asyncio
import os
import warnings

from dotenv import load_dotenv

from .models import ConfessionPoint, SemanticNode
from .prompts.self_confession_prompt import PromptFactory

load_dotenv()


class LLMProvider(str):
    """LLM 提供商"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"


class LLMGenerator:
    """LLM 自述生成器"""

    # 重试配置
    MAX_RETRIES: int = 3
    RETRY_DELAY: float = 1.0  # 初始延迟（秒）
    RETRY_BACKOFF_FACTOR: float = 2.0  # 退避因子

    # 并发配置
    MAX_CONCURRENT: int = 5  # 默认最大并发数

    def __init__(
        self,
        provider: str = "openai",
        model: str = "gpt-4o-mini",
        api_key: str | None = None,
        base_url: str | None = None,
        record_id: str = "UNKNOWN",
        department: str = "未知科室",
        admission_time: str = "未知",
        version_count: int = 0,
        rule_results: str | None = None,
    ):
        """
        初始化 LLM 生成器

        Args:
            provider: LLM 提供商 (openai/anthropic)
            model: 模型名称
            api_key: API 密钥（若为 None 则从环境变量读取）
            base_url: API base URL（可选，用于代理）
            record_id: 病历号（用于 PromptFactory）
            department: 科室（用于 PromptFactory）
            admission_time: 入院时间（用于 PromptFactory）
            version_count: 修改历史版本数（用于 PromptFactory）
            rule_results: 规则引擎初检结果（用于 PromptFactory）
        """
        self.provider = LLMProvider(provider.lower())
        self.model = model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
        self.base_url = base_url

        # PromptFactory 所需的上下文信息
        self.record_id = record_id
        self.department = department
        self.admission_time = admission_time
        self.version_count = version_count
        self.rule_results = rule_results

        if not self.api_key:
            warnings.warn("未设置 API 密钥，将使用 dry-run 模式", stacklevel=2)

    def _build_prompt(self, node: SemanticNode, style: str = "default") -> str:
        """
        根据语义节点构建自述提示（使用 PromptFactory）

        Args:
            node: 语义节点
            style: 自述风格

        Returns:
            提示词
        """
        return PromptFactory.build_prompt(
            node=node,
            record_id=self.record_id,
            department=self.department,
            admission_time=self.admission_time,
            version_count=self.version_count,
            rule_results=self.rule_results,
        )

    async def _call_openai_with_retry(self, prompt: str) -> str:
        """调用 OpenAI API（带重试逻辑）"""
        try:
            from openai import APIError, AsyncOpenAI, RateLimitError
        except ImportError:
            raise ImportError("请安装 openai 包: pip install openai") from None

        client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
        last_error: Exception | None = None

        for attempt in range(self.MAX_RETRIES):
            try:
                response = await client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.7,
                    max_tokens=500,
                )
                return response.choices[0].message.content or ""
            except (RateLimitError, APIError) as e:
                last_error = e
                if attempt < self.MAX_RETRIES - 1:
                    delay = self.RETRY_DELAY * (self.RETRY_BACKOFF_FACTOR ** attempt)
                    warnings.warn(f"OpenAI API 调用失败（尝试 {attempt + 1}/{self.MAX_RETRIES}）: {e}，{delay:.1f}秒后重试", stacklevel=2)
                    await asyncio.sleep(delay)
                else:
                    warnings.warn(f"OpenAI API 调用失败，已达最大重试次数: {e}", stacklevel=2)

        raise last_error or Exception("OpenAI API 调用失败")

    async def _call_anthropic_with_retry(self, prompt: str) -> str:
        """调用 Anthropic Claude API（带重试逻辑）"""
        try:
            from anthropic import APIError, AsyncAnthropic, RateLimitError
        except ImportError:
            raise ImportError("请安装 anthropic 包: pip install anthropic") from None

        client = AsyncAnthropic(api_key=self.api_key)
        last_error: Exception | None = None

        for attempt in range(self.MAX_RETRIES):
            try:
                response = await client.messages.create(
                    model=self.model,
                    max_tokens=500,
                    messages=[{"role": "user", "content": prompt}],
                )
                return response.content[0].text if response.content else ""  # type: ignore[union-attr]
            except (RateLimitError, APIError) as e:
                last_error = e
                if attempt < self.MAX_RETRIES - 1:
                    delay = self.RETRY_DELAY * (self.RETRY_BACKOFF_FACTOR ** attempt)
                    warnings.warn(f"Anthropic API 调用失败（尝试 {attempt + 1}/{self.MAX_RETRIES}）: {e}，{delay:.1f}秒后重试", stacklevel=2)
                    await asyncio.sleep(delay)
                else:
                    warnings.warn(f"Anthropic API 调用失败，已达最大重试次数: {e}", stacklevel=2)

        raise last_error or Exception("Anthropic API 调用失败")

    async def _call_llm(self, prompt: str) -> str:
        """调用 LLM API"""
        if not self.api_key:
            return self._dry_run(prompt)

        if self.provider == LLMProvider.OPENAI:
            return await self._call_openai_with_retry(prompt)
        elif self.provider == LLMProvider.ANTHROPIC:
            return await self._call_anthropic_with_retry(prompt)
        else:
            raise ValueError(f"不支持的 LLM 提供商: {self.provider}")

    def _dry_run(self, prompt: str) -> str:
        """Dry-run 模式：返回模拟输出"""
        return "【DRY-RUN 模式】这是一个模拟的自述输出。在配置真实的 API 密钥后，将生成真实的 LLM 自述内容。"

    async def generate_confession(self, node: SemanticNode, style: str = "default") -> ConfessionPoint:
        """
        生成单个语义节点的自述文本

        Args:
            node: 语义节点
            style: 自述风格

        Returns:
            自述点
        """
        prompt = self._build_prompt(node, style)
        content = await self._call_llm(prompt)

        point_type = self._classify_point_type(node)
        return ConfessionPoint(
            point_type=point_type,
            point_content=content,
            related_node=node,
            confidence=0.8 if self.api_key else 0.3,
        )

    def _classify_point_type(self, node: SemanticNode) -> str:
        """根据节点类型分类自述点类型"""
        if node.node_type.value in ["diagnosis", "medication", "surgery"]:
            return "困惑"
        elif node.uncertainty_flag:
            return "不确定"
        else:
            return "矛盾"

    async def batch_generate_confession(
        self,
        nodes: list[SemanticNode],
        style: str = "default",
        max_concurrent: int = 3,
    ) -> list[ConfessionPoint]:
        """
        批量生成自述文本

        Args:
            nodes: 语义节点列表
            style: 自述风格
            max_concurrent: 最大并发数

        Returns:
            自述点列表
        """
        semaphore = asyncio.Semaphore(max_concurrent)

        async def generate_with_semaphore(node: SemanticNode) -> ConfessionPoint:
            async with semaphore:
                return await self.generate_confession(node, style)

        tasks = [generate_with_semaphore(node) for node in nodes]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        confession_points = []
        for result in results:
            if isinstance(result, ConfessionPoint):
                confession_points.append(result)
            elif isinstance(result, Exception):
                warnings.warn(f"生成自述时出错: {result}", stacklevel=2)

        return confession_points

    def generate_sync(self, node: SemanticNode, style: str = "default") -> ConfessionPoint:
        """同步版本的 generate_confession"""
        return asyncio.run(self.generate_confession(node, style))

    async def concurrent_generate(
        self,
        nodes: list[SemanticNode],
        style: str = "default",
        max_concurrent: int | None = None,
    ) -> list[ConfessionPoint]:
        """
        并发生成自述文本（使用信号量控制并发数）

        这是 batch_generate_confession 的别名，提供更清晰的并发语义。

        Args:
            nodes: 语义节点列表
            style: 自述风格
            max_concurrent: 最大并发数（默认使用类级别 MAX_CONCURRENT）

        Returns:
            自述点列表
        """
        if max_concurrent is None:
            max_concurrent = self.MAX_CONCURRENT
        return await self.batch_generate_confession(nodes, style, max_concurrent)

    async def _stream_openai(self, prompt: str):
        """流式调用 OpenAI API"""
        try:
            from openai import APIError, AsyncOpenAI, RateLimitError
        except ImportError:
            raise ImportError("请安装 openai 包: pip install openai") from None

        client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)

        try:
            stream = await client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=500,
                stream=True,
            )
            async for chunk in stream:
                content = chunk.choices[0].delta.content
                if content:
                    yield content
        except (RateLimitError, APIError) as e:
            warnings.warn(f"OpenAI 流式 API 调用失败: {e}", stacklevel=2)
            yield f"【错误】{str(e)}"

    async def _stream_anthropic(self, prompt: str):
        """流式调用 Anthropic Claude API"""
        try:
            from anthropic import APIError, AsyncAnthropic, RateLimitError
        except ImportError:
            raise ImportError("请安装 anthropic 包: pip install anthropic") from None

        client = AsyncAnthropic(api_key=self.api_key)

        try:
            async with client.messages.stream(
                model=self.model,
                max_tokens=500,
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                async for text in stream.text_stream:
                    yield text
        except (RateLimitError, APIError) as e:
            warnings.warn(f"Anthropic 流式 API 调用失败: {e}", stacklevel=2)
            yield f"【错误】{str(e)}"

    async def stream_generate(self, node: SemanticNode, style: str = "default"):
        """
        流式生成单个语义节点的自述文本

        Args:
            node: 语义节点
            style: 自述风格

        Yields:
            文本片段
        """
        prompt = self._build_prompt(node, style)

        if not self.api_key:
            # Dry-run 模式
            dry_run_content = "【DRY-RUN 模式】这是一个模拟的流式自述输出。在配置真实的 API 密钥后，将生成真实的 LLM 自述内容。"
            for char in dry_run_content:
                yield char
                await asyncio.sleep(0.02)
            return

        if self.provider == LLMProvider.OPENAI:
            async for chunk in self._stream_openai(prompt):
                yield chunk
        elif self.provider == LLMProvider.ANTHROPIC:
            async for chunk in self._stream_anthropic(prompt):
                yield chunk
        else:
            raise ValueError(f"不支持的 LLM 提供商: {self.provider}")
