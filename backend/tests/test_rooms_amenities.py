from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.auth import get_current_user
from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import Amenity, Hotel, Room, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(email="rooms-owner@example.com", password_hash="hash", full_name="Owner", role=UserRole.HOTEL_OWNER)
other_owner = User(email="rooms-other@example.com", password_hash="hash", full_name="Other", role=UserRole.HOTEL_OWNER)
customer = User(email="rooms-customer@example.com", password_hash="hash", full_name="Customer", role=UserRole.CUSTOMER)
with TestingSessionLocal() as db:
    db.add_all([owner, other_owner, customer])
    db.commit()
    db.refresh(owner)
    db.refresh(other_owner)
    db.refresh(customer)


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_db


def test_room_crud_and_owner_authorization():
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: owner

    with TestingSessionLocal() as db:
        hotel = Hotel(owner_id=owner.id, name="Room Hotel", location="Goa")
        db.add(hotel)
        db.commit()
        db.refresh(hotel)
        hotel_id = hotel.id

    create_response = client.post(
        f"/api/hotels/{hotel_id}/rooms",
        json={"name":"Deluxe", "category":"Deluxe", "capacity":2, "quantity":3, "price_per_night":"4500.00"},
    )
    assert create_response.status_code == 201
    room_id = create_response.json()["id"]

    update_response = client.put(
        f"/api/hotels/{hotel_id}/rooms/{room_id}",
        json={"quantity":5, "price_per_night":"5000.00"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["quantity"] == 5

    app.dependency_overrides[get_current_user] = lambda: other_owner
    forbidden = client.delete(f"/api/hotels/{hotel_id}/rooms/{room_id}")
    assert forbidden.status_code == 403

    app.dependency_overrides[get_current_user] = lambda: owner
    delete_response = client.delete(f"/api/hotels/{hotel_id}/rooms/{room_id}")
    assert delete_response.status_code == 204


def test_amenity_crud_and_hotel_assignment():
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: owner

    with TestingSessionLocal() as db:
        hotel = Hotel(owner_id=owner.id, name="Amenity Hotel", location="Mumbai")
        db.add(hotel)
        db.commit()
        db.refresh(hotel)
        hotel_id = hotel.id

    wifi = client.post("/api/amenities", json={"name":"Wi-Fi"})
    pool = client.post("/api/amenities", json={"name":"Pool"})
    assert wifi.status_code == 201
    assert pool.status_code == 201

    assign = client.put(
        f"/api/hotels/{hotel_id}/amenities",
        json={"amenity_ids":[wifi.json()["id"], pool.json()["id"]]},
    )
    assert assign.status_code == 200
    assert {item["name"] for item in assign.json()} == {"Wi-Fi", "Pool"}

    app.dependency_overrides.pop(get_current_user, None)
    public = client.get(f"/api/hotels/{hotel_id}/amenities")
    assert public.status_code == 200


def test_customer_cannot_mutate_amenities():
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: customer

    response = client.post("/api/amenities", json={"name":"Gym"})

    assert response.status_code == 403
