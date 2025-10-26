# tests/test_services.py
"""
测试PromptService核心逻辑
覆盖所有方法路径，包括异常、边缘case
"""
from unittest.mock import MagicMock, patch

import pytest

from app.exceptions import (
    InvalidDataException,
    PromptNotFoundException,
)
from app.models import ClientPrinciple, LLMClient, Role
from app.providers import OllamaEmbeddingProvider, get_embedding_provider
from app.schemas import OpenAIRequest


class TestPromptService:
    def test_create_role_success(self, prompt_service, db_session):
        """测试创建角色成功"""
        role = prompt_service.create_role("test_role", "Test desc")
        assert role.name == "test_role"
        assert role.description == "Test desc"

    def test_create_role_exists(self, prompt_service, db_session):
        """测试角色已存在"""
        db_session.add(Role(name="existing_role"))
        db_session.commit()
        with pytest.raises(InvalidDataException):
            prompt_service.create_role("existing_role", "desc")

    def test_list_roles(self, prompt_service, default_roles):
        """测试列出角色"""
        roles = prompt_service.list_roles()
        assert len(roles) >= 2

    def test_create_prompt_success(self, prompt_service, db_session, default_roles):
        """测试创建提示成功"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test", "example"],
        }
        result = prompt_service.create_prompt(prompt_data)
        assert result["name"] == "test_prompt"

    def test_create_prompt_missing_fields(self, prompt_service):
        """测试创建提示缺少字段"""
        with pytest.raises(InvalidDataException):
            prompt_service.create_prompt({})

    def test_create_prompt_invalid_role(self, prompt_service):
        """测试创建提示无效角色"""
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": 999,
            "tags": ["test"],
        }
        with pytest.raises(InvalidDataException):
            prompt_service.create_prompt(prompt_data)

    def test_get_prompt_details_success(
        self, prompt_service, db_session, default_roles
    ):
        """测试获取提示详情成功"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)
        result = prompt_service.get_prompt_details(prompt["id"])
        assert result["name"] == "test_prompt"

    def test_get_prompt_details_not_found(self, prompt_service):
        """测试获取不存在的提示详情"""
        with pytest.raises(PromptNotFoundException):
            prompt_service.get_prompt_details(999)

    def test_soft_delete_prompt_success(
        self, prompt_service, db_session, default_roles
    ):
        """测试软删除提示成功"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)
        result = prompt_service.soft_delete_prompt(prompt["id"])
        assert result is True

    def test_soft_delete_prompt_not_found(self, prompt_service):
        """测试软删除不存在的提示"""
        with pytest.raises(PromptNotFoundException):
            prompt_service.soft_delete_prompt(999)

    def test_get_prompt_string_success(self, prompt_service, db_session, default_roles):
        """测试获取提示字符串成功"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)
        result = prompt_service.get_prompt(prompt["id"])
        assert isinstance(result, str)

    def test_get_prompt_openai_success(self, prompt_service, db_session, default_roles):
        """测试获取OpenAI格式提示成功"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)
        request = OpenAIRequest(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "test"}],
        )
        result = prompt_service.get_prompt(prompt["id"], output_format="openai")
        assert "messages" in result

    def test_get_prompt_missing_variable(
        self, prompt_service, db_session, default_roles
    ):
        """测试获取提示缺少变量"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content with {{required_variable}}",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)
        with pytest.raises(InvalidDataException):
            prompt_service.get_prompt(
                prompt["id"], substitutions={"missing": "value"}
            )

    def test_get_prompt_with_principles(
        self, prompt_service, db_session, default_roles
    ):
        """测试获取带原则的提示"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)

        # 首先创建一个原则提示
        principle_prompt_data = {
            "name": "test_principle",
            "description": "Test principle",
            "content": "Test principle content",
            "role_id": role.id,
            "tags": ["principle"],
        }
        principle_prompt = prompt_service.create_prompt(principle_prompt_data)
        
        # 创建客户端
        client = LLMClient(
            name="test_client", 
            description="Test client"
        )
        db_session.add(client)
        db_session.flush()
        
        # 创建客户端原则关联
        principle = ClientPrinciple(
            client_id=client.id,
            principle_prompt_id=principle_prompt["id"],
            priority=1
        )
        db_session.add(principle)
        db_session.commit()

        request = OpenAIRequest(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "test"}],
        )
        result = prompt_service.get_prompt(
            prompt["id"], client_id=client.id, output_format="openai"
        )
        assert "messages" in result

    def test_search_prompts_by_tags_v2(self, prompt_service, db_session, default_roles):
        """测试按标签搜索提示v2"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["search_test"],
        }
        prompt_service.create_prompt(prompt_data)

        results = prompt_service.search_prompts_by_tags_v2(tags=["search_test"])
        assert len(results["prompts"]) >= 1

    def test_search_prompts_by_role_v2(self, prompt_service, db_session, default_roles):
        """测试按角色搜索提示v2"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt_service.create_prompt(prompt_data)

        results = prompt_service.search_prompts_by_role_v2(role_name=role.name)
        assert len(results["prompts"]) >= 1

    def test_search_prompts_semantic_search_v2(
        self, prompt_service, db_session, default_roles
    ):
        """测试语义搜索提示v2"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt_service.create_prompt(prompt_data)

        results = prompt_service.search_prompts_semantic_search_v2(query="test")
        assert isinstance(results, dict)
        assert "prompts" in results

    def test_get_prompt_with_client_principles(
        self, prompt_service, db_session, default_roles
    ):
        """测试获取带客户端原则的提示"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)

        # 首先创建一个原则提示
        principle_prompt_data = {
            "name": "test_principle_2",
            "description": "Test principle 2",
            "content": "Test principle content 2",
            "role_id": role.id,
            "tags": ["principle"],
        }
        principle_prompt = prompt_service.create_prompt(principle_prompt_data)
        
        # 创建客户端
        client = LLMClient(
            name="test_client_2", 
            description="Test client 2"
        )
        db_session.add(client)
        db_session.flush()
        
        # 创建客户端原则关联
        principle = ClientPrinciple(
            client_id=client.id,
            principle_prompt_id=principle_prompt["id"],
            priority=1
        )
        db_session.add(principle)
        db_session.commit()

        request = OpenAIRequest(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "test"}],
        )
        result = prompt_service.get_prompt(
            prompt["id"], client_id=client.id, output_format="openai"
        )
        assert "messages" in result


class TestEmbeddingProvider:
    def test_get_embedding_provider_ollama(self):
        """测试Ollama提供者"""
        provider = get_embedding_provider("nomic-embed-text")
        assert isinstance(provider, OllamaEmbeddingProvider)

    def test_get_embedding_provider_invalid(self):
        """测试无效模型"""
        with pytest.raises(ValueError):
            get_embedding_provider("invalid_model")

    @patch.object(
        OllamaEmbeddingProvider,
        "__init__",
        lambda self, base_url, model: None,
    )
    def test_ollama_generate_embedding(self):
        """测试Ollama生成嵌入"""
        with patch("langchain_community.embeddings.OllamaEmbeddings") as mock_ollama:
            mock_embeddings = MagicMock()
            mock_embeddings.embed_query.return_value = [0.1, 0.2, 0.3]
            mock_ollama.return_value = mock_embeddings

            from app.services import OllamaEmbeddingProvider

            provider = OllamaEmbeddingProvider(
                "http://localhost:11434", "nomic-embed-text"
            )
            result = provider.generate_embedding("test text")
            assert result == [0.1, 0.2, 0.3]

    def test_ollama_embed_documents(self):
        """测试Ollama批量嵌入文档"""
        with patch("langchain_community.embeddings.OllamaEmbeddings") as mock_ollama:
            mock_embeddings = MagicMock()
            mock_embeddings.embed_documents.return_value = [
                [0.1, 0.2],
                [0.3, 0.4],
            ]
            mock_ollama.return_value = mock_embeddings

            from app.services import OllamaEmbeddingProvider

            provider = OllamaEmbeddingProvider(
                "http://localhost:11434", "nomic-embed-text"
            )
            result = provider.embed_documents(["text1", "text2"])
            assert result == [[0.1, 0.2], [0.3, 0.4]]
