# app/logger.py (修复结构化日志patch)
"""
日志配置模块
使用loguru进行日志管理
"""

import sys
from pathlib import Path

from loguru import logger


def setup_logger(debug=False, log_file=None):
    """配置日志系统"""
    # 移除默认处理器
    logger.remove()

    # 确定日志级别
    console_level = "DEBUG" if debug else "INFO"
    
    # 控制台输出
    logger.add(
        sys.stderr,
        level=console_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:"
        "<cyan>{line}</cyan> - <level>{message}</level>",
        colorize=True,
    )

    # 如果指定了自定义日志文件，使用它
    if log_file:
        logger.add(
            log_file,
            rotation="10 MB",
            retention="30 days",
            level=console_level,
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | "
            "{name}:{function}:{line} - {message}",
        )
    else:
        # 默认文件输出
        log_path = Path("logs")
        log_path.mkdir(exist_ok=True)

        logger.add(
            "logs/app.log",
            rotation="10 MB",
            retention="30 days",
            level="INFO",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | "
            "{name}:{function}:{line} - {message}",
        )

        # 错误日志单独文件
        logger.add(
            "logs/error.log",
            rotation="10 MB",
            retention="30 days",
            level="ERROR",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | "
            "{name}:{function}:{line} - {message}",
        )

        # 调试日志（仅在开发环境）
        logger.add(
            "logs/debug.log",
            rotation="10 MB",
            retention="7 days",
            level="DEBUG",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | "
            "{name}:{function}:{line} - {message}",
        )

    # 为了测试，我们需要创建一个包装器对象
    class LoggerWrapper:
        def __init__(self, logger_instance, level):
            self._logger = logger_instance
            self.level = level
            
        def __getattr__(self, name):
            return getattr(self._logger, name)
    
    return LoggerWrapper(logger, console_level)


# 初始化日志
setup_logger()
