from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, Integer, String, Table

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.hotel import Hotel


hotel_amenities = Table(
    "hotel_amenities",
    Base.metadata,
    Column("hotel_id", ForeignKey("hotels.id", ondelete="CASCADE"), primary_key=True),
    Column("amenity_id", ForeignKey("amenities.id", ondelete="CASCADE"), primary_key=True),
)


class Amenity(Base):
    __tablename__ = "amenities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    hotels: Mapped[list["Hotel"]] = relationship(
        secondary=hotel_amenities,
        back_populates="amenities",
    )
