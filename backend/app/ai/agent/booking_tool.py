import json
from datetime import date
from decimal import Decimal
from typing import Annotated

from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, tool
from langgraph.prebuilt import InjectedState
from pydantic import Field

from app.ai.agent.confirmation import (
    get_latest_confirmation_quote,
    has_matching_confirmation_quote,
    is_explicit_confirmation,
)
from app.ai.agent.state import AgentState
from app.database.session import SessionLocal
from app.models.hotel import Hotel
from app.models.room import Room
from app.models.user import User
from app.services.availability_service import (
    AvailabilityResourceNotFoundError,
    RoomNotAvailableError,
    get_room_availability,
)
from app.services.booking_service import create_booking


def create_booking_tool(customer_id: int) -> BaseTool:
    @tool("create_booking")
    def create_booking_for_customer(
        hotel_id: Annotated[int, Field(gt=0, description="Hotel ID returned by room search.")],
        room_id: Annotated[int, Field(gt=0, description="Room ID returned by room search.")],
        check_in: Annotated[date, Field(description="Check-in date in YYYY-MM-DD format.")],
        check_out: Annotated[date, Field(description="Check-out date in YYYY-MM-DD format.")],
        rooms_booked: Annotated[int, Field(gt=0, description="Number of rooms to book.")] = 1,
        confirmed: Annotated[
            bool,
            Field(
                description=(
                    "Set true only after a matching booking quote was shown in the previous turn "
                    "and the customer explicitly confirmed it in their latest message."
                )
            ),
        ] = False,
        *,
        state: Annotated[AgentState, InjectedState],
    ) -> str:
        """Prepare a booking quote and create the booking only after explicit customer confirmation."""
        messages = state["messages"]
        latest_user_index = next(
            (index for index in range(len(messages) - 1, -1, -1) if isinstance(messages[index], HumanMessage)),
            None,
        )
        is_customer_confirmation = (
            latest_user_index is not None
            and is_explicit_confirmation(messages[latest_user_index].content, "booking")
        )
        prior_quote = (
            get_latest_confirmation_quote(messages, latest_user_index, "create_booking")
            if is_customer_confirmation and latest_user_index is not None
            else None
        )
        if prior_quote is not None:
            try:
                hotel_id = int(prior_quote["hotel_id"])
                room_id = int(prior_quote["room_id"])
                check_in = date.fromisoformat(prior_quote["check_in"])
                check_out = date.fromisoformat(prior_quote["check_out"])
                rooms_booked = int(prior_quote["rooms_booked"])
            except (KeyError, TypeError, ValueError):
                return json.dumps(
                    {
                        "status": "error",
                        "message": "The previous booking quote could not be verified. Please request a new quote.",
                    }
                )

        if check_out <= check_in:
            raise ValueError("check_out must be after check_in")

        with SessionLocal() as db:
            customer = db.get(User, customer_id)
            if customer is None:
                return json.dumps({"status": "error", "message": "Customer account not found. Please log in again."})

            room = db.get(Room, room_id)
            hotel = db.get(Hotel, hotel_id)
            if room is None or hotel is None or room.hotel_id != hotel_id:
                return json.dumps({"status": "not_found", "message": "The specified hotel or room was not found."})

            try:
                availability = get_room_availability(
                    db,
                    hotel_id,
                    room_id,
                    check_in,
                    check_out,
                    rooms_booked,
                )
            except AvailabilityResourceNotFoundError:
                return json.dumps({"status": "not_found", "message": "The specified hotel or room was not found."})

            if not availability["available"]:
                return json.dumps(
                    {
                        "status": "unavailable",
                        "available_quantity": availability["available_quantity"],
                        "message": "The requested number of rooms is no longer available for these dates.",
                    }
                )

            nights = (check_out - check_in).days
            total_price = Decimal(str(room.price_per_night)) * nights * rooms_booked
            has_customer_confirmation = (
                prior_quote is not None
                and is_customer_confirmation
                and latest_user_index is not None
                and has_matching_confirmation_quote(
                    messages,
                    latest_user_index,
                    "create_booking",
                    {
                        "hotel_id": hotel_id,
                        "hotel_name": hotel.name,
                        "room_id": room_id,
                        "room_name": room.name,
                        "category": room.category,
                        "check_in": check_in.isoformat(),
                        "check_out": check_out.isoformat(),
                        "rooms_booked": rooms_booked,
                        "total_price": str(total_price.quantize(Decimal("0.01"))),
                        "currency": "INR",
                    },
                )
            )
            if not has_customer_confirmation:
                return json.dumps(
                    {
                        "status": "confirmation_required",
                        "hotel_id": hotel_id,
                        "hotel_name": hotel.name,
                        "room_id": room_id,
                        "room_name": room.name,
                        "category": room.category,
                        "check_in": check_in.isoformat(),
                        "check_out": check_out.isoformat(),
                        "nights": nights,
                        "rooms_booked": rooms_booked,
                        "total_price": str(total_price.quantize(Decimal("0.01"))),
                        "currency": "INR",
                        "message": "Show this exact booking summary and ask the customer to confirm before creating it.",
                    }
                )

            try:
                booking = create_booking(
                    db,
                    customer,
                    hotel_id,
                    room_id,
                    check_in,
                    check_out,
                    rooms_booked,
                )
            except RoomNotAvailableError:
                return json.dumps(
                    {
                        "status": "unavailable",
                        "message": "The room became unavailable before the booking could be completed.",
                    }
                )
            except AvailabilityResourceNotFoundError:
                return json.dumps({"status": "not_found", "message": "The specified hotel or room was not found."})

        return json.dumps(
            {
                "status": booking["status"].value,
                "booking_id": booking["id"],
                "customer_id": booking["customer_id"],
                "hotel_name": booking["hotel_name"],
                "room_id": booking["room_id"],
                "room_name": booking["room_name"],
                "room_category": booking["room_category"],
                "check_in": booking["check_in"].isoformat(),
                "check_out": booking["check_out"].isoformat(),
                "rooms_booked": booking["rooms_booked"],
                "total_price": str(booking["total_price"]),
                "refund_status": booking["refund_status"].value,
                "refund_amount": str(booking["refund_amount"]),
            }
        )

    return create_booking_for_customer
