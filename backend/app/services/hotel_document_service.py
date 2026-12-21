from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.hotel import Hotel
from app.models.hotel_document import HotelDocument
from app.models.user import User

from app.services.document_extraction import extract_document_text
from app.services.document_storage import read_stored_document, remove_stored_document, store_hotel_document


class HotelDocumentNotFoundError(Exception):
    pass


class HotelDocumentForbiddenError(Exception):
    pass


class HotelDocumentExtractionNotFoundError(Exception):
    pass


def list_hotel_documents(db: Session, owner: User, hotel_id: int) -> list[HotelDocument]:
    hotel = db.get(Hotel, hotel_id)
    if hotel is None:
        raise HotelDocumentNotFoundError
    if hotel.owner_id != owner.id:
        raise HotelDocumentForbiddenError

    return list(
        db.scalars(
            select(HotelDocument)
            .where(HotelDocument.hotel_id == hotel_id)
            .order_by(HotelDocument.uploaded_at.desc(), HotelDocument.id.desc())
        )
    )


def create_hotel_document(
    db: Session,
    owner: User,
    hotel_id: int,
    filename: str,
    content: bytes,
) -> HotelDocument:
    hotel = db.get(Hotel, hotel_id)
    if hotel is None:
        raise HotelDocumentNotFoundError
    if hotel.owner_id != owner.id:
        raise HotelDocumentForbiddenError

    extracted_text = extract_document_text(filename, content)
    storage_key, content_type = store_hotel_document(hotel_id, filename, content)
    document = HotelDocument(
        hotel_id=hotel_id,
        original_filename=filename,
        storage_key=storage_key,
        content_type=content_type,
        file_size=len(content),
        extracted_text=extracted_text,
    )
    try:
        db.add(document)
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        remove_stored_document(storage_key)
        raise

    return document


def get_hotel_document_text(db: Session, owner: User, hotel_id: int, document_id: int) -> str:
    hotel = db.get(Hotel, hotel_id)
    if hotel is None:
        raise HotelDocumentNotFoundError
    if hotel.owner_id != owner.id:
        raise HotelDocumentForbiddenError

    document = db.scalar(
        select(HotelDocument).where(
            HotelDocument.id == document_id,
            HotelDocument.hotel_id == hotel_id,
        )
    )
    if document is None:
        raise HotelDocumentExtractionNotFoundError
    if document.extracted_text is None:
        content = read_stored_document(document.storage_key)
        document.extracted_text = extract_document_text(document.original_filename, content)
        db.commit()
        db.refresh(document)
    return document.extracted_text
