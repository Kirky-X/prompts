"""
测试MCP服务器
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from mcp.server.fastmcp import Context

from app.mcp_server import create_prompt, render_prompt, search_prompts


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_create_prompt_mcp(mock_session, mock_service_class, default_roles):
    """测试MCP create_prompt tool"""
    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    # 返回字典而不是MagicMock对象
    mock_service.create_prompt.return_value = {
        "id": 1,
        "name": "mcp_test",
        "created_at": "2024-01-01T00:00:00"
    }

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()

    result = await create_prompt(
        "mcp_test", role_name="system", content="test content", ctx=mock_ctx
    )
    assert "Prompt创建成功" in result
    assert "ID=1" in result
    assert "名称=mcp_test" in result


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_search_prompts_mcp(mock_session, mock_service_class):
    """测试MCP search tool"""
    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    
    # 创建一个mock SearchResult对象
    mock_search_result = MagicMock()
    mock_search_result.model_dump.return_value = {
        "id": 1,
        "name": "test",
        "description": "test desc",
        "role": "system",
        "tags": ["test"],
        "latest_version": "v1",
        "score": 0.9,
    }
    mock_service.search_prompts.return_value = [mock_search_result]

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()

    result = await search_prompts("query", ctx=mock_ctx)
    assert len(result.content) == 1
    assert "找到 1 个结果" in result.content[0].text
    assert isinstance(result.structuredContent, dict)
    assert "results" in result.structuredContent
    assert "count" in result.structuredContent
    assert result.structuredContent["count"] == 1


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_render_prompt_mcp(mock_session, mock_service_class):
    """测试MCP render_prompt tool"""
    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    mock_service.get_prompt.return_value = "Rendered content"
    mock_service.get_client.return_value = MagicMock(id=1)

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()

    result = await render_prompt(1, ctx=mock_ctx)
    assert "Rendered content" in result.content[0].text
    assert "rendered_content" in result.structuredContent


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_create_prompt_invalid_data_exception(mock_session, mock_service_class):
    """测试MCP create_prompt InvalidDataException异常处理"""
    from app.exceptions import InvalidDataException

    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    mock_service.create_prompt.side_effect = InvalidDataException("Invalid data")

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()
    mock_ctx.error = AsyncMock()

    with pytest.raises(ValueError, match="Invalid data"):
        await create_prompt("", ctx=mock_ctx)

    mock_ctx.error.assert_called_once()


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_create_prompt_general_exception(mock_session, mock_service_class):
    """测试MCP create_prompt 一般异常处理"""
    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    mock_service.create_prompt.side_effect = Exception("Database error")

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()
    mock_ctx.error = AsyncMock()

    with pytest.raises(Exception, match="Database error"):
        await create_prompt("test", ctx=mock_ctx)

    mock_ctx.error.assert_called_once()


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_search_prompts_exception(mock_session, mock_service_class):
    """测试MCP search_prompts 异常处理"""
    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    mock_service.search_prompts.side_effect = Exception("Search error")

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()
    mock_ctx.error = AsyncMock()

    with pytest.raises(ValueError, match="Search error"):
        await search_prompts("query", ctx=mock_ctx)

    mock_ctx.error.assert_called_once()


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_get_prompt_mcp(mock_session, mock_service_class):
    """测试MCP get_prompt tool"""
    from app.mcp_server import get_prompt

    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    # 直接返回字典，这样json.dumps就能正常工作
    mock_service.get_prompt_details.return_value = {"id": 1, "name": "test"}

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()

    result = await get_prompt(1, mock_ctx)
    assert '{"id": 1, "name": "test"}' == result


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_get_prompt_not_found_exception(mock_session, mock_service_class):
    """测试MCP get_prompt PromptNotFoundException异常处理"""
    from app.exceptions import PromptNotFoundException
    from app.mcp_server import get_prompt

    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    mock_service.get_prompt_details.side_effect = PromptNotFoundException(
        "Prompt not found"
    )

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()
    mock_ctx.error = AsyncMock()

    with pytest.raises(ValueError, match="Prompt 1 不存在"):
        await get_prompt(1, mock_ctx)

    mock_ctx.error.assert_called_once()


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_get_prompt_general_exception(mock_session, mock_service_class):
    """测试MCP get_prompt 一般异常处理"""
    from app.mcp_server import get_prompt

    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    mock_service.get_prompt_details.side_effect = Exception("Database error")

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()
    mock_ctx.error = AsyncMock()

    with pytest.raises(Exception, match="Database error"):
        await get_prompt(1, mock_ctx)

    mock_ctx.error.assert_called_once()


@pytest.mark.asyncio
@patch("app.mcp_server.PromptService")
@patch("app.mcp_server.db.get_session_context")
async def test_render_prompt_exception(mock_session, mock_service_class):
    """测试MCP render_prompt 异常处理"""
    # Mock session context
    mock_session_obj = MagicMock()
    mock_session.return_value.__enter__.return_value = mock_session_obj
    mock_session.return_value.__exit__.return_value = None

    # Mock service
    mock_service = MagicMock()
    mock_service_class.return_value = mock_service
    mock_service.get_prompt.side_effect = Exception("Render error")

    # 创建mock context
    mock_ctx = MagicMock(spec=Context)
    mock_ctx.info = AsyncMock()
    mock_ctx.error = AsyncMock()

    with pytest.raises(ValueError, match="Render error"):
        await render_prompt(1, ctx=mock_ctx)

    mock_ctx.error.assert_called_once()


@pytest.mark.asyncio
async def test_generate_prompt_template():
    """测试MCP generate_prompt_template prompt"""
    from app.mcp_server import generate_prompt_template

    result = await generate_prompt_template("system", "test topic")
    assert isinstance(result, str)
    assert "test topic" in result or "system" in result


def test_mcp_server_initialization():
    """测试MCP服务器初始化"""
    from app.mcp_server import mcp

    assert mcp is not None
    assert mcp.name == "Prompt Management MCP Server"


def test_lifespan_function():
    """测试lifespan函数存在"""
    from app.mcp_server import lifespan

    assert lifespan is not None


@pytest.mark.asyncio
@patch("app.mcp_server.db.check_connection")
@patch("app.mcp_server.db.close")
async def test_lifespan_success(mock_close, mock_check):
    """测试lifespan函数成功情况"""
    from app.mcp_server import lifespan, mcp

    mock_check.return_value = True

    async with lifespan(mcp):
        pass

    mock_check.assert_called_once()
    mock_close.assert_called_once()


@pytest.mark.asyncio
@patch("app.mcp_server.db.check_connection")
async def test_lifespan_database_failure(mock_check):
    """测试lifespan函数数据库连接失败"""
    from app.mcp_server import lifespan, mcp

    mock_check.return_value = False

    with pytest.raises(RuntimeError, match="Database connection failed"):
        async with lifespan(mcp):
            pass

    mock_check.assert_called_once()


def test_main_execution():
    """测试main执行分支覆盖"""
    # 这个测试主要是为了覆盖 if __name__ == "__main__": 分支
    # 由于这行代码在模块级别，我们只能通过导入来确保它存在
    import app.mcp_server

    # 检查main分支相关的代码存在
    assert hasattr(app.mcp_server, "mcp")
    assert app.mcp_server.mcp is not None

    # 检查文件中确实包含main分支代码
    import inspect

    source = inspect.getsource(app.mcp_server)
    assert 'if __name__ == "__main__":' in source
    assert 'mcp.run(transport="stdio")' in source
