"""
服务层 - 业务逻辑实现
优化：更多事务管理；动态搜索limit；LLMClient api_format影响渲染；Embedding更新钩子；结构化日志
"""

import re
from typing import Any, Dict, List, Optional, Union

import redis  # 假设已安装redis-py
from loguru import logger
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app import schemas
from app.config import settings
from app.exceptions import (
    ConcurrencyException,
    InvalidDataException,
    PromptNotFoundException,
    VersionNotFoundException,
)
from app.models import (
    ClientPrinciple,
    LLMClient,
    LLMConfig,
    Prompt,
    PromptTag,
    PromptVersion,
    Role,
    Tag,
    VersionAutoIncrement,
)
from app.providers import EmbeddingProvider
from app.schemas import LLMConfigResponse, OpenAIRequest


class PromptService:
    """提示词服务类"""

    def __init__(self, session: Session):
        self.db = session
        # 初始化Redis连接（如果配置了）
        if hasattr(settings, "redis_url") and settings.redis_url:
            self.redis = redis.from_url(settings.redis_url)
        else:
            self.redis = None

    def _cache_embedding(
        self, prompt_id: int, embedding: str, expire: Optional[int] = None
    ):
        """缓存embedding"""
        if self.redis:
            key = f"embedding:{prompt_id}"
            self.redis.set(key, embedding, ex=expire or 3600)

    def _get_cached_embedding(self, prompt_id: int) -> Optional[str]:
        """获取缓存的embedding"""
        if self.redis:
            return self.redis.get(f"embedding:{prompt_id}")
        return None

    def _get_or_create_tags(self, tag_names: List[str]) -> List[Tag]:
        """获取或创建标签"""
        tags = []
        for name in tag_names:
            tag = self.db.query(Tag).filter(Tag.name == name).first()
            if not tag:
                tag = Tag(name=name)
                self.db.add(tag)
                self.db.flush()
            tags.append(tag)
        return tags

    def _get_role_by_name(self, role_name: str) -> Role:
        """根据名称获取角色"""
        role = self.db.query(Role).filter(Role.name == role_name).first()
        if not role:
            raise InvalidDataException(f"角色不存在: {role_name}")
        return role

    def _extract_placeholders(self, content: str) -> List[str]:
        """提取内容中的占位符"""
        return re.findall(r"\{\{(\w+)\}\}", content)

    def _render_content(self, content: str, variables: Dict[str, str]) -> str:
        """渲染内容，替换占位符"""
        rendered = content
        for key, value in variables.items():
            placeholder = f"{{{key}}}"
            rendered = rendered.replace(placeholder, value)

        # 检查是否还有未替换的占位符
        remaining_placeholders = self._extract_placeholders(rendered)
        if remaining_placeholders:
            raise InvalidDataException(f"缺少变量: {', '.join(remaining_placeholders)}")

        return rendered

    def _build_openai_request(
        self,
        rendered_content: str,
        role: str,
        principles: List[str],
        config: Optional[LLMConfigResponse],
        api_format: str,
    ) -> OpenAIRequest:
        """构建OpenAI请求格式"""
        from app.schemas import OpenAIMessage

        messages = []
        if principles:
            messages.append(OpenAIMessage(role="system", content="\n".join(principles)))
        messages.append(
            OpenAIMessage(
                role=role.lower() if role else "user", content=rendered_content
            )
        )

        return OpenAIRequest(
            model=config.model if config and config.model else "gpt-3.5-turbo",
            messages=messages,
            temperature=config.temperature if config else 0.7,
            max_tokens=config.max_tokens if config else 1000,
            top_p=config.top_p if config else None,
            frequency_penalty=config.frequency_penalty if config else None,
            presence_penalty=config.presence_penalty if config else None,
        )

    def create_role(self, name: str, description: Optional[str] = None) -> Role:
        """创建角色"""
        # 验证名称不能为空
        if not name or not name.strip():
            raise InvalidDataException("角色名称不能为空")
        
        # 检查角色是否已存在
        existing_role = self.db.query(Role).filter(Role.name == name).first()
        if existing_role:
            raise InvalidDataException(f"角色 '{name}' 已存在")

        role = Role(name=name, description=description)
        self.db.add(role)
        self.db.commit()
        self.db.refresh(role)
        return role

    def list_roles(self, include_system: bool = True) -> List[Role]:
        """列出所有角色"""
        query = self.db.query(Role)
        if not include_system:
            query = query.filter(Role.is_system.is_(False))
        return query.all()

    def create_prompt(self, data: Dict) -> Dict[str, Any]:
        """创建提示词"""
        # 验证必需字段
        required_fields = ["name", "content"]
        for field in required_fields:
            if field not in data or not data[field]:
                raise InvalidDataException(f"缺少必需字段: {field}")

        # 验证角色字段 - 必须有 role_id 或 role_name 之一
        if "role_id" not in data and "role_name" not in data:
            raise InvalidDataException("缺少必需字段: role_id 或 role_name")

        # 获取角色
        if "role_name" in data:
            role = self._get_role_by_name(data["role_name"])
        else:
            role = self.db.query(Role).filter(Role.id == data["role_id"]).first()
            if not role:
                raise InvalidDataException(f"角色 ID {data['role_id']} 不存在")

        # 创建提示词
        prompt = Prompt(
            name=data["name"],
            description=data.get("description", ""),
            role_id=role.id,
        )

        self.db.add(prompt)
        self.db.flush()  # 获取prompt.id

        # 处理标签
        if "tags" in data and data["tags"]:
            tags = self._get_or_create_tags(data["tags"])
            for tag in tags:
                prompt_tag = PromptTag(prompt_id=prompt.id, tag_id=tag.id)
                self.db.add(prompt_tag)

        # 创建初始版本
        version = PromptVersion(
            prompt_id=prompt.id,
            version="1.0",  # 添加必需的version字段
            content=data["content"],
            version_number=1,
            is_latest=True,
            is_active=True,
            created_by=data.get("created_by", "system"),
        )
        self.db.add(version)

        # 创建版本自增记录
        version_increment = VersionAutoIncrement(
            prompt_id=prompt.id, major_version=1, minor_version=0
        )
        self.db.add(version_increment)

        self.db.commit()
        self.db.refresh(prompt)

        return {
            "id": prompt.id,
            "name": prompt.name,
            "description": prompt.description,
            "role": role.name,
            "tags": [tag.name for tag in prompt.tags],
            "version": "1.0",
            "created_at": prompt.created_at.isoformat(),
        }

    def get_prompt_details(self, prompt_id: int) -> Dict[str, Any]:
        """获取提示词详情"""
        prompt = (
            self.db.query(Prompt)
            .options(
                joinedload(Prompt.role),
                joinedload(Prompt.versions),
                joinedload(Prompt.tags),
            )
            .filter(Prompt.id == prompt_id, Prompt.is_deleted.is_(False))
            .first()
        )

        if not prompt:
            raise PromptNotFoundException(f"提示词 {prompt_id} 不存在")

        # 获取最新版本
        latest_version = next(
            (v for v in prompt.versions if v.is_latest and v.is_active), None
        )

        if not latest_version:
            raise VersionNotFoundException("没有可用的版本")

        # 构建符合 PromptResponse schema 的数据结构
        return {
            "id": prompt.id,
            "name": prompt.name,
            "description": prompt.description,
            "role": prompt.role.name if prompt.role else None,
            "tags": [tag.name for tag in prompt.tags],
            "latest_version": {
                "id": latest_version.id,
                "prompt_id": latest_version.prompt_id,
                "version": latest_version.version,
                "content": latest_version.content,
                "change_log": latest_version.change_log,
                "placeholders": self._extract_placeholders(latest_version.content),
                "is_active": latest_version.is_active,
                "is_latest": latest_version.is_latest,
                "target_client_id": latest_version.target_client_id,
                "created_by": latest_version.created_by,
                "version_number": latest_version.version_number,
                "llm_configs": []  # 可以后续添加
            },
            "created_at": prompt.created_at,
            "updated_at": prompt.updated_at,
        }

    def get_prompt_version(self, prompt_id: int, version: str = None) -> Dict[str, Any]:
        """获取提示词版本"""
        prompt = (
            self.db.query(Prompt)
            .options(joinedload(Prompt.versions))
            .filter(Prompt.id == prompt_id, Prompt.is_deleted.is_(False))
            .first()
        )

        if not prompt:
            raise PromptNotFoundException(f"提示词 {prompt_id} 不存在")

        # 获取指定版本或最新版本
        if version:
            prompt_version = next(
                (
                    v
                    for v in prompt.versions
                    if v.version == version and v.is_active
                ),
                None,
            )
            if not prompt_version:
                raise VersionNotFoundException(f"版本 {version} 不存在或已停用")
        else:
            prompt_version = next(
                (v for v in prompt.versions if v.is_latest and v.is_active), None
            )
            if not prompt_version:
                raise VersionNotFoundException("没有可用的版本")

        return {
            "id": prompt_version.id,
            "prompt_id": prompt_version.prompt_id,
            "version": prompt_version.version,
            "content": prompt_version.content,
            "change_log": prompt_version.change_log,
            "is_active": prompt_version.is_active,
            "is_latest": prompt_version.is_latest,
            "created_at": prompt_version.created_at.isoformat(),
            "updated_at": prompt_version.updated_at.isoformat(),
        }

    def soft_delete_prompt(self, prompt_id: int) -> bool:
        """软删除提示词"""
        prompt = (
            self.db.query(Prompt)
            .filter(Prompt.id == prompt_id, Prompt.is_deleted.is_(False))
            .first()
        )

        if not prompt:
            raise PromptNotFoundException(f"提示词 {prompt_id} 不存在")

        prompt.is_deleted = True  # type: ignore
        prompt.deleted_at = func.now()
        self.db.commit()
        return True

    def get_prompt(
        self,
        prompt_id: int,
        version: Optional[str] = None,
        client_id: Optional[int] = None,
        substitutions: Dict[str, str] = {},
        output_format: str = "string",
        config_name: str = "default",
    ) -> Union[str, OpenAIRequest]:
        """获取提示词内容"""
        # 获取提示词
        prompt = (
            self.db.query(Prompt)
            .options(joinedload(Prompt.role), joinedload(Prompt.versions))
            .filter(Prompt.id == prompt_id, Prompt.is_deleted.is_(False))
            .first()
        )

        if not prompt:
            raise PromptNotFoundException(f"提示词 {prompt_id} 不存在")

        # 获取指定版本或最新版本
        if version:
            prompt_version = next(
                (
                    v
                    for v in prompt.versions
                    if v.version == version and v.is_active
                ),
                None,
            )
            if not prompt_version:
                raise VersionNotFoundException(f"版本 {version} 不存在或已停用")
        else:
            prompt_version = next(
                (v for v in prompt.versions if v.is_latest and v.is_active), None
            )
            if not prompt_version:
                raise VersionNotFoundException("没有可用的版本")

        # 渲染内容
        rendered_content = self._render_content(prompt_version.content, substitutions)

        # 获取客户端原则
        principles = []
        if client_id:
            client_principles = (
                self.db.query(ClientPrinciple)
                .options(joinedload(ClientPrinciple.principle_prompt).joinedload(Prompt.versions))
                .filter(ClientPrinciple.client_id == client_id)
                .all()
            )
            for cp in client_principles:
                if cp.principle_prompt:
                    # 获取原则提示的最新版本内容
                    latest_version = next(
                        (v for v in cp.principle_prompt.versions if v.is_latest and v.is_active), 
                        None
                    )
                    if latest_version:
                        principles.append(latest_version.content)
                    else:
                        principles.append(cp.principle_prompt.name)

        # 获取LLM配置
        config = None
        if prompt_version:
            llm_config = (
                self.db.query(LLMConfig)
                .filter(
                    LLMConfig.prompt_version_id == prompt_version.id,
                    LLMConfig.config_name == config_name,
                )
                .first()
            )
            if llm_config:
                config = LLMConfigResponse(
                    id=llm_config.id,  # type: ignore
                    prompt_version_id=llm_config.prompt_version_id,  # type: ignore
                    config_name=llm_config.config_name,  # type: ignore
                    model=llm_config.model,  # type: ignore
                    temperature=llm_config.temperature,  # type: ignore
                    max_tokens=llm_config.max_tokens,  # type: ignore
                    top_p=llm_config.top_p,  # type: ignore
                    top_k=llm_config.top_k,  # type: ignore
                    frequency_penalty=llm_config.frequency_penalty,  # type: ignore
                    presence_penalty=llm_config.presence_penalty,  # type: ignore
                    created_at=llm_config.created_at,  # type: ignore
                )

        # 根据输出格式返回
        if output_format == "openai":
            # 构建消息列表
            messages = []
            
            # 添加系统消息（如果有原则）
            if principles:
                system_content = "Please follow these principles:\n" + "\n".join(
                    f"- {principle}" for principle in principles
                )
                messages.append({"role": "system", "content": system_content})
            
            # 添加主要内容消息
            role = prompt.role.name.lower() if prompt.role and prompt.role.name.lower() in ["user", "assistant", "system"] else "user"
            messages.append({"role": role, "content": rendered_content})
            
            # 构建返回结果
            result = {
                "messages": messages,
                "model": config.model if config else "gpt-3.5-turbo",
                "temperature": config.temperature if config else 0.7,
                "max_tokens": config.max_tokens if config else None,
                "top_p": config.top_p if config else None,
                "frequency_penalty": config.frequency_penalty if config else None,
                "presence_penalty": config.presence_penalty if config else None,
            }
            
            return result
        else:
            return rendered_content

    def update_prompt_version(self, prompt_id: int, data: Dict) -> PromptVersion:
        """更新提示词版本"""
        # 获取提示词
        prompt = (
            self.db.query(Prompt)
            .options(joinedload(Prompt.versions))
            .filter(Prompt.id == prompt_id, Prompt.is_deleted.is_(False))
            .first()
        )

        if not prompt:
            raise PromptNotFoundException(f"提示词 {prompt_id} 不存在")

        # 乐观锁检查：如果提供了当前版本号
        current_version_number = data.get("current_version_number")
        if current_version_number is not None:
            latest_version = next(
                (v for v in prompt.versions if v.is_latest and v.is_active), None
            )
            # 将字符串版本号转换为数字进行比较
            expected_version_number = current_version_number
            if isinstance(current_version_number, str):
                try:
                    expected_version_number = int(float(current_version_number))
                except ValueError:
                    expected_version_number = 1
            
            if (
                latest_version
                and latest_version.version_number != expected_version_number
            ):
                raise ConcurrencyException(
                    f"版本冲突: 当前版本号 {latest_version.version_number} "
                    f"与预期 {expected_version_number} 不匹配"
                )

        # 版本号处理
        version_type = data.get("version_type", "minor")
        if re.match(r"^\d+\.\d+$", version_type):  # 如果是'x.x'格式，直接使用
            new_version = version_type
            inc_record = prompt.version_increment
        else:  # 自动递增
            inc_record = (
                self.db.query(VersionAutoIncrement)
                .filter(VersionAutoIncrement.prompt_id == prompt_id)
                .first()
            )

            if not inc_record:
                inc_record = VersionAutoIncrement(
                    prompt_id=prompt_id, major_version=1, minor_version=0
                )
                self.db.add(inc_record)
                self.db.flush()

            if version_type == "major":
                inc_record.major_version += 1  # type: ignore
                inc_record.minor_version = 0  # type: ignore
            else:  # minor
                inc_record.minor_version += 1  # type: ignore

            new_version = f"{inc_record.major_version}.{inc_record.minor_version}"

        # 将当前最新版本设为非最新
        for version in prompt.versions:
            if version.is_latest:
                version.is_latest = False

        # 获取下一个版本号
        max_version_number = (
            self.db.query(func.max(PromptVersion.version_number))
            .filter(PromptVersion.prompt_id == prompt_id)
            .scalar()
        ) or 0
        next_version_number = max_version_number + 1

        # 创建新版本
        new_version_obj = PromptVersion(
            prompt_id=prompt_id,
            version=new_version,  # 添加必需的version字段
            content=data["content"],
            version_number=next_version_number,  # 使用递增的版本号
            is_latest=True,
            is_active=True,
            created_by=data.get("created_by", "system"),
        )

        self.db.add(new_version_obj)
        self.db.commit()
        self.db.refresh(new_version_obj)

        return new_version_obj

    def search_prompts_semantic_search_v2(
        self, query: str, limit: int = 10, offset: int = 0
    ) -> Dict[str, Any]:
        """语义搜索提示词 v2"""
        try:
            # 使用嵌入提供者进行语义搜索
            embedding_provider = self.get_embedding_provider()
            if not embedding_provider:
                raise InvalidDataException("嵌入提供者未配置")

            # TODO: 实现真正的语义搜索逻辑
            # 当前为简化实现，直接返回所有提示词
            # 生成查询嵌入并与存储的嵌入进行相似度计算

            # 在数据库中搜索相似的提示词
            prompts = (
                self.db.query(Prompt)
                .filter(Prompt.is_deleted.is_(False))
                .limit(limit)
                .offset(offset)
                .all()
            )

            return {
                "prompts": [
                    {
                        "id": prompt.id,
                        "name": prompt.name,
                        "description": prompt.description,
                        "role": prompt.role.name if prompt.role else None,
                        "tags": prompt.tags,
                        "created_at": prompt.created_at.isoformat(),
                        "updated_at": prompt.updated_at.isoformat(),
                    }
                    for prompt in prompts
                ],
                "total": len(prompts),
                "limit": limit,
                "offset": offset,
            }
        except Exception as e:
            logger.error(f"语义搜索失败: {e}")
            raise InvalidDataException(f"语义搜索失败: {e}")

    def search_prompts(
        self,
        query: str,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        limit: int = 20,
    ) -> List[schemas.SearchResult]:
        """搜索提示词"""
        # 构建基础查询
        base_query = (
            self.db.query(Prompt)
            .options(
                joinedload(Prompt.role),
                joinedload(Prompt.tags),
            )
            .filter(Prompt.is_deleted.is_(False))
        )

        # 文本搜索
        if query:
            base_query = base_query.filter(
                or_(
                    Prompt.name.ilike(f"%{query}%"),
                    Prompt.description.ilike(f"%{query}%"),
                )
            )

        # 角色过滤
        if role:
            base_query = base_query.join(Role).filter(Role.name == role)

        # 标签过滤
        if tags:
            base_query = base_query.join(PromptTag).join(Tag).filter(Tag.name.in_(tags))

        # 执行查询
        prompts = base_query.limit(limit).all()

        # 格式化结果
        results = []
        for prompt in prompts:
            # 获取最新版本
            latest_version = next(
                (v for v in prompt.versions if v.is_latest and v.is_active), None
            )

            results.append(
                schemas.SearchResult(
                    id=int(prompt.id),
                    name=str(prompt.name),
                    description=str(prompt.description) if prompt.description else None,
                    role=str(prompt.role.name) if prompt.role else "",
                    tags=[str(tag.name) for tag in prompt.tags],
                    latest_version=(
                        str(latest_version.version) if latest_version else "1.0"
                    ),
                    score=1.0,  # 默认分数，可以后续实现真正的相关性评分
                )
            )

        return results

    def get_embedding_provider(self) -> Optional[EmbeddingProvider]:
        """获取嵌入提供者"""
        # 这里可以根据配置返回不同的嵌入提供者
        if hasattr(settings, "embedding_provider"):
            if settings.embedding_provider == "ollama":
                return OllamaEmbeddingProvider(
                    base_url=settings.ollama_base_url,
                    model=settings.embedding_model,
                )
        return None

    def search_prompts_by_tags_v2(
        self, tags: List[str], limit: int = 10, offset: int = 0
    ) -> Dict[str, Any]:
        """按标签搜索提示词 v2"""
        prompts = (
            self.db.query(Prompt)
            .join(PromptTag)
            .join(Tag)
            .filter(Tag.name.in_(tags), Prompt.is_deleted.is_(False))
            .limit(limit)
            .offset(offset)
            .all()
        )

        return {
            "prompts": [
                {
                    "id": prompt.id,
                    "name": prompt.name,
                    "description": prompt.description,
                    "role": prompt.role.name if prompt.role else None,
                    "tags": [tag.name for tag in prompt.tags],
                    "created_at": prompt.created_at.isoformat(),
                    "updated_at": prompt.updated_at.isoformat(),
                }
                for prompt in prompts
            ],
            "total": len(prompts),
            "limit": limit,
            "offset": offset,
        }

    def search_prompts_by_role_v2(
        self, role_name: str, limit: int = 10, offset: int = 0
    ) -> Dict[str, Any]:
        """按角色搜索提示词 v2"""
        prompts = (
            self.db.query(Prompt)
            .join(Role)
            .filter(Role.name == role_name, Prompt.is_deleted.is_(False))
            .limit(limit)
            .offset(offset)
            .all()
        )

        return {
            "prompts": [
                {
                    "id": prompt.id,
                    "name": prompt.name,
                    "description": prompt.description,
                    "role": prompt.role.name if prompt.role else None,
                    "tags": [tag.name for tag in prompt.tags],
                    "created_at": prompt.created_at.isoformat(),
                    "updated_at": prompt.updated_at.isoformat(),
                }
                for prompt in prompts
            ],
            "total": len(prompts),
            "limit": limit,
            "offset": offset,
        }

    def get_client(self, client_name: str) -> Optional[LLMClient]:
        """获取客户端"""
        return self.db.query(LLMClient).filter(LLMClient.name == client_name).first()

    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        total_prompts = (
            self.db.query(func.count(Prompt.id))
            .filter(Prompt.is_deleted.is_(False))
            .scalar()
        )

        total_versions = (
            self.db.query(func.count(PromptVersion.id))
            .filter(PromptVersion.is_active.is_(True))
            .scalar()
        )

        total_roles = self.db.query(func.count(Role.id)).scalar()

        total_tags = self.db.query(func.count(Tag.id)).scalar()

        active_prompts = (
            self.db.query(func.count(Prompt.id))
            .join(PromptVersion)
            .filter(
                Prompt.is_deleted.is_(False),
                PromptVersion.is_latest.is_(True),
                PromptVersion.is_active.is_(True),
            )
            .scalar()
        )

        return {
            "total_prompts": total_prompts,
            "total_versions": total_versions,
            "total_roles": total_roles,
            "total_tags": total_tags,
            "active_prompts": active_prompts,
        }


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Ollama嵌入提供者"""

    def __init__(self, base_url: str, model: str):
        self.base_url = base_url
        self.model = model
        from langchain_community.embeddings import OllamaEmbeddings

        self.embeddings = OllamaEmbeddings(base_url=base_url, model=model)

    def generate_embedding(self, text: str) -> List[float]:
        return self.embeddings.embed_query(text)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self.embeddings.embed_documents(texts)
