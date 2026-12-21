from datetime import date

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models.booking import Booking, BookingStatus
from app.models.hotel import Hotel
from app.models.room import Room


class AvailabilityResourceNotFoundError(Exception):
    pass


class RoomNotAvailableError(Exception):
    pass


def get_room_availability(
    db: Session,
    hotel_id: int,
    room_id: int,
    check_in: date,
    check_out: date,
    rooms_requested: int = 1,
) -> dict:
    if check_out <= check_in:
        raise ValueError("check_out must be after check_in")

    room = db.get(Room, room_id)
    hotel = db.get(Hotel, hotel_id)
    if not room or not hotel or room.hotel_id != hotel_id:
        raise AvailabilityResourceNotFoundError

    overlapping_bookings = db.scalars(
        select(Booking).where(
            and_(
                Booking.room_id == room_id,
                Booking.status == BookingStatus.CONFIRMED,
                Booking.check_in < check_out,
                Booking.check_out > check_in,
            )
        )
    ).all()

    occupied_quantity = sum(booking.rooms_booked for booking in overlapping_bookings)
    available_quantity = max(room.quantity - occupied_quantity, 0)

    return {
        "hotel_id": hotel_id,
        "room_id": room_id,
        "check_in": check_in,
        "check_out": check_out,
        "rooms_requested": rooms_requested,
        "available": available_quantity >= rooms_requested,
        "available_quantity": available_quantity,
    }


def validate_room_availability(
    db: Session,
    hotel_id: int,
    room_id: int,
    check_in: date,
    check_out: date,
    rooms_requested: int = 1,
) -> None:
    result = get_room_availability(db, hotel_id, room_id, check_in, check_out, rooms_requested)
    if not result["available"]:
        raise RoomNotAvailableError
