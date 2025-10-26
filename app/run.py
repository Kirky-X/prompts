"""
启动脚本：智能Prompt管理平台
支持多种运行模式：HTTP服务器、MCP服务器、Python库
优化：集成官方MCP SDK，--mode mcp 运行 mcp_server.py
"""

import argparse
import sys
from typing import Optional

import uvicorn
from loguru import logger

from app.config import settings
from app.database import db


def run_http_server(host: Optional[str] = None, port: Optional[int] = None):
    """启动HTTP服务器模式（优化：支持覆盖host/port）"""
    host = host or settings.server_host
    port = port or settings.server_port
    logger.info(f"启动HTTP服务器，地址: {host}:{port}")
    uvicorn.run(
        "app.main:app",  # 绝对导入
        host=host,
        port=port,
        workers=settings.server_workers,
        reload=settings.environment == "development",
        log_level="info",
        access_log=True,
    )


def run_mcp_server():
    """启动MCP服务器模式（优化：使用官方MCP SDK运行 mcp_server.py）"""
    logger.info("启动MCP服务器模式")
    try:
        # 使用MCP CLI运行 mcp_server.py
        import os
        import subprocess

        # 假设在项目根目录运行，确保 mcp_server.py 在 app/ 下
        script_path = os.path.join(os.path.dirname(__file__), "mcp_server.py")
        cmd = [
            "mcp",
            "run",
            script_path,
            "--transport",
            "stdio",
        ]  # 或 "streamable-http"
        logger.info(f"执行: {' '.join(cmd)}")
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        logger.info(result.stdout)
        if result.stderr:
            logger.warning(result.stderr)
    except FileNotFoundError:
        logger.error(
            "MCP CLI未安装，请运行: uv add 'mcp[cli]' 或 pip install 'mcp[cli]'"
        )
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        logger.error(f"MCP启动失败: {e.stderr}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"MCP启动失败: {e}")
        sys.exit(1)


def run_python_lib():
    """Python库模式：仅初始化，不启动服务器（优化：用于嵌入式使用）"""
    logger.info("Python库模式：初始化完成，可导入app.services使用")
    # 仅初始化db和logger
    db.check_connection()
    return {
        "status": "ready",
        "usage": "from app.services import PromptService; session = db.get_session()",
    }


def main():
    parser = argparse.ArgumentParser(
        description="智能Prompt管理平台",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py --mode http --host 0.0.0.0 --port 8080
  python run.py --mode mcp  # 运行MCP stdio服务器
  python run.py --mode lib
        """,
    )
    parser.add_argument(
        "--mode",
        choices=["http", "mcp", "lib"],  # 优化：添加lib模式
        default="http",
        help="运行模式: http (HTTP服务器), mcp (MCP服务器), lib (Python库初始化)",
    )
    parser.add_argument("--host", type=str, help="HTTP服务器主机（仅http模式）")
    parser.add_argument("--port", type=int, help="HTTP服务器端口（仅http模式）")
    parser.add_argument(
        "--mcp-transport",
        type=str,
        default="stdio",
        help="MCP传输方式: stdio 或 streamable-http（仅mcp模式）",
    )

    args = parser.parse_args()

    # 环境检查
    if settings.environment == "production" and not db.check_connection():
        logger.error("生产环境数据库连接失败")
        sys.exit(1)

    if args.mode == "http":
        run_http_server(args.host, args.port)
    elif args.mode == "mcp":
        # 更新cmd以支持transport
        import os
        import subprocess

        script_path = os.path.join(os.path.dirname(__file__), "mcp_server.py")
        cmd = ["mcp", "run", script_path, "--transport", args.mcp_transport]
        subprocess.run(cmd, check=True)
    elif args.mode == "lib":
        result = run_python_lib()
        if not args.host:  # 如果无其他参数，打印结果
            print(result)
            input("按Enter退出...\n")  # 保持运行以防嵌入式使用


if __name__ == "__main__":
    main()
