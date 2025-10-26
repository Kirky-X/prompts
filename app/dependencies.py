"""
FastAPI 依赖项定义
优化：添加EmbeddingService注入
"""

from typing import Generator

from sqlalchemy.orm import Session

from .database import db
from .embedding import embedding_service


def get_db_session() -> Generator[Session, None, None]:
    """
    FastAPI 依赖项：为每个请求提供一个数据库会话。
    这是整个应用获取数据库会话的唯一入口，也是测试时需要覆盖的目标。
    """
    session = db.get_session()
    try:
        yield session
    finally:
        session.close()


def get_embedding_service():
    """获取嵌入服务实例"""
    return embedding_service
