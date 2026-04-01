"""配置加载器 - 支持 YAML 配置文件和环境变量"""

import os
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml


@dataclass
class LLMConfig:
    """LLM 配置"""
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    api_key: str | None = None
    base_url: str | None = None
    temperature: float = 0.7
    max_tokens: int = 500
    max_retries: int = 3
    retry_delay: float = 1.0
    retry_backoff_factor: float = 2.0
    max_concurrent: int = 5


@dataclass
class PromptsConfig:
    """Prompt 模板配置"""
    default_style: str = "default"
    max_confession_length: int = 500
    detailed_mode: bool = False
    custom_template_path: str | None = None


@dataclass
class RuleEngineConfig:
    """规则引擎配置"""
    enabled: bool = True
    check_time_inversion: bool = True
    check_self_contradiction: bool = True
    check_logical_exclusion: bool = True
    check_missing_critical_field: bool = True
    contradictory_pairs: list[list[str]] = field(default_factory=lambda: [
        ["好转", "恶化"], ["稳定", "不稳定"], ["治愈", "未愈"],
        ["死亡", "存活"], ["有", "无"], ["阳性", "阴性"], ["正常", "异常"]
    ])
    exclusion_diagnosis_groups: list[list[str]] = field(default_factory=lambda: [
        ["好转", "恶化"], ["治愈", "未愈", "死亡"],
        ["稳定", "不稳定", "危重"], ["入院", "出院"]
    ])
    critical_fields: list[str] = field(default_factory=lambda: [
        "病历号", "患者ID", "入院时间", "科室"
    ])


@dataclass
class ExtractorConfig:
    """语义节点提取器配置"""
    enable_uncertainty_marking: bool = True
    modification_frequency_threshold: int = 3
    time_interval_threshold: int = 3600


@dataclass
class OutputConfig:
    """输出配置"""
    default_format: str = "markdown"
    include_rule_results: bool = True
    include_summary: bool = True
    timestamp_format: str = "%Y-%m-%d %H:%M:%S"


@dataclass
class CLIConfig:
    """CLI 配置"""
    default_show_progress: bool = True
    default_stream: bool = False
    verbose: bool = False
    dry_run: bool = False


