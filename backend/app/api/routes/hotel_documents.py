from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.routes.auth import require_roles
from app.core.config import get_settings
from app.database import get_db
from app.models.user import User, UserRole
from app.schemas.hotel_document import (
    HotelDocumentIndexResponse,
    HotelDocumentResponse,
    HotelDocumentAnswerResponse,
    HotelDocumentSearchRequest,
    HotelDocumentSearchResultResponse,
    HotelDocumentTextResponse,
)
from app.services.document_extraction import DocumentExtractionError
from app.services.document_storage import UnsupportedDocumentTypeError
from app.services.hotel_document_service import (
    HotelDocumentExtractionNotFoundError,
    HotelDocumentAnswerError,
    HotelDocumentForbiddenError,
    HotelDocumentIndexingError,
    HotelDocumentNotFoundError,
    HotelDocumentSearchError,
    create_hotel_document,
    answer_hotel_policy_question,
    get_hotel_document_text,
    index_hotel_document,
    list_hotel_documents,
    search_hotel_documents,
)

router = APIRouter(prefix="/hotels/{hotel_id}/documents", tags=["hotel documents"])
owner_only = require_roles(UserRole.HOTEL_OWNER)
MAX_FILENAME_LENGTH = 255


def validate_filename(filename: str) -> str:
    safe_filename = Path(filename).name
    if not safe_filename or safe_filename in {".", ".."} or len(safe_filename) > MAX_FILENAME_LENGTH:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid document filename")
    return safe_filename


@router.post("", response_model=HotelDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_hotel_document(
    hotel_id: int,
    file: UploadFile = File(...),
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    try:
        filename = validate_filename(file.filename or "")
        extension = Path(filename).suffix.lower()
        settings = get_settings()
        if extension not in {".pdf", ".docx", ".txt"}:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Only PDF, DOCX, and TXT documents are supported",
            )

        content = await file.read(settings.upload_max_bytes + 1)
        if len(content) > settings.upload_max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Document exceeds the upload size limit",
            )
        if not content:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Document cannot be empty")

        return create_hotel_document(db, owner, hotel_id, filename, content)
    except DocumentExtractionError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error
    except HotelDocumentIndexingError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
    except HotelDocumentNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except HotelDocumentForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")
    except UnsupportedDocumentTypeError:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF, DOCX, and TXT documents are supported",
        )
    finally:
        await file.close()


@router.post("/{document_id}/index", response_model=HotelDocumentIndexResponse)
def index_document(
    hotel_id: int,
    document_id: int,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    try:
        chunks_indexed = index_hotel_document(db, owner, hotel_id, document_id)
        return {
            "document_id": document_id,
            "hotel_id": hotel_id,
            "chunks_indexed": chunks_indexed,
        }
    except HotelDocumentIndexingError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
    except HotelDocumentNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except HotelDocumentExtractionNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    except HotelDocumentForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")


@router.post("/search", response_model=list[HotelDocumentSearchResultResponse])
def search_hotel_policy_documents(
    hotel_id: int,
    request: HotelDocumentSearchRequest,
    db: Session = Depends(get_db),
):
    try:
        return search_hotel_documents(db, hotel_id, request.query.strip(), request.limit)
    except HotelDocumentNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except HotelDocumentSearchError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error


@router.post("/answer", response_model=HotelDocumentAnswerResponse)
def answer_hotel_policy_question_route(
    hotel_id: int,
    request: HotelDocumentSearchRequest,
    db: Session = Depends(get_db),
):
    try:
        return answer_hotel_policy_question(db, hotel_id, request.query, request.limit)
    except HotelDocumentNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except (HotelDocumentSearchError, HotelDocumentAnswerError) as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error


@router.get("/{document_id}/text", response_model=HotelDocumentTextResponse)
def get_document_text(
    hotel_id: int,
    document_id: int,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    try:
        text = get_hotel_document_text(db, owner, hotel_id, document_id)
        return {"document_id": document_id, "hotel_id": hotel_id, "text": text}
    except DocumentExtractionError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error
    except HotelDocumentNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except HotelDocumentExtractionNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    except HotelDocumentForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")


@router.get("", response_model=list[HotelDocumentResponse])
def get_hotel_documents(
    hotel_id: int,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    try:
        return list_hotel_documents(db, owner, hotel_id)
    except HotelDocumentNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    except HotelDocumentForbiddenError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this hotel")
