import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import Amenity, Hotel, Room, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(email="search-owner@example.com", password_hash="hash", full_name="Search Owner", role=UserRole.HOTEL_OWNER)
with TestingSessionLocal() as db:
    db.add(owner)
    db.commit()
    db.refresh(owner)

    wifi = Amenity(name="Wi-Fi")
    pool = Amenity(name="Pool")
    spa = Amenity(name="Spa")

    goa_hotel = Hotel(owner_id=owner.id, name="Goa Beach Hotel", location="Goa, India", amenities=[wifi, pool])
    goa_hotel.rooms = [
        Room(name="Standard", category="Standard", capacity=2, quantity=4, price_per_night=3500),
        Room(name="Suite", category="Suite", capacity=4, quantity=2, price_per_night=6000),
    ]

    pune_hotel = Hotel(owner_id=owner.id, name="Pune City Hotel", location="Pune, India", amenities=[wifi, spa])
    pune_hotel.rooms = [Room(name="City Room", category="Standard", capacity=2, quantity=5, price_per_night=3000)]

    db.add_all([goa_hotel, pune_hotel])
    db.commit()
    db.refresh(goa_hotel)
    db.refresh(pune_hotel)
    wifi_id = wifi.id
    pool_id = pool.id


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def isolated_search_database():
    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db
    yield
    if previous_override is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous_override


client = TestClient(app)


def test_location_filter():
    response = client.get("/api/hotels", params={"location": "goa"})

    assert response.status_code == 200
    assert [hotel["name"] for hotel in response.json()] == ["Goa Beach Hotel"]


def test_price_filter_uses_room_prices():
    response = client.get("/api/hotels", params={"min_price": "2900", "max_price": "3100"})

    assert response.status_code == 200
    assert [hotel["name"] for hotel in response.json()] == ["Pune City Hotel"]


def test_capacity_filter_uses_room_capacity():
    response = client.get("/api/hotels", params={"min_capacity": 3})

    assert response.status_code == 200
    assert [hotel["name"] for hotel in response.json()] == ["Goa Beach Hotel"]


def test_capacity_filter_combines_with_price_for_the_same_room():
    response = client.get("/api/hotels", params={"min_capacity": 4, "max_price": "5000"})

    assert response.status_code == 200
    assert response.json() == []


def test_amenity_filters_require_all_selected_amenities():
    response = client.get("/api/hotels", params=[("amenity_ids", wifi_id), ("amenity_ids", pool_id)])

    assert response.status_code == 200
    assert [hotel["name"] for hotel in response.json()] == ["Goa Beach Hotel"]


def test_invalid_price_range_returns_unprocessable_entity():
    response = client.get("/api/hotels", params={"min_price": "5000", "max_price": "3000"})

    assert response.status_code == 422


def test_invalid_capacity_returns_unprocessable_entity():
    response = client.get("/api/hotels", params={"min_capacity": 0})

    assert response.status_code == 422
