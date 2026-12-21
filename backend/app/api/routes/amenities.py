from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.routes.auth import require_roles
from app.database import get_db
from app.models.user import User, UserRole
from app.schemas.amenity import AmenityCreate, AmenityResponse, AmenityUpdate, HotelAmenitiesUpdate
from app.services.amenity_service import (
    AmenityNotFoundError,
    HotelForbiddenError,
    HotelNotFoundError,
    create_amenity,
    delete_amenity,
    list_amenities,
    list_hotel_amenities,
    set_hotel_amenities,
    update_amenity,
)

router = APIRouter(tags=["amenities"])
owner_only = require_roles(UserRole.HOTEL_OWNER)


@router.get("/amenities", response_model=list[AmenityResponse])
def get_amenities(db: Session = Depends(get_db)):
    return list_amenities(db)


@router.post("/amenities", response_model=AmenityResponse, status_code=status.HTTP_201_CREATED)
def add_amenity(request: AmenityCreate, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    return create_amenity(db, request.name)


@router.put("/amenities/{amenity_id}", response_model=AmenityResponse)
def edit_amenity(amenity_id: int, request: AmenityUpdate, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    try:
        return update_amenity(db, amenity_id, request.name)
    except AmenityNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Amenity not found")


@router.delete("/amenities/{amenity_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_amenity(amenity_id: int, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    try:
        delete_amenity(db, amenity_id)
    except AmenityNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Amenity not found")


@router.get("/hotels/{hotel_id}/amenities", response_model=list[AmenityResponse])
def get_hotel_amenities(hotel_id: int, db: Session = Depends(get_db)):
    try:
        return list_hotel_amenities(db, hotel_id)
    except HotelNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")


@router.put("/hotels/{hotel_id}/amenities", response_model=list[AmenityResponse])
def assign_hotel_amenities(hotel_id: int, request: HotelAmenitiesUpdate, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    try:
        return set_hotel_amenities(db, owner, hotel_id, request.amenity_ids)
    except HotelNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except HotelForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")
    except AmenityNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or more amenities not found")
