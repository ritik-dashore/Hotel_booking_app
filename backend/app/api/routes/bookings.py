from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.routes.auth import require_roles
from app.database import get_db
from app.models.user import User, UserRole
from app.schemas.booking import BookingCancelRequest, BookingCreate, BookingResponse, RefundResponse
from app.services.availability_service import (
    AvailabilityResourceNotFoundError,
    RoomNotAvailableError,
)
from app.services.booking_service import (
    BookingAlreadyCancelledError,
    BookingCancellationIneligibleError,
    BookingForbiddenError,
    BookingNotFoundError,
    cancel_customer_booking,
    create_booking,
    get_customer_booking,
    get_customer_refund,
    list_customer_bookings,
)

router = APIRouter(prefix="/bookings", tags=["bookings"])
customer_only = require_roles(UserRole.CUSTOMER)
owner_only = require_roles(UserRole.HOTEL_OWNER)


@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_new_booking(
    request: BookingCreate,
    customer: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    try:
        return create_booking(
            db,
            customer,
            request.hotel_id,
            request.room_id,
            request.check_in,
            request.check_out,
            request.rooms_booked,
        )
    except AvailabilityResourceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel or room not found")
    except RoomNotAvailableError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No rooms available for the requested dates")


@router.get("", response_model=list[BookingResponse])
def booking_history(
    customer: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    return list_customer_bookings(db, customer)


@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: int,
    request: BookingCancelRequest,
    customer: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    try:
        return cancel_customer_booking(db, customer, booking_id, request.cancellation_date)
    except BookingNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    except BookingForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this booking")
    except BookingAlreadyCancelledError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Booking is already cancelled")
    except BookingCancellationIneligibleError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cancellation is only allowed before check-in")


@router.get("/{booking_id}/refund", response_model=RefundResponse)
def refund_status(
    booking_id: int,
    customer: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    try:
        return get_customer_refund(db, customer, booking_id)
    except BookingNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    except BookingForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this booking")


@router.get("/{booking_id}", response_model=BookingResponse)
def booking_details(
    booking_id: int,
    customer: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    try:
        return get_customer_booking(db, customer, booking_id)
    except BookingNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found")
    except BookingForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this booking")
