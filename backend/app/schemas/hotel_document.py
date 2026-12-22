from datetime import datetime

from pydantic import BaseModel, ConfigDict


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
