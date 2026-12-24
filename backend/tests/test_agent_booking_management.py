import json
from datetime import date, timedelta

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.agent import booking_management_tools
from app.ai.agent.booking_management_tools import (
    create_booking_details_tool,
    create_cancel_booking_tool,
    create_refund_status_tool,
)
from app.ai.agent.graph import build_agent_graph
from app.database.session import Base
from app.models import Booking, BookingStatus, Hotel, RefundStatus, Room, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(
    email="agent-booking-management-owner@example.com",
    password_hash="hash",
    full_name="Booking Management Owner",
    role=UserRole.HOTEL_OWNER,
)
customer = User(
    email="agent-booking-management-customer@example.com",
    password_hash="hash",
    full_name="Booking Management Customer",
    role=UserRole.CUSTOMER,
)
other_customer = User(
    email="agent-booking-management-other@example.com",
    password_hash="hash",
    full_name="Other Booking Customer",
    role=UserRole.CUSTOMER,
)
hotel = Hotel(
    owner=owner,
    name="Booking Management Hotel",
    location="Delhi",
    rooms=[
        Room(
            name="Business Room",
            category="Business",
            capacity=2,
            quantity=5,
            price_per_night=5000,
        )
    ],
)
with TestingSessionLocal() as db:
    db.add_all([owner, customer, other_customer, hotel])
    db.commit()
    db.refresh(customer)
    db.refresh(other_customer)
    db.refresh(hotel)
    customer_id = customer.id
    other_customer_id = other_customer.id
    hotel_id = hotel.id
    room_id = hotel.rooms[0].id


def create_test_booking(customer: User = customer) -> int:
    return create_test_booking_for_date(customer, date.today() + timedelta(days=400))


def create_test_booking_for_date(customer: User, check_in: date) -> int:
    with TestingSessionLocal() as db:
        booking = Booking(
            room_id=room_id,
            customer_id=customer.id,
            check_in=check_in,
            check_out=check_in + timedelta(days=2),
            rooms_booked=1,
            status=BookingStatus.CONFIRMED,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        return booking.id


def test_booking_details_tool_returns_only_the_authenticated_customers_booking(monkeypatch):
    monkeypatch.setattr(booking_management_tools, "SessionLocal", TestingSessionLocal)
    customer_booking_id = create_test_booking()
    other_booking_id = create_test_booking(other_customer)
    tool = create_booking_details_tool(customer_id)

    own_booking = json.loads(tool.invoke({"booking_id": customer_booking_id}))
    other_booking = json.loads(tool.invoke({"booking_id": other_booking_id}))

    assert own_booking["status"] == "found"
    assert own_booking["booking_status"] == "confirmed"
    assert own_booking["booking_id"] == customer_booking_id
    assert own_booking["customer_id"] == customer_id
    assert own_booking["hotel_name"] == "Booking Management Hotel"
    assert own_booking["room_name"] == "Business Room"
    assert own_booking["total_price"] == "10000.00"
    assert other_booking == {
        "status": "not_found",
        "message": "Booking not found in your booking history.",
    }


def test_refund_status_tool_returns_status_only_for_customers_own_booking(monkeypatch):
    monkeypatch.setattr(booking_management_tools, "SessionLocal", TestingSessionLocal)
    customer_booking_id = create_test_booking()
    other_booking_id = create_test_booking(other_customer)
    with TestingSessionLocal() as db:
        booking = db.get(Booking, customer_booking_id)
        booking.status = BookingStatus.CANCELLED
        booking.cancelled_at = date.today() - timedelta(days=8)
        booking.refund_status = RefundStatus.COMPLETED
        booking.refund_amount = 10000
        db.commit()
    tool = create_refund_status_tool(customer_id)

    own_refund = json.loads(tool.invoke({"booking_id": customer_booking_id}))
    other_refund = json.loads(tool.invoke({"booking_id": other_booking_id}))

    assert own_refund == {
        "status": "found",
        "booking_id": customer_booking_id,
        "booking_status": "cancelled",
        "refund_status": "completed",
        "refund_amount": "10000.00",
        "cancelled_at": (date.today() - timedelta(days=8)).isoformat(),
    }
    assert other_refund == {
        "status": "not_found",
        "message": "Booking not found in your booking history.",
    }


def test_cancellation_tool_previews_refund_without_changing_booking(monkeypatch):
    monkeypatch.setattr(booking_management_tools, "SessionLocal", TestingSessionLocal)
    booking_id = create_test_booking()
    tool = create_cancel_booking_tool(customer_id)

    preview = json.loads(
        tool.invoke(
            {
                "booking_id": booking_id,
                "confirmed": False,
                "state": {"messages": [HumanMessage(content="Cancel this booking")]},
            }
        )
    )

    assert preview["status"] == "confirmation_required"
    assert preview["booking_id"] == booking_id
    assert preview["hotel_name"] == "Booking Management Hotel"
    assert preview["refund_amount"] == "10000.00"
    with TestingSessionLocal() as db:
        booking = db.get(Booking, booking_id)
        assert booking.status == BookingStatus.CONFIRMED
        assert booking.cancelled_at is None


def test_cancellation_tool_hides_other_customers_booking(monkeypatch):
    monkeypatch.setattr(booking_management_tools, "SessionLocal", TestingSessionLocal)
    other_booking_id = create_test_booking(other_customer)
    tool = create_cancel_booking_tool(customer_id)

    result = json.loads(
        tool.invoke(
            {
                "booking_id": other_booking_id,
                "state": {"messages": [HumanMessage(content="Cancel this booking")]},
            }
        )
    )

    assert result == {
        "status": "not_found",
        "message": "Booking not found in your booking history.",
    }


def test_cancellation_tool_rejects_booking_on_checkin_date(monkeypatch):
    monkeypatch.setattr(booking_management_tools, "SessionLocal", TestingSessionLocal)
    booking_id = create_test_booking_for_date(customer, date.today())
    tool = create_cancel_booking_tool(customer_id)

    result = json.loads(
        tool.invoke(
            {
                "booking_id": booking_id,
                "state": {"messages": [HumanMessage(content="Cancel this booking")]},
            }
        )
    )

    assert result["status"] == "ineligible"
    with TestingSessionLocal() as db:
        assert db.get(Booking, booking_id).status == BookingStatus.CONFIRMED


def test_agent_cancels_only_after_explicit_confirmation_of_preview(monkeypatch):
    monkeypatch.setattr(booking_management_tools, "SessionLocal", TestingSessionLocal)
    booking_id = create_test_booking()

    class CancellationModel:
        def bind_tools(self, tools):
            names = {agent_tool.name for agent_tool in tools}
            assert {"get_booking_details", "cancel_booking", "get_refund_status"} <= names
            return self

        def invoke(self, messages):
            if isinstance(messages[-1], HumanMessage):
                confirmed = messages[-1].content.casefold() in {"yes, cancel it", "yes cancel it"}
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "cancel_booking",
                            "args": {"booking_id": booking_id, "confirmed": confirmed},
                            "id": f"cancel-call-{len(messages)}",
                            "type": "tool_call",
                        }
                    ],
                )
            assert isinstance(messages[-1], ToolMessage)
            return AIMessage(content=f"Cancellation result: {messages[-1].content}")

    graph = build_agent_graph(
        model=CancellationModel(),
        checkpointer=MemorySaver(),
        customer_id=customer_id,
    )
    config = {"configurable": {"thread_id": "booking-cancellation-confirmation-test"}}

    preview_response = graph.invoke(
        {"messages": [HumanMessage(content=f"Cancel booking {booking_id}")]},
        config=config,
    )
    preview = json.loads(preview_response["messages"][-2].content)
    assert preview["status"] == "confirmation_required"
    with TestingSessionLocal() as db:
        assert db.get(Booking, booking_id).status == BookingStatus.CONFIRMED

    cancellation_response = graph.invoke(
        {"messages": [HumanMessage(content="Yes, cancel it")]},
        config=config,
    )
    cancellation = json.loads(cancellation_response["messages"][-2].content)
    assert cancellation["status"] == "cancelled"
    assert cancellation["booking_id"] == booking_id
    assert cancellation["refund_amount"] == "10000.00"
    with TestingSessionLocal() as db:
        booking = db.get(Booking, booking_id)
        assert booking.status == BookingStatus.CANCELLED
        assert booking.refund_amount == 10000


