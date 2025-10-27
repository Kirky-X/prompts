"""Embedding provider abstractions and factory.

This module provides abstract interfaces and concrete implementations for various
embedding providers, including Ollama and OpenAI. It follows the factory pattern
to create appropriate providers based on configuration.
"""
from abc import ABC, abstractmethod
from typing import List, Optional

from langchain_community.embeddings import OllamaEmbeddings
from langchain_openai import OpenAIEmbeddings

from app.config import settings


class EmbeddingProvider(ABC):
    """Abstract interface for embedding providers.
    
    This interface defines the contract that all embedding providers must implement
    to generate vector embeddings from text.
    """

    @abstractmethod
    def generate_embedding(self, text: str) -> List[float]:
        """Generate vector embedding for a single text.
        
        Args:
            text: The input text to generate embedding for.
            
        Returns:
            A list of float values representing the embedding vector.
            
        Raises:
            Exception: If embedding generation fails.
        """
        pass

    @abstractmethod
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts in batch.
        
        Args:
            texts: List of input texts to generate embeddings for.
            
        Returns:
            A list of embedding vectors, where each vector is a list of floats.
            
        Raises:
            Exception: If batch embedding generation fails.
        """
        pass


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Ollama embedding provider implementation.
    
    This provider uses Ollama's local embedding models to generate vector
    embeddings. It's suitable for local deployment scenarios.
    """

    def __init__(self, base_url: str, model: str) -> None:
        """Initialize Ollama embedding provider.
        
        Args:
            base_url: The base URL of the Ollama service.
            model: The name of the embedding model to use.
        """
        self.embeddings = OllamaEmbeddings(base_url=base_url, model=model)

    def generate_embedding(self, text: str) -> List[float]:
        """Generate vector embedding using Ollama.
        
        Args:
            text: The input text to generate embedding for.
            
        Returns:
            A list of float values representing the embedding vector.
        """
        return self.embeddings.embed_query(text)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts using Ollama.
        
        Args:
            texts: List of input texts to generate embeddings for.
            
        Returns:
            A list of embedding vectors, where each vector is a list of floats.
        """
        return self.embeddings.embed_documents(texts)


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI embedding provider implementation.
    
    This provider uses OpenAI's embedding API to generate vector embeddings.
    It supports various OpenAI embedding models and custom base URLs.
    """

    def __init__(
        self, 
        api_key: str, 
        model: str = "text-embedding-3-small",
        base_url: Optional[str] = None
    ) -> None:
        """Initialize OpenAI embedding provider.
        
        Args:
            api_key: The OpenAI API key for authentication.
            model: The name of the OpenAI embedding model to use.
            base_url: Optional custom base URL for OpenAI API.
            
        Raises:
            ValueError: If api_key is None or empty.
        """
        if not api_key:
            raise ValueError("OpenAI API key is required")
            
        self.embeddings = OpenAIEmbeddings(
            api_key=api_key,
            model=model,
            base_url=base_url
        )

    def generate_embedding(self, text: str) -> List[float]:
        """Generate vector embedding using OpenAI.
        
        Args:
            text: The input text to generate embedding for.
            
        Returns:
            A list of float values representing the embedding vector.
        """
        return self.embeddings.embed_query(text)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts using OpenAI.
        
        Args:
            texts: List of input texts to generate embeddings for.
            
        Returns:
            A list of embedding vectors, where each vector is a list of floats.
        """
        return self.embeddings.embed_documents(texts)


def get_embedding_provider(model_name: str = "nomic-embed-text") -> EmbeddingProvider:
    """Factory function to get appropriate embedding provider.
    
    This function creates and returns the appropriate embedding provider based on
    the model name and current configuration settings.
    
    Args:
        model_name: The name of the embedding model to use.
        
    Returns:
        An instance of EmbeddingProvider suitable for the specified model.
        
    Raises:
        ValueError: If the model is not supported or required configuration is missing.
    """
    model_lower = model_name.lower()
    
    if "nomic" in model_lower or "ollama" in model_lower:
        return OllamaEmbeddingProvider(settings.ollama_base_url, settings.embedding_model)
    elif "openai" in model_lower or "text-embedding" in model_lower:
        if not settings.openai_api_key:
            raise ValueError("OpenAI API key is required for OpenAI embedding models")
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            model=model_name,
            base_url=settings.openai_base_url if settings.openai_base_url != "https://api.openai.com/v1" else None
        )
    else:
        raise ValueError(f"Unsupported embedding model: {model_name}")
