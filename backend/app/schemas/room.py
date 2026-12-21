from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class RoomCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    capacity: int = Field(gt=0)
    quantity: int = Field(default=1, gt=0)
    price_per_night: Decimal = Field(gt=0, decimal_places=2)


class RoomUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    capacity: int | None = Field(default=None, gt=0)
    quantity: int | None = Field(default=None, gt=0)
    price_per_night: Decimal | None = Field(default=None, gt=0, decimal_places=2)


class RoomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    hotel_id: int
    name: str
    category: str
    capacity: int
    quantity: int
    price_per_night: Decimal
