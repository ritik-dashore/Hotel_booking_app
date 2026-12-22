import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.auth import get_current_user
from app.core.config import get_settings
from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import Hotel, HotelDocument, User, UserRole
from app.services import hotel_document_service
from app.services import gemini_embeddings, gemini_rag, qdrant_vector_store
from app.services.hotel_document_service import (
    HotelDocumentAnswerError,
    HotelDocumentIndexingError,
    HotelDocumentSearchError,
)
from app.services.qdrant_vector_store import store_document_chunks

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
Base.metadata.create_all(bind=engine)

owner = User(email="documents-owner@example.com", password_hash="hash", full_name="Owner", role=UserRole.HOTEL_OWNER)
other_owner = User(
    email="documents-other-owner@example.com",
    password_hash="hash",
    full_name="Other Owner",
    role=UserRole.HOTEL_OWNER,
)
customer = User(
    email="documents-customer@example.com",
    password_hash="hash",
    full_name="Customer",
    role=UserRole.CUSTOMER,
)
with TestingSessionLocal() as db:
    db.add_all([owner, other_owner, customer])
    db.commit()
    db.refresh(owner)
    db.refresh(other_owner)
    db.refresh(customer)
    hotel = Hotel(owner_id=owner.id, name="Documents Hotel", location="Goa")
    db.add(hotel)
    db.commit()
    db.refresh(hotel)
    hotel_id = hotel.id


def make_docx(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_pdf(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=100)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
    })
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client_and_upload_dir(tmp_path, monkeypatch):
    previous_db = app.dependency_overrides.get(get_db)
    previous_user = app.dependency_overrides.get(get_current_user)
    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    monkeypatch.setattr(
        "app.services.hotel_document_service._index_document_chunks",
        lambda hotel_id, document_id, text: 1,
    )
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: owner
    yield client, tmp_path
    if previous_db is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous_db
    if previous_user is None:
        app.dependency_overrides.pop(get_current_user, None)
    else:
        app.dependency_overrides[get_current_user] = previous_user


def test_owner_can_upload_supported_documents_and_list_metadata(client_and_upload_dir):
    client, upload_dir = client_and_upload_dir
    uploaded_files = [
        ("cancellation.pdf", "application/pdf", make_pdf("Cancellation policy applies before arrival."), "Cancellation policy applies before arrival."),
        ("refund.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", make_docx("Refunds are processed within seven days."), "Refunds are processed within seven days."),
        ("rules.txt", "text/plain", b"Check-in starts at 3 PM.", "Check-in starts at 3 PM."),
    ]

    uploaded_ids = {}
    for filename, content_type, file_content, extracted_text in uploaded_files:
        response = client.post(
            f"/api/hotels/{hotel_id}/documents",
            files={"file": (filename, file_content, content_type)},
        )
        assert response.status_code == 201
        assert response.json()["original_filename"] == filename
        assert response.json()["content_type"] == content_type
        assert response.json()["file_size"] == len(file_content)
        assert response.json()["extracted_character_count"] == len(extracted_text)
        uploaded_ids[filename] = response.json()["id"]

    with TestingSessionLocal() as db:
        documents = list(db.scalars(select(HotelDocument).where(HotelDocument.hotel_id == hotel_id)))
        assert len(documents) == len(uploaded_files)
        for document in documents:
            stored_path = (Path(upload_dir) / document.storage_key).resolve()
            assert stored_path.is_relative_to(Path(upload_dir).resolve())
            assert stored_path.is_file()
            assert document.extracted_text

    list_response = client.get(f"/api/hotels/{hotel_id}/documents")
    assert list_response.status_code == 200
    assert {item["original_filename"] for item in list_response.json()} == {
        "cancellation.pdf",
        "refund.docx",
        "rules.txt",
    }
    assert "storage_key" not in list_response.json()[0]

    text_response = client.get(f"/api/hotels/{hotel_id}/documents/{uploaded_ids['cancellation.pdf']}/text")
    assert text_response.status_code == 200
    assert text_response.json()["text"] == "Cancellation policy applies before arrival."


