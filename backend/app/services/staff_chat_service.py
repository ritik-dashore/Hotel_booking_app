from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.hotel import Hotel
from app.models.staff_chat import (
    StaffChatConversation,
    StaffChatMessage,
    StaffConversationStatus,
    StaffMessageSender,
)
from app.models.user import User, UserRole


class StaffChatNotFoundError(Exception):
    pass


class StaffChatForbiddenError(Exception):
    pass


class StaffChatClosedError(Exception):
    pass


def _conversation_response(db: Session, conversation: StaffChatConversation) -> dict:
    hotel = db.get(Hotel, conversation.hotel_id)
    last_message = db.scalar(
        select(StaffChatMessage)
        .where(StaffChatMessage.conversation_id == conversation.id)
        .order_by(StaffChatMessage.created_at.desc(), StaffChatMessage.id.desc())
        .limit(1)
    )
    return {
        "id": conversation.id,
        "hotel_id": conversation.hotel_id,
        "hotel_name": hotel.name,
        "customer_id": conversation.customer_id,
        "status": conversation.status,
        "created_at": conversation.created_at,
        "updated_at": conversation.updated_at,
        "last_message": last_message.content if last_message else None,
    }


def _message_response(message: StaffChatMessage) -> dict:
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "sender_id": message.sender_id,
        "sender_type": message.sender_type,
        "content": message.content,
        "created_at": message.created_at,
    }


def _get_authorized_conversation(
    db: Session,
    user: User,
    conversation_id: int,
) -> StaffChatConversation:
    conversation = db.get(StaffChatConversation, conversation_id)
    if conversation is None:
        raise StaffChatNotFoundError
    hotel = db.get(Hotel, conversation.hotel_id)
    if user.role == UserRole.CUSTOMER and conversation.customer_id == user.id:
        return conversation
    if user.role == UserRole.HOTEL_OWNER and hotel is not None and hotel.owner_id == user.id:
        return conversation
    raise StaffChatForbiddenError


def get_staff_conversations(db: Session, user: User) -> list[dict]:
    statement = select(StaffChatConversation)
    if user.role == UserRole.CUSTOMER:
        statement = statement.where(StaffChatConversation.customer_id == user.id)
    elif user.role == UserRole.HOTEL_OWNER:
        statement = statement.join(Hotel, Hotel.id == StaffChatConversation.hotel_id).where(
            Hotel.owner_id == user.id
        )
    else:
        raise StaffChatForbiddenError

    conversations = db.scalars(
        statement.order_by(StaffChatConversation.updated_at.desc(), StaffChatConversation.id.desc())
    ).all()
    return [_conversation_response(db, conversation) for conversation in conversations]


def start_staff_conversation(
    db: Session,
    customer: User,
    hotel_id: int,
    content: str,
) -> dict:
    if customer.role != UserRole.CUSTOMER:
        raise StaffChatForbiddenError
    hotel = db.get(Hotel, hotel_id)
    if hotel is None:
        raise StaffChatNotFoundError

    conversation = db.scalar(
        select(StaffChatConversation)
        .where(
            StaffChatConversation.hotel_id == hotel_id,
            StaffChatConversation.customer_id == customer.id,
            StaffChatConversation.status == StaffConversationStatus.OPEN,
        )
        .order_by(StaffChatConversation.id.desc())
        .limit(1)
    )
    if conversation is None:
        conversation = StaffChatConversation(
            hotel_id=hotel_id,
            customer_id=customer.id,
            status=StaffConversationStatus.OPEN,
        )
        db.add(conversation)
        db.flush()

    message = StaffChatMessage(
        conversation_id=conversation.id,
        sender_id=customer.id,
        sender_type=StaffMessageSender.CUSTOMER,
        content=content.strip(),
    )
    conversation.updated_at = datetime.now(timezone.utc)
    db.add(message)
    db.commit()
    db.refresh(conversation)
    return _conversation_response(db, conversation)


def get_staff_chat_messages(db: Session, user: User, conversation_id: int) -> list[dict]:
    conversation = _get_authorized_conversation(db, user, conversation_id)
    messages = db.scalars(
        select(StaffChatMessage)
        .where(StaffChatMessage.conversation_id == conversation.id)
        .order_by(StaffChatMessage.created_at, StaffChatMessage.id)
    ).all()
    return [_message_response(message) for message in messages]


def add_staff_chat_message(
    db: Session,
    user: User,
    conversation_id: int,
    content: str,
) -> dict:
    conversation = _get_authorized_conversation(db, user, conversation_id)
    if conversation.status == StaffConversationStatus.CLOSED:
        raise StaffChatClosedError

    if user.role == UserRole.CUSTOMER:
        sender_type = StaffMessageSender.CUSTOMER
    elif user.role == UserRole.HOTEL_OWNER:
        sender_type = StaffMessageSender.HOTEL_OWNER
    else:
        raise StaffChatForbiddenError

    message = StaffChatMessage(
        conversation_id=conversation.id,
        sender_id=user.id,
        sender_type=sender_type,
        content=content.strip(),
    )
    conversation.updated_at = datetime.now(timezone.utc)
    db.add(message)
    db.commit()
    db.refresh(message)
    return _message_response(message)


def close_staff_conversation(db: Session, user: User, conversation_id: int) -> dict:
    conversation = _get_authorized_conversation(db, user, conversation_id)
    conversation.status = StaffConversationStatus.CLOSED
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conversation)
    return _conversation_response(db, conversation)


def create_staff_handoff(
    db: Session,
    customer: User,
    hotel_id: int,
    content: str,
) -> dict:
    if customer.role != UserRole.CUSTOMER:
        raise StaffChatForbiddenError
    hotel = db.get(Hotel, hotel_id)
    if hotel is None:
        raise StaffChatNotFoundError

    conversation = db.scalar(
        select(StaffChatConversation)
        .where(
            StaffChatConversation.hotel_id == hotel_id,
            StaffChatConversation.customer_id == customer.id,
            StaffChatConversation.status == StaffConversationStatus.OPEN,
        )
        .order_by(StaffChatConversation.id.desc())
        .limit(1)
    )
    if conversation is None:
        conversation = StaffChatConversation(
            hotel_id=hotel_id,
            customer_id=customer.id,
            status=StaffConversationStatus.OPEN,
        )
        db.add(conversation)
        db.flush()

    message = StaffChatMessage(
        conversation_id=conversation.id,
        sender_id=None,
        sender_type=StaffMessageSender.AI_ASSISTANT,
        content=content.strip(),
    )
    conversation.updated_at = datetime.now(timezone.utc)
    db.add(message)
    db.commit()
    db.refresh(conversation)
    db.refresh(message)
    return {
        "conversation": _conversation_response(db, conversation),
        "message": _message_response(message),
    }
