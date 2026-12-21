from datetime import date

from pydantic import BaseModel, Field, model_validator


class AvailabilityRequest(BaseModel):
    check_in: date
    check_out: date
    rooms_requested: int = Field(default=1, gt=0)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.check_out <= self.check_in:
            raise ValueError("check_out must be after check_in")
        return self


class AvailabilityResponse(BaseModel):
    hotel_id: int
    room_id: int
    check_in: date
    check_out: date
    rooms_requested: int
    available: bool
    available_quantity: int
