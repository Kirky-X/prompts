"""
测试API端点（使用TestClient）
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_create_prompt_api(client, default_roles):
    """测试创建Prompt API"""
    response = client.post(
        "/api/v1/prompts/",
        json={
            "name": "api_test_prompt",
            "role_name": "system",
            "content": "API test content",
            "change_log": "API initial",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "api_test_prompt"


def test_search_prompts_api(client, default_roles):
    """测试搜索API"""
    # 先创建prompt
    client.post(
        "/api/v1/prompts/",
        json={
            "name": "search_test",
            "role_name": "system",
            "content": "search content",
            "change_log": "test",
        },
    )
    response = client.post("/api/v1/prompts/search", json={"query": "search"})
    assert response.status_code == 200
    assert "prompts" in response.json()


def test_get_prompt_api(client, default_roles):
    """测试获取Prompt API"""
    create_resp = client.post(
        "/api/v1/prompts/",
        json={
            "name": "get_api_prompt",
            "role_name": "system",
            "content": "Get test",
            "change_log": "test",
        },
    )
    prompt_id = create_resp.json()["id"]
    response = client.get(f"/api/v1/prompts/{prompt_id}")
    assert response.status_code == 200
    assert "get_api_prompt" in response.json()["name"]


def test_render_prompt_api(client, default_roles):
    """测试渲染API"""
    create_resp = client.post(
        "/api/v1/prompts/",
        json={
            "name": "render_api",
            "role_name": "system",
            "content": "Hello {name}",
            "change_log": "test",
        },
    )
    prompt_id = create_resp.json()["id"]
    response = client.post(
        f"/api/v1/prompts/{prompt_id}/render",
        json={"variables": {"name": "World"}, "output_format": "string"},
    )
    assert response.status_code == 200
    assert "Hello World" in response.json()["rendered_content"]


def test_render_openai_format(client, default_roles):
    """测试OpenAI格式渲染"""
    create_resp = client.post(
        "/api/v1/prompts/",
        json={
            "name": "openai_render",
            "role_name": "system",
            "content": "You are AI",
            "change_log": "test",
        },
    )
    prompt_id = create_resp.json()["id"]
    response = client.post(
        f"/api/v1/prompts/{prompt_id}/render", json={"output_format": "openai"}
    )
    assert response.status_code == 200
    data = response.json()["rendered_content"]
    assert "model" in data
    assert "messages" in data


def test_update_version_api(client, default_roles):
    """测试更新版本API"""
    create_resp = client.post(
        "/api/v1/prompts/",
        json={
            "name": "update_api",
            "role_name": "system",
            "content": "v1",
            "change_log": "v1",
        },
    )
    prompt_id = create_resp.json()["id"]
    response = client.put(
        f"/api/v1/prompts/{prompt_id}/versions",
        json={"content": "v2", "change_log": "update"},
    )
    assert response.status_code == 201
    assert response.json()["content"] == "v2"


def test_delete_prompt_api(client, default_roles):
    """测试删除API"""
    create_resp = client.post(
        "/api/v1/prompts/",
        json={
            "name": "delete_api",
            "role_name": "system",
            "content": "delete test",
            "change_log": "test",
        },
    )
    prompt_id = create_resp.json()["id"]
    response = client.delete(f"/api/v1/prompts/{prompt_id}")
    assert response.status_code == 204

    get_resp = client.get(f"/api/v1/prompts/{prompt_id}")
    assert get_resp.status_code == 404


def test_health_check(client):
    """测试健康检查"""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
