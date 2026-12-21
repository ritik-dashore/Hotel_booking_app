from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.hotel import Hotel
from app.models.room import Room
from app.models.user import User


class ResourceNotFoundError(Exception):
    pass


class ResourceForbiddenError(Exception):
    pass


def _owned_hotel(db: Session, owner: User, hotel_id: int) -> Hotel:
    hotel = db.get(Hotel, hotel_id)
    if not hotel:
        raise ResourceNotFoundError
    if hotel.owner_id != owner.id:
        raise ResourceForbiddenError
    return hotel


def list_rooms(db: Session, hotel_id: int) -> list[Room]:
    if not db.get(Hotel, hotel_id):
        raise ResourceNotFoundError
    return list(db.scalars(select(Room).where(Room.hotel_id == hotel_id).order_by(Room.id)))


def create_room(db: Session, owner: User, hotel_id: int, data: dict) -> Room:
    _owned_hotel(db, owner, hotel_id)
    room = Room(hotel_id=hotel_id, **data)
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


def update_room(db: Session, owner: User, hotel_id: int, room_id: int, updates: dict) -> Room:
    _owned_hotel(db, owner, hotel_id)
    room = db.get(Room, room_id)
    if not room or room.hotel_id != hotel_id:
        raise ResourceNotFoundError

    for field, value in updates.items():
        setattr(room, field, value)
    db.commit()
    db.refresh(room)
    return room


def delete_room(db: Session, owner: User, hotel_id: int, room_id: int) -> None:
    _owned_hotel(db, owner, hotel_id)
    room = db.get(Room, room_id)
    if not room or room.hotel_id != hotel_id:
        raise ResourceNotFoundError
    db.delete(room)
    db.commit()
