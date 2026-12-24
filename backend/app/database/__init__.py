"""Database configuration and session management."""

from sqlalchemy import inspect, text

from app.database.session import Base, SessionLocal, engine, get_db


def create_db_and_tables() -> None:
    from app.models import (
        Amenity,
        Booking,
        Hotel,
        HotelDocument,
        Room,
        StaffChatConversation,
        StaffChatMessage,
        User,
    )
    from app.models.connectivity_test import DatabaseConnectivityTest

    Base.metadata.create_all(bind=engine)

    if engine.dialect.name == "sqlite":
        table_names = set(inspect(engine).get_table_names())
        if "hotel_documents" in table_names:
            existing_columns = {column["name"] for column in inspect(engine).get_columns("hotel_documents")}
            if "extracted_text" not in existing_columns:
                with engine.begin() as connection:
                    connection.execute(text("ALTER TABLE hotel_documents ADD COLUMN extracted_text TEXT"))

        if "bookings" in table_names:
            existing_columns = {column["name"] for column in inspect(engine).get_columns("bookings")}
            migrations = {
                "cancelled_at": "ALTER TABLE bookings ADD COLUMN cancelled_at DATE",
                "refund_status": "ALTER TABLE bookings ADD COLUMN refund_status VARCHAR(20) NOT NULL DEFAULT 'none'",
                "refund_amount": "ALTER TABLE bookings ADD COLUMN refund_amount NUMERIC(10, 2) NOT NULL DEFAULT 0",
            }
            with engine.begin() as connection:
                for column_name, statement in migrations.items():
                    if column_name not in existing_columns:
                        connection.execute(text(statement))


__all__ = ["Base", "SessionLocal", "engine", "get_db", "create_db_and_tables"]
