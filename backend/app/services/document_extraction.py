from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError
from pypdf import PdfReader
from pypdf.errors import PdfReadError, PdfStreamError

from app.services.document_storage import CONTENT_TYPES


class DocumentExtractionError(Exception):
    pass


def extract_document_text(filename: str, content: bytes) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in CONTENT_TYPES:
        raise DocumentExtractionError("Only PDF, DOCX, and TXT documents are supported")

    try:
        if extension == ".txt":
            text = content.decode("utf-8-sig")
        elif extension == ".docx":
            document = Document(BytesIO(content))
            sections = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
            sections.extend(
                "\n".join(cell.text for cell in row.cells if cell.text.strip())
                for table in document.tables
                for row in table.rows
            )
            text = "\n".join(section for section in sections if section.strip())
        else:
            reader = PdfReader(BytesIO(content), strict=False)
            if reader.is_encrypted:
                raise DocumentExtractionError("Encrypted PDF documents are not supported")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except DocumentExtractionError:
        raise
    except (
        BadZipFile,
        PackageNotFoundError,
        PdfReadError,
        PdfStreamError,
        UnicodeDecodeError,
        ValueError,
        XMLSyntaxError,
    ) as error:
        raise DocumentExtractionError("Document is invalid or its text could not be extracted") from error

    normalized_text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not normalized_text:
        raise DocumentExtractionError("No extractable text was found in the document")
    return normalized_text
