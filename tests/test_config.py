# tests/test_config.py
"""
测试配置
"""
import pytest

from app.config import settings


def test_database_url_property():
    """测试数据库URL属性"""
    url = settings.database_url
    assert url is not None
    assert isinstance(url, str)


def test_get_postgres_url():
    """测试PostgreSQL URL构建"""
    url = settings.get_postgres_url()
    assert "postgresql://" in url
    assert settings.postgres_host in url
    assert settings.postgres_user in url


def test_settings_defaults():
    """测试默认设置"""
    assert settings.embedding_provider == "ollama"
    assert settings.embedding_model == "nomic-embed-text"
    assert settings.ollama_base_url == "http://localhost:11434"
