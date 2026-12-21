from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.routes.auth import require_roles
from app.database import get_db
from app.models.user import User, UserRole
from app.schemas.hotel import HotelCreate, HotelResponse, HotelUpdate
from app.services.booking_service import (
    BookingForbiddenError,
    BookingNotFoundError,
    list_hotel_bookings,
)
from app.schemas.booking import BookingResponse
from app.services.hotel_service import (
    HotelForbiddenError,
    HotelNotFoundError,
    create_hotel,
    delete_hotel,
    get_hotel,
    list_hotels,
    list_owner_hotels,
    update_hotel,
)

router = APIRouter(prefix="/hotels", tags=["hotels"])
owner_only = require_roles(UserRole.HOTEL_OWNER)


@router.get("/{hotel_id}/bookings", response_model=list[BookingResponse])
def hotel_booking_history(
    hotel_id: int,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    try:
        return list_hotel_bookings(db, owner, hotel_id)
    except BookingNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except BookingForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")


@router.get("", response_model=list[HotelResponse])
def get_all_hotels(
    location: str | None = Query(default=None, min_length=1),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    min_capacity: int | None = Query(default=None, ge=1),
    amenity_ids: list[int] | None = Query(default=None),
    db: Session = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="min_price cannot exceed max_price")
    return list_hotels(db, location, min_price, max_price, amenity_ids, min_capacity)


@router.get("/mine", response_model=list[HotelResponse])
def get_my_hotels(
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    return list_owner_hotels(db, owner)


@router.get("/{hotel_id}", response_model=HotelResponse)
def get_hotel_by_id(hotel_id: int, db: Session = Depends(get_db)):
    try:
        return get_hotel(db, hotel_id)
    except HotelNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")


@router.post("", response_model=HotelResponse, status_code=status.HTTP_201_CREATED)
def create_new_hotel(
    request: HotelCreate,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    return create_hotel(db, owner, request.name, request.location, request.description)


@router.put("/{hotel_id}", response_model=HotelResponse)
def update_existing_hotel(
    hotel_id: int,
    request: HotelUpdate,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    try:
        return update_hotel(db, owner, hotel_id, request.model_dump(exclude_unset=True))
    except HotelNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except HotelForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")


@router.delete("/{hotel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_existing_hotel(
    hotel_id: int,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    try:
        delete_hotel(db, owner, hotel_id)
    except HotelNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except HotelForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")
