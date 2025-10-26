"""
测试服务层最终覆盖率
"""

from unittest.mock import Mock, patch


class TestPromptServiceFinalCoverage:
    """测试提示服务的最终覆盖率"""

    def test_create_prompt_with_tags_coverage(
        self, prompt_service, db_session, default_roles
    ):
        """测试创建带标签的提示覆盖率"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt_tags",
            "description": "Test prompt with tags",
            "content": "Test content for tags",
            "role_name": role.name,
            "tags": ["tag1", "tag2", "tag3"],
        }

        result = prompt_service.create_prompt(prompt_data)
        assert len(result["tags"]) == 3
        assert "tag1" in result["tags"]

    def test_get_prompt_version_coverage(
        self, prompt_service, db_session, default_roles
    ):
        """测试获取提示版本覆盖率"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt_version",
            "description": "Test prompt version",
            "content": "Test content for version",
            "role_name": role.name,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)

        version = prompt_service.get_prompt_version(prompt["id"], version="1.0")
        assert version["version"] == "1.0"

    def test_soft_delete_prompt_coverage(
        self, prompt_service, db_session, default_roles
    ):
        """测试软删除提示覆盖率"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt_delete",
            "description": "Test prompt delete",
            "content": "Test content for delete",
            "role_name": role.name,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)

        result = prompt_service.soft_delete_prompt(prompt["id"])
        assert result is True

    def test_search_prompts_no_results_coverage(
        self, prompt_service, db_session, default_roles
    ):
        """测试搜索无结果覆盖率"""
        results = prompt_service.search_prompts(
            query="nonexistent_query_that_should_not_match_anything"
        )
        assert results == []

    def test_ollama_embedding_provider_coverage(self, db_session):
        """测试Ollama嵌入提供者覆盖率"""
        from app.services import OllamaEmbeddingProvider

        with patch("langchain_community.embeddings.OllamaEmbeddings") as mock_ollama:
            mock_instance = Mock()
            mock_instance.embed_documents.return_value = [[0.1, 0.2], [0.3, 0.4]]
            mock_ollama.return_value = mock_instance

            provider = OllamaEmbeddingProvider(
                model="nomic-embed-text", base_url="http://localhost:11434"
            )
            result = provider.embed_documents(["text1", "text2"])
            assert result == [[0.1, 0.2], [0.3, 0.4]]

    def test_get_statistics_coverage(self, prompt_service, db_session, default_roles):
        """测试获取统计信息覆盖率"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt_stats",
            "description": "Test prompt stats",
            "content": "Test content for statistics",
            "role_name": role.name,
            "tags": ["test"],
        }
        prompt_service.create_prompt(prompt_data)

        stats = prompt_service.get_statistics()
        assert "total_prompts" in stats
        assert stats["total_prompts"] >= 1

    def test_create_prompt_version_coverage(
        self, prompt_service, db_session, default_roles
    ):
        """测试创建提示版本覆盖率"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt_version_create",
            "description": "Test prompt version create",
            "content": "Initial version content",
            "role_name": role.name,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)

        version_data = {
            "content": "New version content",
            "change_log": "Version 2",
        }

        result = prompt_service.update_prompt_version(prompt["id"], version_data)
        assert result.version == "1.1"

    def test_update_prompt_coverage(self, prompt_service, db_session, default_roles):
        """测试更新提示版本覆盖率"""
        role = default_roles[0]
        prompt_data = {
            "name": "test_prompt_update",
            "description": "Test prompt update",
            "content": "Initial content for update test",
            "role_name": role.name,
            "tags": ["test"],
        }
        prompt = prompt_service.create_prompt(prompt_data)

        update_data = {
            "content": "Updated content for test",
            "change_log": "Updated version",
        }

        result = prompt_service.update_prompt_version(prompt["id"], update_data)
        assert result.content == "Updated content for test"
