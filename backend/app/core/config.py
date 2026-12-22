from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Hotel Booking API"
    environment: str = "development"
    debug: bool = False
    api_prefix: str = "/api"
    cors_origins: str = "http://localhost:4201,http://127.0.0.1:4201,http://localhost:4200,http://127.0.0.1:4200"
    database_url: str = "sqlite:///./hotel_booking.db"
    upload_dir: str = "uploads"
    upload_max_bytes: int = 10 * 1024 * 1024
    gemini_api_key: str | None = None
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimensions: int = 768
    gemini_generation_model: str = "gemini-2.5-flash"
    gemini_chat_model: str = "gemini-2.5-flash"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection_name: str = "hotel_documents"
    jwt_secret_key: str = "change-this-secret-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
