"""
MCP服务器实现：使用官方MCP Python SDK包装PromptService。
支持tools如create_prompt、search_prompts、render_prompt等（优化：添加render tool）。
运行：python -m mcp run mcp_server.py --transport stdio (开发) 或 streamable-http (生产)。
"""

from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional, Union

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import CallToolResult, TextContent
from pydantic import BaseModel

from app.database import db
from app.exceptions import InvalidDataException, PromptNotFoundException
from app.schemas import RenderRequest
from app.services import PromptService


# 定义响应模型
class SearchResult(BaseModel):
    id: int
    name: str
    description: Optional[str]
    role: str
    tags: List[str]
    latest_version: str
    score: float


class CreatePromptResult(BaseModel):
    id: int
    name: str
    created_at: str  # ISO格式


class RenderResult(BaseModel):
    rendered_content: Union[str, Dict[str, Any]]  # 支持字符串或字典


# MCP服务器实例
mcp = FastMCP("Prompt Management MCP Server")  # type: ignore


# 生命周期管理：初始化数据库
@asynccontextmanager
async def lifespan(app: FastMCP):  # type: ignore
    # 启动：检查DB
    if not db.check_connection():
        raise RuntimeError("Database connection failed")
    yield
    # 关闭：清理
    db.close()


# 注意：FastMCP 可能不支持直接设置 lifespan 属性
# 如果需要生命周期管理，可能需要在 run() 方法中处理


@mcp.tool()
async def create_prompt(
    name: str,
    description: Optional[str] = None,
    role_name: str = "system",
    content: str = "",
    change_log: str = "Initial version",
    tags: Optional[List[str]] = None,
    *,
    ctx: Context,
) -> str:
    """
    创建一个新的Prompt。
    Args:
        name: Prompt名称
        description: 描述
        role_name: 角色名称
        content: 初始内容
        change_log: 变更日志
        tags: 标签列表
    Returns: 创建的Prompt ID
    """
    await ctx.info(f"创建Prompt: {name}")
    try:
        with db.get_session_context() as session:
            service = PromptService(session)
            prompt_data = {
                "name": name,
                "description": description,
                "role_name": role_name,
                "content": content,
                "change_log": change_log,
                "tags": tags or [],
            }
            new_prompt = service.create_prompt(prompt_data)
            return f"Prompt创建成功: ID={new_prompt['id']}, 名称={new_prompt['name']}"
    except InvalidDataException as e:
        await ctx.error(f"无效数据: {str(e)}")
        raise ValueError(str(e))
    except Exception as e:
        await ctx.error(f"创建失败: {str(e)}")
        raise


@mcp.tool()
async def search_prompts(
    query: str,
    tags: Optional[List[str]] = None,
    role: Optional[str] = None,
    limit: int = 20,
    *,
    ctx: Context,
) -> CallToolResult:
    """
    搜索Prompts。
    Args:
        query: 搜索查询
        tags: 标签过滤
        role: 角色过滤
        limit: 结果限制
    Returns: 结构化搜索结果
    """
    await ctx.info(f"搜索Prompts: {query}")
    try:
        with db.get_session_context() as session:
            service = PromptService(session)
            results = service.search_prompts(
                query=query, tags=tags, role=role, limit=limit
            )
            structured_results = [r.model_dump() for r in results]
            content_text = f"找到 {len(results)} 个结果。"
            return CallToolResult(
                content=[TextContent(type="text", text=content_text)],
                structuredContent={
                    "results": structured_results,
                    "count": len(results),
                },
                isError=False,
            )
    except Exception as e:
        await ctx.error(f"搜索失败: {str(e)}")
        raise ValueError(str(e))


@mcp.tool()
async def get_prompt(prompt_id: int, ctx: Context) -> str:
    """
    获取指定Prompt详情。
    Args:
        prompt_id: Prompt ID
    Returns: Prompt详情JSON
    """
    await ctx.info(f"获取Prompt: {prompt_id}")
    try:
        with db.get_session_context() as session:
            service = PromptService(session)
            # 获取提示词详情
            details = service.get_prompt_details(prompt_id)
            import json

            return json.dumps(details)
    except PromptNotFoundException:
        await ctx.error(f"Prompt {prompt_id} 不存在")
        raise ValueError(f"Prompt {prompt_id} 不存在")
    except Exception as e:
        await ctx.error(f"获取失败: {str(e)}")
        raise


@mcp.tool()  # 优化：添加render tool
async def render_prompt(
    prompt_id: int,
    version: Optional[str] = None,
    variables: Optional[Dict[str, str]] = None,
    client_name: Optional[str] = None,
    include_principles: bool = True,
    output_format: str = "string",
    config_name: str = "default",
    *,
    ctx: Context,
) -> CallToolResult:
    """
    渲染Prompt，支持变量替换和原则关联。
    Args:
        prompt_id: Prompt ID
        version: 指定版本 (可选)
        variables: 占位符变量 (可选)
        client_name: 客户端名称 (可选)
        include_principles: 是否包含原则 (默认True)
        output_format: "string" or "openai" (默认string)
        config_name: 配置名称 (默认default)
    Returns: 渲染结果
    """
    await ctx.info(f"渲染Prompt: {prompt_id}")
    try:
        with db.get_session_context() as session:
            service = PromptService(session)
            render_request = RenderRequest(
                version=version,
                variables=variables or {},
                client_name=client_name,
                include_principles=include_principles,
                output_format=output_format,
                config_name=config_name,
            )
            rendered = service.get_prompt(
                prompt_id=prompt_id,
                version=render_request.version,
                client_id=(
                    int(client.id)
                    if render_request.client_name
                    and (client := service.get_client(render_request.client_name))
                    else None
                ),
                substitutions=render_request.variables or {},
                output_format=render_request.output_format,
                config_name=render_request.config_name,
            )
            content_text = (
                str(rendered) if isinstance(rendered, str) else "OpenAI格式渲染完成"
            )
            structured = RenderResult(
                rendered_content=(
                    rendered if isinstance(rendered, str) else rendered.model_dump()
                )
            )
            return CallToolResult(
                content=[TextContent(type="text", text=content_text)],
                structuredContent=structured.model_dump(),
                isError=False,
            )
    except Exception as e:
        await ctx.error(f"渲染失败: {str(e)}")
        raise ValueError(str(e))


@mcp.prompt(title="Generate Prompt Template")
async def generate_prompt_template(role: str = "system", topic: str = "") -> str:
    """生成Prompt模板。"""
    return f"You are a {role} assistant specializing in {topic}. Respond helpfully."


if __name__ == "__main__":
    mcp.run(transport="stdio")  # 开发：stdio；生产：streamable-http
