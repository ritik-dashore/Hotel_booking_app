from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from langchain_core.messages import AIMessage, HumanMessage

from app.api.routes.auth import get_optional_current_user
from app.ai.agent.graph import (
    AgentConfigurationError,
    AgentError,
    AgentInvocationError,
    ConversationNotFoundError,
    delete_conversation,
    get_conversation_messages,
    run_conversation,
)
from app.models.user import User, UserRole
from app.schemas.agent import (
    ConversationHistoryResponse,
    ConversationRequest,
    ConversationResponse,
    ConversationTurn,
)

router = APIRouter(prefix="/agent", tags=["AI conversation"])


@router.post("/chat", response_model=ConversationResponse)
def chat(
    request: ConversationRequest,
    current_user: User | None = Depends(get_optional_current_user),
) -> ConversationResponse:
    conversation_id = request.conversation_id or uuid4()
    history = [
        AIMessage(content=turn.content) if turn.role == "assistant" else HumanMessage(content=turn.content)
        for turn in request.history
    ]

    try:
        customer_id = (
            current_user.id
            if current_user is not None and current_user.role == UserRole.CUSTOMER
            else None
        )
        reply = run_conversation(
            str(conversation_id),
            request.message,
            history,
            customer_id=customer_id,
            user_role=current_user.role if current_user is not None else None,
        )
    except AgentError as error:
        if isinstance(error, AgentConfigurationError):
            detail = "The AI assistant is not configured. Please contact the administrator."
        elif isinstance(error, AgentInvocationError):
            detail = "The AI assistant could not complete the request. Please try again."
        else:
            detail = "The AI assistant request failed. Please try again."
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        ) from error
    return ConversationResponse(conversation_id=conversation_id, reply=reply)


@router.get("/conversations/{conversation_id}", response_model=ConversationHistoryResponse)
def get_conversation(conversation_id: UUID) -> ConversationHistoryResponse:
    try:
        messages = get_conversation_messages(str(conversation_id))
    except ConversationNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except AgentError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error

    history = [
        ConversationTurn(
            role="user" if message.type == "human" else "assistant",
            content=message.content,
        )
        for message in messages
        if message.type in {"human", "ai"} and isinstance(message.content, str) and message.content.strip()
    ]
    return ConversationHistoryResponse(conversation_id=conversation_id, messages=history)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_conversation(conversation_id: UUID) -> Response:
    try:
        delete_conversation(str(conversation_id))
    except ConversationNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except AgentError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)
