import json
from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, tool
from langgraph.prebuilt import InjectedState
from pydantic import Field

from app.ai.agent.confirmation import has_matching_confirmation_quote, is_explicit_confirmation
from app.ai.agent.state import AgentState
from app.database.session import SessionLocal
from app.models.booking import BookingStatus
from app.models.user import User
from app.services.booking_service import (
    BookingAlreadyCancelledError,
    BookingCancellationIneligibleError,
    BookingForbiddenError,
    BookingNotFoundError,
    calculate_refund,
    cancel_customer_booking,
    get_customer_booking,
    get_customer_refund,
)


def _serialize_booking(booking: dict[str, Any]) -> dict[str, Any]:
    return {
        "booking_id": booking["id"],
        "customer_id": booking["customer_id"],
        "room_id": booking["room_id"],
        "hotel_name": booking["hotel_name"],
        "room_name": booking["room_name"],
        "room_category": booking["room_category"],
        "check_in": booking["check_in"].isoformat(),
        "check_out": booking["check_out"].isoformat(),
        "rooms_booked": booking["rooms_booked"],
        "booking_status": booking["status"].value,
        "total_price": str(booking["total_price"]),
        "cancelled_at": booking["cancelled_at"].isoformat() if booking["cancelled_at"] else None,
        "refund_status": booking["refund_status"].value,
        "refund_amount": str(booking["refund_amount"]),
    }


def create_booking_details_tool(customer_id: int) -> BaseTool:
    @tool("get_booking_details")
    def get_booking_details_for_customer(
        booking_id: Annotated[int, Field(gt=0, description="Booking ID to look up.")],
    ) -> str:
        """Get details for a booking owned by the authenticated customer."""
        with SessionLocal() as db:
            customer = db.get(User, customer_id)
            if customer is None:
                return json.dumps({"status": "error", "message": "Customer account not found. Please log in again."})
            try:
                booking = get_customer_booking(db, customer, booking_id)
            except (BookingNotFoundError, BookingForbiddenError):
                return json.dumps(
                    {"status": "not_found", "message": "Booking not found in your booking history."}
                )
        return json.dumps({"status": "found", **_serialize_booking(booking)})

    return get_booking_details_for_customer


def create_refund_status_tool(customer_id: int) -> BaseTool:
    @tool("get_refund_status")
    def get_refund_status_for_customer(
        booking_id: Annotated[int, Field(gt=0, description="Booking ID to check refund status for.")],
    ) -> str:
        """Check the refund status for a booking owned by the authenticated customer."""
        with SessionLocal() as db:
            customer = db.get(User, customer_id)
            if customer is None:
                return json.dumps({"status": "error", "message": "Customer account not found. Please log in again."})
            try:
                refund = get_customer_refund(db, customer, booking_id)
            except (BookingNotFoundError, BookingForbiddenError):
                return json.dumps(
                    {"status": "not_found", "message": "Booking not found in your booking history."}
                )

        return json.dumps(
            {
                "status": "found",
                "booking_id": refund["booking_id"],
                "booking_status": refund["booking_status"].value,
                "refund_status": refund["refund_status"].value,
                "refund_amount": str(refund["refund_amount"]),
                "cancelled_at": refund["cancelled_at"].isoformat() if refund["cancelled_at"] else None,
            }
        )

    return get_refund_status_for_customer


def create_cancel_booking_tool(customer_id: int) -> BaseTool:
    @tool("cancel_booking")
    def cancel_booking_for_customer(
        booking_id: Annotated[int, Field(gt=0, description="Booking ID from the customer's booking history.")],
        confirmed: Annotated[
            bool,
            Field(
                description=(
                    "Set true only after a cancellation preview was shown and the customer explicitly "
                    "confirmed cancellation in their latest message."
                )
            ),
        ] = False,
        *,
        state: Annotated[AgentState, InjectedState],
    ) -> str:
        """Preview a booking cancellation, then cancel only after explicit customer confirmation."""
        messages = state["messages"]
        latest_user_index = next(
            (index for index in range(len(messages) - 1, -1, -1) if isinstance(messages[index], HumanMessage)),
            None,
        )
        cancellation_date = date.today()

        with SessionLocal() as db:
            customer = db.get(User, customer_id)
            if customer is None:
                return json.dumps({"status": "error", "message": "Customer account not found. Please log in again."})
            try:
                booking = get_customer_booking(db, customer, booking_id)
            except (BookingNotFoundError, BookingForbiddenError):
                return json.dumps(
                    {"status": "not_found", "message": "Booking not found in your booking history."}
                )

            if booking["status"] == BookingStatus.CANCELLED:
                return json.dumps({"status": "already_cancelled", **_serialize_booking(booking)})
            if cancellation_date >= booking["check_in"]:
                return json.dumps(
                    {
                        "status": "ineligible",
                        "booking_id": booking_id,
                        "check_in": booking["check_in"].isoformat(),
                        "message": "This booking cannot be cancelled on or after check-in.",
                    }
                )

            refund_amount = calculate_refund(
                Decimal(str(booking["total_price"])),
                booking["check_in"],
                cancellation_date,
            )
            expected_quote = {
                "booking_id": booking_id,
                "hotel_name": booking["hotel_name"],
                "room_name": booking["room_name"],
                "check_in": booking["check_in"].isoformat(),
                "check_out": booking["check_out"].isoformat(),
                "rooms_booked": booking["rooms_booked"],
                "total_price": str(booking["total_price"]),
                "cancellation_date": cancellation_date.isoformat(),
                "refund_amount": str(refund_amount),
            }
            has_customer_confirmation = (
                confirmed
                and latest_user_index is not None
                and is_explicit_confirmation(messages[latest_user_index].content, "cancellation")
                and has_matching_confirmation_quote(
                    messages,
                    latest_user_index,
                    "cancel_booking",
                    expected_quote,
                )
            )
            if not has_customer_confirmation:
                return json.dumps(
                    {
                        "status": "confirmation_required",
                        **expected_quote,
                        "refund_status_after_cancellation": (
                            "completed" if refund_amount > 0 else "none"
                        ),
                        "message": (
                            "Show this cancellation summary and refund amount, then ask the customer "
                            "to explicitly confirm before cancelling."
                        ),
                    }
                )

            try:
                cancelled_booking = cancel_customer_booking(
                    db,
                    customer,
                    booking_id,
                    cancellation_date=cancellation_date,
                )
            except BookingAlreadyCancelledError:
                return json.dumps({"status": "already_cancelled", "booking_id": booking_id})
            except BookingCancellationIneligibleError:
                return json.dumps(
                    {
                        "status": "ineligible",
                        "booking_id": booking_id,
                        "message": "This booking is no longer eligible for cancellation.",
                    }
                )

        return json.dumps({"status": "cancelled", **_serialize_booking(cancelled_booking)})

    return cancel_booking_for_customer
