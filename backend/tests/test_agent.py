import sqlite3

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.agent import graph as agent_graph
from app.api.routes.auth import get_optional_current_user
from app.api.routes import agent as agent_route
from app.core.security import create_access_token
from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import User, UserRole


client = TestClient(app)


class FakeToolCallingModel:
    def __init__(self, response_for_messages):
        self.response_for_messages = response_for_messages
        self.bound_tools = []

    def bind_tools(self, tools):
        self.bound_tools = list(tools)
        return self

    def invoke(self, messages):
        return self.response_for_messages(messages)


def test_basic_agent_graph_runs_assistant_and_returns_response():
    observed_messages = []

    def respond(messages):
        observed_messages.extend(messages)
        return AIMessage(content="Hello! How can I help with your stay?")

    graph = agent_graph.build_agent_graph(
        RunnableLambda(respond),
        tools=[],
        checkpointer=MemorySaver(),
    )
    result = graph.invoke(
        {"messages": [HumanMessage(content="Hello")]},
        config={"configurable": {"thread_id": "basic-agent-test"}},
    )

    assert result["messages"][-1].content == "Hello! How can I help with your stay?"
    assert isinstance(observed_messages[0], SystemMessage)
    assert observed_messages[-1].content == "Hello"
    assert len(observed_messages) == 2


def test_run_conversation_extracts_text_from_content_blocks(monkeypatch):
    class FakeGraph:
        def invoke(self, *_args, **_kwargs):
            return {
                "messages": [
                    AIMessage(
                        content=[
                            {"type": "text", "text": "Hello! "},
                            {"type": "thought", "text": "internal reasoning"},
                            {"type": "text", "text": "How can I help?"},
                        ]
                    )
                ]
            }

    monkeypatch.setattr(agent_graph, "build_agent_graph", lambda **_kwargs: FakeGraph())

    reply = agent_graph.run_conversation("test-thread", "Hi")

    assert reply == "Hello! How can I help?"


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [HumanMessage(content="not an assistant response")],
    ],
)
def test_run_conversation_rejects_malformed_graph_results(monkeypatch, messages):
    class MalformedGraph:
        def invoke(self, *_args, **_kwargs):
            return {"messages": messages}

    monkeypatch.setattr(agent_graph, "build_agent_graph", lambda **_kwargs: MalformedGraph())

    with pytest.raises(agent_graph.AgentInvocationError, match="unexpected response"):
        agent_graph.run_conversation("malformed-response-test", "Hello")


def test_run_conversation_wraps_and_logs_model_failures(monkeypatch, caplog):
    class FailingGraph:
        def invoke(self, *_args, **_kwargs):
            raise RuntimeError("provider-specific failure detail")

    monkeypatch.setattr(agent_graph, "build_agent_graph", lambda **_kwargs: FailingGraph())

    with pytest.raises(agent_graph.AgentInvocationError, match="could not complete"):
        agent_graph.run_conversation("model-failure-test", "Hello")

    assert "AI conversation failed" in caplog.text
    assert "provider-specific failure detail" in caplog.text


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

    model = FakeToolCallingModel(respond)
    graph = agent_graph.build_agent_graph(model, tools=[example_lookup], checkpointer=MemorySaver())
    result = graph.invoke(
        {"messages": [HumanMessage(content="Look this up")]},
        config={"configurable": {"thread_id": "tool-routing-test"}},
    )

    assert result["messages"][-1].content == "looked up hotel"
    assert [message.type for message in result["messages"]].count("tool") == 1
    assert model.bound_tools == [example_lookup]


