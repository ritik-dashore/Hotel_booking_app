from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.auth import get_current_user
from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import Amenity, Booking, BookingStatus, Hotel, Room, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

customer = User(email="booking-customer@example.com", password_hash="hash", full_name="Customer", role=UserRole.CUSTOMER)
other_customer = User(email="other-booking@example.com", password_hash="hash", full_name="Other Customer", role=UserRole.CUSTOMER)
owner = User(email="booking-owner@example.com", password_hash="hash", full_name="Owner", role=UserRole.HOTEL_OWNER)

with TestingSessionLocal() as db:
    db.add_all([customer, other_customer, owner])
    db.commit()
    db.refresh(customer)
    db.refresh(other_customer)
    db.refresh(owner)

    customer_id = customer.id
    other_customer_id = other_customer.id

    hotel = Hotel(owner_id=owner.id, name="Booking Hotel", location="Delhi")
    db.add(hotel)
    db.commit()
    db.refresh(hotel)

    room = Room(
        hotel_id=hotel.id,
        name="Business Room",
        category="Business",
        capacity=2,
        quantity=1,
        price_per_night=5000,
    )
    db.add(room)
    db.commit()
    db.refresh(room)

    hotel_id = hotel.id
    room_id = room.id


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def isolated_booking_database():
    previous_db_override = app.dependency_overrides.get(get_db)
    previous_user_override = app.dependency_overrides.get(get_current_user)
    app.dependency_overrides[get_db] = override_db

    def current_customer():
        db = TestingSessionLocal()
        try:
            return db.get(User, customer_id)
        finally:
            db.close()

    app.dependency_overrides[get_current_user] = current_customer
    yield

    if previous_db_override is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous_db_override

    if previous_user_override is None:
        app.dependency_overrides.pop(get_current_user, None)
    else:
        app.dependency_overrides[get_current_user] = previous_user_override


client = TestClient(app)


def test_create_booking_history_and_details():
    create_response = client.post("/api/bookings", json={
        "hotel_id": hotel_id,
        "room_id": room_id,
        "check_in": "2027-03-10",
        "check_out": "2027-03-13",
        "rooms_booked": 1,
    })

    assert create_response.status_code == 201
    booking = create_response.json()
    assert booking["hotel_name"] == "Booking Hotel"
    assert booking["room_name"] == "Business Room"
    assert booking["total_price"] == "15000.00"

    history_response = client.get("/api/bookings")
    assert history_response.status_code == 200
    assert len(history_response.json()) == 1

    details_response = client.get(f"/api/bookings/{booking['id']}")
    assert details_response.status_code == 200
    assert details_response.json()["id"] == booking["id"]


def test_overlapping_booking_is_rejected():
    first = client.post("/api/bookings", json={
        "hotel_id": hotel_id,
        "room_id": room_id,
        "check_in": "2027-04-10",
        "check_out": "2027-04-15",
        "rooms_booked": 1,
    })
    assert first.status_code == 201

    overlapping = client.post("/api/bookings", json={
        "hotel_id": hotel_id,
        "room_id": room_id,
        "check_in": "2027-04-14",
        "check_out": "2027-04-16",
        "rooms_booked": 1,
    })

    assert overlapping.status_code == 409


def test_history_is_customer_scoped_and_details_reject_other_customer():
    with TestingSessionLocal() as db:
        booking = Booking(
            room_id=room_id,
            customer_id=other_customer_id,
            check_in=date(2027, 5, 10),
            check_out=date(2027, 5, 12),
            rooms_booked=1,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        booking_id = booking.id

    history_response = client.get("/api/bookings")
    assert all(item["customer_id"] == customer_id for item in history_response.json())

    details_response = client.get(f"/api/bookings/{booking_id}")
    assert details_response.status_code == 403


def test_cancellation_returns_full_refund_before_seven_days():
    with TestingSessionLocal() as db:
        booking = Booking(
            room_id=room_id,
            customer_id=customer_id,
            check_in=date(2027, 7, 10),
            check_out=date(2027, 7, 12),
            rooms_booked=1,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        booking_id = booking.id

    response = client.post(
        f"/api/bookings/{booking_id}/cancel",
        json={"cancellation_date": "2027-07-01"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert response.json()["refund_status"] == "completed"
    assert response.json()["refund_amount"] == "10000.00"

    refund = client.get(f"/api/bookings/{booking_id}/refund")
    assert refund.status_code == 200
    assert refund.json()["refund_status"] == "completed"
    assert refund.json()["refund_amount"] == "10000.00"


def test_cancellation_returns_partial_refund_two_to_six_days_before_checkin():
    with TestingSessionLocal() as db:
        booking = Booking(
            room_id=room_id,
            customer_id=customer_id,
            check_in=date(2027, 8, 10),
            check_out=date(2027, 8, 12),
            rooms_booked=1,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        booking_id = booking.id

    response = client.post(
        f"/api/bookings/{booking_id}/cancel",
        json={"cancellation_date": "2027-08-06"},
    )

    assert response.status_code == 200
    assert response.json()["refund_status"] == "completed"
    assert response.json()["refund_amount"] == "5000.00"


def test_cancellation_is_rejected_on_or_after_checkin():
    with TestingSessionLocal() as db:
        booking = Booking(
            room_id=room_id,
            customer_id=customer_id,
            check_in=date(2027, 9, 10),
            check_out=date(2027, 9, 12),
            rooms_booked=1,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        booking_id = booking.id

    response = client.post(
        f"/api/bookings/{booking_id}/cancel",
        json={"cancellation_date": "2027-09-10"},
    )

    assert response.status_code == 409


def test_already_cancelled_booking_is_rejected():
    with TestingSessionLocal() as db:
        booking = Booking(
            room_id=room_id,
            customer_id=customer_id,
            check_in=date(2027, 10, 10),
            check_out=date(2027, 10, 12),
            rooms_booked=1,
            status=BookingStatus.CANCELLED,
        )
        db.add(booking)
        db.commit()
        db.refresh(booking)
        booking_id = booking.id

    response = client.post(f"/api/bookings/{booking_id}/cancel", json={})

    assert response.status_code == 409


def test_invalid_dates_are_rejected():
    response = client.post("/api/bookings", json={
        "hotel_id": hotel_id,
        "room_id": room_id,
        "check_in": "2027-06-15",
        "check_out": "2027-06-10",
        "rooms_booked": 1,
    })

    assert response.status_code == 422
