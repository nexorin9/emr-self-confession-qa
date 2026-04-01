"""报告生成器 - 整合 LLM 输出和规则引擎结果"""

import json
from datetime import datetime
from pathlib import Path

from .models import ConfessionReport

WEASYPRINT_AVAILABLE = True
MARKDOWN_AVAILABLE = True

try:
    import markdown
except ImportError:
    MARKDOWN_AVAILABLE = False

try:
    from weasyprint import HTML
except ImportError:
    WEASYPRINT_AVAILABLE = False


class ConfessionReporter:
    """自述报告生成器"""

    def __init__(self, record_id: str):
        """
        初始化报告生成器

        Args:
            record_id: 病历号
        """
        self.record_id = record_id
        self.report_time = datetime.now()

    def generate_markdown_report(
        self,
        report: ConfessionReport,
        include_rule_violations: bool = True,
    ) -> str:
        """
        生成 Markdown 格式的自述报告

        Args:
            report: 自述报告
            include_rule_violations: 是否包含规则引擎检测结果

        Returns:
            Markdown 格式报告
        """
        lines = []

        lines.append(f"# 病历号：{self.record_id}")
        lines.append("")
        lines.append(f"_报告生成时间：{self.report_time.strftime('%Y-%m-%d %H:%M:%S')}_")
        lines.append("")

        if report.confusion_points:
            lines.append("## 我的困惑")
            lines.append("")
            for i, point in enumerate(report.confusion_points, 1):
                lines.append(f"**困惑点 {i}**（置信度：{point.confidence:.0%}）")
                if point.related_node:
                    lines.append(f"_关联节点：{point.related_node.node_content}_")
                lines.append(f"> {point.point_content}")
                lines.append("")

        if report.contradiction_points:
            lines.append("## 我的矛盾")
            lines.append("")
            for i, point in enumerate(report.contradiction_points, 1):
                lines.append(f"**矛盾点 {i}**（置信度：{point.confidence:.0%}）")
                if point.related_node:
                    lines.append(f"_关联节点：{point.related_node.node_content}_")
                lines.append(f"> {point.point_content}")
                lines.append("")

        if report.uncertainty_points:
            lines.append("## 我的不确定点")
            lines.append("")
            for i, point in enumerate(report.uncertainty_points, 1):
                lines.append(f"**不确定点 {i}**（置信度：{point.confidence:.0%}）")
                if point.related_node:
                    lines.append(f"_关联节点：{point.related_node.node_content}_")
                lines.append(f"> {point.point_content}")
                lines.append("")

        if include_rule_violations and report.rule_violations:
            lines.append("## 规则引擎检测结果")
            lines.append("")
            lines.append("以下问题由规则引擎自动检测：")
            lines.append("")
            for violation in report.rule_violations:
                lines.append(f"- {violation}")
            lines.append("")

        if report.overall_summary:
            lines.append("## 总体摘要")
            lines.append("")
            lines.append(report.overall_summary)
            lines.append("")

        return "\n".join(lines)

    def generate_json_report(self, report: ConfessionReport) -> str:
        """
        生成 JSON 格式的报告

        Args:
            report: 自述报告

        Returns:
            JSON 格式报告
        """
        report_dict = {
            "record_id": self.record_id,
            "report_time": self.report_time.isoformat(),
            "confusion_points": [
                {
                    "type": p.point_type,
                    "content": p.point_content,
                    "confidence": p.confidence,
                    "related_node": (
                        p.related_node.node_content if p.related_node else None
                    ),
                }
                for p in report.confusion_points
            ],
            "contradiction_points": [
                {
                    "type": p.point_type,
                    "content": p.point_content,
                    "confidence": p.confidence,
                    "related_node": (
                        p.related_node.node_content if p.related_node else None
                    ),
                }
                for p in report.contradiction_points
            ],
            "uncertainty_points": [
                {
                    "type": p.point_type,
                    "content": p.point_content,
                    "confidence": p.confidence,
                    "related_node": (
                        p.related_node.node_content if p.related_node else None
                    ),
                }
                for p in report.uncertainty_points
            ],
            "rule_violations": report.rule_violations,
            "overall_summary": report.overall_summary,
        }

        return json.dumps(report_dict, ensure_ascii=False, indent=2)

    def generate_summary(self, report: ConfessionReport) -> str:
        """
        生成中文摘要

        Args:
            report: 自述报告

        Returns:
            摘要文本
        """
        total_issues = report.total_points()
        rule_count = len(report.rule_violations)

        summary_parts = []

        if total_issues > 0:
            summary_parts.append(f"共发现 {total_issues} 个自述点")
        else:
            summary_parts.append("未发现明显问题")

        if report.confusion_points:
            summary_parts.append(f"困惑点 {len(report.confusion_points)} 个")
        if report.contradiction_points:
            summary_parts.append(f"矛盾点 {len(report.contradiction_points)} 个")
        if report.uncertainty_points:
            summary_parts.append(f"不确定点 {len(report.uncertainty_points)} 个")
        if rule_count > 0:
            summary_parts.append(f"规则引擎检测到 {rule_count} 个硬性问题")

        return "；".join(summary_parts) + "。"

    def export_html(
        self,
        report: ConfessionReport,
        output_path: str,
        include_rule_violations: bool = True,
    ) -> None:
        """
        导出 HTML 格式的报告

        Args:
            report: 自述报告
            output_path: 输出文件路径
            include_rule_violations: 是否包含规则引擎检测结果

        Raises:
            ImportError: 如果 markdown 库未安装
        """
        if not MARKDOWN_AVAILABLE:
            raise ImportError(
                "导出 HTML 需要安装 markdown 库，请运行: pip install markdown"
            )

        # 生成 Markdown 内容
        md_content = self.generate_markdown_report(
            report, include_rule_violations=include_rule_violations
        )

        # Markdown 转 HTML
        html_body = markdown.markdown(
            md_content,
            extensions=["tables", "fenced_code", "nl2br"],
        )

        # 构建完整 HTML 文档
        html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>病历质控报告 - {self.record_id}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            line-height: 1.6;
            max-width: 900px;
            margin: 0 auto;
            padding: 20px;
            color: #333;
        }}
        h1 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
        h2 {{ color: #34495e; margin-top: 30px; }}
        h3 {{ color: #7f8c8d; }}
        blockquote {{
            background: #f8f9fa;
            border-left: 4px solid #3498db;
            margin: 15px 0;
            padding: 10px 15px;
            color: #555;
        }}
        .metadata {{
            color: #7f8c8d;
            font-size: 0.9em;
        }}
        .confidence {{
            color: #e74c3c;
            font-weight: bold;
        }}
        ul {{ list-style-type: none; padding-left: 0; }}
        li {{ margin: 10px 0; }}
        .summary {{
            background: #e8f4fd;
            border-radius: 8px;
            padding: 15px;
            margin-top: 20px;
        }}
    </style>
</head>
<body>
{html_body}
</body>
</html>"""

        # 写入文件
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(html_content, encoding="utf-8")

    def export_pdf(
        self,
        report: ConfessionReport,
        output_path: str,
        include_rule_violations: bool = True,
    ) -> None:
        """
        导出 PDF 格式的报告

        Args:
            report: 自述报告
            output_path: 输出文件路径
            include_rule_violations: 是否包含规则引擎检测结果

        Raises:
            ImportError: 如果 weasyprint 或 markdown 库未安装
        """
        if not WEASYPRINT_AVAILABLE:
            raise ImportError(
                "导出 PDF 需要安装 weasyprint 库，请运行: pip install weasyprint"
            )
        if not MARKDOWN_AVAILABLE:
            raise ImportError(
                "导出 PDF 需要安装 markdown 库，请运行: pip install markdown"
            )

        # 生成 Markdown 内容
        md_content = self.generate_markdown_report(
            report, include_rule_violations=include_rule_violations
        )

        # Markdown 转 HTML
        html_body = markdown.markdown(
            md_content,
            extensions=["tables", "fenced_code", "nl2br"],
        )

        # 构建完整 HTML 文档（针对 PDF 打印优化）
        html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>病历质控报告 - {self.record_id}</title>
    <style>
        @page {{
            size: A4;
            margin: 2cm;
            @top-center {{
                content: "病历质控报告 - {self.record_id}";
                font-size: 10px;
                color: #999;
            }}
            @bottom-center {{
                content: "第 " counter(page) " 页";
                font-size: 10px;
                color: #999;
            }}
        }}
        body {{
            font-family: "Microsoft YaHei", "SimHei", "Arial", sans-serif;
            line-height: 1.8;
            font-size: 12px;
            color: #333;
        }}
        h1 {{
            color: #2c3e50;
            border-bottom: 2px solid #3498db;
            padding-bottom: 10px;
            font-size: 20px;
            page-break-after: avoid;
        }}
        h2 {{
            color: #34495e;
            margin-top: 25px;
            font-size: 16px;
            page-break-after: avoid;
        }}
        h3 {{
            color: #7f8c8d;
            font-size: 14px;
        }}
        blockquote {{
            background: #f8f9fa;
            border-left: 4px solid #3498db;
            margin: 15px 0;
            padding: 10px 15px;
            color: #555;
        }}
        .metadata {{
            color: #7f8c8d;
            font-size: 10px;
        }}
        strong {{ color: #e74c3c; }}
        ul {{ list-style-type: none; padding-left: 0; }}
        li {{ margin: 8px 0; }}
    </style>
</head>
<body>
{html_body}
</body>
</html>"""

        # 使用 WeasyPrint 生成 PDF
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        HTML(string=html_content).write_pdf(output_path)
