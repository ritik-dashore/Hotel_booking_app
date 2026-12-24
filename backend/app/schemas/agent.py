from uuid import UUID
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("conversation content must not be blank")
        return normalized


class ConversationRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    history: list[ConversationTurn] = Field(default_factory=list, max_length=20)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("message must not be blank")
        return normalized


    @model_validator(mode="after")
    def validate_history_mode(self) -> "ConversationRequest":
        if self.conversation_id is not None and self.history:
            raise ValueError("history can only be supplied when starting a new conversation")
        return self


class ConversationResponse(BaseModel):
    conversation_id: UUID
    reply: str


class ConversationHistoryResponse(BaseModel):
    conversation_id: UUID
    messages: list[ConversationTurn]
