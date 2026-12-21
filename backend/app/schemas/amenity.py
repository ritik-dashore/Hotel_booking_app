from pydantic import BaseModel, ConfigDict, Field


class AmenityCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class AmenityUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class AmenityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class HotelAmenitiesUpdate(BaseModel):
    amenity_ids: list[int]
