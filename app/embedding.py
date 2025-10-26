"""
向量嵌入服务模块
- 使用LangChain与Ollama交互
- 优化了搜索逻辑，利用数据库进行向量查询
- 添加抽象接口支持多提供者
"""

import base64
import hashlib
from typing import List

import numpy as np
from loguru import logger
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.models import PromptEmbedding
from app.providers import get_embedding_provider


class EmbeddingService:
    """向量嵌入服务"""

    def __init__(self):
        try:
            # 使用factory获取提供者
            self.provider = get_embedding_provider(settings.embedding_model)
            logger.info(f"初始化嵌入服务: 模型 {settings.embedding_model}")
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
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def embedding_to_base64(self, embedding: List[float]) -> str:
        """将嵌入向量转换为Base64字符串"""
        np_array = np.array(embedding, dtype=np.float32)
        return base64.b64encode(np_array.tobytes()).decode("utf-8")

    def update_prompt_embedding(
        self, session: Session, prompt_id: int, description: str
    ) -> None:
        """
        创建或更新Prompt的嵌入向量。
        这是一个 'upsert' (update or insert) 操作。
        """
        if not description:
            logger.warning(f"Prompt {prompt_id} 没有描述，跳过嵌入向量生成")
            return

        content_hash = self.generate_content_hash(description)

        existing_embedding = (
            session.query(PromptEmbedding).filter_by(prompt_id=prompt_id).first()
        )

        if existing_embedding and existing_embedding.content_hash == content_hash:
            logger.debug(f"Prompt {prompt_id} 的嵌入向量已是最新")
            return

        try:
            embedding = self.generate_embedding(description)
            embedding_b64 = self.embedding_to_base64(embedding)

            if existing_embedding:
                existing_embedding.embedding = str(embedding_b64)  # type: ignore
                existing_embedding.content_hash = str(content_hash)  # type: ignore
                existing_embedding.dimension = int(len(embedding))  # type: ignore
                existing_embedding.model = str(settings.embedding_model)  # type: ignore
                logger.info(f"更新Prompt {prompt_id} 的嵌入向量")
            else:
                new_embedding = PromptEmbedding(
                    prompt_id=prompt_id,
                    embedding=embedding_b64,
                    content_hash=content_hash,
                    dimension=len(embedding),
                    model=settings.embedding_model,
                )
                session.add(new_embedding)
                logger.info(f"创建Prompt {prompt_id} 的嵌入向量")

            # session.commit() # 让调用者决定何时提交
        except Exception as e:
            logger.error(f"更新Prompt {prompt_id} 嵌入向量失败: {e}")
            session.rollback()  # 回滚本次失败的操作
            raise

    def search_similar_prompts(
        self, session: Session, query: str, limit: int = 10
    ) -> List[tuple]:
        """
        【优化点】使用数据库（sqlite-vec）直接进行语义搜索。
        这避免了将所有向量加载到内存中，性能和扩展性都大大提高。
        """
        try:
            query_embedding = self.generate_embedding(query)

            # sqlite-vec需要向量是blob类型，我们通过SQLAlchemy的text()构造原生SQL
            # 注意：这里的 'vec_search' 和 'vec_distance' 是 sqlite-vec 提供的函数
            # 'prompt_embeddings' 应该是用 sqlite-vec 创建的虚拟表
            # 我们将 embedding 作为参数传递以防止SQL注入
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
                    "query_embedding": np.array(
                        query_embedding, dtype=np.float32
                    ).tobytes(),
                    "limit": limit,
                },
            ).fetchall()

            # 距离越小越相似，我们需要将其转换为相似度分数 (0-1)
            # 这里的转换是示例，可以根据距离的范围调整
            similarities = []
            for prompt_id, distance in result:
                similarity = 1 / (1 + distance)  # 示例转换公式
                similarities.append((prompt_id, similarity))

            return similarities

        except Exception as e:
            logger.error(
                f"数据库语义搜索失败: {e}. 请确保 'prompt_embeddings' 是一个 sqlite-vec 虚拟表。"
            )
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
