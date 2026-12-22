import json
from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.services import gemini_rag
from app.services.gemini_rag import (
    GeminiResponseGenerationError,
    build_hotel_policy_prompt,
    generate_hotel_policy_answer,
)


def test_build_hotel_policy_prompt_serializes_question_and_source_chunks():
    chunks = [
        SimpleNamespace(
            document_id=12,
            chunk_index=3,
            text="Cancellations are refundable up to 48 hours before check-in.",
        )
    ]

    prompt = build_hotel_policy_prompt("What is the cancellation policy?", chunks)

    assert json.loads(prompt) == {
        "customer_question": "What is the cancellation policy?",
        "hotel_policy_excerpts": [
            {
                "document_id": 12,
                "chunk_index": 3,
                "text": "Cancellations are refundable up to 48 hours before check-in.",
            }
        ],
    }


def test_generate_hotel_policy_answer_sends_grounded_prompt_to_gemini(monkeypatch):
    observed = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            observed.update(kwargs)
            return SimpleNamespace(text=" Refunds are available up to 48 hours before check-in. ")

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(get_settings(), "gemini_generation_model", "test-generation-model")
    monkeypatch.setattr(gemini_rag.genai, "Client", lambda **kwargs: FakeClient())
    chunks = [
        SimpleNamespace(
            document_id=12,
            chunk_index=3,
            text="Refunds are available up to 48 hours before check-in.",
        )
    ]

    answer = generate_hotel_policy_answer("When can I get a refund?", chunks)

    assert answer == "Refunds are available up to 48 hours before check-in."
    assert observed["model"] == "test-generation-model"
    assert json.loads(observed["contents"])["customer_question"] == "When can I get a refund?"
    assert observed["config"].system_instruction == gemini_rag.SYSTEM_INSTRUCTION
    assert observed["config"].temperature == 0.2


def test_generate_hotel_policy_answer_requires_api_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)
    chunks = [SimpleNamespace(document_id=1, chunk_index=0, text="Policy excerpt")]

    with pytest.raises(GeminiResponseGenerationError, match="GEMINI_API_KEY"):
        generate_hotel_policy_answer("Question", chunks)


def test_generate_hotel_policy_answer_rejects_empty_response(monkeypatch):
    class FakeModels:
        def generate_content(self, **kwargs):
            return SimpleNamespace(text="  ")

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(gemini_rag.genai, "Client", lambda **kwargs: FakeClient())
    chunks = [SimpleNamespace(document_id=1, chunk_index=0, text="Policy excerpt")]

    with pytest.raises(GeminiResponseGenerationError, match="empty hotel policy answer"):
        generate_hotel_policy_answer("Question", chunks)


@pytest.mark.parametrize(
    ("question", "chunks"),
    [
        (" ", [SimpleNamespace(document_id=1, chunk_index=0, text="Policy excerpt")]),
        ("Question", []),
    ],
)
def test_generate_hotel_policy_answer_validates_input(question, chunks):
    with pytest.raises(ValueError):
        generate_hotel_policy_answer(question, chunks)
