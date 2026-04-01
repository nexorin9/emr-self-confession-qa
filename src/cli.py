"""Python CLI 主入口 - 病历自述式质控报告生成器

支持命令行参数解析、进度显示、数据加载流程编排。
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

# 添加项目根目录到 path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv

from src.config import load_config
from src.extractor import SemanticNodeExtractor
from src.llm_generator import LLMGenerator
from src.loader import EMRModificationHistoryLoader
from src.logger import debug, error, info, setup_logging
from src.models import ConfessionPoint, ConfessionReport
from src.reporter import ConfessionReporter
from src.rule_engine import RuleEngine

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.progress import (
        BarColumn,
        Progress,
        SpinnerColumn,
        TaskProgressColumn,
        TextColumn,
    )
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

load_dotenv()

console = Console() if RICH_AVAILABLE else None


def print_info(msg: str) -> None:
    """打印信息消息"""
    if RICH_AVAILABLE and console:
        console.print(f"[blue bold][INFO][/blue bold] {msg}")
    else:
        print(f"[INFO] {msg}", file=sys.stderr)


def print_success(msg: str) -> None:
    """打印成功消息"""
    if RICH_AVAILABLE and console:
        console.print(f"[green bold][SUCCESS][/green bold] {msg}")
    else:
        print(f"[SUCCESS] {msg}")


def print_error(msg: str) -> None:
    """打印错误消息"""
    if RICH_AVAILABLE and console:
        console.print(f"[red bold][ERROR][/red bold] {msg}")
    else:
        print(f"[ERROR] {msg}", file=sys.stderr)


def print_warning(msg: str) -> None:
    """打印警告消息"""
    if RICH_AVAILABLE and console:
        console.print(f"[yellow bold][WARNING][/yellow bold] {msg}")
    else:
        print(f"[WARNING] {msg}", file=sys.stderr)


class EMRConfessionCLI:
    """病历自述质控 CLI 客户端"""

    def __init__(
        self,
        provider: str = "openai",
        model: str = "gpt-4o-mini",
        max_concurrent: int = 5,
        config_path: str | None = None,
    ):
        """初始化 CLI

        Args:
            provider: LLM 提供商 (openai/anthropic)
            model: LLM 模型名称
            max_concurrent: 最大并发数
            config_path: 配置文件路径（可选）
        """
        self.config = load_config(config_path)
        self.loader = EMRModificationHistoryLoader()
        self.extractor = SemanticNodeExtractor()
        self.llm_generator = LLMGenerator(
            provider=provider,
            model=model,
        )
        self.max_concurrent = max_concurrent
        self.console_output_format = "markdown"

    def analyze(
        self,
        input_path: str,
        output_path: str | None = None,
        format: str = "markdown",
        style: str = "default",
        show_progress: bool = True,
        stream: bool = False,
        export_format: str | None = None,
    ) -> ConfessionReport:
        """分析单条病历修改历史

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径
            format: 输出格式 (markdown/json)
            style: 自述风格
            show_progress: 是否显示进度条
            export_format: 导出格式 (html/pdf)

        Returns:
            自述报告
        """
        if show_progress and RICH_AVAILABLE and console:
            return self._analyze_with_progress(
                input_path, output_path, format, style, stream, export_format
            )
        else:
            return self._analyze_simple(
                input_path, output_path, format, style, stream, export_format
            )

    def _analyze_simple(
        self,
        input_path: str,
        output_path: str | None,
        format: str,
        style: str,
        stream: bool = False,
        export_format: str | None = None,
    ) -> ConfessionReport:
        """简单模式分析（无进度条）"""
        print_info(f"加载病历数据: {input_path}")
        records = self.loader.load_from_jsonl(input_path)

        if not records:
            print_warning("未找到病历记录")
            return ConfessionReport(record_id="N/A")

        record = records[0]
        print_info(f"已加载病历: {record.record_id}")

        # 规则引擎检查
        print_info("运行规则引擎检查...")
        rule_engine = RuleEngine()
        rule_violations = rule_engine.run_all_checks(record)
        print_success(f"规则引擎检测到 {len(rule_violations)} 个问题")

        # 提取语义节点
        print_info("提取语义节点...")
        nodes = self.extractor.extract(record)
        print_success(f"提取到 {len(nodes)} 个语义节点")

        # LLM 生成自述
        confession_points: list[ConfessionPoint] = []
        if nodes:
            print_info("生成自述报告（LLM）...")
            import asyncio
            if stream:
                confession_points = asyncio.run(
                    self._generate_with_stream(nodes, style)
                )
            else:
                confession_points = asyncio.run(
                    self.llm_generator.batch_generate_confession(nodes, style=style)
                )
            print_success(f"生成 {len(confession_points)} 个自述点")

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

        # 生成报告
        reporter = ConfessionReporter(record.record_id)

        # 处理导出格式
        if export_format:
            self._export_report(reporter, report, output_path, export_format)
        else:
            if format == "json":
                output_content = reporter.generate_json_report(report)
            else:
                output_content = reporter.generate_markdown_report(report)

            if output_path:
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_text(output_content, encoding="utf-8")
                print_success(f"报告已保存至: {output_path}")
            else:
                print()
                print(output_content)

        return report

    def _analyze_with_progress(
        self,
        input_path: str,
        output_path: str | None,
        format: str,
        style: str,
        stream: bool = False,
        export_format: str | None = None,
    ) -> ConfessionReport:
        """带进度条的分析"""
        assert console is not None

        records = None
        record = None
        rule_violations: list[str] = []
        nodes: list = []
        confession_points: list[ConfessionPoint] = []

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            # 任务1: 加载数据
            task_load = progress.add_task("[cyan]加载病历数据...", total=100)
            try:
                records = self.loader.load_from_jsonl(input_path)
                progress.update(task_load, advance=100)
            except FileNotFoundError:
                print_error(f"文件不存在: {input_path}")
                raise
            except Exception as e:
                print_error(f"加载数据失败: {e}")
                raise

            if not records:
                print_warning("未找到病历记录")
                return ConfessionReport(record_id="N/A")

            record = records[0]
            progress.update(task_load, description=f"[green]已加载: {record.record_id}")

            # 任务2: 规则引擎
            task_rule = progress.add_task("[cyan]运行规则引擎检查...", total=100)
            rule_engine = RuleEngine()
            rule_violations = rule_engine.run_all_checks(record)
            progress.update(task_rule, advance=100)

            # 任务3: 提取节点
            task_extract = progress.add_task("[cyan]提取语义节点...", total=100)
            nodes = self.extractor.extract(record)
            progress.update(task_extract, advance=100)

            # 任务4: LLM 生成
            if nodes:
                task_llm = progress.add_task("[cyan]生成自述报告...", total=100)
                import asyncio
                if stream:
                    confession_points = asyncio.run(
                        self._generate_with_stream(nodes, style)
                    )
                else:
                    confession_points = asyncio.run(
                        self.llm_generator.batch_generate_confession(nodes, style=style)
                    )
                progress.update(task_llm, advance=100)
            else:
                progress.add_task("[yellow]无语义节点，跳过 LLM 生成", total=100)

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

        # 生成报告
        reporter = ConfessionReporter(record.record_id)

        # 处理导出格式
        if export_format:
            self._export_report(reporter, report, output_path, export_format)
        else:
            if format == "json":
                output_content = reporter.generate_json_report(report)
            else:
                output_content = reporter.generate_markdown_report(report)

            if output_path:
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_text(output_content, encoding="utf-8")
                print_success(f"报告已保存至: {output_path}")
            else:
                console.print()
                console.print(Panel(
                    f"[bold]分析完成:[/bold] {record.record_id}\n"
                    f"困惑点: {len(confusion_points)} | "
                    f"矛盾点: {len(contradiction_points)} | "
                    f"不确定点: {len(uncertainty_points)} | "
                    f"规则违规: {len(rule_violations)}",
                    title="[green]摘要[/green]",
                    border_style="green"
                ))
                console.print()
                console.print(output_content)

        return report

    async def _generate_with_stream(
        self,
        nodes: list,
        style: str = "default",
    ) -> list[ConfessionPoint]:
        """使用流式输出生成自述报告

        Args:
            nodes: 语义节点列表
            style: 自述风格

        Returns:
            自述点列表
        """
        confession_points: list[ConfessionPoint] = []

        for i, node in enumerate(nodes):
            print_info(f"正在生成自述 [{i+1}/{len(nodes)}]...")
            # 启用流式输出
            full_content = ""

            try:
                async for chunk in self.llm_generator.stream_generate(node, style):
                    # 实时输出流式内容
                    if hasattr(sys.stdout, 'buffer'):
                        sys.stdout.buffer.write(chunk.encode('utf-8') if isinstance(chunk, str) else chunk)
                    else:
                        sys.stdout.write(chunk if isinstance(chunk, str) else chunk.decode('utf-8'))
                    sys.stdout.flush()
                    full_content += chunk if isinstance(chunk, str) else chunk.decode('utf-8') if isinstance(chunk, bytes) else str(chunk)
                print()  # 换行

                # 构建 ConfessionPoint
                point_type = self.llm_generator._classify_point_type(node)
                confession_points.append(ConfessionPoint(
                    point_type=point_type,
                    point_content=full_content,
                    related_node=node,
                    confidence=0.8 if self.llm_generator.api_key else 0.3,
                ))
            except Exception as e:
                print_warning(f"生成自述时出错: {e}")
                # 出错时使用占位内容
                confession_points.append(ConfessionPoint(
                    point_type="困惑",
                    point_content=f"【生成失败】{str(e)}",
                    related_node=node,
                    confidence=0.0,
                ))

        return confession_points

    def _export_report(
        self,
        reporter: ConfessionReporter,
        report: ConfessionReport,
        output_path: str | None,
        export_format: str,
    ) -> None:
        """导出报告为指定格式

        Args:
            reporter: 报告生成器实例
            report: 自述报告
            output_path: 输出文件路径（不含扩展名）
            export_format: 导出格式 (html/pdf)
        """
        if not output_path:
            # 如果没有指定输出路径，生成默认文件名
            output_path = f"output/{report.record_id}_report.{export_format}"

        # 确保输出路径有正确的扩展名
        output_path = str(output_path)
        if not output_path.endswith(f".{export_format}"):
            output_path = f"{output_path}.{export_format}"

        try:
            if export_format == "html":
                reporter.export_html(report, output_path)
                print_success(f"HTML 报告已导出至: {output_path}")
            elif export_format == "pdf":
                reporter.export_pdf(report, output_path)
                print_success(f"PDF 报告已导出至: {output_path}")
        except ImportError as e:
            print_error(f"导出失败: {e}")
            print_info("提示: 请确保已安装所需依赖库")

    def analyze_batch(
        self,
        input_dir: str,
        output_dir: str,
        format: str = "markdown",
        style: str = "default",
    ) -> list[ConfessionReport]:
        """批量分析目录下所有病历

        Args:
            input_dir: 输入目录路径
            output_dir: 输出目录路径
            format: 输出格式
            style: 自述风格

        Returns:
            报告列表
        """
        import asyncio

        print_info(f"批量分析目录: {input_dir}")

        records = self.loader.load_from_directory(input_dir)
        print_info(f"共找到 {len(records)} 条病历记录")

        # 使用异步并发处理
        reports = asyncio.run(
            self._analyze_batch_concurrent(
                records, output_dir, format, style
            )
        )

        print_success(f"批量处理完成，共生成 {len(reports)} 份报告")
        return reports

    async def _analyze_batch_concurrent(
        self,
        records: list,
        output_dir: str,
        format: str,
        style: str,
    ) -> list[ConfessionReport]:
        """并发批量分析

        Args:
            records: 病历记录列表
            output_dir: 输出目录路径
            format: 输出格式
            style: 自述风格

        Returns:
            报告列表
        """
        semaphore = asyncio.Semaphore(self.max_concurrent)

        async def process_record_with_semaphore(
            record, idx: int, total: int
        ) -> tuple[ConfessionReport | None, str | None]:
            async with semaphore:
                print_info(f"处理 [{idx}/{total}]: {record.record_id}")
                try:
                    output_path = os.path.join(
                        output_dir,
                        f"{record.record_id}_{style}.{'md' if format == 'markdown' else 'json'}"
                    )
                    report = await self._analyze_record_async(
                        record, output_path, format, style
                    )
                    return (report, None)
                except Exception as e:
                    print_error(f"处理 {record.record_id} 失败: {e}")
                    return (None, str(e))

        # 创建所有任务
        tasks = [
            process_record_with_semaphore(record, i, len(records))
            for i, record in enumerate(records, 1)
        ]

        # 并发执行
        results = await asyncio.gather(*tasks, return_exceptions=True)

        reports = []
        for result in results:
            if isinstance(result, tuple) and result[0] is not None:
                reports.append(result[0])
            elif isinstance(result, Exception):
                print_error(f"并发任务异常: {result}")

        return reports

    async def _analyze_record_async(
        self,
        record,
        output_path: str,
        format: str,
        style: str,
    ) -> ConfessionReport:
        """异步分析单条病历

        Args:
            record: 病历记录
            output_path: 输出文件路径
            format: 输出格式
            style: 自述风格

        Returns:
            自述报告
        """
        # 规则引擎检查
        rule_engine = RuleEngine()
        rule_violations = rule_engine.run_all_checks(record)

        # 提取语义节点
        nodes = self.extractor.extract(record)

        # LLM 生成自述（使用并发方法）
        confession_points: list[ConfessionPoint] = []
        if nodes:
            confession_points = await self.llm_generator.concurrent_generate(
                nodes, style=style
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

        # 生成报告
        reporter = ConfessionReporter(record.record_id)
        if format == "json":
            output_content = reporter.generate_json_report(report)
        else:
            output_content = reporter.generate_markdown_report(report)

        # 写入文件
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(output_content, encoding="utf-8")

        return report


def create_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        description="EMR Self-Confession QA Reporter - 病历自述式质控报告生成器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 分析单个病历文件
  emr-confession -i data/sample_emr_history.jsonl -o output/report.md

  # 生成 JSON 格式报告
  emr-confession -i data/sample_emr_history.jsonl -f json -o output/report.json

  # 指定 LLM 提供商和模型
  emr-confession -i data/sample.jsonl --provider anthropic --model claude-sonnet

  # 批量分析目录
  emr-confession --batch -i data/ -o reports/
        """
    )

    # 输入输出参数
    parser.add_argument(
        "-i", "--input",
        required=False,
        help="输入文件路径（JSONL 格式的病历修改历史）",
    )

    parser.add_argument(
        "-o", "--output",
        help="输出文件路径（默认输出到终端）",
    )

    parser.add_argument(
        "-f", "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="输出格式（默认：markdown）",
    )

    parser.add_argument(
        "-s", "--style",
        default="default",
        help="自述风格（默认：default）",
    )

    # 批量处理
    parser.add_argument(
        "--batch",
        action="store_true",
        help="批量处理模式（输入为目录）",
    )

    parser.add_argument(
        "-I", "--input-dir",
        help="批量处理时的输入目录",
    )

    parser.add_argument(
        "-O", "--output-dir",
        help="批量处理时的输出目录",
    )

    # LLM 配置
    parser.add_argument(
        "--provider",
        choices=["openai", "anthropic"],
        default="openai",
        help="LLM 提供商（默认：openai）",
    )

    parser.add_argument(
        "--model",
        default="gpt-4o-mini",
        help="LLM 模型（默认：gpt-4o-mini）",
    )

    parser.add_argument(
        "--max-concurrent",
        type=int,
        default=5,
        help="批量处理时的最大并发数（默认：5）",
    )

    # 其他选项
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="禁用进度条显示",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅加载数据，不调用 LLM（用于测试）",
    )

    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="显示详细调试信息",
    )

    parser.add_argument(
        "--stream",
        action="store_true",
        help="启用流式输出，实时显示 LLM 生成进度",
    )

    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 0.1.0",
    )

    # 配置
    parser.add_argument(
        "--config", "-c",
        help="配置文件路径（YAML 格式），默认使用 config/default.yaml",
    )

    # 导出格式
    parser.add_argument(
        "--export",
        choices=["html", "pdf"],
        help="导出为 HTML 或 PDF 格式（需安装对应依赖）",
    )

    return parser


