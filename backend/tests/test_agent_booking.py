import json
from datetime import date

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.agent import booking_tool
from app.ai.agent.booking_tool import create_booking_tool
from app.ai.agent.confirmation import is_explicit_confirmation
from app.ai.agent.graph import TOOLS, build_agent_graph
from app.database.session import Base
from app.models import Booking, Hotel, Room, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(
    email="agent-booking-owner@example.com",
    password_hash="hash",
    full_name="Agent Booking Owner",
    role=UserRole.HOTEL_OWNER,
)
customer = User(
    email="agent-booking-customer@example.com",
    password_hash="hash",
    full_name="Agent Booking Customer",
    role=UserRole.CUSTOMER,
)
hotel = Hotel(
    owner=owner,
    name="Agent Booking Hotel",
    location="Delhi",
    rooms=[
        Room(
            name="Business Room",
            category="Business",
            capacity=2,
            quantity=2,
            price_per_night=5000,
        )
    ],
)
with TestingSessionLocal() as db:
    db.add_all([owner, customer, hotel])
    db.commit()
    db.refresh(customer)
    db.refresh(hotel)
    customer_id = customer.id
    hotel_id = hotel.id
    room_id = hotel.rooms[0].id


def test_booking_tool_is_only_available_to_authenticated_customers():
    assert all(agent_tool.name != "create_booking" for agent_tool in TOOLS)
    tool = create_booking_tool(customer_id)
    assert tool.name == "create_booking"


def test_booking_confirmation_phrases_are_explicit_and_action_specific():
    assert is_explicit_confirmation("Yes, I confirm the booking.", "booking")
    assert is_explicit_confirmation("Yes, cancel it.", "cancellation")
    assert not is_explicit_confirmation("Yes, cancel it.", "booking")
    assert not is_explicit_confirmation("Yes, I confirm the booking.", "cancellation")


def test_agent_creates_booking_only_after_matching_quote_and_explicit_confirmation(monkeypatch):
    monkeypatch.setattr(booking_tool, "SessionLocal", TestingSessionLocal)

    class BookingModel:
        def bind_tools(self, tools):
            assert any(agent_tool.name == "create_booking" for agent_tool in tools)
            return self

        def invoke(self, messages):
            if isinstance(messages[-1], HumanMessage):
                is_confirmation = messages[-1].content.casefold() in {
                    "yes",
                    "yes, confirm",
                    "yes, i confirm the booking",
                }
                arguments = {
                    "hotel_id": hotel_id,
                    "room_id": room_id,
                    "check_in": "2027-05-10",
                    "check_out": "2027-05-12",
                    "rooms_booked": 1,
                    "confirmed": False,
                }
                if is_confirmation:
                    arguments.update(
                        check_in="2027-05-11",
                        check_out="2027-05-13",
                        rooms_booked=2,
                    )
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "create_booking",
                            "args": arguments,
                            "id": f"booking-call-{len(messages)}",
                            "type": "tool_call",
                        }
                    ],
                )
            assert isinstance(messages[-1], ToolMessage)
            return AIMessage(content=messages[-1].content)

    graph = build_agent_graph(
        model=BookingModel(),
        checkpointer=MemorySaver(),
        customer_id=customer_id,
    )
    config = {"configurable": {"thread_id": "booking-confirmation-test"}}

    quote_response = graph.invoke(
        {"messages": [HumanMessage(content="Please book this room for those dates")]},
        config=config,
    )
    quote = json.loads(quote_response["messages"][-2].content)
    assert quote["status"] == "confirmation_required"
    assert quote["hotel_name"] == "Agent Booking Hotel"
    assert quote["room_name"] == "Business Room"
    assert quote["total_price"] == "10000.00"
    with TestingSessionLocal() as db:
        assert db.scalar(
            select(func.count()).select_from(Booking).where(Booking.check_in == date(2027, 5, 10))
        ) == 0

    booking_response = graph.invoke(
        {"messages": [HumanMessage(content="Yes, I confirm the booking")]},
        config=config,
    )
    created = json.loads(booking_response["messages"][-2].content)
    assert created["status"] == "confirmed"
    assert created["booking_id"] > 0
    assert created["customer_id"] == customer_id
    assert created["total_price"] == "10000.00"
    with TestingSessionLocal() as db:
        booking = db.scalar(select(Booking).where(Booking.check_in == date(2027, 5, 10)))
        assert booking.customer_id == customer_id
        assert booking.room.hotel_id == hotel_id
        assert booking.check_out == date(2027, 5, 12)
        assert booking.rooms_booked == 1


def test_booking_tool_does_not_create_without_prior_quote_or_explicit_yes(monkeypatch):
    monkeypatch.setattr(booking_tool, "SessionLocal", TestingSessionLocal)

    class PrematureBookingModel:
        def bind_tools(self, tools):
            assert any(agent_tool.name == "create_booking" for agent_tool in tools)
            return self

        def invoke(self, messages):
            if isinstance(messages[-1], HumanMessage):
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "create_booking",
                            "args": {
                                "hotel_id": hotel_id,
                                "room_id": room_id,
                                "check_in": "2027-05-20",
                                "check_out": "2027-05-22",
                                "rooms_booked": 1,
                                "confirmed": True,
                            },
                            "id": "premature-booking-call",
                            "type": "tool_call",
                        }
                    ],
                )
            return AIMessage(content=messages[-1].content)

    graph = build_agent_graph(
        model=PrematureBookingModel(),
        checkpointer=MemorySaver(),
        customer_id=customer_id,
    )
    result = graph.invoke(
        {"messages": [HumanMessage(content="Yes")]},
        config={"configurable": {"thread_id": "premature-booking-test"}},
    )
    tool_result = json.loads(result["messages"][-2].content)
    assert tool_result["status"] == "confirmation_required"
    with TestingSessionLocal() as db:
        assert db.scalar(
            select(func.count()).select_from(Booking).where(Booking.check_in == date(2027, 5, 20))
        ) == 0


def test_booking_confirmation_tool_schema_hides_injected_state():
    booking_tool_instance = create_booking_tool(customer_id)
    assert "state" not in booking_tool_instance.args
    assert {"hotel_id", "room_id", "check_in", "check_out", "confirmed"} <= set(
        booking_tool_instance.args
    )
