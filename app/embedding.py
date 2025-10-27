"""Vector embedding service module.

This module provides comprehensive vector embedding services with the following features:
- Integration with multiple embedding providers through LangChain
- Optimized search logic using database-level vector queries
- Abstract interfaces supporting multiple embedding providers
- Production-ready caching and hash-based content tracking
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
    """Vector embedding service for managing text embeddings.
    
    This service provides a high-level interface for generating, storing, and
    searching vector embeddings. It supports multiple embedding providers and
    includes optimizations for production use.
    """

    def __init__(self) -> None:
        """Initialize the embedding service.
        
        Raises:
            Exception: If the embedding provider initialization fails.
        """
        try:
            # Use factory to get the appropriate provider
            self.provider = get_embedding_provider(settings.embedding_model)
            logger.info(f"Initialized embedding service with model: {settings.embedding_model}")
        except Exception as e:
            logger.error(f"Failed to initialize embedding service: {e}")
            raise

    def generate_embedding(self, text: str) -> List[float]:
        """Generate vector embedding for the given text.
        
        Args:
            text: The input text to generate embedding for.
            
        Returns:
            A list of float values representing the embedding vector.
            
        Raises:
            Exception: If embedding generation fails.
        """
        try:
            embedding = self.provider.generate_embedding(text)
            logger.debug(f"Generated embedding vector with dimension: {len(embedding)}")
            return embedding
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            raise

    def generate_content_hash(self, content: str) -> str:
        """Generate SHA256 hash for the given content.
        
        Args:
            content: The content to generate hash for.
            
        Returns:
            A hexadecimal string representation of the SHA256 hash.
        """
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def embedding_to_base64(self, embedding: List[float]) -> str:
        """Convert embedding vector to Base64 string for storage.
        
        Args:
            embedding: The embedding vector as a list of floats.
            
        Returns:
            A Base64 encoded string representation of the embedding.
        """
        np_array = np.array(embedding, dtype=np.float32)
        return base64.b64encode(np_array.tobytes()).decode("utf-8")

    def update_prompt_embedding(
        self, session: Session, prompt_id: int, description: str
    ) -> None:
        """Create or update embedding vector for a prompt (upsert operation).
        
        This method performs an upsert operation - it either creates a new embedding
        or updates an existing one if the content has changed. It uses content hashing
        to avoid unnecessary recomputation of embeddings.
        
        Args:
            session: The database session to use for the operation.
            prompt_id: The ID of the prompt to update embedding for.
            description: The text content to generate embedding from.
            
        Raises:
            Exception: If embedding generation or database operation fails.
        """
        if not description:
            logger.warning(f"Prompt {prompt_id} has no description, skipping embedding generation")
            return

        content_hash = self.generate_content_hash(description)

        existing_embedding = (
            session.query(PromptEmbedding).filter_by(prompt_id=prompt_id).first()
        )

        if existing_embedding and existing_embedding.content_hash == content_hash:
            logger.debug(f"Embedding for prompt {prompt_id} is already up to date")
            return

        try:
            embedding = self.generate_embedding(description)
            embedding_b64 = self.embedding_to_base64(embedding)

            if existing_embedding:
                existing_embedding.embedding = str(embedding_b64)  # type: ignore
                existing_embedding.content_hash = str(content_hash)  # type: ignore
                existing_embedding.dimension = int(len(embedding))  # type: ignore
                existing_embedding.model = str(settings.embedding_model)  # type: ignore
                logger.info(f"Updated embedding for prompt {prompt_id}")
            else:
                new_embedding = PromptEmbedding(
                    prompt_id=prompt_id,
                    embedding=embedding_b64,
                    content_hash=content_hash,
                    dimension=len(embedding),
                    model=settings.embedding_model,
                )
                session.add(new_embedding)
                logger.info(f"Created embedding for prompt {prompt_id}")

            # Let the caller decide when to commit
        except Exception as e:
            logger.error(f"Failed to update embedding for prompt {prompt_id}: {e}")
            session.rollback()  # Rollback this failed operation
            raise

    def search_similar_prompts(
        self, session: Session, query: str, limit: int = 10
    ) -> List[tuple]:
        """Search for similar prompts using database-level vector search.
        
        This method uses sqlite-vec for efficient vector similarity search directly
        in the database, avoiding the need to load all vectors into memory. This
        provides significant performance and scalability improvements.
        
        Args:
            session: The database session to use for the search.
            query: The search query text to find similar prompts for.
            limit: Maximum number of results to return.
            
        Returns:
            A list of tuples containing (prompt_id, similarity_score) pairs,
            ordered by similarity score in descending order.
            
        Raises:
            Exception: If the search operation fails.
        """
        try:
            query_embedding = self.generate_embedding(query)

            # sqlite-vec requires vectors as blob type, we use SQLAlchemy's text()
            # to construct raw SQL. The 'vec_search' and 'vec_distance' functions
            # are provided by sqlite-vec. 'prompt_embeddings' should be a virtual
            # table created with sqlite-vec. We pass embedding as parameter to
            # prevent SQL injection.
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

            # Convert distance to similarity score (0-1 range)
            # Smaller distance means higher similarity
            similarities = []
            for prompt_id, distance in result:
                similarity = 1 / (1 + distance)  # Example conversion formula
                similarities.append((prompt_id, similarity))

            return similarities

        except Exception as e:
            logger.error(
                f"Database semantic search failed: {e}. "
                f"Please ensure 'prompt_embeddings' is a sqlite-vec virtual table."
            )
            return []


# Global embedding service instance with lazy initialization proxy
class _EmbeddingServiceProxy:
    """Proxy class for lazy initialization of the embedding service.
    
    This proxy ensures that the embedding service is only initialized when
    first accessed, which helps with application startup time and resource
    management.
    """
    
    def __init__(self) -> None:
        """Initialize the proxy with no instance."""
        self._instance = None

    def _get_instance(self) -> EmbeddingService:
        """Get or create the embedding service instance.
        
        Returns:
            The singleton EmbeddingService instance.
        """
        if self._instance is None:
            self._instance = EmbeddingService()
        return self._instance

    def __getattr__(self, name: str):
        """Delegate attribute access to the embedding service instance.
        
        Args:
            name: The attribute name to access.
            
        Returns:
            The requested attribute from the embedding service.
        """
        return getattr(self._get_instance(), name)


embedding_service = _EmbeddingServiceProxy()
