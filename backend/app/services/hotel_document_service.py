from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.hotel import Hotel
from app.models.hotel_document import HotelDocument
from app.models.user import User

from app.services.document_extraction import extract_document_text
from app.services.document_storage import read_stored_document, remove_stored_document, store_hotel_document
from app.services.document_text_processing import split_text
from app.services.gemini_embeddings import GeminiEmbeddingError, generate_embeddings
from app.services.qdrant_vector_store import (
    QdrantVectorStoreError,
    delete_document_chunks,
    store_document_chunks,
)


class HotelDocumentNotFoundError(Exception):
    pass


class HotelDocumentForbiddenError(Exception):
    pass


class HotelDocumentExtractionNotFoundError(Exception):
    pass


class HotelDocumentIndexingError(Exception):
    pass


def _index_document_chunks(hotel_id: int, document_id: int, text: str) -> int:
    chunks = split_text(text)
    if not chunks:
        raise HotelDocumentIndexingError("No text chunks were produced for indexing")

    try:
        embeddings = generate_embeddings(chunks)
    except GeminiEmbeddingError as error:
        raise HotelDocumentIndexingError(str(error)) from error
    except Exception as error:
        raise HotelDocumentIndexingError("Gemini embeddings could not be generated") from error

    try:
        store_document_chunks(hotel_id, document_id, chunks, embeddings)
    except QdrantVectorStoreError as error:
        raise HotelDocumentIndexingError(str(error)) from error

    return len(chunks)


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
    chunks_indexed = False
    try:
        db.add(document)
        db.flush()
        _index_document_chunks(hotel_id, document.id, extracted_text)
        chunks_indexed = True
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        if chunks_indexed:
            try:
                delete_document_chunks(hotel_id, document.id)
            except QdrantVectorStoreError as cleanup_error:
                remove_stored_document(storage_key)
                raise HotelDocumentIndexingError(
                    "Document upload failed and its indexed chunks could not be removed from Qdrant"
                ) from cleanup_error
        remove_stored_document(storage_key)
        raise

    return document


def index_hotel_document(
    db: Session,
    owner: User,
    hotel_id: int,
    document_id: int,
) -> int:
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

    text = document.extracted_text
    if text is None:
        content = read_stored_document(document.storage_key)
        text = extract_document_text(document.original_filename, content)
        document.extracted_text = text
        db.commit()

    chunks_indexed = _index_document_chunks(hotel_id, document_id, text)
    return chunks_indexed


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
