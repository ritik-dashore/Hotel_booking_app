from collections.abc import Sequence
from typing import Literal

from google import genai
from google.genai import types

from app.core.config import get_settings

EmbeddingTaskType = Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
DEFAULT_BATCH_SIZE = 32


class GeminiEmbeddingError(Exception):
    pass


def generate_embeddings(
    texts: Sequence[str],
    task_type: EmbeddingTaskType = "RETRIEVAL_DOCUMENT",
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> list[list[float]]:
    """Generate Gemini embeddings for document chunks or retrieval queries."""
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")
    if any(not text.strip() for text in texts):
        raise ValueError("texts must not contain empty or whitespace-only values")
    if not texts:
        return []

    settings = get_settings()
    if not settings.gemini_api_key:
        raise GeminiEmbeddingError("GEMINI_API_KEY is required to generate embeddings")
    if settings.gemini_embedding_dimensions <= 0:
        raise GeminiEmbeddingError("GEMINI_EMBEDDING_DIMENSIONS must be greater than zero")

    client = genai.Client(api_key=settings.gemini_api_key)
    embeddings: list[list[float]] = []

    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        response = client.models.embed_content(
            model=settings.gemini_embedding_model,
            contents=list(batch),
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=settings.gemini_embedding_dimensions,
            ),
        )
        response_embeddings = response.embeddings
        if response_embeddings is None or len(response_embeddings) != len(batch):
            raise GeminiEmbeddingError("Gemini returned an unexpected number of embeddings")
        if any(embedding.values is None for embedding in response_embeddings):
            raise GeminiEmbeddingError("Gemini returned an empty embedding")
        for embedding in response_embeddings:
            values = [float(value) for value in embedding.values]
            if len(values) != settings.gemini_embedding_dimensions:
                raise GeminiEmbeddingError("Gemini returned an embedding with an unexpected dimension")
            embeddings.append(values)

    return embeddings