def test_text_endpoint_extracts_legacy_document_without_saved_text(client_and_upload_dir):
    client, upload_dir = client_and_upload_dir
    storage_key = f"{hotel_id}/legacy.txt"
    stored_path = Path(upload_dir) / storage_key
    stored_path.parent.mkdir(parents=True)
    stored_path.write_text("Legacy hotel rules.", encoding="utf-8")
    with TestingSessionLocal() as db:
        document = HotelDocument(
            hotel_id=hotel_id,
            original_filename="legacy.txt",
            storage_key=storage_key,
            content_type="text/plain",
            file_size=19,
        )
        db.add(document)
        db.commit()
        document_id = document.id

    response = client.get(f"/api/hotels/{hotel_id}/documents/{document_id}/text")

    assert response.status_code == 200
    assert response.json()["text"] == "Legacy hotel rules."
    with TestingSessionLocal() as db:
        assert db.get(HotelDocument, document_id).extracted_text == "Legacy hotel rules."


def test_owner_can_reindex_existing_document(client_and_upload_dir, monkeypatch):
    client, upload_dir = client_and_upload_dir
    storage_key = f"{hotel_id}/reindex-existing-policy.txt"
    with TestingSessionLocal() as db:
        document = HotelDocument(
            hotel_id=hotel_id,
            original_filename="legacy.txt",
            storage_key=storage_key,
            content_type="text/plain",
            file_size=20,
            extracted_text="Existing hotel policy.",
        )
        db.add(document)
        db.commit()
        document_id = document.id

    calls = []
    monkeypatch.setattr(
        "app.services.hotel_document_service._index_document_chunks",
        lambda current_hotel_id, current_document_id, text: calls.append(
            (current_hotel_id, current_document_id, text)
        ) or 2,
    )

    response = client.post(f"/api/hotels/{hotel_id}/documents/{document_id}/index")

    assert response.status_code == 200
    assert response.json() == {
        "document_id": document_id,
        "hotel_id": hotel_id,
        "chunks_indexed": 2,
    }
    assert calls == [(hotel_id, document_id, "Existing hotel policy.")]


def test_upload_returns_service_unavailable_and_cleans_up_if_indexing_fails(
    client_and_upload_dir,
    monkeypatch,
):
    client, upload_dir = client_and_upload_dir

    def fail_indexing(*_args):
        raise HotelDocumentIndexingError("GEMINI_API_KEY is required to generate embeddings")

    monkeypatch.setattr("app.services.hotel_document_service._index_document_chunks", fail_indexing)

    response = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.txt", b"Cancellation policy applies.", "text/plain")},
    )

    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]
    with TestingSessionLocal() as db:
        assert db.scalar(
            select(HotelDocument).where(
                HotelDocument.hotel_id == hotel_id,
                HotelDocument.original_filename == "policy.txt",
            )
        ) is None
    assert not [path for path in Path(upload_dir).rglob("*") if path.is_file()]


def test_index_document_chunks_passes_split_text_vectors_and_metadata(monkeypatch):
    observed = {}

    def generate_test_embeddings(chunks):
        observed["embedded_chunks"] = chunks
        return [[0.1], [0.2]]

    monkeypatch.setattr(
        hotel_document_service,
        "split_text",
        lambda text: [f"{text} chunk 1", f"{text} chunk 2"],
    )
    monkeypatch.setattr(hotel_document_service, "generate_embeddings", generate_test_embeddings)
    monkeypatch.setattr(
        hotel_document_service,
        "store_document_chunks",
        lambda hotel, document, chunks, embeddings: observed.update(
            hotel_id=hotel,
            document_id=document,
            chunks=chunks,
            embeddings=embeddings,
        ),
    )

    chunk_count = hotel_document_service._index_document_chunks(12, 34, "policy")

    assert chunk_count == 2
    assert observed == {
        "embedded_chunks": ["policy chunk 1", "policy chunk 2"],
        "hotel_id": 12,
        "document_id": 34,
        "chunks": ["policy chunk 1", "policy chunk 2"],
        "embeddings": [[0.1], [0.2]],
    }


