from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.services import gemini_embeddings
from app.services.gemini_embeddings import GeminiEmbeddingError, generate_embeddings


class FakeModels:
    def __init__(self):
        self.calls = []
        self.responses = []

    def embed_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.responses:
            return self.responses.pop(0)
        contents = kwargs["contents"]
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=[float(index)] * 768)
                for index, _ in enumerate(contents)
            ]
        )


class FakeClient:
    def __init__(self, models):
        self.models = models


def test_generate_embeddings_sends_document_task_and_returns_vectors(monkeypatch):
    models = FakeModels()
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(gemini_embeddings.genai, "Client", lambda **_: FakeClient(models))

    vectors = generate_embeddings(["Hotel check-in is at 3 PM.", "Refunds are handled by policy."])

    assert vectors == [[0.0] * 768, [1.0] * 768]
    assert len(models.calls) == 1
    assert models.calls[0]["model"] == "gemini-embedding-001"
    assert models.calls[0]["contents"] == ["Hotel check-in is at 3 PM.", "Refunds are handled by policy."]
    assert models.calls[0]["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert models.calls[0]["config"].output_dimensionality == 768


def test_generate_embeddings_batches_and_accepts_retrieval_query(monkeypatch):
    models = FakeModels()
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(gemini_embeddings.genai, "Client", lambda **_: FakeClient(models))

    vectors = generate_embeddings(["first", "second", "third"], task_type="RETRIEVAL_QUERY", batch_size=2)

    assert len(vectors) == 3
    assert [call["contents"] for call in models.calls] == [["first", "second"], ["third"]]
    assert all(call["config"].task_type == "RETRIEVAL_QUERY" for call in models.calls)


def test_generate_embeddings_returns_empty_for_no_texts(monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)
    monkeypatch.setattr(
        gemini_embeddings.genai,
        "Client",
        lambda **_: pytest.fail("Client should not be created for empty input"),
    )

    assert generate_embeddings([]) == []


def test_generate_embeddings_requires_api_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    with pytest.raises(GeminiEmbeddingError, match="GEMINI_API_KEY"):
        generate_embeddings(["Policy text"])


@pytest.mark.parametrize("text", ["", "  \n"])
def test_generate_embeddings_rejects_empty_text(text):
    with pytest.raises(ValueError, match="empty or whitespace-only"):
        generate_embeddings([text])


def test_generate_embeddings_rejects_invalid_batch_size():
    with pytest.raises(ValueError, match="batch_size must be greater than zero"):
        generate_embeddings(["Policy text"], batch_size=0)


def test_generate_embeddings_rejects_unexpected_response_count(monkeypatch):
    models = FakeModels()
    models.responses.append(SimpleNamespace(embeddings=[]))
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(gemini_embeddings.genai, "Client", lambda **_: FakeClient(models))

    with pytest.raises(GeminiEmbeddingError, match="unexpected number"):
        generate_embeddings(["Policy text"])


def test_generate_embeddings_rejects_unexpected_vector_dimensions(monkeypatch):
    models = FakeModels()
    models.responses.append(SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2])]))
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(gemini_embeddings.genai, "Client", lambda **_: FakeClient(models))

    with pytest.raises(GeminiEmbeddingError, match="unexpected dimension"):
        generate_embeddings(["Policy text"])
