"""
测试模型定义
"""

from app.models import (
    ClientPrinciple,
    LLMClient,
    LLMConfig,
    Prompt,
    PromptEmbedding,
    PromptTag,
    PromptVersion,
    Role,
    VersionAutoIncrement,
)


def test_prompt_model():
    """测试Prompt模型"""
    prompt = Prompt(name="test", description="test description")
    assert prompt.name == "test"
    assert prompt.description == "test description"


def test_prompt_version_model():
    """测试PromptVersion模型"""
    version = PromptVersion(
        prompt_id=1,
        version_number=1,
        content="test content",
        change_log="initial version",
    )
    assert version.prompt_id == 1
    assert version.version_number == 1
    assert version.content == "test content"
    assert version.change_log == "initial version"


def test_role_model():
    """测试Role模型"""
    role = Role(name="user", description="User role")
    assert role.name == "user"
    assert role.description == "User role"


def test_llm_client_model():
    """测试LLMClient模型"""
    client = LLMClient(name="test_client", description="Test client")
    assert client.name == "test_client"
    assert client.description == "Test client"


def test_llm_config_model():
    """测试LLMConfig模型"""
    config = LLMConfig(
        prompt_version_id=1,
        config_name="test_config",
        model="gpt-3.5-turbo",
        temperature=0.7,
        max_tokens=1000,
    )
    assert config.config_name == "test_config"
    assert config.model == "gpt-3.5-turbo"
    assert config.temperature == 0.7
    assert config.max_tokens == 1000


def test_client_principle_model():
    """测试ClientPrinciple模型"""
    principle = ClientPrinciple(client_id=1, principle_prompt_id=1, priority=1)
    assert principle.client_id == 1
    assert principle.principle_prompt_id == 1
    assert principle.priority == 1


def test_prompt_tag_model():
    """测试PromptTag模型"""
    tag = PromptTag(prompt_id=1, tag_id=1)
    assert tag.prompt_id == 1
    assert tag.tag_id == 1


def test_prompt_embedding_model():
    """测试PromptEmbedding模型"""
    embedding = PromptEmbedding(
        prompt_id=1, 
        embedding="[0.1, 0.2, 0.3]",
        content_hash="test_hash",
        dimension=3
    )
    assert embedding.prompt_id == 1
    assert embedding.embedding == "[0.1, 0.2, 0.3]"
    assert embedding.content_hash == "test_hash"
    assert embedding.dimension == 3


def test_version_auto_increment_model():
    """测试VersionAutoIncrement模型"""
    auto_inc = VersionAutoIncrement(prompt_id=1, major_version=1, minor_version=0)
    assert auto_inc.prompt_id == 1
    assert auto_inc.major_version == 1
    assert auto_inc.minor_version == 0
