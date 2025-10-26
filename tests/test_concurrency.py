"""
并发测试：连接池和多线程session
使用threading测试db_session并发
"""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.models import Role


def test_db_session_concurrency(test_database):
    """测试多线程session使用（连接池）"""

    def create_role(database, name):
        with database.get_session_context() as session:
            role = Role(name=name)
            session.add(role)
            session.commit()

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [
            executor.submit(create_role, test_database, f"thread_role_{i}")
            for i in range(5)
        ]
        for future in futures:
            try:
                future.result()
            except Exception as e:
                pytest.fail(f"并发错误: {e}")

    # 验证角色创建
    with test_database.get_session_context() as session:
        roles = session.query(Role).filter(Role.name.like("thread_role_%")).count()
        assert roles == 5
