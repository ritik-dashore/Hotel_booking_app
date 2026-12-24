from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import DateTime, Enum as SQLAlchemyEnum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class StaffConversationStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"


class StaffMessageSender(str, Enum):
    CUSTOMER = "customer"
    HOTEL_OWNER = "hotel_owner"
    AI_ASSISTANT = "ai_assistant"


class StaffChatConversation(Base):
    __tablename__ = "staff_chat_conversations"
    __table_args__ = (
        Index("ix_staff_chat_customer_hotel_status", "customer_id", "hotel_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    hotel_id: Mapped[int] = mapped_column(ForeignKey("hotels.id", ondelete="CASCADE"), index=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[StaffConversationStatus] = mapped_column(
        SQLAlchemyEnum(StaffConversationStatus, name="staff_conversation_status"),
        nullable=False,
        default=StaffConversationStatus.OPEN,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class StaffChatMessage(Base):
    __tablename__ = "staff_chat_messages"
    __table_args__ = (Index("ix_staff_chat_message_conversation_created", "conversation_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("staff_chat_conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sender_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    sender_type: Mapped[StaffMessageSender] = mapped_column(
        SQLAlchemyEnum(StaffMessageSender, name="staff_message_sender"),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
