import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.agent import staff_handoff_tool
from app.ai.agent.graph import build_agent_graph
from app.api.routes.auth import get_current_user
from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import (
    Hotel,
    StaffChatConversation,
    StaffChatMessage,
    StaffConversationStatus,
    StaffMessageSender,
    User,
    UserRole,
)
from app.services.staff_chat_service import (
    StaffChatNotFoundError,
    create_staff_handoff,
    start_staff_conversation,
)

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(
    email="staff-chat-agent-owner@example.com",
    password_hash="hash",
    full_name="Staff Chat Owner",
    role=UserRole.HOTEL_OWNER,
)
other_owner = User(
    email="staff-chat-other-owner@example.com",
    password_hash="hash",
    full_name="Other Staff Chat Owner",
    role=UserRole.HOTEL_OWNER,
)
customer = User(
    email="staff-chat-agent-customer@example.com",
    password_hash="hash",
    full_name="Staff Chat Customer",
    role=UserRole.CUSTOMER,
)
other_customer = User(
    email="staff-chat-other-customer@example.com",
    password_hash="hash",
    full_name="Other Staff Chat Customer",
    role=UserRole.CUSTOMER,
)
hotel = Hotel(owner=owner, name="Staff Chat Hotel", location="Delhi")
other_hotel = Hotel(owner=other_owner, name="Other Staff Chat Hotel", location="Pune")
with TestingSessionLocal() as db:
    db.add_all([owner, other_owner, customer, other_customer, hotel, other_hotel])
    db.commit()
    for item in (owner, other_owner, customer, other_customer, hotel, other_hotel):
        db.refresh(item)
    customer_id = customer.id
    hotel_id = hotel.id


@pytest.fixture
def api_client():
    selected_user = {"user": customer}

    def override_db():
        with TestingSessionLocal() as db:
            yield db

    previous_db_override = app.dependency_overrides.get(get_db)
    previous_user_override = app.dependency_overrides.get(get_current_user)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: selected_user["user"]
    try:
        client = TestClient(app)
        yield client, selected_user
    finally:
        if previous_db_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_db_override
        if previous_user_override is None:
            app.dependency_overrides.pop(get_current_user, None)
        else:
            app.dependency_overrides[get_current_user] = previous_user_override


@pytest.fixture(autouse=True)
def use_test_database(monkeypatch):
    monkeypatch.setattr(staff_handoff_tool, "SessionLocal", TestingSessionLocal)


def create_handoff() -> int:
    with TestingSessionLocal() as db:
        conversation = StaffChatConversation(
            hotel_id=hotel_id,
            customer_id=customer_id,
            status=StaffConversationStatus.OPEN,
        )
        db.add(conversation)
        db.flush()
        db.add(
            StaffChatMessage(
                conversation_id=conversation.id,
                sender_type=StaffMessageSender.AI_ASSISTANT,
                content="Customer asked for help with check-in.",
            )
        )
        db.commit()
        return conversation.id


def test_agent_handoff_opens_staff_chat_and_shares_conversation_context():
    class HandoffModel:
        def bind_tools(self, tools):
            assert any(item.name == "request_human_handoff" for item in tools)
            return self

        def invoke(self, messages):
            if isinstance(messages[-1], HumanMessage):
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "request_human_handoff",
                            "args": {"hotel_id": hotel_id, "reason": "I need help with check-in."},
                            "id": "staff-handoff-call",
                            "type": "tool_call",
                        }
                    ],
                )
            assert isinstance(messages[-1], ToolMessage)
            return AIMessage(content=f"I opened staff chat: {messages[-1].content}")

    graph = build_agent_graph(
        model=HandoffModel(),
        checkpointer=MemorySaver(),
        customer_id=customer_id,
    )
    result = graph.invoke(
        {"messages": [HumanMessage(content="Please connect me with hotel staff about check-in.")]},
        config={"configurable": {"thread_id": "staff-handoff-agent-test"}},
    )
    tool_result = json.loads(result["messages"][-2].content)

    assert tool_result["status"] == "handed_off"
    assert tool_result["hotel_name"] == "Staff Chat Hotel"
    assert tool_result["staff_conversation_id"] > 0
    with TestingSessionLocal() as db:
        conversation = db.get(StaffChatConversation, tool_result["staff_conversation_id"])
        message = db.query(StaffChatMessage).filter_by(conversation_id=conversation.id).one()
        assert conversation.customer_id == customer_id
        assert message.sender_type == StaffMessageSender.AI_ASSISTANT
        assert "I need help with check-in." in message.content
        assert "Please connect me with hotel staff about check-in." in message.content