def test_customer_can_search_hotel_policy_documents(client_and_upload_dir, monkeypatch):
    client, _ = client_and_upload_dir
    embedding_calls = []
    search_calls = []

    def generate_embeddings(texts, task_type):
        embedding_calls.append((texts, task_type))
        return [[0.1, 0.2, 0.3]]

    def search_chunks(searched_hotel_id, query_embedding, limit):
        search_calls.append((searched_hotel_id, query_embedding, limit))
        return [
            SimpleNamespace(
                payload={
                    "hotel_id": hotel_id,
                    "document_id": 42,
                    "chunk_index": 3,
                    "text": "Cancellations are refundable up to 48 hours before check-in.",
                },
                score=0.91,
            )
        ]

    monkeypatch.setattr(hotel_document_service, "generate_embeddings", generate_embeddings)
    monkeypatch.setattr(hotel_document_service, "search_hotel_document_chunks", search_chunks)

    response = client.post(
        f"/api/hotels/{hotel_id}/documents/search",
        json={"query": "  What is your cancellation policy?  ", "limit": 4},
    )

    assert response.status_code == 200
    assert response.json() == [
        {
            "document_id": 42,
            "chunk_index": 3,
            "text": "Cancellations are refundable up to 48 hours before check-in.",
            "score": 0.91,
        }
    ]
    assert embedding_calls == [(["What is your cancellation policy?"], "RETRIEVAL_QUERY")]
    assert search_calls == [(hotel_id, [0.1, 0.2, 0.3], 4)]


def test_hotel_document_search_rejects_blank_query_and_invalid_limit(client_and_upload_dir):
    client, _ = client_and_upload_dir

    blank_query = client.post(
        f"/api/hotels/{hotel_id}/documents/search",
        json={"query": "   "},
    )
    invalid_limit = client.post(
        f"/api/hotels/{hotel_id}/documents/search",
        json={"query": "policy", "limit": 21},
    )

    assert blank_query.status_code == 422
    assert invalid_limit.status_code == 422


