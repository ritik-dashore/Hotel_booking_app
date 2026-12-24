import logging
from collections.abc import Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.graph.state import CompiledStateGraph

from app.ai.agent.booking_tool import create_booking_tool
from app.ai.agent.booking_management_tools import (
    create_booking_details_tool,
    create_cancel_booking_tool,
    create_refund_status_tool,
)
from app.ai.agent.checkpointer import CheckpointerConfigurationError, get_checkpointer
from app.ai.agent.hotel_search import search_hotels
from app.ai.agent.rag_tool import search_hotel_policies
from app.ai.agent.room_tools import check_room_availability, search_rooms
from app.ai.agent.staff_handoff_tool import create_staff_handoff_tool
from app.ai.agent.state import AgentState
from app.core.config import get_settings
from app.models.user import UserRole

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a friendly conversational assistant for a hotel booking marketplace. "
    "Answer general questions clearly and briefly. When a user asks to find or compare hotels, "
    "use search_hotels. When a user asks for room options, use search_rooms. For any date-specific "
    "availability question, use check_room_availability with the hotel and room IDs from search "
    "results; ask for missing dates or room IDs rather than guessing. Base hotel and room details "
    "only on tool results. Do not claim a room is available without checking its requested dates. "
    "When asked about a hotel's cancellation, refund, check-in, or other policy, use "
    "search_hotel_policies for the requested hotel's ID. Answer only from its retrieved passages, "
    "identify the source document and passage when useful, and say when no relevant policy is found. "
    "Ask which hotel the customer means if its ID is not known; never use another hotel's documents. "
    "Explain when no matching hotels or rooms are found. Do not invent booking IDs or claim a booking "
    "was created unless the create_booking tool confirms success. If a tool fails or returns an error, "
    "state clearly that the requested operation did not complete and never claim it succeeded."
)
TOOLS: list[BaseTool] = [search_hotels, search_rooms, check_room_availability, search_hotel_policies]


class AgentError(Exception):
    pass


class AgentConfigurationError(AgentError):
    pass


class ConversationNotFoundError(AgentError):
    pass


class AgentInvocationError(AgentError):
    pass


def create_gemini_chat_model() -> ChatGoogleGenerativeAI:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise AgentConfigurationError("GEMINI_API_KEY is required to use the AI conversation endpoint")

    return ChatGoogleGenerativeAI(
        model=settings.gemini_chat_model,
        api_key=settings.gemini_api_key,
        temperature=0.2,
    )


def _handle_tool_error(error: Exception) -> str:
    logger.error(
        "Agent tool execution failed: %s",
        error,
        exc_info=(type(error), error, error.__traceback__),
    )
    return (
        "The requested operation did not complete because a tool failed. "
        "Do not claim success; explain that the customer can retry or provide corrected information."
    )


def build_agent_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    checkpointer=None,
    customer_id: int | None = None,
    user_role: UserRole | None = None,
) -> CompiledStateGraph:
    chat_model = model if model is not None else create_gemini_chat_model()
    registered_tools = list(TOOLS if tools is None else tools)
    if tools is None and customer_id is not None:
        registered_tools.append(create_booking_tool(customer_id))
        registered_tools.append(create_staff_handoff_tool(customer_id))
        registered_tools.extend(
            [
                create_booking_details_tool(customer_id),
                create_cancel_booking_tool(customer_id),
                create_refund_status_tool(customer_id),
            ]
        )
    assistant_model = chat_model.bind_tools(registered_tools) if registered_tools else chat_model
    system_prompt = SYSTEM_PROMPT
    if customer_id is not None and tools is None:
        system_prompt += (
            " You are acting for the authenticated customer and the create_booking tool is available to you. "
            "Never tell this customer that you lack a booking tool or cannot create bookings. For a booking "
            "request, call create_booking first with confirmed=false, present the returned hotel, room, dates, "
            "number of rooms, and total price, then ask for explicit confirmation. Only call it again with "
            "confirmed=true after the customer explicitly confirms that matching quote in a later message. "
            "A bare booking request is not confirmation. If the customer changes any booking detail, request "
            "a new quote. Use search_hotel_policies for hotel policy questions, grounding the answer only in "
            "the returned passages. Use get_booking_details when the customer asks about their reservation and "
            "get_refund_status when they ask about a refund. For "
            "cancellation requests, use get_booking_details to identify the customer's booking when needed, "
            "then call cancel_booking with confirmed=false to show a cancellation and refund preview. Ask the "
            "customer to confirm that exact booking and refund amount. Call cancel_booking again with "
            "confirmed=true only after explicit confirmation in the next customer message. Never claim a "
            "booking was cancelled unless the tool returns status cancelled. When the customer requests a "
            "human or hotel staff, or the issue needs staff intervention, ask which hotel if necessary and "
            "use search_hotels to resolve a hotel name to its ID rather than guessing; clarify if multiple "
            "hotels match. Then call request_human_handoff. Tell them the returned staff conversation ID "
            "and how to continue "
            "the staff chat. Do not claim a staff member has replied until a staff message is returned."
        )
    elif user_role == UserRole.HOTEL_OWNER:
        system_prompt += (
            " The user is authenticated with a hotel-owner account, not a customer account. "
            "Do not say the user is logged out. Explain that booking through the assistant requires "
            "a customer account; do not claim to create a booking."
        )
    else:
        system_prompt += (
            " Hotel policy answers must use search_hotel_policies and only its returned passages. "
            "Booking creation, booking details, and cancellation require the customer to log in first. "
            "Do not claim to access, change, or cancel bookings. Contacting hotel staff through the agent "
            "also requires a customer login."
        )

    def assistant(state: AgentState) -> dict[str, list[BaseMessage]]:
        response = assistant_model.invoke([SystemMessage(content=system_prompt), *state["messages"]])
        return {"messages": [response]}

    graph_builder = StateGraph(AgentState)
    graph_builder.add_node("assistant", assistant)
    graph_builder.add_node(
        "tools",
        ToolNode(registered_tools, handle_tool_errors=_handle_tool_error),
    )
    graph_builder.add_edge(START, "assistant")
    graph_builder.add_conditional_edges(
        "assistant",
        tools_condition,
        {"tools": "tools", END: END},
    )
    graph_builder.add_edge("tools", "assistant")
    return graph_builder.compile(checkpointer=checkpointer if checkpointer is not None else get_checkpointer())


