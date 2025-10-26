"""
处理所有与 Prompt 相关的 API 端点
优化：添加API文档描述
"""

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

# 使用相对导入来访问项目内的其他模块
from .. import models, schemas
from ..dependencies import get_db_session
from ..services import PromptService

# 创建一个API路由实例
router = APIRouter(
    prefix="/prompts", tags=["Prompts"]  # 此模块下所有路由的前缀  # 在API文档中进行分组
)


# =================================================================
# API 端点定义（优化：详细docs）
# =================================================================


@router.post("/", response_model=schemas.PromptResponse, status_code=201)
def create_prompt(
    prompt_data: schemas.PromptCreate, session: Session = Depends(get_db_session)
):
    """
    创建一个新的Prompt及其初始版本。

    ### 参数
    - **name**: Prompt唯一名称 (必填)
    - **description**: 语义描述 (可选，用于搜索)
    - **role_name**: 角色如'system' (必填)
    - **content**: 初始Prompt内容 (必填)
    - **tags**: 分类标签列表 (可选)

    ### 返回
    - Prompt详情，包括最新版本
    """
    service = PromptService(session)
    new_prompt = service.create_prompt(
        prompt_data.model_dump()
    )

    # 提交事务以确保数据被保存
    session.commit()

    # 重新查询以获取完整的对象和关联数据
    prompt_with_details = session.query(models.Prompt).filter_by(
        id=new_prompt["id"]
    ).one()

    latest_version = next(
        (v for v in prompt_with_details.versions if v.is_latest), None
    )
    if not latest_version:
        raise HTTPException(status_code=500, detail="创建Prompt后未能找到其最新版本。")

    return schemas.PromptResponse.model_validate(
        {
            "id": prompt_with_details.id,
            "name": prompt_with_details.name,
            "description": prompt_with_details.description,
            "role": prompt_with_details.role.name,
            "tags": [tag.name for tag in prompt_with_details.tags],
            "latest_version": latest_version,
            "created_at": prompt_with_details.created_at,
            "updated_at": prompt_with_details.updated_at,
        }
    )


@router.post("/search", response_model=schemas.SearchResponse)
def search_prompts(
    query: schemas.SearchQuery, session: Session = Depends(get_db_session)
):
    """
    根据关键词、标签和角色进行混合搜索（语义+标签+全文）。

    ### 参数
    - **query**: 搜索关键词
    - **tags**: 标签过滤 (可选)
    - **role**: 角色过滤 (可选)
    - **limit**: 结果数量 (默认20)

    ### 返回
    - 搜索结果列表，带分数
    """
    service = PromptService(session)
    results = service.search_prompts(
        query=query.query, tags=query.tags, role=query.role, limit=query.limit
    )
    return schemas.SearchResponse(total=len(results), prompts=results)


@router.get("/{prompt_id}", response_model=schemas.PromptResponse)
def get_prompt(prompt_id: int, session: Session = Depends(get_db_session)):
    """
    获取一个Prompt的详细信息（过滤已删除）。

    ### 参数
    - **prompt_id**: Prompt ID

    ### 返回
    - Prompt详情，包括标签和最新版本
    """
    service = PromptService(session)
    return service.get_prompt_details(prompt_id)


@router.post("/{prompt_id}/render", response_model=schemas.RenderResponse)
def render_prompt(
    prompt_id: int,
    render_request: schemas.RenderRequest = Body(...),
    session: Session = Depends(get_db_session),
):
    """
    渲染一个Prompt，支持版本选择、客户端原则和动态变量替换。

    ### 参数
    - **version**: 指定版本 (可选，默认最新)
    - **variables**: 占位符变量 {key: value}
    - **client_name**: 客户端名称 (可选，自动添加原则)
    - **output_format**: "string" 或 "openai" (默认string)
    - **config_name**: LLM配置名称 (默认default)

    ### 返回
    - 渲染后的内容 (字符串或OpenAI请求)
    """
    from ..exceptions import InvalidDataException

    service = PromptService(session)
    client_id = None
    if render_request.client_name:
        client = service.get_client(render_request.client_name)
        if client:
            client_id = int(client.id)
        else:
            raise HTTPException(
                status_code=404,
                detail=f"客户端 '{render_request.client_name}' 不存在。",
            )

    try:
        rendered_result = service.get_prompt(
            prompt_id=prompt_id,
            version=render_request.version,
            client_id=client_id if render_request.include_principles else None,
            substitutions=render_request.variables or {},
            output_format=render_request.output_format,
            config_name=render_request.config_name,
        )

        return schemas.RenderResponse(rendered_content=rendered_result)
    except InvalidDataException as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put(
    "/{prompt_id}/versions",
    response_model=schemas.PromptVersionResponse,
    status_code=201,
)
def create_prompt_version(
    prompt_id: int,
    update_data: schemas.PromptVersionCreate,
    session: Session = Depends(get_db_session),
):
    """
    为指定的Prompt创建一个新版本（即更新Prompt）。

    ### 参数
    - **content**: 新版本内容 (必填)
    - **change_log**: 变更描述 (默认"Version update")
    - **version_type**: 'minor'/'major' 或 'x.x' (默认minor)
    - **current_version_number**: 乐观锁当前版本 (可选)

    ### 返回
    - 新版本详情
    """
    service = PromptService(session)
    new_version = service.update_prompt_version(prompt_id, update_data.model_dump())

    # 提交事务以确保数据被保存
    session.commit()

    return new_version


@router.delete("/{prompt_id}", status_code=204)
def delete_prompt(prompt_id: int, session: Session = Depends(get_db_session)):
    """
    软删除一个Prompt（设置is_deleted=True）。

    ### 参数
    - **prompt_id**: Prompt ID

    ### 返回
    - 204 No Content
    """
    service = PromptService(session)
    service.soft_delete_prompt(prompt_id)
    return None  # 204 No Content
