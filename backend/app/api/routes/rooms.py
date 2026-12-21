from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.routes.auth import require_roles
from app.database import get_db
from app.models.user import User, UserRole
from app.schemas.room import RoomCreate, RoomResponse, RoomUpdate
from app.services.room_service import (
    ResourceForbiddenError,
    ResourceNotFoundError,
    create_room,
    delete_room,
    list_rooms,
    update_room,
)

router = APIRouter(prefix="/hotels/{hotel_id}/rooms", tags=["rooms"])
owner_only = require_roles(UserRole.HOTEL_OWNER)


def http_error(error: Exception):
    if isinstance(error, ResourceForbiddenError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel or room not found")


@router.get("", response_model=list[RoomResponse])
def get_rooms(hotel_id: int, db: Session = Depends(get_db)):
    try:
        return list_rooms(db, hotel_id)
    except ResourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")


@router.post("", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
def add_room(hotel_id: int, request: RoomCreate, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    try:
        return create_room(db, owner, hotel_id, request.model_dump())
    except (ResourceNotFoundError, ResourceForbiddenError) as error:
        http_error(error)


@router.put("/{room_id}", response_model=RoomResponse)
def edit_room(hotel_id: int, room_id: int, request: RoomUpdate, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    try:
        return update_room(db, owner, hotel_id, room_id, request.model_dump(exclude_unset=True))
    except (ResourceNotFoundError, ResourceForbiddenError) as error:
        http_error(error)


@router.delete("/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_room(hotel_id: int, room_id: int, owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    try:
        delete_room(db, owner, hotel_id, room_id)
    except (ResourceNotFoundError, ResourceForbiddenError) as error:
        http_error(error)
