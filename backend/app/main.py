from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.hotels import router as hotels_router
from app.api.routes.rooms import router as rooms_router
from app.api.routes.amenities import router as amenities_router
from app.api.routes.availability import router as availability_router
from app.api.routes.bookings import router as bookings_router
from app.api.routes.hotel_documents import router as hotel_documents_router
from app.api.routes.agent import router as agent_router
from app.api.routes.staff_chat import router as staff_chat_router
from app.ai.agent.checkpointer import close_checkpointer
from app.core.config import get_settings
from app.database import create_db_and_tables
from app.services.qdrant_vector_store import ensure_vector_collection


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    ensure_vector_collection()
    try:
        yield
    finally:
        close_checkpointer()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        debug=settings.debug,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router, prefix=settings.api_prefix)
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(hotels_router, prefix=settings.api_prefix)
    app.include_router(rooms_router, prefix=settings.api_prefix)
    app.include_router(amenities_router, prefix=settings.api_prefix)
    app.include_router(availability_router, prefix=settings.api_prefix)
    app.include_router(bookings_router, prefix=settings.api_prefix)
    app.include_router(hotel_documents_router, prefix=settings.api_prefix)
    app.include_router(agent_router, prefix=settings.api_prefix)
    app.include_router(staff_chat_router, prefix=settings.api_prefix)

    return app


app = create_app()
