"""结构化日志系统 - 病历自述式质控报告生成器

支持多级别日志输出，输出到文件（logs/emr_confession.log）和终端。
日志格式：[时间戳] [级别] [模块] 消息
"""

import logging
import sys
from datetime import datetime
from pathlib import Path

# 日志格式模板
LOG_FORMAT = "[{timestamp}] [{level}] [{module}] {message}"

# 日志级别名称映射
LEVEL_NAMES = {
    logging.DEBUG: "DEBUG",
    logging.INFO: "INFO",
    logging.WARNING: "WARNING",
    logging.ERROR: "ERROR",
    logging.CRITICAL: "CRITICAL",
}

# 全局日志器实例
_logger: logging.Logger | None = None
_verbose: bool = False


class TimestampFormatter(logging.Formatter):
    """自定义格式化器，带时间戳格式"""

    def __init__(self, fmt: str = "%Y-%m-%d %H:%M:%S"):
        super().__init__()
        self.fmt = fmt

    def format(self, record: logging.LogRecord) -> str:
        # 格式化时间戳
        timestamp = datetime.fromtimestamp(record.created).strftime(self.fmt)
        # 级别名称
        level_name = LEVEL_NAMES.get(record.levelno, "UNKNOWN")
        # 模块名称
        module = record.module
        return LOG_FORMAT.format(
            timestamp=timestamp,
            level=level_name.ljust(8),
            module=module.ljust(20),
            message=record.getMessage(),
        )


def get_logger(name: str = "emr_confession") -> logging.Logger:
    """获取日志器实例

    Args:
        name: 日志器名称

    Returns:
        logging.Logger 实例
    """
    global _logger

    if _logger is not None:
        return _logger

    _logger = logging.getLogger(name)

    # 设置基础级别
    level = logging.DEBUG if _verbose else logging.INFO
    _logger.setLevel(level)

    # 避免重复添加 handler
    if not _logger.handlers:
        # 添加终端处理器
        _add_console_handler(_logger)

        # 添加文件处理器
        _add_file_handler(_logger)

    return _logger


def _add_console_handler(logger: logging.Logger) -> None:
    """添加终端处理器

    Args:
        logger: 日志器实例
    """
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if _verbose else logging.INFO)
    console_handler.setFormatter(TimestampFormatter())
    logger.addHandler(console_handler)


def _add_file_handler(logger: logging.Logger) -> None:
    """添加文件处理器

    Args:
        logger: 日志器实例
    """
    # 创建 logs 目录
    project_root = Path(__file__).parent.parent
    log_dir = project_root / "logs"
    log_dir.mkdir(exist_ok=True)

    log_file = log_dir / "emr_confession.log"

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)  # 文件记录所有级别
    file_handler.setFormatter(TimestampFormatter())
    logger.addHandler(file_handler)


def set_verbose(verbose: bool) -> None:
    """设置 verbose 模式

    Args:
        verbose: 是否启用 verbose 模式
    """
    global _verbose
    _verbose = verbose

    if _logger is not None:
        level = logging.DEBUG if verbose else logging.INFO
        _logger.setLevel(level)
        for handler in _logger.handlers:
            handler.setLevel(level)


def is_verbose() -> bool:
    """检查是否为 verbose 模式

    Returns:
        verbose 模式状态
    """
    return _verbose


def debug(message: str, module: str = "main") -> None:
    """记录 DEBUG 级别日志

    Args:
        message: 日志消息
        module: 模块名称
    """
    logger = get_logger()
    logger.debug(message)


def info(message: str, module: str = "main") -> None:
    """记录 INFO 级别日志

    Args:
        message: 日志消息
        module: 模块名称
    """
    logger = get_logger()
    logger.info(message)


def warning(message: str, module: str = "main") -> None:
    """记录 WARNING 级别日志

    Args:
        message: 日志消息
        module: 模块名称
    """
    logger = get_logger()
    logger.warning(message)


def error(message: str, module: str = "main") -> None:
    """记录 ERROR 级别日志

    Args:
        message: 日志消息
        module: 模块名称
    """
    logger = get_logger()
    logger.error(message)


def critical(message: str, module: str = "main") -> None:
    """记录 CRITICAL 级别日志

    Args:
        message: 日志消息
        module: 模块名称
    """
    logger = get_logger()
    logger.critical(message)


def log_exception(message: str, exc: Exception, module: str = "main") -> None:
    """记录异常日志

    Args:
        message: 日志消息
        exc: 异常对象
        module: 模块名称
    """
    logger = get_logger()
    logger.exception(f"{message}: {exc}")


def setup_logging(verbose: bool = False) -> None:
    """初始化日志系统

    Args:
        verbose: 是否启用 verbose 模式
    """
    set_verbose(verbose)
    get_logger()
