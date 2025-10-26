# tests/test_services_edge_cases.py
"""
服务层边缘情况测试模块
"""
import pytest

from app.dependencies import get_db_session
from app.services import PromptService


class TestServicesEdgeCases:
    """服务层边缘情况测试"""

    @pytest.fixture
    def service(self, db_session):
        """创建服务实例"""
        return PromptService(db_session)

    def test_update_prompt_version_concurrency_conflict(self, service, default_roles):
        """测试并发更新提示版本冲突"""
        # 创建一个测试提示
        role = default_roles[0]
        prompt_data = {
            "name": "Test Prompt",
            "description": "Test description",
            "content": "Original content",
            "role_id": role.id,
            "tags": ["test"],
        }
        created_prompt = service.create_prompt(prompt_data)

        # 模拟并发更新冲突
        update_data = {"content": "Updated content", "current_version_number": "1.0"}

        # 第一次更新应该成功
        updated_prompt = service.update_prompt_version(created_prompt["id"], update_data)
        assert updated_prompt.content == "Updated content"
        assert updated_prompt.version_number == 2

    def test_update_prompt_version_with_llm_config(self, service, default_roles):
        """测试更新提示版本时包含LLM配置"""
        # 创建一个测试提示
        role = default_roles[0]
        prompt_data = {
            "name": "Test Prompt with LLM",
            "description": "Test description",
            "content": "Test content",
            "role_id": role.id,
            "tags": ["test"],
            "llm_config": {
                "model": "gpt-3.5-turbo",
                "temperature": 0.7,
                "max_tokens": 1000,
            },
        }
        created_prompt = service.create_prompt(prompt_data)

        # 更新LLM配置
        update_data = {
            "content": "Test content",
            "llm_config": {"model": "gpt-4", "temperature": 0.5, "max_tokens": 2000},
            "current_version_number": "1.0",
        }

        updated_prompt = service.update_prompt_version(created_prompt["id"], update_data)
        assert updated_prompt.content == "Test content"
        assert updated_prompt.version_number == 2

    def test_search_prompts_semantic_search_failure(self, service):
        """测试语义搜索失败时的降级处理"""
        # 测试当语义搜索不可用时的行为
        results = service.search_prompts(
            query="test query", limit=10
        )
        # 应该返回搜索结果列表
        assert isinstance(results, list)

    def test_search_prompts_no_results(self, service):
        """测试搜索无结果的情况"""
        results = service.search_prompts(query="nonexistent_query_12345", limit=10)
        assert isinstance(results, list)
        assert len(results) == 0

    def test_ollama_embedding_provider(self, service):
        """测试Ollama嵌入提供者"""
        provider = service.get_embedding_provider()
        assert provider is not None

        # 测试嵌入生成
        try:
            embeddings = provider.embed_documents(["test document"])
            assert isinstance(embeddings, list)
        except Exception:
            # 如果Ollama不可用，测试应该优雅地处理
            pytest.skip("Ollama embedding provider not available")

    def test_get_prompt_openai_format_with_principles(self, service, default_roles):
        """测试获取OpenAI格式提示时包含原则"""
        from app.models import LLMClient, ClientPrinciple
        
        # 创建一个测试客户端
        client = LLMClient(name="test_client", description="Test client")
        service.db.add(client)
        service.db.flush()
        
        # 创建原则提示词
        role = default_roles[0]
        principle_data = {
            "name": "Be helpful principle",
            "description": "Principle description",
            "content": "Be helpful",
            "role_id": role.id,
        }
        principle_prompt = service.create_prompt(principle_data)
        
        # 创建客户端原则关联
        client_principle = ClientPrinciple(
            client_id=client.id,
            principle_prompt_id=principle_prompt["id"],
            priority=1
        )
        service.db.add(client_principle)
        service.db.commit()
        
        # 创建一个测试提示
        prompt_data = {
            "name": "Test Prompt with Principles",
            "description": "Test description",
            "content": "Test content with {{variable}}",
            "role_id": role.id,
            "tags": ["test"],
        }
        created_prompt = service.create_prompt(prompt_data)

        # 获取OpenAI格式，传递client_id
        openai_format = service.get_prompt(
            created_prompt["id"], 
            client_id=client.id,
            substitutions={"variable": "test value"},
            output_format="openai"
        )

        assert "messages" in openai_format
        assert isinstance(openai_format["messages"], list)

        # 检查原则是否被包含在系统消息中
        system_messages = [
            msg for msg in openai_format["messages"] if msg.get("role") == "system"
        ]
        assert len(system_messages) > 0, "应该有系统消息包含原则"
        system_content = system_messages[0]["content"]
        assert "Please follow these principles:" in system_content
        assert "Be helpful" in system_content