def test_hotel_document_search_returns_empty_list_when_no_chunks_match(
    client_and_upload_dir, monkeypatch
):
    client, _ = client_and_upload_dir
    monkeypatch.setattr(hotel_document_service, "generate_embeddings", lambda texts, task_type: [[0.1]])
    monkeypatch.setattr(hotel_document_service, "search_hotel_document_chunks", lambda *args, **kwargs: [])

    response = client.post(
        f"/api/hotels/{hotel_id}/documents/search",
        json={"query": "policy"},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_hotel_document_search_returns_not_found_for_unknown_hotel(client_and_upload_dir, monkeypatch):
    client, _ = client_and_upload_dir
    monkeypatch.setattr(
        hotel_document_service,
        "generate_embeddings",
        lambda *args, **kwargs: pytest.fail("Embedding should not run for an unknown hotel"),
    )

    response = client.post(
        "/api/hotels/999999/documents/search",
        json={"query": "policy"},
    )

    assert response.status_code == 404


def test_hotel_document_search_maps_service_errors_to_service_unavailable(
    client_and_upload_dir, monkeypatch
):
    client, _ = client_and_upload_dir

    def fail_search(db, searched_hotel_id, query, limit):
        raise HotelDocumentSearchError("Qdrant is unavailable")

    monkeypatch.setattr("app.api.routes.hotel_documents.search_hotel_documents", fail_search)

    response = client.post(
        f"/api/hotels/{hotel_id}/documents/search",
        json={"query": "policy"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Qdrant is unavailable"


def test_customer_can_get_grounded_hotel_policy_answer(client_and_upload_dir, monkeypatch):
    client, _ = client_and_upload_dir
    sources = [
        hotel_document_service.HotelDocumentSearchResult(
            document_id=42,
            chunk_index=3,
            text="Cancellations are refundable up to 48 hours before check-in.",
            score=0.91,
        )
    ]
    search_calls = []
    generation_calls = []

    def search_documents(db, searched_hotel_id, question, limit):
        search_calls.append((searched_hotel_id, question, limit))
        return sources

    def generate_answer(question, chunks):
        generation_calls.append((question, chunks))
        return "Cancellations are refundable up to 48 hours before check-in."

    monkeypatch.setattr("app.services.hotel_document_service.search_hotel_documents", search_documents)
    monkeypatch.setattr("app.services.hotel_document_service.generate_hotel_policy_answer", generate_answer)

    response = client.post(
        f"/api/hotels/{hotel_id}/documents/answer",
        json={"query": "When can I cancel?", "limit": 4},
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Cancellations are refundable up to 48 hours before check-in.",
        "sources": [
            {
                "document_id": 42,
                "chunk_index": 3,
                "text": "Cancellations are refundable up to 48 hours before check-in.",
                "score": 0.91,
            }
        ],
    }
    assert search_calls == [(hotel_id, "When can I cancel?", 4)]
    assert generation_calls == [("When can I cancel?", sources)]


def test_rag_answer_api_runs_complete_retrieval_workflow(client_and_upload_dir, monkeypatch):
    client, _ = client_and_upload_dir
    collection_name = "hotel_documents_workflow_test"
    qdrant_client = QdrantClient(":memory:")
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(get_settings(), "gemini_embedding_dimensions", 3)
    monkeypatch.setattr(get_settings(), "gemini_generation_model", "test-generation-model")
    monkeypatch.setattr(get_settings(), "qdrant_collection_name", collection_name)
    qdrant_client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(size=3, distance=Distance.COSINE),
    )
    store_document_chunks(
        hotel_id,
        71,
        ["Cancellations are refundable up to 48 hours before check-in."],
        [[1.0, 0.0, 0.0]],
        client=qdrant_client,
    )
    store_document_chunks(
        hotel_id,
        72,
        ["Pets are not allowed in guest rooms."],
        [[0.0, 1.0, 0.0]],
        client=qdrant_client,
    )
    store_document_chunks(
        hotel_id + 1,
        73,
        ["The other hotel has a different cancellation policy."],
        [[1.0, 0.0, 0.0]],
        client=qdrant_client,
    )
    monkeypatch.setattr(qdrant_vector_store, "_create_client", lambda: qdrant_client)

    class FakeGeminiModels:
        def __init__(self):
            self.embedding_calls = []
            self.generation_calls = []

        def embed_content(self, **kwargs):
            self.embedding_calls.append(kwargs)
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[1.0, 0.0, 0.0]) for _ in kwargs["contents"]]
            )

        def generate_content(self, **kwargs):
            self.generation_calls.append(kwargs)
            return SimpleNamespace(text="The cancellation policy allows refunds up to 48 hours before check-in.")

    fake_models = FakeGeminiModels()
    fake_gemini_client = SimpleNamespace(models=fake_models)
    monkeypatch.setattr(gemini_embeddings.genai, "Client", lambda **kwargs: fake_gemini_client)
    monkeypatch.setattr(gemini_rag.genai, "Client", lambda **kwargs: fake_gemini_client)

    response = client.post(
        f"/api/hotels/{hotel_id}/documents/answer",
        json={"query": "When can I get a cancellation refund?", "limit": 5},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "The cancellation policy allows refunds up to 48 hours before check-in."
    assert [source["document_id"] for source in body["sources"]] == [71, 72]
    assert all(source["document_id"] != 73 for source in body["sources"])
    assert fake_models.embedding_calls[0]["config"].task_type == "RETRIEVAL_QUERY"
    assert fake_models.embedding_calls[0]["contents"] == ["When can I get a cancellation refund?"]
    generated_prompt = json.loads(fake_models.generation_calls[0]["contents"])
    assert generated_prompt["customer_question"] == "When can I get a cancellation refund?"
    assert {source["document_id"] for source in generated_prompt["hotel_policy_excerpts"]} == {71, 72}
    assert all(
        "other hotel" not in source["text"].lower()
        for source in generated_prompt["hotel_policy_excerpts"]
    )


def test_hotel_policy_answer_skips_generation_without_retrieved_chunks(client_and_upload_dir, monkeypatch):
    client, _ = client_and_upload_dir
    monkeypatch.setattr("app.services.hotel_document_service.search_hotel_documents", lambda *args: [])
    monkeypatch.setattr(
        "app.services.hotel_document_service.generate_hotel_policy_answer",
        lambda *args: pytest.fail("Gemini must not run without retrieved policy context"),
    )

    response = client.post(
        f"/api/hotels/{hotel_id}/documents/answer",
        json={"query": "Does the hotel allow pets?"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "I couldn't find this information in the hotel's uploaded policy documents.",
        "sources": [],
    }


def test_hotel_policy_answer_maps_generation_errors_to_service_unavailable(
    client_and_upload_dir, monkeypatch
):
    client, _ = client_and_upload_dir
    sources = [
        hotel_document_service.HotelDocumentSearchResult(
            document_id=42,
            chunk_index=3,
            text="Policy content",
            score=0.8,
        )
    ]
    monkeypatch.setattr("app.services.hotel_document_service.search_hotel_documents", lambda *args: sources)

    def fail_generation(question, chunks):
        raise HotelDocumentAnswerError("Gemini could not generate an answer")

    monkeypatch.setattr("app.services.hotel_document_service.generate_hotel_policy_answer", fail_generation)

    response = client.post(
        f"/api/hotels/{hotel_id}/documents/answer",
        json={"query": "policy"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Gemini could not generate an answer"


def test_upload_requires_hotel_owner_and_hotel_ownership(client_and_upload_dir):
    client, _ = client_and_upload_dir
    app.dependency_overrides[get_current_user] = lambda: customer
    customer_response = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.txt", b"policy", "text/plain")},
    )
    assert customer_response.status_code == 403
    customer_index_response = client.post(f"/api/hotels/{hotel_id}/documents/99999/index")
    assert customer_index_response.status_code == 403

    app.dependency_overrides[get_current_user] = lambda: other_owner
    other_owner_response = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.txt", b"policy", "text/plain")},
    )
    assert other_owner_response.status_code == 403
    other_owner_index_response = client.post(f"/api/hotels/{hotel_id}/documents/99999/index")
    assert other_owner_index_response.status_code == 403

    missing_hotel_response = client.post(
        "/api/hotels/99999/documents",
        files={"file": ("policy.txt", b"policy", "text/plain")},
    )
    assert missing_hotel_response.status_code == 404

    list_forbidden = client.get(f"/api/hotels/{hotel_id}/documents")
    assert list_forbidden.status_code == 403


def test_upload_rejects_malformed_documents_without_saving_them(client_and_upload_dir):
    client, upload_dir = client_and_upload_dir
    response = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("malformed.docx", b"not a real document", "application/octet-stream")},
    )

    assert response.status_code == 422
    with TestingSessionLocal() as db:
        assert db.scalar(
            select(HotelDocument).where(
                HotelDocument.hotel_id == hotel_id,
                HotelDocument.original_filename == "malformed.docx",
            )
        ) is None
    assert list(Path(upload_dir).rglob("*")) == []


def test_upload_rejects_unsupported_extensions_and_oversized_files(client_and_upload_dir, monkeypatch):
    client, upload_dir = client_and_upload_dir

    unsupported = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.exe", b"content", "application/octet-stream")},
    )
    assert unsupported.status_code == 415

    monkeypatch.setattr(get_settings(), "upload_max_bytes", 4)
    oversized = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.txt", b"12345", "text/plain")},
    )
    assert oversized.status_code == 413
    assert list(Path(upload_dir).rglob("*")) == []

    empty = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty.status_code == 422
