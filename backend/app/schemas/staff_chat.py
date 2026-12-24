from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.staff_chat import StaffConversationStatus, StaffMessageSender


class StaffChatMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("message content must not be blank")
        return normalized


class StaffChatConversationCreate(StaffChatMessageCreate):
    hotel_id: int = Field(gt=0)


class StaffChatMessageResponse(BaseModel):
    id: int
    conversation_id: int
    sender_id: int | None
    sender_type: StaffMessageSender
    content: str
    created_at: datetime


class StaffChatConversationResponse(BaseModel):
    id: int
    hotel_id: int
    hotel_name: str
    customer_id: int
    status: StaffConversationStatus
    created_at: datetime
    updated_at: datetime
    last_message: str | None
