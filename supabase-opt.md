### 高优先级修改（核心数据库/模型）

<DOCUMENT filename="config.py">
"""
配置管理模块
优化：添加Supabase支持；环境变量优先级已由Pydantic BaseSettings处理 (.env > 默认)
"""
from typing import Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置"""

    # 数据库配置
    database_type: str = "sqlite"  # "sqlite", "postgresql", "supabase"
    database_url: str = "sqlite:///./prompts.db"

    # PostgreSQL配置（当database_type为postgresql时使用）
    postgres_host: Optional[str] = None
    postgres_port: int = 5432
    postgres_user: Optional[str] = None
    postgres_password: Optional[str] = None
    postgres_database: Optional[str] = None

    # Supabase配置（当database_type为supabase时使用）
    supabase_url: Optional[str] = None  # e.g., "postgresql://postgres:[YOUR-PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres"

    # 数据库连接池配置
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 3600
    database_echo: bool = False

    # 日志配置
    log_level: str = "INFO"
    log_file: Optional[str] = "logs/app.log"
    log_rotation: str = "1 day"
    log_retention: str = "30 days"

    # Ollama配置
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "nomic-embed-text"

    # 向量搜索配置
    embedding_dimension: int = 768

    # Redis缓存配置（优化：用于热门embedding缓存）
    redis_url: Optional[str] = None  # e.g., "redis://localhost:6379"
    redis_expire: int = 3600  # 缓存过期时间（秒）

    # API配置
    api_title: str = "Prompt Management Platform"
    api_description: str = "智能Prompt管理平台API"
    api_version: str = "1.0.0"

    # 服务器配置
    server_host: str = "0.0.0.0"
    server_port: int = 8000
    server_workers: int = 1
    environment: str = "development"  # "development" 或 "production"

    # 搜索权重配置
    search_weight_semantic: float = 0.2
    search_weight_tag: float = 0.2
    search_weight_fulltext: float = 0.6

    # 动态搜索limit（优化：性能调整）
    search_semantic_limit: int = 20  # 降低从50到20

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

    def get_database_url(self) -> str:
        """根据配置生成数据库URL"""
        if self.database_type == "sqlite":
            return self.database_url
        elif self.database_type == "postgresql":
            if not all([self.postgres_host, self.postgres_user, self.postgres_password, self.postgres_database]):
                raise ValueError("PostgreSQL配置不完整")
            return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_database}"
        elif self.database_type == "supabase":
            if not self.supabase_url:
                raise ValueError("Supabase URL配置不完整")
            return self.supabase_url
        else:
            raise ValueError(f"不支持的数据库类型: {self.database_type}")


# 全局配置实例
settings = Settings()
</DOCUMENT>

<DOCUMENT filename="database.py">
"""
数据库连接管理
支持SQLite、PostgreSQL和Supabase，使用连接池
"""
from contextlib import contextmanager
from typing import Generator

from loguru import logger
from sqlalchemy import create_engine, event, Engine, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool, NullPool
from sqlalchemy.dialects.postgresql import ARRAY

from app.config import settings
from app.models import Base, Role


class Database:
    """数据库管理类"""

    def __init__(self, db_url: str = None):
        """
        初始化数据库管理器

        Args:
            db_url: 数据库连接URL，如果为None则从settings获取
        """
        self.database_url = db_url or settings.get_database_url()

        # 判断数据库类型
        self.is_sqlite = self.database_url.startswith('sqlite')
        self.is_postgres = self.database_url.startswith('postgresql')

        # 创建引擎
        self.engine = self._create_engine()

        # 创建会话工厂
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine
        )

        # 初始化数据库
        self.create_tables()
        self._init_default_roles()

    def _create_engine(self) -> Engine:
        """创建数据库引擎"""

        engine_kwargs = {
            'echo': settings.database_echo,
        }

        if self.is_sqlite:
            # SQLite配置
            engine_kwargs.update({
                'connect_args': {
                    'check_same_thread': False,  # 允许多线程
                    'timeout': settings.db_pool_timeout
                },
                'poolclass': NullPool if self.database_url == 'sqlite:///:memory:' else QueuePool,
            })

            # 如果不是内存数据库，添加连接池配置
            if self.database_url != 'sqlite:///:memory:':
                engine_kwargs.update({
                    'pool_size': settings.db_pool_size,
                    'max_overflow': settings.db_max_overflow,
                    'pool_timeout': settings.db_pool_timeout,
                    'pool_recycle': settings.db_pool_recycle,
                })

            # SQLite特殊配置：启用外键约束和sqlite-vec扩展
            @event.listens_for(self.engine, "connect")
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
            # PostgreSQL/Supabase配置
            engine_kwargs.update({
                'poolclass': QueuePool,
                'pool_size': settings.db_pool_size,
                'max_overflow': settings.db_max_overflow,
                'pool_timeout': settings.db_pool_timeout,
                'pool_recycle': settings.db_pool_recycle,
                'pool_pre_ping': True,  # 连接前检查连接是否有效
            })

            # Supabase/PostgreSQL特殊配置：启用pgvector扩展
            @event.listens_for(self.engine, "connect")
            def set_postgres_extensions(dbapi_conn, connection_record):
                cursor = dbapi_conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                cursor = dbapi_conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))  # 可选：全文搜索
                logger.info("pgvector扩展加载成功")

        engine = create_engine(self.database_url, **engine_kwargs)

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
            {"name": "system", "description": "System message that sets behavior", "is_system": True},
            {"name": "user", "description": "User/Human message", "is_system": True},
            {"name": "assistant", "description": "AI assistant message", "is_system": True},
            {"name": "principle", "description": "Principle/guideline prompt", "is_system": True},
            {"name": "function", "description": "Function calling message", "is_system": True},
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
                if self.database_url.startswith('postgresql'):
                    session.execute(text("SELECT '[1,2]'::vector"))
            return True
        except Exception as e:
            logger.error(f"数据库连接检查失败: {e}")
            return False


# 全局数据库实例
db = Database()
</DOCUMENT>

<DOCUMENT filename="models.py">
"""
数据库模型定义
使用SQLAlchemy ORM，支持SQLite/PostgreSQL/Supabase (pgvector)
"""
import json
from datetime import datetime
from typing import List, Optional, Dict, Any

from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey,
    Table, ARRAY, Float
)
from sqlalchemy.orm import relationship, declarative_base, backref
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import ARRAY as PG_ARRAY, VECTOR

from app.config import settings


Base = declarative_base()


class TimestampMixin(object):
    """时间戳混合类"""
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class Role(Base, TimestampMixin):
    """角色表"""
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_system = Column(Boolean, default=False)

    prompts = relationship("Prompt", backref="role")


class Tag(Base, TimestampMixin):
    """标签表"""
    __tablename__ = "tags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)

    prompts = relationship("Prompt", secondary="prompt_tags", back_populates="tags")


# 多对多关联表
prompt_tags = Table(
    "prompt_tags",
    Base.metadata,
    Column("prompt_id", Integer, ForeignKey("prompts.id"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id"), primary_key=True)
)


class Prompt(Base, TimestampMixin):
    """Prompt主表"""
    __tablename__ = "prompts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False, index=True)
    description = Column(Text, nullable=True)  # 用于语义搜索
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    is_deleted = Column(Boolean, default=False)  # 软删除
    version_number = Column(Integer, default=1)  # 乐观锁

    role = relationship("Role", backref="prompts")
    tags = relationship("Tag", secondary=prompt_tags, back_populates="prompts")
    versions = relationship("PromptVersion", backref="prompt", cascade="all, delete-orphan")
    version_increment = relationship("VersionAutoIncrement", backref="prompt", uselist=False)
    embeddings = relationship("PromptEmbedding", backref="prompt", cascade="all, delete-orphan")


class VersionAutoIncrement(Base, TimestampMixin):
    """版本自动递增表"""
    __tablename__ = "version_auto_increments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id"), unique=True, nullable=False)
    major_version = Column(Integer, default=1)
    minor_version = Column(Integer, default=0)


class PromptVersion(Base, TimestampMixin):
    """Prompt版本表"""
    __tablename__ = "prompt_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id"), nullable=False)
    version = Column(String(20), nullable=False, index=True)
    content = Column(Text, nullable=False)
    change_log = Column(Text, nullable=False)
    placeholders = Column(Text, nullable=True)  # JSON字符串
    is_latest = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    target_client_id = Column(Integer, ForeignKey("llm_clients.id"), nullable=True)
    version_number = Column(Integer, default=1)  # 乐观锁
    created_by = Column(String(100), default="system")

    llm_configs = relationship("LLMConfig", backref="prompt_version", cascade="all, delete-orphan")


class LLMConfig(Base, TimestampMixin):
    """LLM配置表（独立）"""
    __tablename__ = "llm_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    prompt_version_id = Column(Integer, ForeignKey("prompt_versions.id"), nullable=False)
    config_name = Column(String(50), default="default", index=True)
    model = Column(String(100), nullable=True)
    temperature = Column(Float, default=0.7)
    max_tokens = Column(Integer, default=1000)
    top_p = Column(Float, default=1.0)
    top_k = Column(Integer, default=50)
    frequency_penalty = Column(Float, default=0.0)
    presence_penalty = Column(Float, default=0.0)
    stop = Column(Text, nullable=True)  # JSON or string
    other_params = Column(Text, nullable=True)  # JSON扩展参数


class LLMClient(Base, TimestampMixin):
    """LLM客户端表"""
    __tablename__ = "llm_clients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    api_format = Column(String(50), default="openai")  # openai, anthropic等

    principles = relationship("ClientPrinciple", backref="client")


class ClientPrinciple(Base, TimestampMixin):
    """客户端-原则多对多表"""
    __tablename__ = "client_principles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("llm_clients.id"), nullable=False)
    principle_prompt_id = Column(Integer, ForeignKey("prompts.id"), nullable=False)
    priority = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)

    # 复合索引
    __table_args__ = (
        {"postgresql_index": True},
    )


class PromptEmbedding(Base, TimestampMixin):
    """Prompt嵌入向量表"""
    __tablename__ = "prompt_embeddings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id"), nullable=False, unique=True)
    embedding = Column(VECTOR(settings.embedding_dimension)) if settings.database_type != "sqlite" else Column(Text)  # pgvector or base64
    content_hash = Column(String(64), nullable=False)
    dimension = Column(Integer, default=settings.embedding_dimension)
    model = Column(String(100), default=settings.ollama_model)

    # pgvector索引
    __table_args__ = (
        {"postgresql_index": True},
    )
</DOCUMENT>

### 中优先级修改（嵌入/服务/测试）

<DOCUMENT filename="embedding.py">
# --- START OF FILE embedding_service.py (OPTIMIZED FOR SUPABASE) ---
"""
向量嵌入服务模块
- 使用LangChain与Ollama交互
- 优化了搜索逻辑，利用数据库进行向量查询（SQLite-vec / pgvector）
- 添加抽象接口支持多提供者
"""
import base64
import hashlib
import numpy as np
from typing import List

from loguru import logger
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import VECTOR

from app.config import settings
from app.models import PromptEmbedding
from app.providers import EmbeddingProvider, get_embedding_provider  # 从providers导入抽象和factory


class EmbeddingService:
    """向量嵌入服务"""

    def __init__(self):
        try:
            # 使用factory获取提供者
            self.provider = get_embedding_provider(settings.ollama_model)
            logger.info(f"初始化嵌入服务: 模型 {settings.ollama_model}")
        except Exception as e:
            logger.error(f"初始化嵌入服务失败: {e}")
            raise

    def generate_embedding(self, text: str) -> List[float]:
        """生成文本的向量嵌入"""
        try:
            embedding = self.provider.generate_embedding(text)
            logger.debug(f"生成嵌入向量，维度: {len(embedding)}")
            return embedding
        except Exception as e:
            logger.error(f"生成嵌入向量失败: {e}")
            raise

    def generate_content_hash(self, content: str) -> str:
        """生成内容的哈希值"""
        return hashlib.sha256(content.encode('utf-8')).hexdigest()

    def embedding_to_base64(self, embedding: List[float]) -> str:
        """将嵌入向量转换为Base64字符串 (SQLite fallback)"""
        np_array = np.array(embedding, dtype=np.float32)
        return base64.b64encode(np_array.tobytes()).decode('utf-8')

    def embedding_to_vector(self, embedding: List[float]) -> str:
        """将嵌入向量转换为pgvector格式 (PostgreSQL/Supabase)"""
        return f"[{','.join(map(str, embedding))}]"

    def update_prompt_embedding(self, session: Session, prompt_id: int, description: str) -> None:
        """
        创建或更新Prompt的嵌入向量。
        这是一个 'upsert' (update or insert) 操作。
        """
        if not description:
            logger.warning(f"Prompt {prompt_id} 没有描述，跳过嵌入向量生成")
            return

        content_hash = self.generate_content_hash(description)

        existing_embedding = session.query(PromptEmbedding).filter_by(prompt_id=prompt_id).first()

        if existing_embedding and existing_embedding.content_hash == content_hash:
            logger.debug(f"Prompt {prompt_id} 的嵌入向量已是最新")
            return

        try:
            embedding = self.generate_embedding(description)
            
            if settings.database_type == "sqlite":
                embedding_b64 = self.embedding_to_base64(embedding)
                embedding_value = embedding_b64
            else:  # PostgreSQL/Supabase
                embedding_value = self.embedding_to_vector(embedding)

            if existing_embedding:
                existing_embedding.embedding = embedding_value
                existing_embedding.content_hash = content_hash
                existing_embedding.dimension = len(embedding)
                existing_embedding.model = settings.ollama_model
                logger.info(f"更新Prompt {prompt_id} 的嵌入向量")
            else:
                new_embedding = PromptEmbedding(
                    prompt_id=prompt_id,
                    embedding=embedding_value,
                    content_hash=content_hash,
                    dimension=len(embedding),
                    model=settings.ollama_model
                )
                session.add(new_embedding)
                logger.info(f"创建Prompt {prompt_id} 的嵌入向量")

            # session.commit() # 让调用者决定何时提交
        except Exception as e:
            logger.error(f"更新Prompt {prompt_id} 嵌入向量失败: {e}")
            session.rollback()  # 回滚本次失败的操作
            raise

    def search_similar_prompts(self, session: Session, query: str, limit: int = 10) -> List[tuple]:
        """
        【优化点】使用数据库（sqlite-vec / pgvector）直接进行语义搜索。
        这避免了将所有向量加载到内存中，性能和扩展性都大大提高。
        """
        try:
            query_embedding = self.generate_embedding(query)

            if settings.database_type == "sqlite":
                # SQLite-vec查询
                sql_query = text(
                    """
                    SELECT prompt_id, distance
                    FROM prompt_embeddings
                    WHERE vec_search(embedding, :query_embedding)
                    ORDER BY distance LIMIT :limit
                    """
                )
                result = session.execute(
                    sql_query,
                    {
                        "query_embedding": np.array(query_embedding, dtype=np.float32).tobytes(),
                        "limit": limit
                    }
                ).fetchall()
            else:
                # pgvector查询 (Supabase/PostgreSQL)
                sql_query = text(
                    """
                    SELECT prompt_id, embedding <=> :query_embedding::vector AS distance
                    FROM prompt_embeddings
                    ORDER BY distance ASC
                    LIMIT :limit
                    """
                )
                result = session.execute(
                    sql_query,
                    {
                        "query_embedding": f"[{','.join(map(str, query_embedding))}]",
                        "limit": limit
                    }
                ).fetchall()

            # 距离越小越相似，我们需要将其转换为相似度分数 (0-1)
            # 这里的转换是示例，可以根据距离的范围调整
            similarities = []
            for prompt_id, distance in result:
                similarity = 1 / (1 + distance)  # 示例转换公式
                similarities.append((prompt_id, similarity))

            return similarities

        except Exception as e:
            logger.error(f"数据库语义搜索失败: {e}. 请确保 'prompt_embeddings' 是一个向量表。")
            return []


# 全局嵌入服务实例 - 保持延迟初始化代理
class _EmbeddingServiceProxy:
    def __init__(self):
        self._instance = None

    def _get_instance(self):
        if self._instance is None:
            self._instance = EmbeddingService()
        return self._instance

    def __getattr__(self, name):
        return getattr(self._get_instance(), name)


embedding_service = _EmbeddingServiceProxy()
</DOCUMENT>

<DOCUMENT filename="services.py">
"""
服务层 - 业务逻辑实现
优化：更多事务管理；动态搜索limit；LLMClient api_format影响渲染；Embedding更新钩子；结构化日志
"""
import json
import re
from abc import ABC, abstractmethod
from typing import List, Dict, Optional, Union, Any, Tuple
import redis  # 假设已安装redis-py

from loguru import logger
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session, joinedload

from app.embedding import embedding_service, EmbeddingProvider
from app.exceptions import (
    PromptNotFoundException, VersionNotFoundException,
    ConcurrencyException, InvalidDataException
)
from app.models import (
    Prompt, PromptVersion, LLMConfig, Tag, Role,
    VersionAutoIncrement, PromptTag, LLMClient, ClientPrinciple
)
from app.schemas import OpenAIRequest, LLMConfigResponse
from app.config import settings


class PromptService:
    """Prompt管理服务"""

    def __init__(self, session: Session):
        self.session = session
        self.redis_client = None
        if settings.redis_url:
            self.redis_client = redis.from_url(settings.redis_url)
            logger.info("Redis缓存初始化", extra={"event": "redis_init"})

    def _cache_embedding(self, prompt_id: int, embedding: str, expire: int = None):
        """缓存embedding（优化：性能）"""
        if self.redis_client:
            expire = expire or settings.redis_expire
            self.redis_client.setex(f"embedding:{prompt_id}", expire, embedding)
            logger.debug("Embedding缓存", extra={"prompt_id": prompt_id, "expire": expire})

    # ============= 辅助方法（优化：结构化日志） =============

    def _get_or_create_tags(self, tag_names: List[str]) -> List[Tag]:
        """获取或创建标签对象，保持原始顺序并去除重复"""
        unique_names = []
        seen = set()
        for name in tag_names:
            if name not in seen:
                unique_names.append(name)
                seen.add(name)
        
        existing_tags = self.session.query(Tag).filter(Tag.name.in_(unique_names)).all()
        existing_tags_dict = {tag.name: tag for tag in existing_tags}
        
        tags = []
        for name in unique_names:
            if name in existing_tags_dict:
                tags.append(existing_tags_dict[name])
            else:
                new_tag = Tag(name=name)
                tags.append(new_tag)
                self.session.add(new_tag)

        logger.debug("标签处理", extra={"tags": unique_names, "new_count": len(unique_names) - len(existing_tags)})
        return tags

    def _get_role_by_name(self, role_name: str) -> Role:
        """根据名称获取角色"""
        if not role_name or not role_name.strip():
            raise InvalidDataException("角色名称不能为空")
        role = self.session.query(Role).filter_by(name=role_name).first()
        if not role:
            raise InvalidDataException(f"角色 '{role_name}' 不存在")
        return role

    def _extract_placeholders(self, content: str) -> List[str]:
        """从内容中提取占位符"""
        pattern = r'\{(\w+)\}'
        return re.findall(pattern, content)

    def _render_content(self, content: str, variables: Dict[str, str]) -> str:
        """渲染内容，替换占位符"""
        required_placeholders = set(self._extract_placeholders(content))
        provided_variables = set(variables.keys()) if variables else set()
        
        missing_variables = required_placeholders - provided_variables
        if missing_variables:
            raise InvalidDataException(f"缺少必需的变量: {', '.join(sorted(missing_variables))}")
        
        rendered = content
        for key, value in variables.items():
            placeholder = f"{{{key}}}"
            rendered = rendered.replace(placeholder, str(value))
        return rendered

    def _build_openai_request(self, rendered_content: str, role: str, principles: List[str], config: Optional[LLMConfigResponse], api_format: str) -> OpenAIRequest:
        """构建OpenAI标准请求格式（优化：根据api_format适配）"""
        messages = [{"role": role, "content": rendered_content}]
        
        # 添加原则作为system messages
        for principle in principles:
            messages.insert(0, {"role": "system", "content": principle})
        
        openai_data = {
            "model": config.model if config and config.model else "gpt-3.5-turbo",
            "messages": messages,
            "stream": False,
        }
        
        # 合并LLM配置参数
        if config:
            openai_data.update({
                "temperature": config.temperature,
                "max_tokens": config.max_tokens,
                "top_p": config.top_p,
                "top_k": config.top_k,
                "frequency_penalty": config.frequency_penalty,
                "presence_penalty": config.presence_penalty,
                "stop": config.stop,
            })
        
        # 根据api_format适配（优化：扩展性）
        if api_format == "anthropic":
            # 示例：转换为Anthropic格式
            openai_data["messages"] = [{"role": "user" if role == "user" else "assistant", "content": rendered_content}]
        
        return OpenAIRequest(**openai_data)

    # ============= 角色管理 =============

    def create_role(self, name: str, description: Optional[str] = None) -> Role:
        """创建自定义角色"""
        existing = self.session.query(Role).filter_by(name=name).first()
        if existing:
            raise InvalidDataException(f"角色 '{name}' 已存在")

        role = Role(name=name, description=description, is_system=False)
        self.session.add(role)
        self.session.commit()
        logger.info("角色创建", extra={"event": "create_role", "name": name, "id": role.id})
        return role

    def list_roles(self, include_system: bool = True) -> List[Role]:
        """列出所有角色"""
        query = self.session.query(Role)
        if not include_system:
            query = query.filter_by(is_system=False)
        roles = query.all()
        logger.debug("角色列表", extra={"count": len(roles), "include_system": include_system})
        return roles

    # ============= Prompt CRUD（优化：更多事务，钩子） =============

    def create_prompt(self, data: Dict) -> Prompt:
        """创建一个新的Prompt及其第一个版本（优化：事务嵌套，Embedding钩子）"""
        required_fields = ['name', 'role_name', 'content', 'change_log']
        if not all(field in data for field in required_fields):
            raise InvalidDataException("缺少必需字段")

        # 1. 获取角色
        role = self._get_role_by_name(data['role_name'])

        # 2. 开启事务（优化：嵌套事务确保原子性）
        with self.session.begin_nested():
            # 3. 创建Prompt主记录
            new_prompt = Prompt(
                name=data['name'],
                description=data.get('description'),
                role_id=role.id
            )

            # 4. 处理标签
            if 'tags' in data and data['tags']:
                new_prompt.tags = self._get_or_create_tags(data['tags'])

            self.session.add(new_prompt)
            self.session.flush()  # 获取ID

            # 5. 创建初始版本
            version_data = {
                'content': data['content'],
                'change_log': data['change_log'],
                'version': '1.0',
                'placeholders': json.dumps(self._extract_placeholders(data['content'])),
                'prompt_id': new_prompt.id,
                'target_client_id': data.get('target_client_id'),
                'created_by': data.get('created_by', 'system')
            }
            initial_version = PromptVersion(**version_data)
            initial_version.is_latest = True
            initial_version.is_active = True
            new_prompt.versions.append(initial_version)
            self.session.add(initial_version)

            # 6. 初始化版本递增记录
            version_inc = VersionAutoIncrement(prompt_id=new_prompt.id)
            self.session.add(version_inc)

            # 7. 生成嵌入钩子（优化：after_create）
            if new_prompt.description:
                embedding_service.update_prompt_embedding(self.session, new_prompt.id, new_prompt.description)
                # 缓存（优化）
                self._cache_embedding(new_prompt.id, "cached_embedding_placeholder")  # 实际embedding_b64

        self.session.commit()
        logger.info("Prompt创建", extra={"event": "create_prompt", "id": new_prompt.id, "name": new_prompt.name})
        return new_prompt

    def get_prompt_details(self, prompt_id: int) -> schemas.PromptResponse:
        """获取Prompt详细信息，确保过滤is_deleted=False"""
        prompt = self.session.query(Prompt).options(
            joinedload(Prompt.role),
            joinedload(Prompt.tags),
            joinedload(Prompt.versions).joinedload(PromptVersion.llm_configs)
        ).filter_by(id=prompt_id, is_deleted=False).one_or_none()
        
        if not prompt:
            raise PromptNotFoundException(f"Prompt {prompt_id} 不存在或已被删除")

        latest_version = next((v for v in prompt.versions if v.is_latest and v.is_active), None)
        if not latest_version:
            raise VersionNotFoundException(f"Prompt {prompt_id} 无有效最新版本")

        details = schemas.PromptResponse.model_validate({
            'id': prompt.id,
            'name': prompt.name,
            'description': prompt.description,
            'role': prompt.role.name,
            'tags': [tag.name for tag in prompt.tags],
            'latest_version': latest_version,
            'created_at': prompt.created_at,
            'updated_at': prompt.updated_at
        })
        logger.debug("Prompt详情获取", extra={"prompt_id": prompt_id})
        return details

    def soft_delete_prompt(self, prompt_id: int) -> None:
        """软删除Prompt：设置is_deleted=True（优化：事务）"""
        with self.session.begin():
            prompt = self.session.query(Prompt).filter_by(id=prompt_id).one_or_none()
            if not prompt:
                raise PromptNotFoundException(f"Prompt {prompt_id} 不存在")

            prompt.is_deleted = True
            self.session.commit()
        logger.info("Prompt软删除", extra={"event": "soft_delete_prompt", "prompt_id": prompt_id})

    def get_prompt(self, prompt_id: int, version: Optional[str] = None, client_id: Optional[int] = None,
                   substitutions: Dict[str, str] = {}, output_format: str = "string", config_name: str = "default") -> Union[str, OpenAIRequest]:
        """
        获取并渲染Prompt，支持不同输出格式（优化：api_format适配）。
        """
        # 获取Prompt和版本（过滤is_deleted和is_active）
        prompt_query = self.session.query(Prompt).options(
            joinedload(Prompt.role),
            joinedload(Prompt.versions)
        ).filter_by(id=prompt_id, is_deleted=False)

        prompt = prompt_query.one_or_none()
        if not prompt:
            raise PromptNotFoundException(f"Prompt {prompt_id} 不存在或已被删除")

        # 获取客户端api_format（优化：扩展性）
        api_format = "openai"
        if client_id:
            client = self.session.query(LLMClient).filter_by(id=client_id).first()
            if client:
                api_format = client.api_format or "openai"

        # 获取版本
        target_version = None
        with self.session.begin_nested():
            if version:
                target_version = prompt.versions.filter_by(version=version, is_active=True).one_or_none()
                if not target_version:
                    raise VersionNotFoundException(f"版本 {version} 不存在或已停用")
            else:
                target_version = prompt.versions.filter_by(is_latest=True, is_active=True).one_or_none()
                if not target_version:
                    raise VersionNotFoundException(f"无有效最新版本")

            # 渲染内容
            rendered_content = self._render_content(target_version.content, substitutions)

            # 添加原则（如果指定客户端）
            principles = []
            if client_id:
                client_principles = self.session.query(ClientPrinciple).options(
                    joinedload(ClientPrinciple.principle_prompt)
                ).filter_by(client_id=client_id, is_active=True).order_by(ClientPrinciple.priority.desc()).all()
                
                for cp in client_principles:
                    if cp.principle_prompt and cp.principle_prompt.role.name == "principle":
                        # 获取原则的最新版本内容
                        principle_version = cp.principle_prompt.versions.filter_by(is_latest=True, is_active=True).first()
                        if principle_version:
                            principles.append(principle_version.content)

            # 获取LLM配置
            config = None
            version_config = target_version.llm_configs.filter_by(config_name=config_name).first()
            if version_config:
                config = LLMConfigResponse.from_orm(version_config)

            if output_format == "string":
                return rendered_content
            elif output_format == "openai":
                return self._build_openai_request(rendered_content, prompt.role.name, principles, config, api_format)
            else:
                raise InvalidDataException(f"不支持的输出格式: {output_format}")

    def update_prompt_version(self, prompt_id: int, data: Dict) -> PromptVersion:
        """更新Prompt版本，支持乐观锁检查（优化：事务嵌套，Embedding钩子）"""
        required_fields = ['content', 'change_log']
        if not all(field in data for field in required_fields):
            raise InvalidDataException("缺少必需字段: content, change_log")

        with self.session.begin():
            prompt = self.session.query(Prompt).filter_by(id=prompt_id, is_deleted=False).one_or_none()
            if not prompt:
                raise PromptNotFoundException(f"Prompt {prompt_id} 不存在或已被删除")

            # 乐观锁检查：如果提供了当前版本号
            current_version_number = data.get('current_version_number')
            if current_version_number is not None:
                latest_version = prompt.versions.filter_by(is_latest=True, is_active=True).one_or_none()
                if latest_version and latest_version.version_number != current_version_number:
                    raise ConcurrencyException(f"版本冲突: 当前版本号 {latest_version.version_number} 与预期 {current_version_number} 不匹配")

            # 版本号处理
            version_type = data.get('version_type', 'minor')
            if re.match(r'^\d+\.\d+$', version_type):  # 如果是'x.x'格式，直接使用
                new_version = version_type
                inc_record = prompt.version_increment
            else:  # 自动递增
                inc_record = prompt.version_increment
                if version_type == 'major':
                    inc_record.major_version += 1
                    inc_record.minor_version = 0
                    new_version = f"{inc_record.major_version}.0"
                else:  # minor
                    inc_record.minor_version += 1
                    new_version = f"{inc_record.major_version}.{inc_record.minor_version}"

            with self.session.begin_nested():
                # 停用旧最新版本
                for v in prompt.versions:
                    if v.is_latest:
                        v.is_latest = False

                # 创建新版本
                new_version_obj = PromptVersion(
                    prompt_id=prompt_id,
                    version=new_version,
                    content=data['content'],
                    change_log=data['change_log'],
                    placeholders=json.dumps(self._extract_placeholders(data['content'])),
                    target_client_id=data.get('target_client_id'),
                    created_by=data.get('created_by', 'system'),
                    version_number=1  # 新版本从1开始，或继承+1
                )
                new_version_obj.is_latest = True
                new_version_obj.is_active = True
                prompt.versions.append(new_version_obj)
                self.session.add(new_version_obj)

                # 更新LLM配置（如果提供）
                if 'llm_config' in data:
                    config_data = data['llm_config']
                    new_config = LLMConfig(
                        prompt_version_id=new_version_obj.id,
                        config_name=config_data.get('config_name', 'default'),
                        **{k: v for k, v in config_data.items() if k != 'config_name'}
                    )
                    new_version_obj.llm_configs.append(new_config)
                    self.session.add(new_config)

                # 更新Prompt的updated_at
                prompt.updated_at = func.now()

                # 更新嵌入钩子（优化：after_update）
                if prompt.description:
                    embedding_service.update_prompt_embedding(self.session, prompt_id, prompt.description)
                    self._cache_embedding(prompt_id, "cached_embedding_placeholder")

            self.session.commit()
            logger.info("Prompt版本更新", extra={"event": "update_prompt_version", "prompt_id": prompt_id, "new_version": new_version})
            return new_version_obj

    def search_prompts(self, query: str, tags: Optional[List[str]] = None, role: Optional[str] = None, limit: int = 20) -> List[Dict]:
        """搜索Prompts，确保过滤is_deleted=False（优化：动态limit）"""
        semantic_limit = settings.search_semantic_limit  # 动态调整

        base_query = self.session.query(Prompt).options(
            joinedload(Prompt.role),
            joinedload(Prompt.tags),
            joinedload(Prompt.versions)
        ).filter_by(is_deleted=False)

        if role:
            base_query = base_query.join(Prompt.role).filter(Role.name == role)

        final_scores: Dict[int, float] = {}

        # 1. 全文检索 (60%)
        if query.strip():
            text_match_prompts = base_query.filter(
                or_(
                    Prompt.name.ilike(f"%{query}%"),
                    Prompt.description.ilike(f"%{query}%")
                )
            ).all()
            logger.debug("全文检索", extra={"event": "search_fulltext", "count": len(text_match_prompts)})

            for prompt in text_match_prompts:
                name_match = query.lower() in (prompt.name or "").lower()
                desc_match = query.lower() in (prompt.description or "").lower()

                text_score = 0
                if name_match:
                    text_score += 1.0
                if desc_match:
                    text_score += 0.5

                final_scores[prompt.id] = final_scores.get(prompt.id, 0) + (
                        text_score * settings.search_weight_fulltext)
        else:
            # 空查询时返回所有未删除的Prompt
            all_prompts = base_query.all()
            for prompt in all_prompts:
                final_scores[prompt.id] = 0.1

        # 2. 标签匹配 (20%)
        if tags:
            tag_query = self.session.query(
                PromptTag.prompt_id,
                func.count(PromptTag.tag_id).label('match_count')
            ).join(Tag).filter(
                Tag.name.in_(tags)
            ).group_by(PromptTag.prompt_id)

            tag_matches = tag_query.all()
            logger.debug("标签匹配", extra={"event": "search_tags", "count": len(tag_matches)})

            for prompt_id, match_count in tag_matches:
                tag_score = match_count / len(tags)
                final_scores[prompt_id] = final_scores.get(prompt_id, 0) + (tag_score * settings.search_weight_tag)

        # 3. 语义搜索 (20%)（优化：动态limit）
        if query.strip():
            try:
                semantic_results = embedding_service.search_similar_prompts(
                    self.session, query, limit=semantic_limit
                )
                logger.debug("语义搜索", extra={"event": "search_semantic", "count": len(semantic_results)})

                if semantic_results:
                    max_similarity = max(sim for _, sim in semantic_results)
                    for prompt_id, similarity in semantic_results:
                        if max_similarity > 0:
                            normalized_score = similarity / max_similarity
                            final_scores[prompt_id] = final_scores.get(prompt_id, 0) + (
                                    normalized_score * settings.search_weight_semantic)
            except Exception as e:
                logger.warning("语义搜索失败", extra={"error": str(e)})

        # 4. 排序并获取结果
        if not final_scores:
            logger.info("搜索无结果", extra={"query": query})
            return []

        sorted_prompt_ids = sorted(final_scores.keys(), key=lambda x: final_scores[x], reverse=True)[:limit]

        # 5. 获取详细信息（优化：事务）
        with self.session.begin_nested():
            results = base_query.options(
                joinedload(Prompt.role),
                joinedload(Prompt.tags),
                joinedload(Prompt.versions).joinedload(PromptVersion.llm_configs)
            ).filter(Prompt.id.in_(sorted_prompt_ids)).all()

            # 保持排序
            results_dict = {r.id: r for r in results}
            sorted_results = [results_dict[pid] for pid in sorted_prompt_ids if pid in results_dict]

            logger.info("搜索完成", extra={"event": "search_complete", "total": len(sorted_results), "query": query})
            return [
                {
                    "id": p.id,
                    "name": p.name,
                    "description": p.description,
                    "role": p.role.name,
                    "tags": [tag.name for tag in p.tags],
                    "latest_version": next(
                        (v.version for v in p.versions if v.is_latest and v.is_active),
                        None
                    ),
                    "score": round(final_scores[p.id], 4)
                }
                for p in sorted_results
            ]

    def get_client(self, client_name: str) -> Optional[LLMClient]:
        """根据名称获取客户端"""
        client = self.session.query(LLMClient).filter_by(name=client_name).one_or_none()
        if client:
            logger.debug("客户端获取", extra={"client_name": client_name})
        return client

    # ============= 统计功能 =============

    def get_statistics(self) -> Dict[str, Any]:
        """获取系统统计信息"""
        total_prompts = self.session.query(Prompt).filter_by(is_deleted=False).count()
        total_versions = self.session.query(PromptVersion).filter_by(is_active=True).count()
        total_tags = self.session.query(Tag).count()
        total_clients = self.session.query(LLMClient).count()

        # 按角色统计Prompt数量
        prompts_by_role = self.session.query(
            Role.name,
            func.count(Prompt.id)
        ).join(Prompt).filter(
            Prompt.is_deleted == False
        ).group_by(Role.name).all()

        stats = {
            "total_prompts": total_prompts,
            "total_versions": total_versions,
            "total_tags": total_tags,
            "total_clients": total_clients,
            "prompts_by_role": dict(prompts_by_role)
        }
        logger.debug("统计获取", extra={"stats": stats})
        return stats


# ============= Embedding 抽象接口（从services移出，但保留） =============
from abc import ABC, abstractmethod
from typing import List

class EmbeddingProvider(ABC):
    """嵌入提供者抽象接口"""
    
    @abstractmethod
    def generate_embedding(self