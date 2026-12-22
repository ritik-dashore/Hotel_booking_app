from pathlib import Path
from uuid import uuid4

from app.core.config import get_settings


CONTENT_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
}


class UnsupportedDocumentTypeError(Exception):
    pass


def store_hotel_document(hotel_id: int, filename: str, content: bytes) -> tuple[str, str]:
    extension = Path(filename).suffix.lower()
    content_type = CONTENT_TYPES.get(extension)
    if content_type is None:
        raise UnsupportedDocumentTypeError

    storage_key = f"hotels/{hotel_id}/{uuid4().hex}{extension}"
    upload_dir = Path(get_settings().upload_dir).expanduser().resolve()
    destination = (upload_dir / storage_key).resolve()
    if not destination.is_relative_to(upload_dir):
        raise ValueError("Invalid generated document storage path")

    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("xb") as document_file:
            document_file.write(content)
    except OSError:
        destination.unlink(missing_ok=True)
        raise

    return storage_key, content_type


def remove_stored_document(storage_key: str) -> None:
    upload_dir = Path(get_settings().upload_dir).expanduser().resolve()
    document_path = (upload_dir / storage_key).resolve()
    if not document_path.is_relative_to(upload_dir):
        raise ValueError("Invalid document storage path")
    document_path.unlink(missing_ok=True)


def read_stored_document(storage_key: str) -> bytes:
    upload_dir = Path(get_settings().upload_dir).expanduser().resolve()
    document_path = (upload_dir / storage_key).resolve()
    if not document_path.is_relative_to(upload_dir):
        raise ValueError("Invalid document storage path")
    return document_path.read_bytes()
