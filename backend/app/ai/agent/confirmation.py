import json
import re
from collections.abc import Sequence
from typing import Any, Literal

from langchain_core.messages import AnyMessage, HumanMessage, ToolMessage

_BOOKING_CONFIRMATIONS = {
    "confirm",
    "confirm booking",
    "go ahead",
    "haan",
    "haan book kar do",
    "haan book karo",
    "i confirm",
    "i confirm the booking",
    "i agree",
    "please book it",
    "please confirm",
    "please confirm booking",
    "proceed",
    "yes",
    "yes book it",
    "yes confirm booking",
    "yes go ahead",
    "yes i confirm",
    "yes i confirm booking",
    "yes i confirm the booking",
    "yes confirm",
    "yes please",
    "yes please book it",
    "yes please confirm",
    "yes please confirm booking",
    "yes proceed",
    "okay confirm",
    "okay please book it",
    "ok confirm",
    "हाँ",
    "हाँ बुक कर दो",
    "हाँ बुक करो",
}

_CANCELLATION_CONFIRMATIONS = {
    "confirm",
    "confirm cancellation",
    "go ahead",
    "haan",
    "haan cancel kar do",
    "i confirm",
    "i confirm the cancellation",
    "i agree",
    "please cancel it",
    "please confirm",
    "please confirm cancellation",
    "proceed",
    "yes",
    "yes cancel",
    "yes cancel it",
    "yes confirm cancellation",
    "yes go ahead",
    "yes i confirm",
    "yes i confirm the cancellation",
    "yes confirm",
    "yes please",
    "yes please cancel it",
    "yes please confirm",
    "yes please confirm cancellation",
    "yes proceed",
    "okay confirm",
    "ok confirm",
    "हाँ",
    "हाँ कैंसल कर दो",
    "हाँ रद्द कर दो",
}


def is_explicit_confirmation(
    message: str,
    action: Literal["booking", "cancellation"],
) -> bool:
    normalized = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", message.casefold())).strip()
    confirmations = _BOOKING_CONFIRMATIONS if action == "booking" else _CANCELLATION_CONFIRMATIONS
    return normalized in confirmations


def has_matching_confirmation_quote(
    messages: Sequence[AnyMessage],
    user_message_index: int,
    tool_name: str,
    expected: dict[str, Any],
) -> bool:
    quote = get_latest_confirmation_quote(messages, user_message_index, tool_name)
    return quote is not None and all(quote.get(key) == value for key, value in expected.items())


def get_latest_confirmation_quote(
    messages: Sequence[AnyMessage],
    user_message_index: int,
    tool_name: str,
) -> dict[str, Any] | None:
    previous_user_index = next(
        (
            index
            for index in range(user_message_index - 1, -1, -1)
            if isinstance(messages[index], HumanMessage)
        ),
        -1,
    )
    for message in reversed(messages[previous_user_index + 1 : user_message_index]):
        if not isinstance(message, ToolMessage) or message.name != tool_name:
            continue
        quote = _confirmation_quote(message.content)
        if quote is not None:
            return quote
    return None


def _confirmation_quote(content: str | list[Any]) -> dict[str, Any] | None:
    if not isinstance(content, str):
        return None
    try:
        quote = json.loads(content)
    except json.JSONDecodeError:
        return None
    if not isinstance(quote, dict):
        return None
    return quote if quote.get("status") == "confirmation_required" else None
