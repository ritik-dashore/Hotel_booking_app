import json
from datetime import date
from decimal import Decimal
from typing import Annotated

from langchain_core.tools import tool
from pydantic import Field

from app.database.session import SessionLocal
from app.services.availability_service import (
    AvailabilityResourceNotFoundError,
    get_room_availability,
)
from app.services.hotel_service import list_hotels


@tool
def search_rooms(
    location: Annotated[str | None, Field(description="City or location to search for.")] = None,
    min_price: Annotated[float | None, Field(ge=0, description="Optional minimum nightly price.")] = None,
    max_price: Annotated[float | None, Field(ge=0, description="Optional maximum nightly price.")] = None,
    min_capacity: Annotated[int | None, Field(ge=1, description="Minimum number of guests the room must hold.")] = None,
    category: Annotated[str | None, Field(description="Optional room category, such as Standard or Suite.")] = None,
    amenity_ids: Annotated[
        list[int] | None,
        Field(description="Optional amenity IDs; hotels must have every requested amenity."),
    ] = None,
    limit: Annotated[int, Field(ge=1, le=20, description="Maximum number of matching rooms to return.")] = 10,
) -> str:
    """Search hotel rooms by location, price, capacity, category, and hotel amenities.

    Returns hotel_id and room_id for each result. Use check_room_availability to verify
    date-specific inventory before telling the customer a room is available.
    """
    normalized_location = location.strip() if location else None
    normalized_category = category.strip().casefold() if category else None
    if normalized_location == "":
        raise ValueError("location must not be blank")
    if normalized_category == "":
        raise ValueError("category must not be blank")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise ValueError("min_price cannot exceed max_price")
    if amenity_ids is not None and any(amenity_id <= 0 for amenity_id in amenity_ids):
        raise ValueError("amenity IDs must be positive integers")

    with SessionLocal() as db:
        hotels = list_hotels(
            db,
            location=normalized_location,
            min_price=Decimal(str(min_price)) if min_price is not None else None,
            max_price=Decimal(str(max_price)) if max_price is not None else None,
            amenity_ids=amenity_ids,
            min_capacity=min_capacity,
        )
        results = []
        for hotel in hotels:
            for room in hotel.rooms:
                if min_price is not None and room.price_per_night < Decimal(str(min_price)):
                    continue
                if max_price is not None and room.price_per_night > Decimal(str(max_price)):
                    continue
                if min_capacity is not None and room.capacity < min_capacity:
                    continue
                if normalized_category and room.category.casefold() != normalized_category:
                    continue
                results.append(
                    {
                        "hotel_id": hotel.id,
                        "hotel_name": hotel.name,
                        "location": hotel.location,
                        "room_id": room.id,
                        "room_name": room.name,
                        "category": room.category,
                        "capacity": room.capacity,
                        "quantity": room.quantity,
                        "price_per_night": str(room.price_per_night),
                    }
                )
                if len(results) == limit:
                    break
            if len(results) == limit:
                break

    if not results:
        return "No rooms matched the supplied search criteria."
    return json.dumps(results, ensure_ascii=False)


@tool
def check_room_availability(
    hotel_id: Annotated[int, Field(gt=0, description="Hotel ID returned by search_rooms.")],
    room_id: Annotated[int, Field(gt=0, description="Room ID returned by search_rooms.")],
    check_in: Annotated[date, Field(description="Check-in date in YYYY-MM-DD format.")],
    check_out: Annotated[date, Field(description="Check-out date in YYYY-MM-DD format.")],
    rooms_requested: Annotated[int, Field(gt=0, description="Number of rooms requested.")] = 1,
) -> str:
    """Check room inventory for a hotel and room over the requested date range."""
    if check_out <= check_in:
        raise ValueError("check_out must be after check_in")

    with SessionLocal() as db:
        try:
            availability = get_room_availability(
                db,
                hotel_id,
                room_id,
                check_in,
                check_out,
                rooms_requested,
            )
        except AvailabilityResourceNotFoundError:
            return "The specified hotel or room was not found."

    return json.dumps(
        {
            **availability,
            "check_in": availability["check_in"].isoformat(),
            "check_out": availability["check_out"].isoformat(),
        }
    )
