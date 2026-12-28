from datetime import date, datetime, timezone

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Hotel(Base):
    __tablename__ = "hotels"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(60), index=True)
    state: Mapped[str] = mapped_column(String(60))
    stars: Mapped[int] = mapped_column(Integer)
    rating: Mapped[float]
    description: Mapped[str] = mapped_column(Text)
    amenities: Mapped[str] = mapped_column(String(200))  # comma separated
    tags: Mapped[str] = mapped_column(String(200))  # comma separated
    hue: Mapped[int] = mapped_column(Integer)  # used for the card gradient

    rooms: Mapped[list["Room"]] = relationship(
        back_populates="hotel", order_by="Room.base_price"
    )

    @property
    def amenity_list(self) -> list[str]:
        return [a for a in self.amenities.split(",") if a]

    @property
    def tag_list(self) -> list[str]:
        return [t for t in self.tags.split(",") if t]


class City(Base):
    """Registry of cities whose hotels have been created. The UNIQUE name is the lock that
    stops two simultaneous first searches from creating the same city twice."""

    __tablename__ = "cities"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    state: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Room(Base):
    """A room TYPE. `units` is how many physical rooms of this type exist."""

    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    hotel_id: Mapped[int] = mapped_column(ForeignKey("hotels.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    base_price: Mapped[int] = mapped_column(Integer)  # INR per night
    max_guests: Mapped[int] = mapped_column(Integer)
    units: Mapped[int] = mapped_column(Integer)

    hotel: Mapped[Hotel] = relationship(back_populates="rooms")


class RoomNight(Base):
    """One row per room type per night. `booked` is how many units are taken.

    Booking increments `booked` with a conditional UPDATE, which is what makes
    double booking impossible (see services/booking.py).
    """

    __tablename__ = "room_nights"
    __table_args__ = (CheckConstraint("booked >= 0", name="ck_booked_non_negative"),)

    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), primary_key=True)
    night: Mapped[date] = mapped_column(Date, primary_key=True)
    booked: Mapped[int] = mapped_column(Integer, default=0)


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(
        String(80), unique=True, nullable=True
    )
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), index=True)
    guest_name: Mapped[str] = mapped_column(String(80))
    guest_email: Mapped[str] = mapped_column(String(120), index=True)
    guests: Mapped[int] = mapped_column(Integer)
    check_in: Mapped[date] = mapped_column(Date)
    check_out: Mapped[date] = mapped_column(Date)
    nights: Mapped[int] = mapped_column(Integer)
    total_price: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="CONFIRMED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    room: Mapped[Room] = relationship()
