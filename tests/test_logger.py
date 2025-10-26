# tests/test_logger.py
"""
日志系统测试模块
"""
import tempfile
from pathlib import Path

from app.logger import setup_logger


class TestLogger:
    """日志系统测试"""

    def test_setup_logger_default(self):
        """测试默认日志设置"""
        logger = setup_logger()
        assert logger is not None
        assert logger.level == "INFO"

    def test_setup_logger_debug(self):
        """测试调试模式日志设置"""
        logger = setup_logger(debug=True)
        assert logger is not None
        assert logger.level == "DEBUG"

    def test_setup_logger_with_file(self):
        """测试文件日志设置"""
        with tempfile.TemporaryDirectory() as temp_dir:
            log_file = Path(temp_dir) / "test.log"
            logger = setup_logger(log_file=str(log_file))
            assert logger is not None

            # 写入一条日志
            logger.info("Test log message")

            # 检查文件是否存在
            assert log_file.exists()

    def test_logger_formatting(self):
        """测试日志格式"""
        logger = setup_logger()
        assert logger is not None

        # 测试不同级别的日志
        logger.debug("Debug message")
        logger.info("Info message")
        logger.warning("Warning message")
        logger.error("Error message")
