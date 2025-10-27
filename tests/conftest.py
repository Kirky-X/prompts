# tests/conftest.py
"""
测试配置文件 - 使用模拟的嵌入服务避免连接到真实的 Ollama 服务
"""
import os
from unittest.mock import Mock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Database
from app.embedding import EmbeddingService
from app.models import Base, Role
from app.services import PromptService

# 在模块级别 patch embedding_service
mock_embedding_service = Mock(spec=EmbeddingService)
mock_embedding_service.generate_embedding.return_value = [0.1, 0.2, 0.3, 0.4, 0.5]
mock_embedding_service.update_prompt_embedding.return_value = None
mock_embedding_service.search_similar_prompts.return_value = []

# 应用 patch
embedding_service_patcher = patch(
    "app.embedding.embedding_service", mock_embedding_service
)
embedding_service_patcher.start()


# 确保在测试结束时停止 patch
def pytest_sessionfinish(session, exitstatus):
    embedding_service_patcher.stop()


@pytest.fixture(scope="function", autouse=True)
def cleanup_test_databases():
    """每个测试前后清理测试数据库文件"""
    test_db_files = [
        "/home/project/prompts/test_prompts.db",
        "/home/project/prompts/prompts.db",
        "/home/project/prompts/prompts.db-shm",  # 添加shm文件
        "/home/project/prompts/prompts.db-wal",  # 添加wal文件
    ]

    # 测试开始前清理
    for db_file in test_db_files:
        if os.path.exists(db_file):
            try:
                os.remove(db_file)
            except OSError:
                pass

    yield

    # 测试结束后清理
    for db_file in test_db_files:
        if os.path.exists(db_file):
            try:
                os.remove(db_file)
            except OSError:
                pass


@pytest.fixture(scope="function")
def sqlite_url():
    """测试SQLite URL"""
    return "sqlite:///./test_prompts.db"


@pytest.fixture(scope="function")
def test_db_engine(sqlite_url):
    """测试数据库引擎"""
    engine = create_engine(sqlite_url, echo=False)
    Base.metadata.create_all(bind=engine)
    yield engine
    try:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
    except Exception:
        pass


@pytest.fixture(scope="function")
def db_session(test_db_engine):
    """每个测试一个新session，确保数据隔离"""
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_db_engine)
    session = SessionLocal()

    try:
        yield session
    finally:
        try:
            # 如果有未提交的事务，回滚
            if session.in_transaction():
                session.rollback()
        except Exception:
            pass
        finally:
            session.close()


# embedding_service 现在在模块级别被 patch，不需要单独的 fixture


@pytest.fixture(scope="function")
def prompt_service(db_session):
    """真实的PromptService，使用测试数据库session"""
    return PromptService(db_session)


@pytest.fixture(scope="function")
def default_roles(db_session):
    """创建默认角色，避免重复插入"""
    default_roles_data = [
        {
            "name": "system",
            "description": "System message that sets behavior",
            "is_system": True,
        },
        {"name": "user", "description": "User/Human message", "is_system": True},
        {"name": "assistant", "description": "AI assistant message", "is_system": True},
        {
            "name": "principle",
            "description": "Principle/guideline prompt",
            "is_system": True,
        },
        {
            "name": "function",
            "description": "Function calling message",
            "is_system": True,
        },
        {"name": "tool", "description": "Tool usage message", "is_system": True},
    ]

    created_roles = []
    for role_data in default_roles_data:
        # 检查是否已存在
        existing_role = db_session.query(Role).filter_by(name=role_data["name"]).first()
        if not existing_role:
            role = Role(**role_data)
            db_session.add(role)
            created_roles.append(role)
        else:
            created_roles.append(existing_role)

    try:
        db_session.commit()
    except Exception:
        db_session.rollback()
        # 如果提交失败，重新查询已存在的角色
        created_roles = []
        for role_data in default_roles_data:
            existing_role = (
                db_session.query(Role).filter_by(name=role_data["name"]).first()
            )
            if existing_role:
                created_roles.append(existing_role)

    return created_roles


@pytest.fixture(scope="function")
def test_database(sqlite_url):
    """测试数据库实例"""
    db = Database(sqlite_url)
    db.create_tables()
    yield db
    try:
        db.close()
    except Exception:
        pass