def main() -> int:
    """主入口函数"""
    parser = create_parser()
    args = parser.parse_args()

    # 初始化日志系统
    setup_logging(verbose=args.verbose)

    # 验证参数
    if args.batch:
        if not args.input_dir or not args.output_dir:
            parser.error("批量处理模式需要指定 --input-dir 和 --output-dir")
    else:
        if not args.input:
            parser.error("需要指定输入文件路径 (-i/--input)")

    # 记录启动信息
    if args.verbose:
        debug("EMR Self-Confession QA Reporter 启动", module="main")
        debug("Verbose 模式已启用", module="main")

    try:
        cli = EMRConfessionCLI(
            provider=args.provider,
            model=args.model,
            max_concurrent=args.max_concurrent,
            config_path=args.config,
        )

        if args.batch:
            cli.analyze_batch(
                input_dir=args.input_dir,
                output_dir=args.output_dir,
                format=args.format,
                style=args.style,
            )
        else:
            if args.dry_run:
                print_info("Dry-run 模式: 仅加载数据，不调用 LLM")
                loader = EMRModificationHistoryLoader()
                records = loader.load_from_jsonl(args.input)
                print_success(f"成功加载 {len(records)} 条病历记录")
                for record in records:
                    print(f"  - {record.record_id} ({record.department})")
            else:
                cli.analyze(
                    input_path=args.input,
                    output_path=args.output,
                    format=args.format,
                    style=args.style,
                    show_progress=not args.no_progress,
                    stream=args.stream,
                    export_format=args.export,
                )

        return 0

    except FileNotFoundError as e:
        print_error(f"文件不存在: {e}")
        error(f"文件不存在: {e}", module="main")
        return 1
    except KeyboardInterrupt:
        print_warning("\n操作已取消")
        info("用户取消操作", module="main")
        return 130
    except Exception as e:
        if args.verbose:
            import traceback
            traceback.print_exc()
            error(f"详细错误信息: {traceback.format_exc()}", module="main")
        print_error(f"发生错误: {e}")
        error(f"发生错误: {e}", module="main")
        return 1


if __name__ == "__main__":
    sys.exit(main())
