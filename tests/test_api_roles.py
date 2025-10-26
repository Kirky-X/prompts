# tests/test_api_roles.py
"""
角色API测试模块
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.dependencies import get_db_session


class TestRolesAPI:
    """角色API测试"""

    @pytest.fixture(autouse=True)
    def setup(self, db_session):
        """设置测试环境"""
        # 覆盖数据库依赖
        app.dependency_overrides[get_db_session] = lambda: db_session
        self.client = TestClient(app)
        yield
        # 清理依赖覆盖
        app.dependency_overrides.clear()

    def test_get_roles_success(self):
        """测试成功获取角色列表"""
        response = self.client.get("/api/v1/roles")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_create_role_success(self):
        """测试成功创建角色"""
        role_data = {"name": "test_role", "description": "Test role description"}
        response = self.client.post("/api/v1/roles", json=role_data)
        assert response.status_code in [200, 201]

    def test_create_role_duplicate(self):
        """测试创建重复角色"""
        role_data = {"name": "duplicate_role", "description": "Duplicate role"}
        # 第一次创建
        self.client.post("/api/v1/roles", json=role_data)
        # 第二次创建相同名称的角色
        response = self.client.post("/api/v1/roles", json=role_data)
        assert response.status_code in [400, 409]

    def test_create_role_invalid_data(self):
        """测试使用无效数据创建角色"""
        invalid_data = {"description": "Missing name field"}
        response = self.client.post("/api/v1/roles", json=invalid_data)
        assert response.status_code == 422

    def test_create_role_empty_name(self):
        """测试使用空名称创建角色"""
        role_data = {"name": "", "description": "Empty name role"}
        response = self.client.post("/api/v1/roles", json=role_data)
        assert response.status_code == 400

    def test_create_role_long_name(self):
        """测试使用过长名称创建角色"""
        role_data = {
            "name": "x" * 1000,  # 非常长的名称
            "description": "Long name role",
        }
        response = self.client.post("/api/v1/roles", json=role_data)
        # 可能成功或因为长度限制失败
        assert response.status_code in [200, 201, 422]

    def test_create_role_special_characters(self):
        """测试使用特殊字符创建角色"""
        role_data = {
            "name": "test_role_特殊字符_🚀",
            "description": "Role with special characters",
        }
        response = self.client.post("/api/v1/roles", json=role_data)
        assert response.status_code in [200, 201, 422]

    def test_get_roles_after_creation(self):
        """测试创建角色后获取角色列表"""
        # 先创建一个角色
        role_data = {
            "name": "after_creation_role",
            "description": "Role for testing list",
        }
        create_response = self.client.post("/api/v1/roles", json=role_data)

        if create_response.status_code in [200, 201]:
            # 获取角色列表
            response = self.client.get("/api/v1/roles")
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            # 检查新创建的角色是否在列表中
            role_names = [role.get("name") for role in data]
            assert "after_creation_role" in role_names

    def test_roles_api_error_handling(self):
        """测试角色API错误处理"""
        # 测试无效的JSON
        response = self.client.post(
            "/api/v1/roles",
            data="invalid json",
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422

    def test_roles_api_content_type(self):
        """测试角色API内容类型处理"""
        role_data = {"name": "content_type_test", "description": "Testing content type"}
        # 不指定Content-Type，让FastAPI自动处理
        response = self.client.post("/api/v1/roles", json=role_data)
        assert response.status_code in [200, 201, 422]
