from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.booking import BookingStatus, RefundStatus


class BookingCreate(BaseModel):
    hotel_id: int = Field(gt=0)
    room_id: int = Field(gt=0)
    check_in: date
    check_out: date
    rooms_booked: int = Field(default=1, gt=0)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.check_out <= self.check_in:
            raise ValueError("check_out must be after check_in")
        return self


class BookingCancelRequest(BaseModel):
    cancellation_date: date | None = None


class RefundResponse(BaseModel):
    booking_id: int
    booking_status: BookingStatus
    refund_status: RefundStatus
    refund_amount: Decimal
    cancelled_at: date | None = None


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    room_id: int
    check_in: date
    check_out: date
    rooms_booked: int
    status: BookingStatus
    hotel_name: str
    room_name: str
    room_category: str
    total_price: Decimal
    cancelled_at: date | None = None
    refund_status: RefundStatus
    refund_amount: Decimal
