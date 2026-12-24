import json
import re
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AnyMessage, HumanMessage, ToolMessage

_EXPLICIT_CONFIRMATIONS = {
    "confirm",
    "confirm booking",
    "confirm cancellation",
    "go ahead",
    "haan",
    "haan book kar do",
    "haan book karo",
    "haan cancel kar do",
    "i confirm",
    "i confirm the booking",
    "i confirm the cancellation",
    "please book it",
    "please cancel it",
    "proceed",
    "yes",
    "yes book it",
    "yes cancel",
    "yes cancel it",
    "yes confirm",
    "yes please",
    "yes please book it",
    "yes please cancel it",
    "हाँ",
    "हाँ बुक कर दो",
    "हाँ बुक करो",
    "हाँ कैंसल कर दो",
    "हाँ रद्द कर दो",
}


def is_explicit_confirmation(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", message.casefold())).strip()
    return normalized in _EXPLICIT_CONFIRMATIONS


def has_matching_confirmation_quote(
    messages: Sequence[AnyMessage],
    user_message_index: int,
    tool_name: str,
    expected: dict[str, Any],
) -> bool:
    previous_user_index = next(
        (
            index
            for index in range(user_message_index - 1, -1, -1)
            if isinstance(messages[index], HumanMessage)
        ),
        -1,
    )
    return any(
        message.name == tool_name
        and previous_user_index < index < user_message_index
        and _quote_matches(message.content, expected)
        for index, message in enumerate(messages)
        if isinstance(message, ToolMessage)
    )


def _quote_matches(content: str | list[Any], expected: dict[str, Any]) -> bool:
    if not isinstance(content, str):
        return False
    try:
        quote = json.loads(content)
    except json.JSONDecodeError:
        return False
    if not isinstance(quote, dict):
        return False
    return quote.get("status") == "confirmation_required" and all(
        quote.get(key) == value for key, value in expected.items()
    )
