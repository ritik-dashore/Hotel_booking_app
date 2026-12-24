import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.agent import hotel_search
from app.ai.agent.graph import build_agent_graph
from app.database.session import Base
from app.models import Amenity, Hotel, Room, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(
    email="agent-search-owner@example.com",
    password_hash="hash",
    full_name="Agent Search Owner",
    role=UserRole.HOTEL_OWNER,
)
wifi = Amenity(name="Agent Search Wi-Fi")
pool = Amenity(name="Agent Search Pool")
matching_hotel = Hotel(
    owner=owner,
    name="Agent Goa Stay",
    location="Goa, India",
    description="A beachside hotel.",
    amenities=[wifi, pool],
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
other_hotel = Hotel(
    owner=owner,
    name="Agent Pune Stay",
    location="Pune, India",
    description="A city hotel.",
    amenities=[wifi],
    rooms=[
        Room(
            name="City Room",
            category="Standard",
            capacity=2,
            quantity=2,
            price_per_night=3000,
        )
    ],
)
with TestingSessionLocal() as db:
    db.add_all([owner, matching_hotel, other_hotel])
    db.commit()
    db.refresh(wifi)
    db.refresh(pool)
    pool_id = pool.id


@pytest.fixture(autouse=True)
def use_test_database(monkeypatch):
    monkeypatch.setattr(hotel_search, "SessionLocal", TestingSessionLocal)


def test_search_hotels_tool_applies_filters_and_returns_matching_room_details():
    result = hotel_search.search_hotels.invoke(
        {
            "location": "goa",
            "min_price": 4000,
            "max_price": 5000,
            "min_capacity": 3,
            "amenity_ids": [pool_id],
            "limit": 5,
        }
    )

    hotels = json.loads(result)
    assert len(hotels) == 1
    assert hotels[0]["name"] == "Agent Goa Stay"
    assert hotels[0]["location"] == "Goa, India"
    assert hotels[0]["amenities"] == ["Agent Search Wi-Fi", "Agent Search Pool"]
    assert hotels[0]["matching_rooms"] == [
        {
            "name": "Family Suite",
            "category": "Suite",
            "capacity": 4,
            "price_per_night": "4500.00",
        }
    ]


def test_search_hotels_tool_reports_no_matches():
    result = hotel_search.search_hotels.invoke({"location": "Tokyo"})

    assert result == "No hotels matched the supplied search criteria."


@pytest.mark.parametrize(
    "arguments",
    [
        {"min_price": 6000, "max_price": 3000},
        {"amenity_ids": [-1]},
    ],
)
def test_search_hotels_tool_rejects_invalid_filters(arguments):
    with pytest.raises(ValueError):
        hotel_search.search_hotels.invoke(arguments)


def test_agent_can_call_hotel_search_tool_and_respond_with_real_results():
    class HotelSearchModel:
        def bind_tools(self, tools):
            assert hotel_search.search_hotels in tools
            return self

        def invoke(self, messages):
            if isinstance(messages[-1], HumanMessage):
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "search_hotels",
                            "args": {"location": "Goa", "min_capacity": 3},
                            "id": "hotel-search-call",
                            "type": "tool_call",
                        }
                    ],
                )
            assert isinstance(messages[-1], ToolMessage)
            results = json.loads(messages[-1].content)
            return AIMessage(content=f"I found {results[0]['name']} in {results[0]['location']}.")

    graph = build_agent_graph(
        model=HotelSearchModel(),
        checkpointer=MemorySaver(),
    )
    result = graph.invoke(
        {"messages": [HumanMessage(content="Find me a hotel in Goa for four guests")]},
        config={"configurable": {"thread_id": "hotel-search-integration"}},
    )

    assert result["messages"][-1].content == "I found Agent Goa Stay in Goa, India."
    assert any(message.name == "search_hotels" for message in result["messages"] if message.type == "tool")
