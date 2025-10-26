# --- START OF FILE app/api/roles.py ---
"""
处理所有与 Role 相关的 API 端点
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

# 使用相对导入来访问项目内的其他模块
from .. import schemas
from ..dependencies import get_db_session
from ..exceptions import InvalidDataException
from ..services import PromptService

# 创建一个API路由实例
router = APIRouter(prefix="/roles", tags=["Roles"])


# =================================================================
# API 端点定义
# =================================================================


@router.post("/", response_model=schemas.RoleResponse)
def create_role(
    role: schemas.RoleCreate,
    # 直接在这里请求 Session。FastAPI 会自动从 main.py 中定义的
    # 路由器全局依赖中解析并注入这个 Session。
    session: Session = Depends(get_db_session),
):
    """创建自定义角色"""
    service = PromptService(session)
    try:
        new_role = service.create_role(role.name, role.description)
        return new_role
    except InvalidDataException as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=List[schemas.RoleResponse])
def list_roles(
    # 同样，直接请求 Session
    session: Session = Depends(get_db_session),
    include_system: bool = Query(True, description="是否包含系统预设角色"),
):
    """列出所有角色"""
    service = PromptService(session)
    return service.list_roles(include_system=include_system)
