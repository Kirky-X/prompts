# tests/test_dependencies.py
"""
测试依赖注入
"""
from app.dependencies import get_db_session, get_embedding_service
from app.embedding import embedding_service


def test_get_db_session():
    """测试DB session依赖"""
    session = next(get_db_session())
    assert hasattr(session, "close")


def test_get_embedding_service():
    """测试Embedding依赖"""
    svc = get_embedding_service()
    assert svc == embedding_service
