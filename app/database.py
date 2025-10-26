"""
数据库连接管理
支持SQLite、PostgreSQL和Supabase，使用连接池
"""

from contextlib import contextmanager
from typing import Generator, Optional

from loguru import logger
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool, QueuePool

from app.config import settings
from app.models import Base, Role


class Database:
    """数据库管理类"""

    def __init__(self, db_url: Optional[str] = None):
        """
        初始化数据库管理器

        Args:
            db_url: 数据库连接URL，如果为None则从settings获取
        """
        self.database_url = db_url or settings.get_database_url()

        # 判断数据库类型
        self.is_sqlite = self.database_url.startswith("sqlite")
        self.is_postgres = self.database_url.startswith("postgresql")

        # 创建引擎
        self.engine = self._create_engine()

        # 创建会话工厂
        self.SessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self.engine
        )

        # 初始化数据库
        self.create_tables()
        self._init_default_roles()

    def _create_engine(self) -> Engine:
        """创建数据库引擎"""

        engine_kwargs = {
            "echo": settings.database_echo,
        }

        if self.is_sqlite:
            # SQLite配置
            engine_kwargs.update(
                {
                    "connect_args": {
                        "check_same_thread": False,  # 允许多线程
                        "timeout": settings.db_pool_timeout,
                    },
                    "poolclass": (
                        NullPool
                        if self.database_url == "sqlite:///:memory:"
                        else QueuePool
                    ),
                }
            )

            # 如果不是内存数据库，添加连接池配置
            if self.database_url != "sqlite:///:memory:":
                engine_kwargs.update(
                    {
                        "pool_size": settings.db_pool_size,
                        "max_overflow": settings.db_max_overflow,
                        "pool_timeout": settings.db_pool_timeout,
                        "pool_recycle": settings.db_pool_recycle,
                    }
                )

        elif self.is_postgres:
            # PostgreSQL/Supabase配置
            engine_kwargs.update(
                {
                    "poolclass": QueuePool,
                    "pool_size": settings.db_pool_size,
                    "max_overflow": settings.db_max_overflow,
                    "pool_timeout": settings.db_pool_timeout,
                    "pool_recycle": settings.db_pool_recycle,
                    "pool_pre_ping": True,  # 连接前检查连接是否有效
                }
            )

        engine = create_engine(self.database_url, **engine_kwargs)

        # SQLite特殊配置：启用外键约束和sqlite-vec扩展
        if self.is_sqlite:

            @event.listens_for(engine, "connect")
            def set_sqlite_pragma(dbapi_conn, connection_record):
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")  # 启用WAL模式提高并发
                # 加载sqlite-vec扩展（确保已安装sqlite-vec.so）
                try:
                    cursor.execute("SELECT load_extension('sqlite-vec')")
                    logger.info("sqlite-vec扩展加载成功")
                except Exception as e:
                    logger.warning(f"加载sqlite-vec扩展失败（可能未安装）: {e}")
                cursor.close()

        elif self.is_postgres:
            # Supabase/PostgreSQL特殊配置：启用pgvector扩展
            @event.listens_for(engine, "connect")
            def set_postgres_extensions(dbapi_conn, connection_record):
                try:
                    cursor = dbapi_conn.cursor()
                    cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
                    cursor.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")  # 可选：全文搜索
                    cursor.close()
                    logger.info("pgvector扩展加载成功")
                except Exception as e:
                    logger.warning(f"加载pgvector扩展失败: {e}")

        return engine

    def create_tables(self):
        """创建所有表（如果不存在）"""
        try:
            Base.metadata.create_all(bind=self.engine)
            logger.info("数据库表创建/检查完成")
        except Exception as e:
            logger.error(f"数据库表创建失败: {e}")
            raise

    def _init_default_roles(self):
        """初始化预设角色"""
        default_roles = [
            {
                "name": "system",
                "description": "System message that sets behavior",
                "is_system": True,
            },
            {"name": "user", "description": "User/Human message", "is_system": True},
            {
                "name": "assistant",
                "description": "AI assistant message",
                "is_system": True,
            },
            {
                "name": "principle",
                "description": "Principle/guideline prompt",
                "is_system": True,
            },
            {
                "name": "function",
                "description": "Function calling message",
                "is_system": True,
            },
            {"name": "tool", "description": "Tool usage message", "is_system": True},
        ]

        session = self.get_session()
        try:
            for role_data in default_roles:
                # 检查角色是否已存在
                existing = session.query(Role).filter_by(name=role_data["name"]).first()
                if not existing:
                    role = Role(**role_data)
                    session.add(role)

            session.commit()
            logger.info("预设角色初始化成功")
        except Exception as e:
            session.rollback()
            logger.warning(f"预设角色初始化失败（可能已存在）: {e}")
        finally:
            session.close()

    @contextmanager
    def get_session_context(self) -> Generator[Session, None, None]:
        """
        获取数据库会话（上下文管理器）

        使用示例:
            with db.get_session_context() as session:
                result = session.query(Model).all()
        """
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"数据库会话错误: {e}")
            raise
        finally:
            session.close()

    def get_session(self) -> Session:
        """
        获取新的数据库会话（需要手动管理）

        注意：使用此方法需要手动调用 session.close()
        """
        return self.SessionLocal()

    def close(self):
        """关闭数据库连接"""
        if self.engine:
            self.engine.dispose()
            logger.info("数据库连接已关闭")

    def check_connection(self) -> bool:
        """检查数据库连接是否正常"""
        try:
            with self.get_session_context() as session:
                session.execute(text("SELECT 1"))
                # Supabase/PostgreSQL: 测试pgvector扩展
                if self.is_postgres:
                    session.execute(text("SELECT '[1,2]'::vector"))
            return True
        except Exception as e:
            logger.error(f"数据库连接检查失败: {e}")
            return False


# 全局数据库实例
db = Database()
