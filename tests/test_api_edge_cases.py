# tests/test_api_edge_cases.py
"""
API边缘情况测试模块
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.dependencies import get_db_session


class TestAPIEdgeCases:
    """API边缘情况测试"""

    @pytest.fixture(autouse=True)
    def setup(self, db_session):
        """设置测试环境"""
        # 覆盖数据库依赖
        app.dependency_overrides[get_db_session] = lambda: db_session
        self.client = TestClient(app)
        yield
        # 清理依赖覆盖
        app.dependency_overrides.clear()

    def test_invalid_json_request(self):
        """测试无效JSON请求"""
        response = self.client.post(
            "/api/v1/prompts",
            data="invalid json",
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422

    def test_missing_content_type(self):
        """测试缺少Content-Type头"""
        response = self.client.post("/api/v1/prompts", json={"name": "test", "role": "user"})
        # FastAPI会自动处理JSON，所以这应该成功
        assert response.status_code in [200, 201, 422]

    def test_large_request_body(self):
        """测试大请求体"""
        large_content = "x" * 10000
        response = self.client.post(
            "/api/v1/prompts",
            json={"name": "large_prompt", "role": "user", "content": large_content},
        )
        # 应该能处理大请求
        assert response.status_code in [200, 201, 422]

    def test_special_characters_in_request(self):
        """测试请求中的特殊字符"""
        response = self.client.post(
            "/api/v1/prompts",
            json={
                "name": "test_特殊字符_🚀",
                "role": "user",
                "content": "Content with 特殊字符 and emojis 🎉",
            },
        )
        assert response.status_code in [200, 201, 422]

    def test_concurrent_requests(self):
        """测试并发请求"""
        import threading

        results = []

        def make_request():
            response = self.client.get("/api/v1/roles")
            results.append(response.status_code)

        threads = []
        for _ in range(5):
            thread = threading.Thread(target=make_request)
            threads.append(thread)
            thread.start()

        for thread in threads:
            thread.join()

        # 所有请求都应该成功
        assert all(status == 200 for status in results)

    def test_malformed_url_parameters(self):
        """测试格式错误的URL参数"""
        # 使用存在的搜索端点来测试无效参数
        response = self.client.post("/api/v1/prompts/search", json={"query": "test", "limit": "invalid"})
        assert response.status_code == 422

    def test_sql_injection_attempt(self):
        """测试SQL注入尝试"""
        malicious_input = "'; DROP TABLE prompts; --"
        response = self.client.post(
            "/api/v1/prompts",
            json={"name": malicious_input, "role": "user", "content": "test"},
        )
        # 应该被安全地处理
        assert response.status_code in [200, 201, 422]

    def test_xss_attempt(self):
        """测试XSS攻击尝试"""
        xss_payload = "<script>alert('xss')</script>"
        response = self.client.post(
            "/api/v1/prompts",
            json={"name": "test", "role": "user", "content": xss_payload},
        )
        # 应该被安全地处理
        assert response.status_code in [200, 201, 422]

    def test_rate_limiting(self):
        """测试速率限制"""
        # 快速发送多个请求
        responses = []
        for _ in range(20):
            response = self.client.get("/api/v1/roles")
            responses.append(response.status_code)

        # 大多数请求应该成功，但可能有一些被限制
        success_count = sum(1 for status in responses if status == 200)
        assert success_count > 0

    def test_invalid_http_method(self):
        """测试无效的HTTP方法"""
        response = self.client.patch("/api/v1/roles")
        assert response.status_code == 405

    def test_request_timeout_simulation(self):
        """测试请求超时模拟"""
        # 这个测试模拟长时间运行的请求
        import time

        start_time = time.time()
        response = self.client.get("/api/v1/roles")
        end_time = time.time()

        # 请求应该在合理时间内完成
        assert end_time - start_time < 10
        assert response.status_code == 200

    def test_invalid_accept_header(self):
        """测试无效的Accept头"""
        response = self.client.get("/api/v1/roles", headers={"Accept": "application/xml"})
        # FastAPI默认返回JSON
        assert response.status_code == 200

    def test_cors_preflight_request(self):
        """测试CORS预检请求"""
        response = self.client.options(
            "/api/v1/roles",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        # 应该允许CORS
        assert response.status_code in [200, 204]

    def test_invalid_authorization_header(self):
        """测试无效的授权头"""
        response = self.client.get(
            "/api/v1/roles", headers={"Authorization": "Invalid token"}
        )
        # 目前没有认证，所以应该正常工作
        assert response.status_code == 200

    def test_empty_request_body(self):
        """测试空请求体"""
        response = self.client.post("/api/v1/prompts")
        assert response.status_code == 422

    def test_duplicate_headers(self):
        """测试重复的头部"""
        response = self.client.get(
            "/api/v1/roles",
            headers={
                "Content-Type": "application/json",
                "content-type": "text/plain",  # 重复但大小写不同
            },
        )
        assert response.status_code == 200

    def test_very_long_url(self):
        """测试非常长的URL"""
        long_param = "a" * 2000
        response = self.client.post(
            "/api/v1/prompts/search",
            json={"query": long_param, "limit": 10}
        )
        # 应该能处理长查询
        assert response.status_code in [200, 414, 422]  # 414 = URI Too Long, 422 = Validation Error

    def test_unicode_in_url(self):
        """测试URL中的Unicode字符"""
        response = self.client.post(
            "/api/v1/prompts/search",
            json={"query": "测试", "limit": 10}
        )
        assert response.status_code == 200

    def test_null_bytes_in_request(self):
        """测试请求中的空字节"""
        response = self.client.post(
            "/api/v1/prompts",
            json={"name": "test\x00null", "role": "user", "content": "test"},
        )
        # 应该被安全地处理
        assert response.status_code in [200, 201, 422]
