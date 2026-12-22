from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams

from app.core.config import get_settings
from app.main import create_app
from app.services.qdrant_vector_store import (
    QdrantCollectionConfigurationError,
    ensure_vector_collection,
    store_document_chunks,
    delete_document_chunks,
    search_hotel_document_chunks,
)


class FakeQdrantClient:
    def __init__(self, collection_exists=False, vectors=None):
        self.exists = collection_exists
        self.vectors = vectors
        self.created_collection = None
        self.closed = False

    def collection_exists(self, collection_name):
        return self.exists

    def get_collection(self, collection_name):
        return SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(vectors=self.vectors)))

    def create_collection(self, collection_name, vectors_config):
        self.created_collection = (collection_name, vectors_config)
        self.exists = True
        return True

    def close(self):
        self.closed = True


def test_ensure_vector_collection_creates_cosine_collection(monkeypatch):
    client = FakeQdrantClient()
    settings = get_settings()
    monkeypatch.setattr(settings, "qdrant_collection_name", "hotel_documents")
    monkeypatch.setattr(settings, "gemini_embedding_dimensions", 768)

    collection_name = ensure_vector_collection(client)

    assert collection_name == "hotel_documents"
    assert client.created_collection is not None
    created_name, vectors = client.created_collection
    assert created_name == "hotel_documents"
    assert vectors == VectorParams(size=768, distance=Distance.COSINE)


def test_ensure_vector_collection_accepts_matching_existing_collection(monkeypatch):
    client = FakeQdrantClient(
        collection_exists=True,
        vectors=VectorParams(size=768, distance=Distance.COSINE),
    )
    monkeypatch.setattr(get_settings(), "gemini_embedding_dimensions", 768)

    assert ensure_vector_collection(client) == "hotel_documents"
    assert client.created_collection is None


@pytest.mark.parametrize(
    "vectors",
    [
        VectorParams(size=384, distance=Distance.COSINE),
        VectorParams(size=768, distance=Distance.DOT),
        {"named": VectorParams(size=768, distance=Distance.COSINE)},
    ],
)
def test_ensure_vector_collection_rejects_mismatched_existing_collection(monkeypatch, vectors):
    client = FakeQdrantClient(collection_exists=True, vectors=vectors)
    monkeypatch.setattr(get_settings(), "gemini_embedding_dimensions", 768)

    with pytest.raises(QdrantCollectionConfigurationError, match="must use 768-dimension cosine vectors"):
        ensure_vector_collection(client)


def test_ensure_vector_collection_closes_a_client_it_creates(monkeypatch):
    client = FakeQdrantClient()
    settings = get_settings()
    monkeypatch.setattr(settings, "qdrant_url", "http://qdrant.test:6333")
    monkeypatch.setattr("app.services.qdrant_vector_store.QdrantClient", lambda url: client)

    assert ensure_vector_collection() == "hotel_documents"
    assert client.closed is True


def test_application_startup_initializes_database_and_qdrant(monkeypatch):
    initialization_calls = []
    monkeypatch.setattr("app.main.create_db_and_tables", lambda: initialization_calls.append("database"))
    monkeypatch.setattr("app.main.ensure_vector_collection", lambda: initialization_calls.append("qdrant"))

    with TestClient(create_app()):
        pass

    assert initialization_calls == ["database", "qdrant"]


def test_stored_chunks_include_hotel_document_and_chunk_metadata(monkeypatch):
    client = QdrantClient(":memory:")
    monkeypatch.setattr(get_settings(), "gemini_embedding_dimensions", 3)
    monkeypatch.setattr(get_settings(), "qdrant_collection_name", "hotel_documents")
    client.create_collection(
        collection_name="hotel_documents",
        vectors_config=VectorParams(size=3, distance=Distance.COSINE),
    )

    store_document_chunks(
        12,
        34,
        ["Check-in begins at 3 PM.", "Checkout is at 11 AM."],
        [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]],
        client=client,
    )

    points, _ = client.scroll("hotel_documents", with_payload=True, with_vectors=True)
    assert len(points) == 2
    assert {point.payload["hotel_id"] for point in points} == {12}
    assert {point.payload["document_id"] for point in points} == {34}
    assert {point.payload["chunk_index"] for point in points} == {0, 1}
    assert {point.payload["text"] for point in points} == {
        "Check-in begins at 3 PM.",
        "Checkout is at 11 AM.",
    }


def test_delete_document_chunks_only_removes_matching_document(monkeypatch):
    client = QdrantClient(":memory:")
    monkeypatch.setattr(get_settings(), "gemini_embedding_dimensions", 3)
    monkeypatch.setattr(get_settings(), "qdrant_collection_name", "hotel_documents")
    client.create_collection(
        collection_name="hotel_documents",
        vectors_config=VectorParams(size=3, distance=Distance.COSINE),
    )

    store_document_chunks(12, 34, ["target policy"], [[0.1, 0.2, 0.3]], client=client)
    store_document_chunks(12, 35, ["other policy"], [[0.4, 0.5, 0.6]], client=client)
    store_document_chunks(13, 34, ["other hotel's policy"], [[0.7, 0.8, 0.9]], client=client)

    delete_document_chunks(12, 34, client=client)

    points, _ = client.scroll("hotel_documents", with_payload=True)
    assert {(point.payload["hotel_id"], point.payload["document_id"]) for point in points} == {
        (12, 35),
        (13, 34),
    }


def test_store_document_chunks_validates_text_vector_pairs(monkeypatch):
    client = FakeQdrantClient()
    monkeypatch.setattr(get_settings(), "gemini_embedding_dimensions", 2)

    with pytest.raises(ValueError, match="exactly one embedding"):
        store_document_chunks(1, 2, ["a", "b"], [[0.1, 0.2]], client=client)
    with pytest.raises(ValueError, match="Embedding dimensions"):
        store_document_chunks(1, 2, ["a"], [[0.1]], client=client)


def test_search_hotel_document_chunks_filters_results_by_hotel_and_limit(monkeypatch):
    client = QdrantClient(":memory:")
    monkeypatch.setattr(get_settings(), "gemini_embedding_dimensions", 3)
    monkeypatch.setattr(get_settings(), "qdrant_collection_name", "hotel_documents")
    client.create_collection(
        collection_name="hotel_documents",
        vectors_config=VectorParams(size=3, distance=Distance.COSINE),
    )
    store_document_chunks(12, 34, ["matching policy"], [[1.0, 0.0, 0.0]], client=client)
    store_document_chunks(12, 35, ["second policy"], [[0.9, 0.1, 0.0]], client=client)
    store_document_chunks(13, 36, ["other hotel's policy"], [[1.0, 0.0, 0.0]], client=client)

    matches = search_hotel_document_chunks(
        12,
        [1.0, 0.0, 0.0],
        limit=1,
        client=client,
    )

    assert len(matches) == 1
    assert matches[0].payload["hotel_id"] == 12
    assert matches[0].payload["document_id"] == 34
    assert matches[0].payload["text"] == "matching policy"
