from decimal import Decimal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models.amenity import Amenity
from app.models.hotel import Hotel
from app.models.room import Room
from app.models.user import User


class HotelNotFoundError(Exception):
    pass


class HotelForbiddenError(Exception):
    pass


def list_hotels(
    db: Session,
    location: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    amenity_ids: list[int] | None = None,
    min_capacity: int | None = None,
) -> list[Hotel]:
    statement = select(Hotel).distinct()

    if location:
        statement = statement.where(Hotel.location.ilike(f"%{location.strip()}%"))

    if min_price is not None or max_price is not None or min_capacity is not None:
        statement = statement.join(Room, Room.hotel_id == Hotel.id)
        room_conditions = []
        if min_price is not None:
            room_conditions.append(Room.price_per_night >= min_price)
        if max_price is not None:
            room_conditions.append(Room.price_per_night <= max_price)
        if min_capacity is not None:
            room_conditions.append(Room.capacity >= min_capacity)
        statement = statement.where(and_(*room_conditions))

    if amenity_ids:
        statement = statement.join(Hotel.amenities).where(Amenity.id.in_(amenity_ids)).group_by(Hotel.id)
        statement = statement.having(func.count(func.distinct(Amenity.id)) == len(set(amenity_ids)))

    statement = statement.order_by(Hotel.id)
    return list(db.scalars(statement))


def list_owner_hotels(db: Session, owner: User) -> list[Hotel]:
    return list(db.scalars(select(Hotel).where(Hotel.owner_id == owner.id).order_by(Hotel.id)))


def get_hotel(db: Session, hotel_id: int) -> Hotel:
    hotel = db.get(Hotel, hotel_id)
    if not hotel:
        raise HotelNotFoundError
    return hotel


def create_hotel(db: Session, owner: User, name: str, location: str, description: str | None) -> Hotel:
    hotel = Hotel(owner_id=owner.id, name=name, location=location, description=description)
    db.add(hotel)
    db.commit()
    db.refresh(hotel)
    return hotel


def update_hotel(db: Session, owner: User, hotel_id: int, updates: dict) -> Hotel:
    hotel = get_hotel(db, hotel_id)
    if hotel.owner_id != owner.id:
        raise HotelForbiddenError

    for field, value in updates.items():
        setattr(hotel, field, value)

    db.commit()
    db.refresh(hotel)
    return hotel


def delete_hotel(db: Session, owner: User, hotel_id: int) -> None:
    hotel = get_hotel(db, hotel_id)
    if hotel.owner_id != owner.id:
        raise HotelForbiddenError

    db.delete(hotel)
    db.commit()
