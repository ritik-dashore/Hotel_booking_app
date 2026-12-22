from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.auth import get_current_user
from app.core.config import get_settings
from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import Hotel, HotelDocument, User, UserRole

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
Base.metadata.create_all(bind=engine)

owner = User(email="documents-owner@example.com", password_hash="hash", full_name="Owner", role=UserRole.HOTEL_OWNER)
other_owner = User(
    email="documents-other-owner@example.com",
    password_hash="hash",
    full_name="Other Owner",
    role=UserRole.HOTEL_OWNER,
)
customer = User(
    email="documents-customer@example.com",
    password_hash="hash",
    full_name="Customer",
    role=UserRole.CUSTOMER,
)
with TestingSessionLocal() as db:
    db.add_all([owner, other_owner, customer])
    db.commit()
    db.refresh(owner)
    db.refresh(other_owner)
    db.refresh(customer)
    hotel = Hotel(owner_id=owner.id, name="Documents Hotel", location="Goa")
    db.add(hotel)
    db.commit()
    db.refresh(hotel)
    hotel_id = hotel.id


def make_docx(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_pdf(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=100)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
    })
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client_and_upload_dir(tmp_path, monkeypatch):
    previous_db = app.dependency_overrides.get(get_db)
    previous_user = app.dependency_overrides.get(get_current_user)
    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: owner
    yield client, tmp_path
    if previous_db is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous_db
    if previous_user is None:
        app.dependency_overrides.pop(get_current_user, None)
    else:
        app.dependency_overrides[get_current_user] = previous_user


def test_owner_can_upload_supported_documents_and_list_metadata(client_and_upload_dir):
    client, upload_dir = client_and_upload_dir
    uploaded_files = [
        ("cancellation.pdf", "application/pdf", make_pdf("Cancellation policy applies before arrival."), "Cancellation policy applies before arrival."),
        ("refund.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", make_docx("Refunds are processed within seven days."), "Refunds are processed within seven days."),
        ("rules.txt", "text/plain", b"Check-in starts at 3 PM.", "Check-in starts at 3 PM."),
    ]

    uploaded_ids = {}
    for filename, content_type, file_content, extracted_text in uploaded_files:
        response = client.post(
            f"/api/hotels/{hotel_id}/documents",
            files={"file": (filename, file_content, content_type)},
        )
        assert response.status_code == 201
        assert response.json()["original_filename"] == filename
        assert response.json()["content_type"] == content_type
        assert response.json()["file_size"] == len(file_content)
        assert response.json()["extracted_character_count"] == len(extracted_text)
        uploaded_ids[filename] = response.json()["id"]

    with TestingSessionLocal() as db:
        documents = list(db.scalars(select(HotelDocument).where(HotelDocument.hotel_id == hotel_id)))
        assert len(documents) == len(uploaded_files)
        for document in documents:
            stored_path = (Path(upload_dir) / document.storage_key).resolve()
            assert stored_path.is_relative_to(Path(upload_dir).resolve())
            assert stored_path.is_file()
            assert document.extracted_text

    list_response = client.get(f"/api/hotels/{hotel_id}/documents")
    assert list_response.status_code == 200
    assert {item["original_filename"] for item in list_response.json()} == {
        "cancellation.pdf",
        "refund.docx",
        "rules.txt",
    }
    assert "storage_key" not in list_response.json()[0]

    text_response = client.get(f"/api/hotels/{hotel_id}/documents/{uploaded_ids['cancellation.pdf']}/text")
    assert text_response.status_code == 200
    assert text_response.json()["text"] == "Cancellation policy applies before arrival."


def test_text_endpoint_extracts_legacy_document_without_saved_text(client_and_upload_dir):
    client, upload_dir = client_and_upload_dir
    storage_key = f"{hotel_id}/legacy.txt"
    stored_path = Path(upload_dir) / storage_key
    stored_path.parent.mkdir(parents=True)
    stored_path.write_text("Legacy hotel rules.", encoding="utf-8")
    with TestingSessionLocal() as db:
        document = HotelDocument(
            hotel_id=hotel_id,
            original_filename="legacy.txt",
            storage_key=storage_key,
            content_type="text/plain",
            file_size=19,
        )
        db.add(document)
        db.commit()
        document_id = document.id

    response = client.get(f"/api/hotels/{hotel_id}/documents/{document_id}/text")

    assert response.status_code == 200
    assert response.json()["text"] == "Legacy hotel rules."
    with TestingSessionLocal() as db:
        assert db.get(HotelDocument, document_id).extracted_text == "Legacy hotel rules."


def test_upload_requires_hotel_owner_and_hotel_ownership(client_and_upload_dir):
    client, _ = client_and_upload_dir
    app.dependency_overrides[get_current_user] = lambda: customer
    customer_response = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.txt", b"policy", "text/plain")},
    )
    assert customer_response.status_code == 403

    app.dependency_overrides[get_current_user] = lambda: other_owner
    other_owner_response = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.txt", b"policy", "text/plain")},
    )
    assert other_owner_response.status_code == 403

    missing_hotel_response = client.post(
        "/api/hotels/99999/documents",
        files={"file": ("policy.txt", b"policy", "text/plain")},
    )
    assert missing_hotel_response.status_code == 404

    list_forbidden = client.get(f"/api/hotels/{hotel_id}/documents")
    assert list_forbidden.status_code == 403


def test_upload_rejects_malformed_documents_without_saving_them(client_and_upload_dir):
    client, upload_dir = client_and_upload_dir
    response = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("malformed.docx", b"not a real document", "application/octet-stream")},
    )

    assert response.status_code == 422
    with TestingSessionLocal() as db:
        assert db.scalar(
            select(HotelDocument).where(
                HotelDocument.hotel_id == hotel_id,
                HotelDocument.original_filename == "malformed.docx",
            )
        ) is None
    assert list(Path(upload_dir).rglob("*")) == []


def test_upload_rejects_unsupported_extensions_and_oversized_files(client_and_upload_dir, monkeypatch):
    client, upload_dir = client_and_upload_dir

    unsupported = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.exe", b"content", "application/octet-stream")},
    )
    assert unsupported.status_code == 415

    monkeypatch.setattr(get_settings(), "upload_max_bytes", 4)
    oversized = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("policy.txt", b"12345", "text/plain")},
    )
    assert oversized.status_code == 413
    assert list(Path(upload_dir).rglob("*")) == []

    empty = client.post(
        f"/api/hotels/{hotel_id}/documents",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty.status_code == 422