@dataclass
class Config:
    """全局配置"""
    llm: LLMConfig = field(default_factory=LLMConfig)
    prompts: PromptsConfig = field(default_factory=PromptsConfig)
    rule_engine: RuleEngineConfig = field(default_factory=RuleEngineConfig)
    extractor: ExtractorConfig = field(default_factory=ExtractorConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    cli: CLIConfig = field(default_factory=CLIConfig)


class ConfigLoader:
    """配置加载器"""

    _instance: Optional["ConfigLoader"] = None
    _config: Config | None = None

    # 默认配置文件路径
    DEFAULT_CONFIG_PATH = Path(__file__).parent.parent / "config" / "default.yaml"

    def __new__(cls):
        """单例模式"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        """初始化配置加载器"""
        if self._config is None:
            self._config = self._load_default_config()

    @classmethod
    def _load_yaml(cls, file_path: Path) -> dict[str, Any]:
        """加载 YAML 文件"""
        if not file_path.exists():
            raise FileNotFoundError(f"配置文件不存在: {file_path}")

        with open(file_path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def _load_default_config(self) -> Config:
        """加载默认配置"""
        try:
            if self.DEFAULT_CONFIG_PATH.exists():
                return self._load_from_yaml(self.DEFAULT_CONFIG_PATH)
        except Exception as e:
            warnings.warn(f"加载默认配置文件失败: {e}，使用内置默认配置", stacklevel=2)

        return Config()

    def _load_from_yaml(self, file_path: Path) -> Config:
        """从 YAML 文件加载配置"""
        data = self._load_yaml(file_path)

        # LLM 配置
        llm_data = data.get("llm", {})
        llm_config = LLMConfig(
            provider=llm_data.get("provider", "openai"),
            model=llm_data.get("model", "gpt-4o-mini"),
            api_key=llm_data.get("api_key"),
            base_url=llm_data.get("base_url"),
            temperature=llm_data.get("temperature", 0.7),
            max_tokens=llm_data.get("max_tokens", 500),
            max_retries=llm_data.get("max_retries", 3),
            retry_delay=llm_data.get("retry_delay", 1.0),
            retry_backoff_factor=llm_data.get("retry_backoff_factor", 2.0),
            max_concurrent=llm_data.get("max_concurrent", 5),
        )

        # Prompt 配置
        prompts_data = data.get("prompts", {})
        prompts_config = PromptsConfig(
            default_style=prompts_data.get("default_style", "default"),
            max_confession_length=prompts_data.get("max_confession_length", 500),
            detailed_mode=prompts_data.get("detailed_mode", False),
            custom_template_path=prompts_data.get("custom_template_path"),
        )

        # 规则引擎配置
        rule_data = data.get("rule_engine", {})
        rule_config = RuleEngineConfig(
            enabled=rule_data.get("enabled", True),
            check_time_inversion=rule_data.get("check_time_inversion", True),
            check_self_contradiction=rule_data.get("check_self_contradiction", True),
            check_logical_exclusion=rule_data.get("check_logical_exclusion", True),
            check_missing_critical_field=rule_data.get("check_missing_critical_field", True),
            contradictory_pairs=rule_data.get("contradictory_pairs", [
                ["好转", "恶化"], ["稳定", "不稳定"], ["治愈", "未愈"],
                ["死亡", "存活"], ["有", "无"], ["阳性", "阴性"], ["正常", "异常"]
            ]),
            exclusion_diagnosis_groups=rule_data.get("exclusion_diagnosis_groups", [
                ["好转", "恶化"], ["治愈", "未愈", "死亡"],
                ["稳定", "不稳定", "危重"], ["入院", "出院"]
            ]),
            critical_fields=rule_data.get("critical_fields", [
                "病历号", "患者ID", "入院时间", "科室"
            ]),
        )

        # 提取器配置
        extractor_data = data.get("extractor", {})
        extractor_config = ExtractorConfig(
            enable_uncertainty_marking=extractor_data.get("enable_uncertainty_marking", True),
            modification_frequency_threshold=extractor_data.get("modification_frequency_threshold", 3),
            time_interval_threshold=extractor_data.get("time_interval_threshold", 3600),
        )

        # 输出配置
        output_data = data.get("output", {})
        output_config = OutputConfig(
            default_format=output_data.get("default_format", "markdown"),
            include_rule_results=output_data.get("include_rule_results", True),
            include_summary=output_data.get("include_summary", True),
            timestamp_format=output_data.get("timestamp_format", "%Y-%m-%d %H:%M:%S"),
        )

        # CLI 配置
        cli_data = data.get("cli", {})
        cli_config = CLIConfig(
            default_show_progress=cli_data.get("default_show_progress", True),
            default_stream=cli_data.get("default_stream", False),
            verbose=cli_data.get("verbose", False),
            dry_run=cli_data.get("dry_run", False),
        )

        return Config(
            llm=llm_config,
            prompts=prompts_config,
            rule_engine=rule_config,
            extractor=extractor_config,
            output=output_config,
            cli=cli_config,
        )

    def load(self, config_path: str | None = None) -> Config:
        """加载配置

        Args:
            config_path: 配置文件路径（可选），若为 None 则加载默认配置

        Returns:
            配置对象
        """
        if config_path:
            config_file = Path(config_path)
            if not config_file.exists():
                raise FileNotFoundError(f"配置文件不存在: {config_path}")
            self._config = self._load_from_yaml(config_file)
        else:
            # 尝试从默认路径加载
            try:
                self._config = self._load_from_yaml(self.DEFAULT_CONFIG_PATH)
            except FileNotFoundError:
                warnings.warn(f"默认配置文件不存在: {self.DEFAULT_CONFIG_PATH}，使用内置默认配置", stacklevel=2)
                self._config = Config()

        return self._config

    @property
    def config(self) -> Config:
        """获取当前配置"""
        if self._config is None:
            self._config = self._load_default_config()
        return self._config

    def get_llm_config(self) -> LLMConfig:
        """获取 LLM 配置（从环境变量覆盖）"""
        cfg = self.config.llm
        # 环境变量覆盖
        api_key = os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
        if api_key:
            cfg.api_key = api_key
        return cfg

    def get_prompts_config(self) -> PromptsConfig:
        """获取 Prompt 配置"""
        return self.config.prompts

    def get_rule_engine_config(self) -> RuleEngineConfig:
        """获取规则引擎配置"""
        return self.config.rule_engine

    def get_extractor_config(self) -> ExtractorConfig:
        """获取提取器配置"""
        return self.config.extractor

    def get_output_config(self) -> OutputConfig:
        """获取输出配置"""
        return self.config.output

    def get_cli_config(self) -> CLIConfig:
        """获取 CLI 配置"""
        return self.config.cli


# 全局配置加载器实例
_config_loader: ConfigLoader | None = None


def get_config_loader() -> ConfigLoader:
    """获取全局配置加载器实例"""
    global _config_loader
    if _config_loader is None:
        _config_loader = ConfigLoader()
    return _config_loader


def load_config(config_path: str | None = None) -> Config:
    """加载配置的便捷函数

    Args:
        config_path: 配置文件路径（可选）

    Returns:
        配置对象
    """
    return get_config_loader().load(config_path)


def get_config() -> Config:
    """获取当前配置"""
    return get_config_loader().config