def test_tool_failures_are_logged_and_reported_without_exposing_exception_details(caplog):
    @tool
    def failing_lookup(value: str) -> str:
        """Raise an internal error for testing tool failure handling."""
        raise RuntimeError(f"database password unavailable for {value}")

    def respond(messages):
        if messages[-1].type == "human":
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "failing_lookup",
                        "args": {"value": "hotel"},
                        "id": "failing-tool-test",
                        "type": "tool_call",
                    }
                ],
            )
        assert messages[-1].type == "tool"
        assert "database password unavailable" not in messages[-1].content
        return AIMessage(content="The lookup did not complete; please try again.")

    graph = agent_graph.build_agent_graph(
        FakeToolCallingModel(respond),
        tools=[failing_lookup],
        checkpointer=MemorySaver(),
    )
    result = graph.invoke(
        {"messages": [HumanMessage(content="Look up the hotel")]},
        config={"configurable": {"thread_id": "tool-error-test"}},
    )

    assert result["messages"][-1].content == "The lookup did not complete; please try again."
    assert "Agent tool execution failed" in caplog.text
    assert "database password unavailable" in caplog.text


def test_conversation_endpoint_passes_history_and_returns_assistant_reply(monkeypatch):
    observed_messages = []
    observed_customer_ids = []

    def run_conversation(conversation_id, message, history, customer_id=None, user_role=None):
        observed_messages.extend([*history, HumanMessage(content=message)])
        observed_customer_ids.append(customer_id)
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
    assert response.json()["reply"] == "I can help answer general questions."
    assert response.json()["conversation_id"]
    assert [message.content for message in observed_messages] == [
        "Hello",
        "Hi there!",
        "What can you do?",
    ]
    assert isinstance(observed_messages[0], HumanMessage)
    assert isinstance(observed_messages[1], AIMessage)
    assert isinstance(observed_messages[2], HumanMessage)
    assert observed_customer_ids == [None]


def test_conversation_endpoint_exposes_booking_tool_for_customer_bearer_token(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with test_session() as db:
        customer = User(
            email="agent-customer-token@example.com",
            password_hash="hash",
            full_name="Agent Customer",
            role=UserRole.CUSTOMER,
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)
        customer_id = customer.id
    bound_tool_names = []
    system_prompts = []
    previous_db_override = app.dependency_overrides.get(get_db)
    previous_user_override = app.dependency_overrides.get(get_optional_current_user)
    checkpointer = MemorySaver()

    def override_db():
        with test_session() as db:
            yield db

    class CustomerAwareModel:
        def bind_tools(self, tools):
            bound_tool_names.extend(tool.name for tool in tools)
            return self

        def invoke(self, messages):
            system_prompts.append(messages[0].content)
            return AIMessage(content="I can help with your booking.")

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides.pop(get_optional_current_user, None)
    monkeypatch.setattr(agent_graph, "create_gemini_chat_model", CustomerAwareModel)
    monkeypatch.setattr(agent_graph, "get_checkpointer", lambda: checkpointer)
    token = create_access_token(str(customer_id), UserRole.CUSTOMER.value)
    try:
        response = client.post(
            "/api/agent/chat",
            json={"message": "Book me a room"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        if previous_db_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_db_override
        if previous_user_override is not None:
            app.dependency_overrides[get_optional_current_user] = previous_user_override
        engine.dispose()

    assert response.status_code == 200
    assert response.json()["reply"] == "I can help with your booking."
    assert "create_booking" in bound_tool_names
    assert "Never tell this customer that you lack a booking tool" in system_prompts[0]


def test_conversation_endpoint_passes_authenticated_owner_role_to_agent(monkeypatch):
    owner = User(
        id=42,
        email="agent-owner@example.com",
        password_hash="hash",
        full_name="Agent Owner",
        role=UserRole.HOTEL_OWNER,
    )
    previous_override = app.dependency_overrides.get(get_optional_current_user)
    app.dependency_overrides[get_optional_current_user] = lambda: owner
    observed_roles = []

    def run_conversation(conversation_id, message, history, customer_id=None, user_role=None):
        observed_roles.append(user_role)
        return "Use a customer account to book."

    monkeypatch.setattr(agent_route, "run_conversation", run_conversation)
    try:
        response = client.post("/api/agent/chat", json={"message": "Book me a room"})
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_optional_current_user, None)
        else:
            app.dependency_overrides[get_optional_current_user] = previous_override

    assert response.status_code == 200
    assert observed_roles == [UserRole.HOTEL_OWNER]


def test_conversation_endpoint_validates_blank_messages():
    response = client.post("/api/agent/chat", json={"message": "   "})

    assert response.status_code == 422


def test_conversation_endpoint_rejects_invalid_optional_bearer_token():
    response = client.post(
        "/api/agent/chat",
        json={"message": "Hello"},
        headers={"Authorization": "Bearer invalid"},
    )

    assert response.status_code == 401


def test_conversation_endpoint_returns_service_unavailable_for_agent_errors(monkeypatch):
    def fail_conversation(conversation_id, message, history, customer_id=None, user_role=None):
        raise agent_graph.AgentConfigurationError("GEMINI_API_KEY is required")

    monkeypatch.setattr(agent_route, "run_conversation", fail_conversation)

    response = client.post("/api/agent/chat", json={"message": "Hello"})

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "The AI assistant is not configured. Please contact the administrator."
    )
    assert "GEMINI_API_KEY" not in response.text


def test_conversation_endpoint_returns_sanitized_service_error(monkeypatch):
    class FailingModel:
        def bind_tools(self, _tools):
            return self

        def invoke(self, _messages):
            raise RuntimeError("provider-specific failure detail")

    monkeypatch.setattr(agent_graph, "create_gemini_chat_model", FailingModel)
    monkeypatch.setattr(agent_graph, "get_checkpointer", MemorySaver)

    response = client.post("/api/agent/chat", json={"message": "Hello"})

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "The AI assistant could not complete the request. Please try again."
    )
    assert "provider-specific failure detail" not in response.text


