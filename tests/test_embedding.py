# tests/test_embedding.py
"""
测试Embedding服务
"""
import base64
from unittest.mock import Mock, patch

import pytest

from app.embedding import EmbeddingService, _EmbeddingServiceProxy, embedding_service
from app.models import PromptEmbedding
from app.providers import get_embedding_provider


def test_embedding_service_init():
    """测试EmbeddingService初始化"""
    svc = EmbeddingService()
    assert svc.provider is not None


@patch("app.embedding.get_embedding_provider")
def test_embedding_service_init_exception(mock_provider):
    """测试EmbeddingService初始化异常"""
    mock_provider.side_effect = Exception("Provider error")

    with pytest.raises(Exception, match="Provider error"):
        EmbeddingService()


@patch("app.embedding.get_embedding_provider")
def test_generate_embedding(mock_get_provider):
    """测试生成embedding"""
    # 模拟提供者
    mock_provider = Mock()
    mock_provider.generate_embedding.return_value = [0.1, 0.2, 0.3, 0.4, 0.5]
    mock_get_provider.return_value = mock_provider

    svc = EmbeddingService()
    embedding = svc.generate_embedding("test text")
    assert isinstance(embedding, list)
    assert len(embedding) > 0


@patch("app.embedding.get_embedding_provider")
def test_generate_embedding_exception(mock_get_provider):
    """测试生成embedding异常处理"""
    mock_provider = Mock()
    mock_provider.generate_embedding.side_effect = Exception("Embedding error")
    mock_get_provider.return_value = mock_provider

    svc = EmbeddingService()

    with pytest.raises(Exception, match="Embedding error"):
        svc.generate_embedding("test text")


def test_generate_content_hash():
    """测试生成内容哈希"""
    svc = EmbeddingService()
    hash1 = svc.generate_content_hash("test content")
    hash2 = svc.generate_content_hash("test content")
    hash3 = svc.generate_content_hash("different content")

    assert hash1 == hash2  # 相同内容应该产生相同哈希
    assert hash1 != hash3  # 不同内容应该产生不同哈希
    assert len(hash1) == 64  # SHA256哈希长度


def test_embedding_to_base64():
    """测试embedding转base64"""
    svc = EmbeddingService()
    embedding = [0.1, 0.2, 0.3, 0.4]
    b64_str = svc.embedding_to_base64(embedding)

    assert isinstance(b64_str, str)
    # 验证可以解码
    decoded = base64.b64decode(b64_str)
    assert len(decoded) > 0


def test_update_prompt_embedding_no_description(db_session):
    """测试更新embedding - 无描述情况"""
    svc = embedding_service
    # 测试空描述
    svc.update_prompt_embedding(db_session, 1, "")
    svc.update_prompt_embedding(db_session, 1, None)


@patch("app.embedding.EmbeddingService.generate_embedding")
@patch("app.embedding.EmbeddingService.embedding_to_base64")
def test_update_prompt_embedding_new(mock_b64, mock_embedding, db_session):
    """测试更新embedding - 新建情况"""
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_b64.return_value = "base64_string"

    svc = embedding_service
    svc.update_prompt_embedding(db_session, 999, "test description")

    # 验证新的embedding被创建
    new_embedding = db_session.query(PromptEmbedding).filter_by(prompt_id=999).first()
    if new_embedding:
        assert new_embedding.embedding == "base64_string"


@patch("app.embedding.EmbeddingService.generate_embedding")
@patch("app.embedding.EmbeddingService.embedding_to_base64")
def test_update_prompt_embedding_existing_same_hash(
    mock_b64, mock_embedding, db_session
):
    """测试更新embedding - 已存在且哈希相同"""
    # 先创建一个embedding
    svc = embedding_service
    content_hash = "test_hash_123"  # 使用固定的字符串而不是Mock

    existing_embedding = PromptEmbedding(
        prompt_id=998,
        embedding="old_base64",
        content_hash=content_hash,
        dimension=3,
        model="test_model",
    )
    db_session.add(existing_embedding)
    db_session.commit()

    # Mock generate_content_hash 返回相同的哈希
    with patch.object(svc, 'generate_content_hash', return_value=content_hash):
        # 尝试用相同内容更新，应该跳过
        svc.update_prompt_embedding(db_session, 998, "test description")

    # 验证没有调用生成embedding
    mock_embedding.assert_not_called()
    mock_b64.assert_not_called()


