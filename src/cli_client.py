"""CLI 客户端 - 命令行入口"""

import argparse
import sys
from pathlib import Path

from .extractor import SemanticNodeExtractor
from .llm_generator import LLMGenerator
from .loader import EMRModificationHistoryLoader
from .models import ConfessionReport
from .reporter import ConfessionReporter
from .rule_engine import RuleEngine


class EMRConfessionCLI:
    """病历自述质控 CLI 客户端"""

    def __init__(self):
        """初始化 CLI"""
        self.loader = EMRModificationHistoryLoader()
        self.extractor = SemanticNodeExtractor()
        self.llm_generator = LLMGenerator()
        self.cli_output_format = "markdown"

    def analyze(
        self,
        input_path: str,
        output_path: str | None = None,
        format: str = "markdown",
        style: str = "default",
    ) -> ConfessionReport:
        """
        分析单条病历修改历史

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径
            format: 输出格式 (markdown/json)
            style: 自述风格

        Returns:
            自述报告
        """
        record = self.loader.load_from_jsonl(input_path)

        rule_engine = RuleEngine()
        rule_violations = rule_engine.run_all_checks(record)

        nodes = self.extractor.extract_all_nodes(record)

        confession_points = []
        if nodes:
            import asyncio
            confession_points = asyncio.run(
                self.llm_generator.batch_generate_confession(nodes, style=style)
            )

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

        reporter = ConfessionReporter(record.record_id)
        if format == "json":
            output_content = reporter.generate_json_report(report)
        else:
            output_content = reporter.generate_markdown_report(report)

        if output_path:
            Path(output_path).write_text(output_content, encoding="utf-8")
            print(f"报告已保存至：{output_path}")
        else:
            print(output_content)

        return report


def main():
    """主入口函数"""
    parser = argparse.ArgumentParser(
        description="EMR Self-Confession QA Reporter - 病历自述式质控报告生成器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--input",
        "-i",
        required=True,
        help="输入文件路径（JSONL 格式的病历修改历史）",
    )

    parser.add_argument(
        "--output",
        "-o",
        help="输出文件路径（默认输出到终端）",
    )

    parser.add_argument(
        "--format",
        "-f",
        choices=["markdown", "json"],
        default="markdown",
        help="输出格式（默认：markdown）",
    )

    parser.add_argument(
        "--style",
        "-s",
        default="default",
        help="自述风格（默认：default）",
    )

    parser.add_argument(
        "--provider",
        choices=["openai", "anthropic"],
        default="openai",
        help="LLM 提供商",
    )

    parser.add_argument(
        "--model",
        default="gpt-4o-mini",
        help="LLM 模型",
    )

    args = parser.parse_args()

    cli = EMRConfessionCLI()
    cli.llm_generator = LLMGenerator(provider=args.provider, model=args.model)

    try:
        cli.analyze(
            input_path=args.input,
            output_path=args.output,
            format=args.format,
            style=args.style,
        )
    except FileNotFoundError:
        print(f"错误：找不到输入文件 '{args.input}'", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"错误：{e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