def run_conversation(
    conversation_id: str,
    message: str,
    history: Sequence[AnyMessage] = (),
    customer_id: int | None = None,
    user_role: UserRole | None = None,
) -> str:
    try:
        graph = build_agent_graph(customer_id=customer_id, user_role=user_role)
        result = graph.invoke(
            {"messages": [*history, HumanMessage(content=message)]},
            config={"configurable": {"thread_id": conversation_id}},
        )
        messages = result.get("messages") if isinstance(result, dict) else None
        if not isinstance(messages, list) or not messages:
            raise AgentInvocationError("The AI assistant returned an unexpected response")
        response = messages[-1]
        if not isinstance(response, AIMessage):
            raise AgentInvocationError("The AI assistant returned an unexpected response")

        if isinstance(response.content, str):
            response_text = response.content.strip()
        elif isinstance(response.content, list):
            response_text = "".join(
                block if isinstance(block, str) else block.get("text", "")
                for block in response.content
                if isinstance(block, str)
                or (
                    isinstance(block, dict)
                    and block.get("type") == "text"
                    and isinstance(block.get("text"), str)
                )
            ).strip()
        else:
            raise AgentInvocationError("The AI assistant returned an unexpected response")

        if not response_text:
            raise AgentInvocationError("The AI assistant returned an empty response")
        return response_text
    except CheckpointerConfigurationError as error:
        raise AgentConfigurationError(str(error)) from error
    except AgentInvocationError as error:
        logger.error("AI assistant returned an invalid response: %s", error)
        raise
    except AgentError:
        raise
    except Exception as error:
        logger.exception("AI conversation failed")
        raise AgentInvocationError("The AI assistant could not complete the conversation") from error


def get_conversation_messages(conversation_id: str) -> list[AnyMessage]:
    try:
        checkpoint = get_checkpointer().get_tuple(
            {"configurable": {"thread_id": conversation_id}}
        )
    except CheckpointerConfigurationError as error:
        raise AgentConfigurationError(str(error)) from error
    except Exception as error:
        logger.exception("Failed to load agent conversation")
        raise AgentInvocationError("The conversation could not be loaded") from error

    if checkpoint is None:
        raise ConversationNotFoundError("Conversation not found")
    messages = checkpoint.checkpoint.get("channel_values", {}).get("messages")
    if not isinstance(messages, list):
        raise AgentInvocationError("Conversation state does not contain a valid message history")
    return messages


def delete_conversation(conversation_id: str) -> None:
    try:
        checkpointer = get_checkpointer()
        checkpoint = checkpointer.get_tuple({"configurable": {"thread_id": conversation_id}})
        if checkpoint is None:
            raise ConversationNotFoundError("Conversation not found")
        checkpointer.delete_thread(conversation_id)
    except (AgentConfigurationError, ConversationNotFoundError):
        raise
    except CheckpointerConfigurationError as error:
        raise AgentConfigurationError(str(error)) from error
    except Exception as error:
        logger.exception("Failed to delete agent conversation")
        raise AgentInvocationError("The conversation could not be deleted") from error
