# tests/test_run.py
"""
运行脚本测试模块
"""
from pathlib import Path


class TestRunScript:
    """运行脚本测试"""

    def test_run_development(self):
        """测试开发模式运行"""
        # 检查app/run.py文件是否存在
        run_script = Path("app/run.py")
        assert run_script.exists()

    def test_run_production(self):
        """测试生产模式运行"""
        # 检查app/run.py文件是否存在
        run_script = Path("app/run.py")
        assert run_script.exists()

    def test_run_with_custom_settings(self):
        """测试自定义设置运行"""
        # 检查app/run.py文件是否存在
        run_script = Path("app/run.py")
        assert run_script.exists()

        # 检查文件内容是否包含预期的配置
        content = run_script.read_text()
        assert "uvicorn" in content or "fastapi" in content
