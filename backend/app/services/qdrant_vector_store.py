from collections.abc import Sequence
from uuid import UUID, uuid5

from qdrant_client import QdrantClient
from qdrant_client.http.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    ScoredPoint,
    VectorParams,
)

from app.core.config import get_settings

_DOCUMENT_CHUNK_NAMESPACE = UUID("a457b97f-88c3-4ee2-b0a2-1291ed4b3099")
_UPSERT_BATCH_SIZE = 64


class QdrantCollectionConfigurationError(RuntimeError):
    pass


class QdrantVectorStoreError(RuntimeError):
    pass


def _create_client() -> QdrantClient:
    return QdrantClient(url=get_settings().qdrant_url)


def ensure_vector_collection(client: QdrantClient | None = None) -> str:
    """Create the configured Qdrant collection, validating an existing collection."""
    settings = get_settings()
    owns_client = client is None
    qdrant = client if client is not None else _create_client()

    try:
        if qdrant.collection_exists(settings.qdrant_collection_name):
            collection = qdrant.get_collection(settings.qdrant_collection_name)
            vectors = collection.config.params.vectors
            if (
                not isinstance(vectors, VectorParams)
                or vectors.size != settings.gemini_embedding_dimensions
                or vectors.distance != Distance.COSINE
            ):
                raise QdrantCollectionConfigurationError(
                    f"Qdrant collection '{settings.qdrant_collection_name}' must use "
                    f"{settings.gemini_embedding_dimensions}-dimension cosine vectors"
                )
        else:
            qdrant.create_collection(
                collection_name=settings.qdrant_collection_name,
                vectors_config=VectorParams(
                    size=settings.gemini_embedding_dimensions,
                    distance=Distance.COSINE,
                ),
            )
        return settings.qdrant_collection_name
    finally:
        if owns_client:
            qdrant.close()


def store_document_chunks(
    hotel_id: int,
    document_id: int,
    chunks: Sequence[str],
    embeddings: Sequence[Sequence[float]],
    client: QdrantClient | None = None,
) -> None:
    if len(chunks) != len(embeddings):
        raise ValueError("Each document chunk must have exactly one embedding")
    if any(not chunk.strip() for chunk in chunks):
        raise ValueError("chunks must not contain empty or whitespace-only values")
    if not chunks:
        return

    settings = get_settings()
    if settings.gemini_embedding_dimensions <= 0:
        raise QdrantVectorStoreError("GEMINI_EMBEDDING_DIMENSIONS must be greater than zero")
    for embedding in embeddings:
        if len(embedding) != settings.gemini_embedding_dimensions:
            raise ValueError("Embedding dimensions do not match GEMINI_EMBEDDING_DIMENSIONS")

    owns_client = client is None
    qdrant = client if client is not None else _create_client()
    points = [
        PointStruct(
            id=str(uuid5(_DOCUMENT_CHUNK_NAMESPACE, f"{hotel_id}:{document_id}:{chunk_index}")),
            vector=[float(value) for value in embedding],
            payload={
                "hotel_id": hotel_id,
                "document_id": document_id,
                "chunk_index": chunk_index,
                "text": chunk,
            },
        )
        for chunk_index, (chunk, embedding) in enumerate(zip(chunks, embeddings, strict=True))
    ]

    try:
        for start in range(0, len(points), _UPSERT_BATCH_SIZE):
            qdrant.upsert(
                collection_name=settings.qdrant_collection_name,
                points=points[start : start + _UPSERT_BATCH_SIZE],
                wait=True,
            )
    except Exception as error:
        try:
            _delete_document_chunks(qdrant, settings.qdrant_collection_name, hotel_id, document_id)
        except Exception as cleanup_error:
            raise QdrantVectorStoreError(
                "Failed to store document chunks in Qdrant and clean up its partial upsert"
            ) from cleanup_error
        raise QdrantVectorStoreError("Failed to store document chunks in Qdrant") from error
    finally:
        if owns_client:
            qdrant.close()


def search_hotel_document_chunks(
    hotel_id: int,
    query_embedding: Sequence[float],
    limit: int = 5,
    client: QdrantClient | None = None,
) -> list[ScoredPoint]:
    if limit <= 0:
        raise ValueError("limit must be greater than zero")

    settings = get_settings()
    if len(query_embedding) != settings.gemini_embedding_dimensions:
        raise ValueError("Embedding dimensions do not match GEMINI_EMBEDDING_DIMENSIONS")

    owns_client = client is None
    qdrant = client if client is not None else _create_client()
    try:
        response = qdrant.query_points(
            collection_name=settings.qdrant_collection_name,
            query=[float(value) for value in query_embedding],
            query_filter=Filter(
                must=[FieldCondition(key="hotel_id", match=MatchValue(value=hotel_id))]
            ),
            limit=limit,
            with_payload=True,
        )
        return response.points
    except Exception as error:
        raise QdrantVectorStoreError("Failed to search hotel document chunks in Qdrant") from error
    finally:
        if owns_client:
            qdrant.close()


def _delete_document_chunks(qdrant: QdrantClient, collection_name: str, hotel_id: int, document_id: int) -> None:
    qdrant.delete(
        collection_name=collection_name,
        points_selector=FilterSelector(
            filter=Filter(
                must=[
                    FieldCondition(key="hotel_id", match=MatchValue(value=hotel_id)),
                    FieldCondition(key="document_id", match=MatchValue(value=document_id)),
                ]
            )
        ),
        wait=True,
    )


def delete_document_chunks(
    hotel_id: int,
    document_id: int,
    client: QdrantClient | None = None,
) -> None:
    settings = get_settings()
    owns_client = client is None
    qdrant = client if client is not None else _create_client()

    try:
        _delete_document_chunks(qdrant, settings.qdrant_collection_name, hotel_id, document_id)
    except Exception as error:
        raise QdrantVectorStoreError("Failed to delete document chunks from Qdrant") from error
    finally:
        if owns_client:
            qdrant.close()
