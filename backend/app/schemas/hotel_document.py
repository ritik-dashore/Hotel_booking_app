from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HotelDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    hotel_id: int
    original_filename: str
    content_type: str
    file_size: int
    extracted_character_count: int
    uploaded_at: datetime


class HotelDocumentTextResponse(BaseModel):
    document_id: int
    hotel_id: int
    text: str


class HotelDocumentIndexResponse(BaseModel):
    document_id: int
    hotel_id: int
    chunks_indexed: int


class HotelDocumentSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=20)

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("query must contain non-whitespace characters")
        return normalized


class HotelDocumentSearchResultResponse(BaseModel):
    document_id: int
    chunk_index: int
    text: str
    score: float


class HotelDocumentAnswerResponse(BaseModel):
    answer: str
    sources: list[HotelDocumentSearchResultResponse]