def test_confirmation_without_matching_cancellation_quote_does_not_cancel(monkeypatch):
    monkeypatch.setattr(booking_management_tools, "SessionLocal", TestingSessionLocal)
    booking_id = create_test_booking()
    tool = create_cancel_booking_tool(customer_id)

    result = json.loads(
        tool.invoke(
            {
                "booking_id": booking_id,
                "confirmed": True,
                "state": {"messages": [HumanMessage(content="Yes, cancel it")]},
            }
        )
    )

    assert result["status"] == "confirmation_required"
    with TestingSessionLocal() as db:
        assert db.get(Booking, booking_id).status == BookingStatus.CONFIRMED


def test_booking_management_tools_are_only_available_for_customer_graphs(monkeypatch):
    monkeypatch.setattr(booking_management_tools, "SessionLocal", TestingSessionLocal)

    class ToolInspectingModel:
        def __init__(self):
            self.names = set()

        def bind_tools(self, tools):
            self.names = {agent_tool.name for agent_tool in tools}
            return self

        def invoke(self, _messages):
            return AIMessage(content="Ready.")

    customer_model = ToolInspectingModel()
    customer_graph = build_agent_graph(
        model=customer_model,
        checkpointer=MemorySaver(),
        customer_id=customer_id,
    )
    customer_graph.invoke(
        {"messages": [HumanMessage(content="Show my bookings")]},
        config={"configurable": {"thread_id": "booking-management-customer-tools"}},
    )
    assert {"get_booking_details", "cancel_booking", "get_refund_status"} <= customer_model.names

    anonymous_model = ToolInspectingModel()
    anonymous_graph = build_agent_graph(model=anonymous_model, checkpointer=MemorySaver())
    anonymous_graph.invoke(
        {"messages": [HumanMessage(content="Show my bookings")]},
        config={"configurable": {"thread_id": "booking-management-anonymous-tools"}},
    )
    assert "get_booking_details" not in anonymous_model.names
    assert "cancel_booking" not in anonymous_model.names
    assert "get_refund_status" not in anonymous_model.names


def test_booking_management_tool_schemas_hide_injected_customer_and_state():
    details_tool = create_booking_details_tool(customer_id)
    refund_tool = create_refund_status_tool(customer_id)
    cancellation_tool = create_cancel_booking_tool(customer_id)

    assert set(details_tool.args) == {"booking_id"}
    assert set(refund_tool.args) == {"booking_id"}
    assert "state" not in cancellation_tool.args
    assert set(cancellation_tool.args) == {"booking_id", "confirmed"}
