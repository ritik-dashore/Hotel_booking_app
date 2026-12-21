from datetime import datetime

from pydantic import BaseModel


class HotelDocumentResponse(BaseModel):
    id: int
    hotel_id: int
    original_filename: str
    content_type: str
    file_size: int
    uploaded_at: datetime
