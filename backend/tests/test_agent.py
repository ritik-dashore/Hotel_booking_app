import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool
from fastapi.testclient import TestClient

from app.ai.agent import graph as agent_graph
from app.api.routes import agent as agent_route
from app.main import app


client = TestClient(app)


def test_basic_agent_graph_runs_assistant_and_returns_response():
    observed_messages = []

    def respond(messages):
        observed_messages.extend(messages)
        return AIMessage(content="Hello! How can I help with your stay?")

    graph = agent_graph.build_agent_graph(RunnableLambda(respond))
    result = graph.invoke({"messages": [HumanMessage(content="Hello")]})

    assert result["messages"][-1].content == "Hello! How can I help with your stay?"
    assert isinstance(observed_messages[0], SystemMessage)
    assert observed_messages[-1].content == "Hello"
    assert len(observed_messages) == 2


def test_conditional_edge_executes_registered_tool_then_returns_to_assistant():
    @tool
    def example_lookup(value: str) -> str:
        """Return a test value from the placeholder tool."""
        return f"looked up {value}"

    def respond(messages):
        if messages[-1].type == "human":
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "example_lookup",
                        "args": {"value": "hotel"},
                        "id": "test-call-1",
                        "type": "tool_call",
                    }
                ],
            )
        return AIMessage(content=messages[-1].content)

    graph = agent_graph.build_agent_graph(
        RunnableLambda(respond),
        tools=[example_lookup],
    )
    result = graph.invoke({"messages": [HumanMessage(content="Look this up")]})

    assert result["messages"][-1].content == "looked up hotel"
    assert [message.type for message in result["messages"]].count("tool") == 1


def test_conversation_endpoint_passes_history_and_returns_assistant_reply(monkeypatch):
    observed_messages = []

    def run_conversation(messages):
        observed_messages.extend(messages)
        return "I can help answer general questions."

    monkeypatch.setattr(agent_route, "run_conversation", run_conversation)

    response = client.post(
        "/api/agent/chat",
        json={
            "history": [
                {"role": "user", "content": "Hello"},
                {"role": "assistant", "content": "Hi there!"},
            ],
            "message": "What can you do?",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "I can help answer general questions."}
    assert [message.content for message in observed_messages] == [
        "Hello",
        "Hi there!",
        "What can you do?",
    ]
    assert isinstance(observed_messages[0], HumanMessage)
    assert isinstance(observed_messages[1], AIMessage)
    assert isinstance(observed_messages[2], HumanMessage)


def test_conversation_endpoint_validates_blank_messages():
    response = client.post("/api/agent/chat", json={"message": "   "})

    assert response.status_code == 422


def test_conversation_endpoint_returns_service_unavailable_for_agent_errors(monkeypatch):
    def fail_conversation(messages):
        raise agent_graph.AgentConfigurationError("GEMINI_API_KEY is required")

    monkeypatch.setattr(agent_route, "run_conversation", fail_conversation)

    response = client.post("/api/agent/chat", json={"message": "Hello"})

    assert response.status_code == 503
    assert response.json()["detail"] == "GEMINI_API_KEY is required"


def test_create_gemini_chat_model_uses_configured_model_and_key(monkeypatch):
    observed = {}

    class FakeChatModel:
        def __init__(self, **kwargs):
            observed.update(kwargs)

    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")
    monkeypatch.setattr(get_settings(), "gemini_chat_model", "test-gemini-chat")
    monkeypatch.setattr(agent_graph, "ChatGoogleGenerativeAI", FakeChatModel)

    agent_graph.create_gemini_chat_model()

    assert observed == {
        "model": "test-gemini-chat",
        "api_key": "test-key",
        "temperature": 0.2,
    }


def test_create_gemini_chat_model_requires_api_key(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    with pytest.raises(agent_graph.AgentConfigurationError, match="GEMINI_API_KEY"):
        agent_graph.create_gemini_chat_model()
