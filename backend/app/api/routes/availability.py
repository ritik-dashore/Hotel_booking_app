from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.availability import AvailabilityResponse
from app.services.availability_service import (
    AvailabilityResourceNotFoundError,
    get_room_availability,
)

router = APIRouter(prefix="/hotels/{hotel_id}/rooms", tags=["availability"])


@router.get("/{room_id}/availability", response_model=AvailabilityResponse)
def check_room_availability(
    hotel_id: int,
    room_id: int,
    check_in: date = Query(...),
    check_out: date = Query(...),
    rooms_requested: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
):
    try:
        return get_room_availability(
            db,
            hotel_id,
            room_id,
            check_in,
            check_out,
            rooms_requested,
        )
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Use ISO dates and check_out after check_in")
    except AvailabilityResourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel or room not found")
