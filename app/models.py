"""
数据模型定义
包含所有数据库表的SQLAlchemy模型定义
"""

import json
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.ext.declarative import declarative_base, DeclarativeMeta
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

# 导入pgvector支持
try:
    from sqlalchemy.dialects.postgresql import VECTOR
except ImportError:
    VECTOR = None

from app.config import settings

Base: DeclarativeMeta = declarative_base()


class TimestampMixin:
    """时间戳混入类"""

    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Role(Base, TimestampMixin):  # type: ignore
    """角色表"""

    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True, index=True)
    description = Column(Text)
    is_system = Column(Boolean, default=False, nullable=False)

    # 关系
    prompts = relationship("Prompt", back_populates="role")

    def __repr__(self):
        return f"<Role(id={self.id}, name='{self.name}')>"


class Prompt(Base, TimestampMixin):  # type: ignore
    """提示词表"""

    __tablename__ = "prompts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False, unique=True)
    description = Column(Text)
    role_id = Column(
        Integer, ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    is_deleted = Column(Boolean, default=False, nullable=False, index=True)
    version = Column(Integer, default=1, nullable=False)  # 乐观锁版本号

    # 关系
    role = relationship("Role", back_populates="prompts")
    versions = relationship(
        "PromptVersion", back_populates="prompt", cascade="all, delete-orphan"
    )
    tags = relationship("Tag", secondary="prompt_tags", back_populates="prompts")
    embedding = relationship(
        "PromptEmbedding",
        back_populates="prompt",
        uselist=False,
        cascade="all, delete-orphan",
    )
    version_increment = relationship(
        "VersionAutoIncrement",
        back_populates="prompt",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index(
            "idx_prompts_name_active", "name", postgresql_where=is_deleted.is_(False)
        ),
        Index("idx_prompts_role", "role_id"),
    )

    def __repr__(self):
        return f"<Prompt(id={self.id}, name='{self.name}')>"

    def to_dict(self, include_content=True):
        """转换为字典格式"""
        result = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "role_id": self.role_id,
            "role_name": self.role.name if self.role else None,
            "tags": [tag.name for tag in self.tags],
            "version": self.version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "is_deleted": self.is_deleted is not False,
        }
        if include_content and hasattr(self, "content"):
            result["content"] = self.content
        return result

    def to_openai_format(
        self, variables: Optional[dict] = None, client_id: Optional[str] = None
    ) -> dict:
        """转换为OpenAI API格式"""
        messages = []

        # 添加系统消息（如果有原则）
        if hasattr(self, "principles") and self.principles:
            system_content = "Please follow these principles:\n" + "\n".join(
                f"- {principle}" for principle in self.principles
            )
            messages.append({"role": "system", "content": system_content})

        # 渲染内容
        content = getattr(self, "content", "")
        if variables:
            for key, value in variables.items():
                content = content.replace(f"{{{{{key}}}}}", str(value))

        # 添加角色消息
        if self.role and self.role.name.lower() in ["user", "assistant", "system"]:
            messages.append({"role": self.role.name.lower(), "content": content})
        else:
            messages.append({"role": "user", "content": content})

        result = {"messages": messages}

        # 添加LLM配置
        if hasattr(self, "llm_config") and self.llm_config:
            result.update(self.llm_config)

        return result

    def get_embedding_vector(self) -> list:
        """获取嵌入向量"""
        if hasattr(self, "embedding_vector") and self.embedding_vector:
            return json.loads(self.embedding_vector)
        return []

    def update_embedding(self, embedding: list):
        """更新嵌入向量"""
        if hasattr(self, "embedding_vector"):
            self.embedding_vector = json.dumps(embedding)
        if hasattr(self, "embedding_updated_at"):
            self.embedding_updated_at = datetime.utcnow()


class PromptVersion(Base, TimestampMixin):  # type: ignore
    """提示词版本表"""

    __tablename__ = "prompt_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    prompt_id = Column(
        Integer, ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False
    )
    version = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    change_log = Column(Text)
    placeholders = Column(Text)  # JSON格式
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    is_latest = Column(Boolean, default=False, nullable=False)
    target_client_id = Column(
        Integer, ForeignKey("llm_clients.id", ondelete="SET NULL")
    )
    created_by = Column(String(100))
    version_number = Column(Integer, default=1, nullable=False)  # 乐观锁版本号

    # 关系
    prompt = relationship("Prompt", back_populates="versions")
    target_client = relationship("LLMClient")
    llm_configs = relationship(
        "LLMConfig", back_populates="prompt_version", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("prompt_id", "version", name="uq_prompt_version"),
        Index("idx_versions_prompt_latest", "prompt_id", "is_latest", "is_active"),
        Index("idx_versions_prompt_version", "prompt_id", "version"),
    )

    def __repr__(self):
        return (
            f"<PromptVersion(id={self.id}, prompt_id={self.prompt_id}, "
            f"version='{self.version}')>"
        )