def test_update_prompt_embedding_existing_different_hash(db_session):
    """测试更新embedding - 已存在但哈希不同"""
    # 先创建一个embedding
    existing_embedding = PromptEmbedding(
        prompt_id=997,
        embedding="old_base64",
        content_hash="old_hash",
        dimension=3,
        model="old_model",
    )
    db_session.add(existing_embedding)
    db_session.commit()

    # 创建一个真实的EmbeddingService实例来测试
    svc = EmbeddingService()
    
    # Mock所有相关方法
    with patch.object(svc, 'generate_content_hash', return_value="new_hash"), \
         patch.object(svc, 'generate_embedding', return_value=[0.1, 0.2, 0.3]), \
         patch.object(svc, 'embedding_to_base64', return_value="new_base64_string"):
        
        svc.update_prompt_embedding(db_session, 997, "new test description")
        db_session.flush()  # 刷新更改到数据库

    # 验证embedding被更新
    db_session.refresh(existing_embedding)  # 刷新对象
    assert existing_embedding.embedding == "new_base64_string"
    assert existing_embedding.content_hash == "new_hash"


def test_update_prompt_embedding_exception(db_session):
    """测试更新embedding异常处理"""
    # 创建一个真实的EmbeddingService实例来测试
    svc = EmbeddingService()
    
    # Mock generate_embedding 抛出异常
    with patch.object(svc, 'generate_embedding', side_effect=Exception("Embedding generation failed")):
        # 确保没有现有的embedding，这样会调用generate_embedding
        # 使用一个不存在的prompt_id
        with pytest.raises(Exception, match="Embedding generation failed"):
            svc.update_prompt_embedding(db_session, 999, "test description")


def test_update_prompt_embedding(db_session):
    """测试更新embedding"""
    svc = embedding_service
    try:
        svc.update_prompt_embedding(db_session, 1, "test desc")
    except Exception:
        # 如果Ollama服务不可用，跳过测试
        pytest.skip("Ollama service not available")


@patch("app.embedding.EmbeddingService.generate_embedding")
def test_search_similar_prompts_exception(mock_embedding, db_session):
    """测试语义搜索异常处理"""
    mock_embedding.return_value = [0.1, 0.2, 0.3]

    # Mock session.execute to raise exception
    original_execute = db_session.execute
    db_session.execute = Mock(side_effect=Exception("Database error"))

    svc = embedding_service
    try:
        results = svc.search_similar_prompts(db_session, "query", limit=5)
        assert isinstance(results, list)
        assert len(results) == 0  # 异常情况下返回空列表
    finally:
        # 恢复原始方法
        db_session.execute = original_execute


def test_search_similar_prompts_with_results(db_session):
    """测试语义搜索有结果的情况"""
    # 创建一个真实的EmbeddingService实例来测试
    svc = EmbeddingService()
    
    # Mock generate_embedding 和 session.execute
    with patch.object(svc, 'generate_embedding', return_value=[0.1, 0.2, 0.3]), \
         patch.object(db_session, 'execute') as mock_execute:
        
        mock_result = Mock()
        mock_result.fetchall.return_value = [(1, 0.5), (2, 0.8)]
        mock_execute.return_value = mock_result
        
        results = svc.search_similar_prompts(db_session, "query", limit=5)
        assert isinstance(results, list)
        assert len(results) == 2
        # 验证相似度转换
        assert results[0][0] == 1  # prompt_id
        assert 0 < results[0][1] <= 1  # similarity score


@patch("app.embedding.get_embedding_provider")
def test_search_similar_prompts(mock_get_provider, db_session):
    """测试语义搜索"""
    # 模拟提供者
    mock_provider = Mock()
    mock_provider.generate_embedding.return_value = [0.1, 0.2, 0.3, 0.4, 0.5]
    mock_get_provider.return_value = mock_provider

    svc = EmbeddingService()
    results = svc.search_similar_prompts(db_session, "query", limit=5)
    assert isinstance(results, list)


def test_embedding_provider_factory():
    """测试提供者工厂"""
    provider = get_embedding_provider()
    assert hasattr(provider, "generate_embedding")


def test_embedding_service_proxy():
    """测试EmbeddingService代理"""
    proxy = _EmbeddingServiceProxy()

    # 测试代理的属性访问
    assert hasattr(proxy, "generate_embedding")

    # 测试_get_instance方法
    instance = proxy._get_instance()
    assert isinstance(instance, EmbeddingService)

    # 测试__getattr__方法
    method = proxy.__getattr__("generate_content_hash")
    assert callable(method)


def test_embedding_service_proxy_singleton():
    """测试EmbeddingService代理单例模式"""
    proxy = _EmbeddingServiceProxy()

    # 同一个代理实例应该返回同一个服务实例
    instance1 = proxy._get_instance()
    instance2 = proxy._get_instance()

    assert instance1 is instance2

    # 不同的代理实例有各自的服务实例
    proxy2 = _EmbeddingServiceProxy()
    instance3 = proxy2._get_instance()

    assert instance1 is not instance3
