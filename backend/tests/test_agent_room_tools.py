import json
from datetime import date

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.agent import room_tools
from app.ai.agent.graph import TOOLS, build_agent_graph
from app.database.session import Base
from app.models import Booking, BookingStatus, Hotel, Room, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(
    email="agent-room-owner@example.com",
    password_hash="hash",
    full_name="Agent Room Owner",
    role=UserRole.HOTEL_OWNER,
)
customer = User(
    email="agent-room-customer@example.com",
    password_hash="hash",
    full_name="Agent Room Customer",
    role=UserRole.CUSTOMER,
)
hotel = Hotel(
    owner=owner,
    name="Agent Room Hotel",
    location="Goa, India",
    rooms=[
        Room(
            name="Family Suite",
            category="Suite",
            capacity=4,
            quantity=2,
            price_per_night=4500,
        ),
        Room(
            name="Budget Room",
            category="Standard",
            capacity=2,
            quantity=3,
            price_per_night=1800,
        ),
    ],
)
with TestingSessionLocal() as db:
    db.add_all([owner, customer, hotel])
    db.commit()
    db.refresh(hotel)
    db.refresh(customer)
    hotel_id = hotel.id
    suite_id, standard_id = [room.id for room in hotel.rooms]
    db.add(
        Booking(
            room_id=suite_id,
            customer_id=customer.id,
            check_in=date(2027, 1, 10),
            check_out=date(2027, 1, 15),
            rooms_booked=1,
            status=BookingStatus.CONFIRMED,
        )
    )
    db.commit()


@pytest.fixture(autouse=True)
def use_test_database(monkeypatch):
    monkeypatch.setattr(room_tools, "SessionLocal", TestingSessionLocal)


def test_search_rooms_filters_and_returns_ids_needed_for_availability():
    result = room_tools.search_rooms.invoke(
        {
            "location": "goa",
            "min_price": 4000,
            "max_price": 5000,
            "min_capacity": 3,
            "category": "suite",
        }
    )

    rooms = json.loads(result)
    assert rooms == [
        {
            "hotel_id": hotel_id,
            "hotel_name": "Agent Room Hotel",
            "location": "Goa, India",
            "room_id": suite_id,
            "room_name": "Family Suite",
            "category": "Suite",
            "capacity": 4,
            "quantity": 2,
            "price_per_night": "4500.00",
        }
    ]


def test_search_rooms_reports_no_matches_and_validates_filters():
    assert room_tools.search_rooms.invoke({"location": "Tokyo"}) == (
        "No rooms matched the supplied search criteria."
    )
    with pytest.raises(ValueError, match="min_price cannot exceed max_price"):
        room_tools.search_rooms.invoke({"min_price": 6000, "max_price": 3000})
    with pytest.raises(ValueError, match="category must not be blank"):
        room_tools.search_rooms.invoke({"category": " "})


def test_check_room_availability_returns_date_specific_inventory():
    result = json.loads(
        room_tools.check_room_availability.invoke(
            {
                "hotel_id": hotel_id,
                "room_id": suite_id,
                "check_in": "2027-01-12",
                "check_out": "2027-01-16",
                "rooms_requested": 1,
            }
        )
    )

    assert result == {
        "hotel_id": hotel_id,
        "room_id": suite_id,
        "check_in": "2027-01-12",
        "check_out": "2027-01-16",
        "rooms_requested": 1,
        "available": True,
        "available_quantity": 1,
    }


def test_check_room_availability_reports_unavailable_and_unknown_rooms():
    result = json.loads(
        room_tools.check_room_availability.invoke(
            {
                "hotel_id": hotel_id,
                "room_id": suite_id,
                "check_in": "2027-01-12",
                "check_out": "2027-01-14",
                "rooms_requested": 2,
            }
        )
    )
    assert result["available"] is False
    assert result["available_quantity"] == 1
    assert room_tools.check_room_availability.invoke(
        {
            "hotel_id": hotel_id,
            "room_id": 99999,
            "check_in": "2027-01-12",
            "check_out": "2027-01-14",
        }
    ) == "The specified hotel or room was not found."


def test_check_room_availability_rejects_reversed_dates():
    with pytest.raises(ValueError, match="check_out must be after check_in"):
        room_tools.check_room_availability.invoke(
            {
                "hotel_id": hotel_id,
                "room_id": standard_id,
                "check_in": "2027-01-14",
                "check_out": "2027-01-12",
            }
        )


@pytest.mark.parametrize(
    ("tool_name", "tool_arguments"),
    [
        (
            "search_rooms",
            {"location": "Goa", "min_capacity": 3},
        ),
        (
            "check_room_availability",
            {
                "hotel_id": hotel_id,
                "room_id": suite_id,
                "check_in": "2027-01-12",
                "check_out": "2027-01-14",
            },
        ),
    ],
)
def test_agent_can_route_to_room_tools(tool_name, tool_arguments):
    assert any(agent_tool.name == tool_name for agent_tool in TOOLS)

    class RoomToolModel:
        def bind_tools(self, tools):
            assert any(agent_tool.name == tool_name for agent_tool in tools)
            return self

        def invoke(self, messages):
            if isinstance(messages[-1], HumanMessage):
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": tool_name,
                            "args": tool_arguments,
                            "id": f"{tool_name}-call",
                            "type": "tool_call",
                        }
                    ],
                )
            assert isinstance(messages[-1], ToolMessage)
            return AIMessage(content=f"Tool result: {messages[-1].content}")

    graph = build_agent_graph(model=RoomToolModel(), checkpointer=MemorySaver())
    result = graph.invoke(
        {"messages": [HumanMessage(content="Find and check a room")]},
        config={"configurable": {"thread_id": f"room-tool-{tool_name}"}},
    )

    assert result["messages"][-1].content.startswith("Tool result:")
    assert any(message.name == tool_name for message in result["messages"] if message.type == "tool")
