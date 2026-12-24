import json
from contextlib import nullcontext

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver

from app.ai.agent import rag_tool
from app.ai.agent.graph import TOOLS, build_agent_graph
from app.ai.agent.rag_tool import search_hotel_policies
from app.services.hotel_document_service import (
    HotelDocumentNotFoundError,
    HotelDocumentSearchError,
    HotelDocumentSearchResult,
)


@pytest.fixture(autouse=True)
def avoid_database_connections(monkeypatch):
    monkeypatch.setattr(rag_tool, "SessionLocal", lambda: nullcontext(object()))


def test_search_hotel_policies_returns_hotel_scoped_passages(monkeypatch):
    observed = {}
    source = HotelDocumentSearchResult(
        document_id=41,
        chunk_index=2,
        text="Check-out is by 11 AM.",
        score=0.91,
    )

    def search(db, hotel_id, query, limit):
        observed.update(hotel_id=hotel_id, query=query, limit=limit)
        assert db is not None
        return [source]

    monkeypatch.setattr(rag_tool, "search_hotel_documents", search)

    result = json.loads(
        search_hotel_policies.invoke(
            {"hotel_id": 17, "query": "  What time is check-out?  ", "limit": 3}
        )
    )

    assert observed == {"hotel_id": 17, "query": "What time is check-out?", "limit": 3}
    assert result == {
        "status": "found",
        "hotel_id": 17,
        "sources": [
            {
                "document_id": 41,
                "chunk_index": 2,
                "text": "Check-out is by 11 AM.",
                "score": 0.91,
            }
        ],
    }


def test_search_hotel_policies_reports_no_matches_and_known_errors(monkeypatch):
    monkeypatch.setattr(rag_tool, "search_hotel_documents", lambda *_args: [])
    no_results = json.loads(search_hotel_policies.invoke({"hotel_id": 17, "query": "pet policy"}))
    assert no_results["status"] == "no_policy_found"
    assert no_results["sources"] == []

    def missing_hotel(*_args):
        raise HotelDocumentNotFoundError

    monkeypatch.setattr(rag_tool, "search_hotel_documents", missing_hotel)
    missing = json.loads(search_hotel_policies.invoke({"hotel_id": 17, "query": "pet policy"}))
    assert missing["status"] == "not_found"

    def failed_search(*_args):
        raise HotelDocumentSearchError("Qdrant unavailable")

    monkeypatch.setattr(rag_tool, "search_hotel_documents", failed_search)
    failed = json.loads(search_hotel_policies.invoke({"hotel_id": 17, "query": "pet policy"}))
    assert failed["status"] == "error"
    assert "Qdrant unavailable" in failed["message"]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"hotel_id": 17, "query": "  "}, "query must contain non-whitespace characters"),
        ({"hotel_id": 0, "query": "policy"}, "Input should be greater than 0"),
        ({"hotel_id": 17, "query": "policy", "limit": 11}, "Input should be less than or equal to 10"),
    ],
)
def test_search_hotel_policies_validates_inputs(arguments, message):
    with pytest.raises(ValueError, match=message):
        search_hotel_policies.invoke(arguments)


def test_agent_routes_policy_question_to_hotel_rag_tool(monkeypatch):
    observed = {}

    def search(_db, hotel_id, query, limit):
        observed.update(hotel_id=hotel_id, query=query, limit=limit)
        return [
            HotelDocumentSearchResult(
                document_id=52,
                chunk_index=0,
                text="Cancellation is free until 48 hours before check-in.",
                score=0.88,
            )
        ]

    monkeypatch.setattr(rag_tool, "search_hotel_documents", search)

    class PolicyModel:
        def bind_tools(self, tools):
            assert search_hotel_policies in tools
            return self

        def invoke(self, messages):
            if isinstance(messages[-1], HumanMessage):
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "search_hotel_policies",
                            "args": {
                                "hotel_id": 17,
                                "query": "What is the cancellation policy?",
                            },
                            "id": "hotel-policy-search",
                            "type": "tool_call",
                        }
                    ],
                )
            assert isinstance(messages[-1], ToolMessage)
            passages = json.loads(messages[-1].content)
            assert passages["hotel_id"] == 17
            assert passages["sources"][0]["document_id"] == 52
            return AIMessage(content="This hotel allows free cancellation until 48 hours before check-in.")

    graph = build_agent_graph(
        model=PolicyModel(),
        tools=[search_hotel_policies],
        checkpointer=MemorySaver(),
    )
    result = graph.invoke(
        {"messages": [HumanMessage(content="What is the cancellation policy at hotel 17?")]},
        config={"configurable": {"thread_id": "hotel-rag-tool-routing"}},
    )

    assert observed == {
        "hotel_id": 17,
        "query": "What is the cancellation policy?",
        "limit": 5,
    }
    assert result["messages"][-1].content.startswith("This hotel allows free cancellation")
    assert any(
        message.name == "search_hotel_policies"
        for message in result["messages"]
        if message.type == "tool"
    )
    assert any(agent_tool is search_hotel_policies for agent_tool in TOOLS)


def test_policy_tool_description_and_prompt_require_grounding():
    assert "uploaded documents" in search_hotel_policies.description
    assert "only source" in search_hotel_policies.description

    class PromptInspectingModel:
        def bind_tools(self, tools):
            assert search_hotel_policies in tools
            return self

        def invoke(self, messages):
            system_prompt = messages[0].content
            assert "Answer only from its retrieved passages" in system_prompt
            assert "never use another hotel's documents" in system_prompt
            return AIMessage(content="Please specify the hotel.")

    graph = build_agent_graph(
        model=PromptInspectingModel(),
        checkpointer=MemorySaver(),
    )
    graph.invoke(
        {"messages": [HumanMessage(content="What is the refund policy?")]},
        config={"configurable": {"thread_id": "hotel-rag-prompt"}},
    )
