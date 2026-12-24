import json
from typing import Annotated

from langchain_core.tools import tool
from pydantic import Field

from app.database.session import SessionLocal
from app.services.hotel_document_service import (
    HotelDocumentNotFoundError,
    HotelDocumentSearchError,
    search_hotel_documents,
)


@tool
def search_hotel_policies(
    hotel_id: Annotated[int, Field(gt=0, description="Hotel ID whose uploaded policy documents to search.")],
    query: Annotated[str, Field(min_length=1, max_length=2000, description="Customer's policy question.")],
    limit: Annotated[int, Field(ge=1, le=10, description="Maximum number of relevant policy passages.")] = 5,
) -> str:
    """Retrieve relevant policy passages from one hotel's uploaded documents.

    Use the returned passages as the only source for hotel-specific policy answers.
    Never use a different hotel's documents or invent policy details.
    """
    normalized_query = query.strip()
    if not normalized_query:
        raise ValueError("query must contain non-whitespace characters")

    try:
        with SessionLocal() as db:
            results = search_hotel_documents(db, hotel_id, normalized_query, limit)
    except HotelDocumentNotFoundError:
        return json.dumps(
            {
                "status": "not_found",
                "hotel_id": hotel_id,
                "message": "The specified hotel was not found.",
                "sources": [],
            }
        )
    except HotelDocumentSearchError as error:
        return json.dumps(
            {
                "status": "error",
                "hotel_id": hotel_id,
                "message": f"Hotel policy retrieval failed: {error}",
                "sources": [],
            }
        )

    if not results:
        return json.dumps(
            {
                "status": "no_policy_found",
                "hotel_id": hotel_id,
                "message": "No relevant passages were found in this hotel's uploaded policy documents.",
                "sources": [],
            }
        )

    return json.dumps(
        {
            "status": "found",
            "hotel_id": hotel_id,
            "sources": [
                {
                    "document_id": result.document_id,
                    "chunk_index": result.chunk_index,
                    "text": result.text,
                    "score": result.score,
                }
                for result in results
            ],
        },
        ensure_ascii=False,
    )
