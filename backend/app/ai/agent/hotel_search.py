import json
from decimal import Decimal
from typing import Annotated

from langchain_core.tools import tool
from pydantic import Field

from app.database.session import SessionLocal
from app.services.hotel_service import list_hotels


@tool
def search_hotels(
    location: Annotated[str | None, Field(description="City or location to search for, such as Goa.")] = None,
    min_price: Annotated[
        float | None,
        Field(ge=0, description="Optional minimum nightly room price."),
    ] = None,
    max_price: Annotated[
        float | None,
        Field(ge=0, description="Optional maximum nightly room price."),
    ] = None,
    min_capacity: Annotated[
        int | None,
        Field(ge=1, description="Optional minimum number of guests a matching room must hold."),
    ] = None,
    amenity_ids: Annotated[
        list[int] | None,
        Field(description="Optional amenity IDs. A hotel must have every requested amenity."),
    ] = None,
    limit: Annotated[int, Field(ge=1, le=10, description="Maximum number of hotels to return.")] = 5,
) -> str:
    """Search listed hotels by location, nightly price, guest capacity, and amenity IDs."""
    normalized_location = location.strip() if location else None
    if normalized_location == "":
        raise ValueError("location must not be blank")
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
        for hotel in hotels[:limit]:
            matching_rooms = [
                {
                    "name": room.name,
                    "category": room.category,
                    "capacity": room.capacity,
                    "price_per_night": str(room.price_per_night),
                }
                for room in hotel.rooms
                if (min_price is None or room.price_per_night >= Decimal(str(min_price)))
                and (max_price is None or room.price_per_night <= Decimal(str(max_price)))
                and (min_capacity is None or room.capacity >= min_capacity)
            ]
            results.append(
                {
                    "hotel_id": hotel.id,
                    "name": hotel.name,
                    "location": hotel.location,
                    "description": hotel.description,
                    "amenities": [amenity.name for amenity in hotel.amenities],
                    "matching_rooms": matching_rooms,
                }
            )

    if not results:
        return "No hotels matched the supplied search criteria."
    return json.dumps(results, ensure_ascii=False)
