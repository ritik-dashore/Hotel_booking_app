from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.routes.auth import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.staff_chat import (
    StaffChatConversationCreate,
    StaffChatConversationResponse,
    StaffChatMessageCreate,
    StaffChatMessageResponse,
)
from app.services.staff_chat_service import (
    StaffChatClosedError,
    StaffChatForbiddenError,
    StaffChatNotFoundError,
    add_staff_chat_message,
    close_staff_conversation,
    get_staff_chat_messages,
    get_staff_conversations,
    start_staff_conversation,
)

router = APIRouter(prefix="/staff-chat", tags=["hotel staff chat"])


def raise_staff_chat_http_error(error: Exception) -> None:
    if isinstance(error, StaffChatNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff conversation not found")
    if isinstance(error, StaffChatForbiddenError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot access this conversation")
    if isinstance(error, StaffChatClosedError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This staff conversation is closed")
    raise error


@router.get("/conversations", response_model=list[StaffChatConversationResponse])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_staff_conversations(db, current_user)
    except StaffChatForbiddenError as error:
        raise_staff_chat_http_error(error)


@router.post(
    "/conversations",
    response_model=StaffChatConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    request: StaffChatConversationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return start_staff_conversation(db, current_user, request.hotel_id, request.content)
    except (StaffChatNotFoundError, StaffChatForbiddenError) as error:
        raise_staff_chat_http_error(error)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[StaffChatMessageResponse],
)
def list_messages(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_staff_chat_messages(db, current_user, conversation_id)
    except (StaffChatNotFoundError, StaffChatForbiddenError) as error:
        raise_staff_chat_http_error(error)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=StaffChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_message(
    conversation_id: int,
    request: StaffChatMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return add_staff_chat_message(db, current_user, conversation_id, request.content)
    except (StaffChatNotFoundError, StaffChatForbiddenError, StaffChatClosedError) as error:
        raise_staff_chat_http_error(error)


@router.post(
    "/conversations/{conversation_id}/close",
    response_model=StaffChatConversationResponse,
)
def close_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return close_staff_conversation(db, current_user, conversation_id)
    except (StaffChatNotFoundError, StaffChatForbiddenError) as error:
        raise_staff_chat_http_error(error)
