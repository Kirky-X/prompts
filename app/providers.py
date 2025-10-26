# app/providers.py
"""
嵌入提供者抽象和工厂
"""
from abc import ABC, abstractmethod
from typing import List

from langchain_community.embeddings import OllamaEmbeddings

from app.config import settings


class EmbeddingProvider(ABC):
    """嵌入提供者抽象接口"""

    @abstractmethod
    def generate_embedding(self, text: str) -> List[float]:
        """生成文本的向量嵌入"""
        pass

    @abstractmethod
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """批量生成嵌入"""
        pass


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Ollama嵌入提供者"""

    def __init__(self, base_url: str, model: str):
        self.embeddings = OllamaEmbeddings(base_url=base_url, model=model)

    def generate_embedding(self, text: str) -> List[float]:
        return self.embeddings.embed_query(text)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self.embeddings.embed_documents(texts)


def get_embedding_provider(model_name: str = "nomic-embed-text") -> EmbeddingProvider:
    """工厂函数：根据模型获取嵌入提供者"""
    if "nomic" in model_name.lower() or "ollama" in model_name.lower():
        return OllamaEmbeddingProvider(settings.ollama_base_url, settings.embedding_model)
    else:
        raise ValueError(f"不支持的嵌入模型: {model_name}")
