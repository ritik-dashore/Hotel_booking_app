import json
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.agent import booking_tool, graph as agent_graph, hotel_search, room_tools
from app.api.routes.auth import get_optional_current_user
from app.core.security import create_access_token
from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import Booking, Hotel, Room, User, UserRole


def test_authenticated_customer_can_search_check_availability_and_confirm_booking(
    monkeypatch,
):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    owner = User(
        email="agent-e2e-owner@example.com",
        password_hash="hash",
        full_name="E2E Owner",
        role=UserRole.HOTEL_OWNER,
    )
    customer = User(
        email="agent-e2e-customer@example.com",
        password_hash="hash",
        full_name="E2E Customer",
        role=UserRole.CUSTOMER,
    )
    hotel = Hotel(
        owner=owner,
        name="E2E Jaipur Hotel",
        location="Jaipur",
        rooms=[
            Room(
                name="E2E Standard Room",
                category="Standard",
                capacity=2,
                quantity=2,
                price_per_night=Decimal("2500.00"),
            )
        ],
    )
    with test_session() as db:
        db.add_all([owner, customer, hotel])
        db.commit()
        db.refresh(customer)
        db.refresh(hotel)
        db.refresh(hotel.rooms[0])
        customer_id = customer.id
        hotel_id = hotel.id
        room_id = hotel.rooms[0].id

    def override_db():
        with test_session() as db:
            yield db

    class DeterministicAgentModel:
        def bind_tools(self, tools):
            self.tool_names = {item.name for item in tools}
            assert {"search_rooms", "check_room_availability", "create_booking"} <= self.tool_names
            return self

        def invoke(self, messages):
            latest = messages[-1]
            if isinstance(latest, ToolMessage):
                result = json.loads(latest.content)
                return AIMessage(content=f"{latest.name} result: {json.dumps(result)}")

            assert isinstance(latest, HumanMessage)
            text = latest.content.casefold()
            if text == "find rooms in jaipur":
                name = "search_rooms"
                arguments = {"location": "Jaipur", "min_capacity": 2}
            elif text == "check room availability":
                name = "check_room_availability"
                arguments = {
                    "hotel_id": hotel_id,
                    "room_id": room_id,
                    "check_in": "2030-07-10",
                    "check_out": "2030-07-12",
                    "rooms_requested": 1,
                }
            elif text == "book the room":
                name = "create_booking"
                arguments = {
                    "hotel_id": hotel_id,
                    "room_id": room_id,
                    "check_in": "2030-07-10",
                    "check_out": "2030-07-12",
                    "rooms_booked": 1,
                    "confirmed": False,
                }
            elif text == "yes, confirm":
                name = "create_booking"
                arguments = {
                    "hotel_id": hotel_id,
                    "room_id": room_id,
                    "check_in": "2030-07-11",
                    "check_out": "2030-07-13",
                    "rooms_booked": 2,
                    "confirmed": False,
                }
            else:
                raise AssertionError(f"Unexpected customer message: {latest.content}")

            assert name in self.tool_names
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": name,
                        "args": arguments,
                        "id": f"e2e-{name}-{len(messages)}",
                        "type": "tool_call",
                    }
                ],
            )

    previous_db_override = app.dependency_overrides.get(get_db)
    previous_user_override = app.dependency_overrides.get(get_optional_current_user)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides.pop(get_optional_current_user, None)
    checkpointer = MemorySaver()
    monkeypatch.setattr(agent_graph, "create_gemini_chat_model", DeterministicAgentModel)
    monkeypatch.setattr(agent_graph, "get_checkpointer", lambda: checkpointer)
    monkeypatch.setattr(hotel_search, "SessionLocal", test_session)
    monkeypatch.setattr(room_tools, "SessionLocal", test_session)
    monkeypatch.setattr(booking_tool, "SessionLocal", test_session)

    token = create_access_token(str(customer_id), UserRole.CUSTOMER.value)
    headers = {"Authorization": f"Bearer {token}"}
    try:
        client = TestClient(app)
        search_response = client.post(
            "/api/agent/chat",
            json={"message": "Find rooms in Jaipur"},
            headers=headers,
        )
        assert search_response.status_code == 200
        conversation_id = search_response.json()["conversation_id"]
        assert '"hotel_id":' in search_response.json()["reply"]
        assert '"room_id":' in search_response.json()["reply"]

        availability_response = client.post(
            "/api/agent/chat",
            json={
                "conversation_id": conversation_id,
                "message": "Check room availability",
            },
            headers=headers,
        )
        assert availability_response.status_code == 200
        assert '"available": true' in availability_response.json()["reply"]

        quote_response = client.post(
            "/api/agent/chat",
            json={"conversation_id": conversation_id, "message": "Book the room"},
            headers=headers,
        )
        assert quote_response.status_code == 200
        assert '"status": "confirmation_required"' in quote_response.json()["reply"]
        with test_session() as db:
            assert db.scalar(select(Booking).where(Booking.customer_id == customer_id)) is None

        confirmation_response = client.post(
            "/api/agent/chat",
            json={"conversation_id": conversation_id, "message": "Yes, confirm"},
            headers=headers,
        )
        assert confirmation_response.status_code == 200
        confirmation_data = json.loads(
            confirmation_response.json()["reply"].split(": ", maxsplit=1)[1]
        )
        assert confirmation_data["status"] == "confirmed"
        assert confirmation_data["customer_id"] == customer_id
        assert confirmation_data["total_price"] == "5000.00"

        with test_session() as db:
            booking = db.scalar(select(Booking).where(Booking.customer_id == customer_id))
            assert booking is not None
            assert booking.room_id == room_id
            assert booking.check_in == date(2030, 7, 10)
            assert booking.check_out == date(2030, 7, 12)
            assert booking.rooms_booked == 1
    finally:
        if previous_db_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_db_override
        if previous_user_override is None:
            app.dependency_overrides.pop(get_optional_current_user, None)
        else:
            app.dependency_overrides[get_optional_current_user] = previous_user_override
        engine.dispose()