def test_conversation_endpoint_persists_and_manages_thread_history(monkeypatch, tmp_path):
    checkpoint_path = tmp_path / "agent-checkpoints.sqlite"
    connection = sqlite3.connect(checkpoint_path, check_same_thread=False)
    checkpointer = SqliteSaver(connection)
    checkpointer.setup()
    monkeypatch.setattr(agent_graph, "get_checkpointer", lambda: checkpointer)

    def respond(messages):
        user_turns = [message for message in messages if isinstance(message, HumanMessage)]
        return AIMessage(content=f"Reply {len(user_turns)}")

    monkeypatch.setattr(
        agent_graph,
        "create_gemini_chat_model",
        lambda: FakeToolCallingModel(respond),
    )

    first_response = client.post("/api/agent/chat", json={"message": "First question"})
    assert first_response.status_code == 200
    conversation_id = first_response.json()["conversation_id"]
    assert first_response.json()["reply"] == "Reply 1"

    second_response = client.post(
        "/api/agent/chat",
        json={"conversation_id": conversation_id, "message": "Follow-up question"},
    )
    assert second_response.status_code == 200
    assert second_response.json() == {"conversation_id": conversation_id, "reply": "Reply 2"}

    connection.close()
    connection = sqlite3.connect(checkpoint_path, check_same_thread=False)
    checkpointer = SqliteSaver(connection)
    checkpointer.setup()
    monkeypatch.setattr(agent_graph, "get_checkpointer", lambda: checkpointer)

    history_response = client.get(f"/api/agent/conversations/{conversation_id}")
    assert history_response.status_code == 200
    assert history_response.json() == {
        "conversation_id": conversation_id,
        "messages": [
            {"role": "user", "content": "First question"},
            {"role": "assistant", "content": "Reply 1"},
            {"role": "user", "content": "Follow-up question"},
            {"role": "assistant", "content": "Reply 2"},
        ],
    }

    delete_response = client.delete(f"/api/agent/conversations/{conversation_id}")
    assert delete_response.status_code == 204
    assert client.get(f"/api/agent/conversations/{conversation_id}").status_code == 404
    connection.close()


def test_conversation_endpoint_rejects_history_with_existing_conversation_id():
    response = client.post(
        "/api/agent/chat",
        json={
            "conversation_id": "d0d5b50d-e6cc-4fad-8a8b-bc0e0a57b050",
            "message": "Follow-up",
            "history": [{"role": "user", "content": "Previous"}],
        },
    )

    assert response.status_code == 422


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
