from datetime import date
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import Date, Enum as SQLAlchemyEnum, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

if TYPE_CHECKING:
    from app.models.room import Room
    from app.models.user import User


class BookingStatus(str, Enum):
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class RefundStatus(str, Enum):
    NONE = "none"
    PENDING = "pending"
    COMPLETED = "completed"


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), index=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    check_in: Mapped[date] = mapped_column(Date, nullable=False)
    check_out: Mapped[date] = mapped_column(Date, nullable=False)
    rooms_booked: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[BookingStatus] = mapped_column(
        SQLAlchemyEnum(BookingStatus, name="booking_status"),
        nullable=False,
        default=BookingStatus.CONFIRMED,
    )
    cancelled_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    refund_status: Mapped[RefundStatus] = mapped_column(
        SQLAlchemyEnum(RefundStatus, name="refund_status"),
        nullable=False,
        default=RefundStatus.NONE,
    )
    refund_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0)

    room: Mapped["Room"] = relationship(back_populates="bookings")
    customer: Mapped["User"] = relationship(back_populates="bookings")