class LLMConfig(Base, TimestampMixin):  # type: ignore
    """LLM配置表"""

    __tablename__ = "llm_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    prompt_version_id = Column(
        Integer, ForeignKey("prompt_versions.id", ondelete="CASCADE"), nullable=False
    )
    config_name = Column(String(100), default="default", nullable=False)
    model = Column(String(100))
    temperature = Column(Float)
    max_tokens = Column(Integer)
    top_p = Column(Float)
    top_k = Column(Integer)
    frequency_penalty = Column(Float)
    presence_penalty = Column(Float)
    stop = Column(Text)  # JSON数组格式
    other_params = Column(Text)  # JSON格式
    version_number = Column(Integer, default=1, nullable=False)  # 乐观锁版本号

    # 关系
    prompt_version = relationship("PromptVersion", back_populates="llm_configs")

    __table_args__ = (
        UniqueConstraint("prompt_version_id", "config_name", name="uq_version_config"),
        Index("idx_configs_version", "prompt_version_id"),
    )

    def __repr__(self):
        return (
            f"<LLMConfig(id={self.id}, version_id={self.prompt_version_id}, "
            f"name='{self.config_name}')>"
        )


class Tag(Base, TimestampMixin):  # type: ignore
    """标签表"""

    __tablename__ = "tags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True, index=True)
    description = Column(Text)

    # 关系
    prompts = relationship("Prompt", secondary="prompt_tags", back_populates="tags")

    def __repr__(self):
        return f"<Tag(id={self.id}, name='{self.name}')>"


class PromptTag(Base):  # type: ignore
    """提示词标签关联表"""

    __tablename__ = "prompt_tags"

    prompt_id = Column(
        Integer, ForeignKey("prompts.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id = Column(
        Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    )
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    __table_args__ = (
        Index("idx_prompt_tags_tag", "tag_id"),
        Index("idx_prompt_tags_prompt", "prompt_id"),
    )

    def __repr__(self):
        return f"<PromptTag(prompt_id={self.prompt_id}, tag_id={self.tag_id})>"


class LLMClient(Base, TimestampMixin):  # type: ignore
    """LLM客户端表"""

    __tablename__ = "llm_clients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True, index=True)
    description = Column(Text)
    api_format = Column(String(50))

    # 关系
    principles = relationship(
        "ClientPrinciple", back_populates="client", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<LLMClient(id={self.id}, name='{self.name}')>"


class ClientPrinciple(Base, TimestampMixin):  # type: ignore
    """客户端原则表"""

    __tablename__ = "client_principles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(
        Integer, ForeignKey("llm_clients.id", ondelete="CASCADE"), nullable=False
    )
    principle_prompt_id = Column(
        Integer, ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False
    )
    priority = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    # 关系
    client = relationship("LLMClient", back_populates="principles")
    principle_prompt = relationship("Prompt")

    __table_args__ = (
        UniqueConstraint(
            "client_id", "principle_prompt_id", name="uq_client_principle"
        ),
        Index("idx_client_principles_client", "client_id", "priority"),
        Index("idx_client_principles_principle", "principle_prompt_id"),
    )

    def __repr__(self):
        return (
            f"<ClientPrinciple(client_id={self.client_id}, "
            f"principle_id={self.principle_prompt_id}, priority={self.priority})>"
        )


class PromptEmbedding(Base, TimestampMixin):  # type: ignore
    """Prompt嵌入向量表"""

    __tablename__ = "prompt_embeddings"

    prompt_id = Column(
        Integer, ForeignKey("prompts.id", ondelete="CASCADE"), primary_key=True
    )
    # 根据数据库类型选择合适的向量存储方式
    embedding = Column(
        VECTOR(settings.embedding_dimension) if VECTOR and settings.database_type in ["postgresql", "supabase"] 
        else Text, 
        nullable=False
    )  # pgvector for PostgreSQL/Supabase, Text for SQLite
    content_hash = Column(String(64), nullable=False, index=True)
    dimension = Column(Integer, nullable=False, default=settings.embedding_dimension)
    model = Column(String(100), default=settings.embedding_model)

    # 关系
    prompt = relationship("Prompt", back_populates="embedding")

    def __repr__(self):
        return (
            f"<PromptEmbedding(prompt_id={self.prompt_id}, "
            f"dimension={self.dimension})>"
        )


class VersionAutoIncrement(Base):  # type: ignore
    """版本自增表"""

    __tablename__ = "version_auto_increment"

    prompt_id = Column(
        Integer, ForeignKey("prompts.id", ondelete="CASCADE"), primary_key=True
    )
    major_version = Column(Integer, default=1, nullable=False)
    minor_version = Column(Integer, default=0, nullable=False)

    # 关系
    prompt = relationship("Prompt", back_populates="version_increment")

    def __repr__(self):
        return (
            f"<VersionAutoIncrement(prompt_id={self.prompt_id}, "
            f"version={self.major_version}.{self.minor_version})>"
        )

    __table_args__ = (
        Index("idx_version_auto_increment_prompt", "prompt_id"),
    )
