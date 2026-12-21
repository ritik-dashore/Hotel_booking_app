from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import Amenity, Booking, BookingStatus, Hotel, Room, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(email="availability-owner@example.com", password_hash="hash", full_name="Owner", role=UserRole.HOTEL_OWNER)
customer = User(email="availability-customer@example.com", password_hash="hash", full_name="Customer", role=UserRole.CUSTOMER)

with TestingSessionLocal() as db:
    db.add_all([owner, customer])
    db.commit()
    db.refresh(owner)
    db.refresh(customer)

    hotel = Hotel(owner_id=owner.id, name="Availability Hotel", location="Goa")
    db.add(hotel)
    db.commit()
    db.refresh(hotel)

    room = Room(
        hotel_id=hotel.id,
        name="Double Room",
        category="Double",
        capacity=2,
        quantity=2,
        price_per_night=4000,
    )
    db.add(room)
    db.commit()
    db.refresh(room)

    db.add_all([
        Booking(
            room_id=room.id,
            customer_id=customer.id,
            check_in=date(2027, 1, 10),
            check_out=date(2027, 1, 15),
            rooms_booked=1,
            status=BookingStatus.CONFIRMED,
        ),
        Booking(
            room_id=room.id,
            customer_id=customer.id,
            check_in=date(2027, 2, 10),
            check_out=date(2027, 2, 15),
            rooms_booked=2,
            status=BookingStatus.CANCELLED,
        ),
    ])
    db.commit()

    hotel_id = hotel.id
    room_id = room.id


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def isolated_availability_database():
    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_db
    yield
    if previous_override is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous_override


client = TestClient(app)


def test_partial_overlap_reduces_available_quantity():
    response = client.get(
        f"/api/hotels/{hotel_id}/rooms/{room_id}/availability",
        params={"check_in": "2027-01-12", "check_out": "2027-01-16", "rooms_requested": 1},
    )

    assert response.status_code == 200
    assert response.json()["available_quantity"] == 1
    assert response.json()["available"] is True


def test_requested_quantity_exceeds_remaining_inventory():
    response = client.get(
        f"/api/hotels/{hotel_id}/rooms/{room_id}/availability",
        params={"check_in": "2027-01-12", "check_out": "2027-01-14", "rooms_requested": 2},
    )

    assert response.status_code == 200
    assert response.json()["available_quantity"] == 1
    assert response.json()["available"] is False


def test_checkout_and_checkin_on_same_day_do_not_overlap():
    response = client.get(
        f"/api/hotels/{hotel_id}/rooms/{room_id}/availability",
        params={"check_in": "2027-01-15", "check_out": "2027-01-16"},
    )

    assert response.status_code == 200
    assert response.json()["available_quantity"] == 2


def test_cancelled_booking_does_not_reduce_inventory():
    response = client.get(
        f"/api/hotels/{hotel_id}/rooms/{room_id}/availability",
        params={"check_in": "2027-02-11", "check_out": "2027-02-13"},
    )

    assert response.status_code == 200
    assert response.json()["available_quantity"] == 2


def test_reversed_dates_return_validation_error():
    response = client.get(
        f"/api/hotels/{hotel_id}/rooms/{room_id}/availability",
        params={"check_in": "2027-01-16", "check_out": "2027-01-15"},
    )

    assert response.status_code == 422
