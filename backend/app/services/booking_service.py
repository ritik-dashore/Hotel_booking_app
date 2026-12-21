from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.booking import Booking, BookingStatus, RefundStatus
from app.models.hotel import Hotel
from app.models.room import Room
from app.models.user import User
from app.services.availability_service import (
    AvailabilityResourceNotFoundError,
    RoomNotAvailableError,
    validate_room_availability,
)


class BookingNotFoundError(Exception):
    pass


class BookingForbiddenError(Exception):
    pass


class BookingAlreadyCancelledError(Exception):
    pass


class BookingCancellationIneligibleError(Exception):
    pass


def _booking_response(db: Session, booking: Booking) -> dict:
    room = db.get(Room, booking.room_id)
    hotel = db.get(Hotel, room.hotel_id)
    nights = (booking.check_out - booking.check_in).days
    total_price = Decimal(str(room.price_per_night)) * nights * booking.rooms_booked

    return {
        "id": booking.id,
        "customer_id": booking.customer_id,
        "room_id": booking.room_id,
        "check_in": booking.check_in,
        "check_out": booking.check_out,
        "rooms_booked": booking.rooms_booked,
        "status": booking.status,
        "hotel_name": hotel.name,
        "room_name": room.name,
        "room_category": room.category,
        "total_price": total_price,
        "cancelled_at": booking.cancelled_at,
        "refund_status": booking.refund_status,
        "refund_amount": Decimal(str(booking.refund_amount)),
    }


def create_booking(
    db: Session,
    customer: User,
    hotel_id: int,
    room_id: int,
    check_in,
    check_out,
    rooms_booked: int,
) -> dict:
    room = db.get(Room, room_id)
    if not room or room.hotel_id != hotel_id:
        raise AvailabilityResourceNotFoundError

    validate_room_availability(db, hotel_id, room_id, check_in, check_out, rooms_booked)

    booking = Booking(
        room_id=room_id,
        customer_id=customer.id,
        check_in=check_in,
        check_out=check_out,
        rooms_booked=rooms_booked,
        status=BookingStatus.CONFIRMED,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return _booking_response(db, booking)


def list_hotel_bookings(db: Session, owner: User, hotel_id: int) -> list[dict]:
    hotel = db.get(Hotel, hotel_id)
    if not hotel:
        raise BookingNotFoundError
    if hotel.owner_id != owner.id:
        raise BookingForbiddenError

    bookings = list(db.scalars(
        select(Booking)
        .join(Room, Room.id == Booking.room_id)
        .where(Room.hotel_id == hotel_id)
        .order_by(Booking.id.desc())
    ))
    return [_booking_response(db, booking) for booking in bookings]


def list_customer_bookings(db: Session, customer: User) -> list[dict]:
    bookings = list(db.scalars(select(Booking).where(Booking.customer_id == customer.id).order_by(Booking.id.desc())))
    return [_booking_response(db, booking) for booking in bookings]


def calculate_refund(total_price: Decimal, check_in: date, cancellation_date: date) -> Decimal:
    days_before_check_in = (check_in - cancellation_date).days
    if days_before_check_in >= 7:
        percentage = Decimal("1.00")
    elif days_before_check_in >= 2:
        percentage = Decimal("0.50")
    else:
        percentage = Decimal("0.00")

    return (total_price * percentage).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def cancel_customer_booking(db: Session, customer: User, booking_id: int, cancellation_date: date | None = None) -> dict:
    booking = db.get(Booking, booking_id)
    if not booking:
        raise BookingNotFoundError
    if booking.customer_id != customer.id:
        raise BookingForbiddenError
    if booking.status == BookingStatus.CANCELLED:
        raise BookingAlreadyCancelledError

    cancellation_date = cancellation_date or date.today()
    if cancellation_date >= booking.check_in:
        raise BookingCancellationIneligibleError

    room = db.get(Room, booking.room_id)
    nights = (booking.check_out - booking.check_in).days
    total_price = Decimal(str(room.price_per_night)) * nights * booking.rooms_booked
    refund_amount = calculate_refund(total_price, booking.check_in, cancellation_date)

    booking.status = BookingStatus.CANCELLED
    booking.cancelled_at = cancellation_date
    booking.refund_status = RefundStatus.COMPLETED if refund_amount > 0 else RefundStatus.NONE
    booking.refund_amount = refund_amount

    db.commit()
    db.refresh(booking)
    return _booking_response(db, booking)


def get_customer_refund(db: Session, customer: User, booking_id: int) -> dict:
    booking = db.get(Booking, booking_id)
    if not booking:
        raise BookingNotFoundError
    if booking.customer_id != customer.id:
        raise BookingForbiddenError

    return {
        "booking_id": booking.id,
        "booking_status": booking.status,
        "refund_status": booking.refund_status,
        "refund_amount": Decimal(str(booking.refund_amount)),
        "cancelled_at": booking.cancelled_at,
    }


def get_customer_booking(db: Session, customer: User, booking_id: int) -> dict:
    booking = db.get(Booking, booking_id)
    if not booking:
        raise BookingNotFoundError
    if booking.customer_id != customer.id:
        raise BookingForbiddenError
    return _booking_response(db, booking)
