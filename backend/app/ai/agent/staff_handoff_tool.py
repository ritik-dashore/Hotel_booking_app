import json
from typing import Annotated

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool, tool
from langgraph.prebuilt import InjectedState
from pydantic import Field

from app.ai.agent.state import AgentState
from app.database.session import SessionLocal
from app.models.user import User
from app.services.staff_chat_service import (
    StaffChatForbiddenError,
    StaffChatNotFoundError,
    create_staff_handoff,
)


def _handoff_message(reason: str, state: AgentState) -> str:
    transcript = []
    for message in state["messages"]:
        if not isinstance(message, (HumanMessage, AIMessage)) or not isinstance(message.content, str):
            continue
        content = message.content.strip()
        if content:
            label = "Customer" if isinstance(message, HumanMessage) else "Assistant"
            transcript.append(f"{label}: {content[-700:]}")

    context = "\n".join(transcript[-4:])
    body = f"Customer requested help from hotel staff.\nReason: {reason.strip()}"
    if context:
        body += f"\n\nRecent conversation context:\n{context}"
    return body[:4000]


def create_staff_handoff_tool(customer_id: int) -> BaseTool:
    @tool("request_human_handoff")
    def request_human_handoff(
        hotel_id: Annotated[int, Field(gt=0, description="Hotel ID the customer needs staff help with.")],
        reason: Annotated[
            str,
            Field(min_length=1, max_length=1000, description="Brief reason the customer needs hotel staff."),
        ],
        *,
        state: Annotated[AgentState, InjectedState],
    ) -> str:
        """Open or continue an authenticated customer chat with the selected hotel's staff."""
        normalized_reason = reason.strip()
        if not normalized_reason:
            raise ValueError("reason must contain non-whitespace characters")

        with SessionLocal() as db:
            customer = db.get(User, customer_id)
            if customer is None:
                return json.dumps(
                    {"status": "error", "message": "Customer account not found. Please log in again."}
                )
            try:
                handoff = create_staff_handoff(
                    db,
                    customer,
                    hotel_id,
                    _handoff_message(normalized_reason, state),
                )
            except StaffChatNotFoundError:
                return json.dumps(
                    {"status": "not_found", "message": "The specified hotel was not found."}
                )
            except StaffChatForbiddenError:
                return json.dumps(
                    {"status": "forbidden", "message": "Only authenticated customers can contact hotel staff."}
                )

        conversation = handoff["conversation"]
        return json.dumps(
            {
                "status": "handed_off",
                "staff_conversation_id": conversation["id"],
                "hotel_id": hotel_id,
                "hotel_name": conversation["hotel_name"],
                "message": (
                    "A staff chat is open. The customer can view or continue it at "
                    f"/api/staff-chat/conversations/{conversation['id']}/messages. "
                    "Tell the customer the staff conversation ID and that recent chat context was shared."
                ),
            }
        )

    return request_human_handoff