def test_handoff_reuses_existing_open_customer_hotel_conversation():
    existing_id = create_handoff()
    with TestingSessionLocal() as db:
        result = create_staff_handoff(
            db,
            db.get(User, customer_id),
            hotel_id,
            "Customer requested hotel staff.\nReason: Also ask about parking.",
        )

    assert result["conversation"]["id"] == existing_id
    with TestingSessionLocal() as db:
        messages = db.query(StaffChatMessage).filter_by(conversation_id=existing_id).all()
        assert len(messages) == 2
        assert "Also ask about parking." in messages[-1].content


def test_customer_can_start_staff_conversation_from_hotel_and_reuse_open_thread(api_client):
    client, _selected_user = api_client

    response = client.post(
        "/api/staff-chat/conversations",
        json={"hotel_id": hotel_id, "content": "I have a question about check-in."},
    )

    assert response.status_code == 201
    conversation_id = response.json()["id"]
    assert response.json()["hotel_id"] == hotel_id
    assert response.json()["status"] == "open"

    messages = client.get(f"/api/staff-chat/conversations/{conversation_id}/messages")
    assert messages.status_code == 200
    assert messages.json()[-1]["content"] == "I have a question about check-in."
    assert messages.json()[-1]["sender_type"] == "customer"

    repeated = client.post(
        "/api/staff-chat/conversations",
        json={"hotel_id": hotel_id, "content": "Following up on my question."},
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == conversation_id
    with TestingSessionLocal() as db:
        messages = (
            db.query(StaffChatMessage)
            .filter_by(conversation_id=conversation_id)
            .order_by(StaffChatMessage.id)
            .all()
        )
        assert messages[-2].content == "I have a question about check-in."
        assert messages[-1].content == "Following up on my question."


def test_only_customers_can_start_staff_conversations_and_hotel_must_exist(api_client):
    client, selected_user = api_client

    missing_hotel = client.post(
        "/api/staff-chat/conversations",
        json={"hotel_id": 999999, "content": "Please contact me."},
    )
    assert missing_hotel.status_code == 404

    selected_user["user"] = owner
    owner_attempt = client.post(
        "/api/staff-chat/conversations",
        json={"hotel_id": hotel_id, "content": "I am an owner."},
    )
    assert owner_attempt.status_code == 403


def test_customer_and_hotel_owner_can_exchange_messages_but_other_users_cannot(api_client):
    client, selected_user = api_client
    conversation_id = create_handoff()

    customer_list = client.get("/api/staff-chat/conversations")
    assert customer_list.status_code == 200
    assert conversation_id in [item["id"] for item in customer_list.json()]

    selected_user["user"] = owner
    owner_list = client.get("/api/staff-chat/conversations")
    assert owner_list.status_code == 200
    assert conversation_id in [item["id"] for item in owner_list.json()]

    owner_reply = client.post(
        f"/api/staff-chat/conversations/{conversation_id}/messages",
        json={"content": "Check-in starts at 3 PM."},
    )
    assert owner_reply.status_code == 201
    assert owner_reply.json()["sender_type"] == "hotel_owner"

    selected_user["user"] = customer
    customer_reply = client.post(
        f"/api/staff-chat/conversations/{conversation_id}/messages",
        json={"content": "Thank you."},
    )
    assert customer_reply.status_code == 201
    messages = client.get(f"/api/staff-chat/conversations/{conversation_id}/messages")
    assert messages.status_code == 200
    assert [message["sender_type"] for message in messages.json()] == [
        "ai_assistant",
        "hotel_owner",
        "customer",
    ]

    selected_user["user"] = other_customer
    assert client.get(f"/api/staff-chat/conversations/{conversation_id}/messages").status_code == 403
    selected_user["user"] = other_owner
    assert client.post(
        f"/api/staff-chat/conversations/{conversation_id}/messages",
        json={"content": "Not your hotel."},
    ).status_code == 403


def test_closed_conversation_rejects_new_messages(api_client):
    client, selected_user = api_client
    conversation_id = create_handoff()
    selected_user["user"] = owner

    closed = client.post(f"/api/staff-chat/conversations/{conversation_id}/close")
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    response = client.post(
        f"/api/staff-chat/conversations/{conversation_id}/messages",
        json={"content": "Can I still reply?"},
    )
    assert response.status_code == 409


def test_staff_chat_rejects_blank_messages_and_missing_hotels(api_client):
    client, _ = api_client
    response = client.post(
        "/api/staff-chat/conversations/1/messages",
        json={"content": "   "},
    )
    assert response.status_code == 422

    with TestingSessionLocal() as db:
        with pytest.raises(StaffChatNotFoundError):
            create_staff_handoff(
                db,
                db.get(User, customer_id),
                999999,
                "Customer requested hotel staff.\nReason: Need assistance.",
            )


def test_owner_cannot_close_a_conversation_for_another_hotel(api_client):
    client, selected_user = api_client
    conversation_id = create_handoff()
    selected_user["user"] = other_owner

    response = client.post(f"/api/staff-chat/conversations/{conversation_id}/close")
    assert response.status_code == 403
