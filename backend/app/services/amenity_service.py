from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.amenity import Amenity
from app.models.hotel import Hotel
from app.models.user import User


class AmenityNotFoundError(Exception):
    pass


class HotelNotFoundError(Exception):
    pass


class HotelForbiddenError(Exception):
    pass


def list_amenities(db: Session) -> list[Amenity]:
    return list(db.scalars(select(Amenity).order_by(Amenity.name)))


def create_amenity(db: Session, name: str) -> Amenity:
    existing = db.scalar(select(Amenity).where(Amenity.name == name))
    if existing:
        return existing

    amenity = Amenity(name=name)
    db.add(amenity)
    db.commit()
    db.refresh(amenity)
    return amenity


def update_amenity(db: Session, amenity_id: int, name: str) -> Amenity:
    amenity = db.get(Amenity, amenity_id)
    if not amenity:
        raise AmenityNotFoundError
    amenity.name = name
    db.commit()
    db.refresh(amenity)
    return amenity


def delete_amenity(db: Session, amenity_id: int) -> None:
    amenity = db.get(Amenity, amenity_id)
    if not amenity:
        raise AmenityNotFoundError
    db.delete(amenity)
    db.commit()


def list_hotel_amenities(db: Session, hotel_id: int) -> list[Amenity]:
    hotel = db.get(Hotel, hotel_id)
    if not hotel:
        raise HotelNotFoundError
    return list(hotel.amenities)


def set_hotel_amenities(db: Session, owner: User, hotel_id: int, amenity_ids: list[int]) -> list[Amenity]:
    hotel = db.get(Hotel, hotel_id)
    if not hotel:
        raise HotelNotFoundError
    if hotel.owner_id != owner.id:
        raise HotelForbiddenError

    amenities = list(db.scalars(select(Amenity).where(Amenity.id.in_(amenity_ids))))
    found_ids = {amenity.id for amenity in amenities}
    if len(found_ids) != len(set(amenity_ids)):
        raise AmenityNotFoundError

    hotel.amenities = amenities
    db.commit()
    db.refresh(hotel)
    return list(hotel.amenities)
