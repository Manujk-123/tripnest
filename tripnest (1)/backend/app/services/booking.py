"""Booking: the part that must never double-book.

How it works
------------
Each (room type, night) has a counter `booked` and the room type has `units`.
To book a stay we run, for every night, ONE statement:

    UPDATE room_nights SET booked = booked + 1
    WHERE room_id = :r AND night = :n AND booked < (SELECT units FROM rooms WHERE id = :r)

The check and the increment happen inside the database in a single atomic
statement, so two people racing for the last room cannot both succeed: the
second UPDATE matches 0 rows. If ANY night matches 0 rows we roll the whole
transaction back, so a stay is booked completely or not at all.

This avoids the classic bug "SELECT free rooms, then INSERT booking", where
both requests read the same free count before either writes.
"""

import secrets
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..config import settings
from ..models import Booking, Room, RoomNight
from ..schemas import BookingIn, BookingOut
from .errors import Conflict, InvalidRequest, NotFound, SoldOut
from .pricing import nights_between, stay_total

# No 0/O/1/I so references are easy to read out over the phone.
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_reference() -> str:
    return "TN-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def to_out(b: Booking) -> BookingOut:
    return BookingOut(
        reference=b.reference, status=b.status, hotel_id=b.room.hotel.id,
        hotel_name=b.room.hotel.name, city=b.room.hotel.city, room_name=b.room.name,
        guest_name=b.guest_name, guest_email=b.guest_email, guests=b.guests,
        check_in=b.check_in, check_out=b.check_out, nights=b.nights,
        total_price=b.total_price, created_at=b.created_at,
    )


def _load(db: Session, where) -> Booking | None:
    return db.scalar(
        select(Booking)
        .options(joinedload(Booking.room).joinedload(Room.hotel))
        .where(where)
    )


def create_booking(
    db: Session, data: BookingIn, idempotency_key: str | None = None, today: date | None = None
) -> tuple[BookingOut, bool]:
    """Returns (booking, created). created=False means an earlier identical
    request (same Idempotency-Key) already made it and we are replaying it."""
    today = today or date.today()

    if idempotency_key:
        existing = _load(db, Booking.idempotency_key == idempotency_key)
        if existing:
            return to_out(existing), False

    if data.check_in < today:
        raise InvalidRequest("Check-in cannot be in the past.")
    if data.check_out <= data.check_in:
        raise InvalidRequest("Check-out must be after check-in.")
    nights = (data.check_out - data.check_in).days
    if nights > settings.max_nights:
        raise InvalidRequest(f"Stays are limited to {settings.max_nights} nights.")

    room = db.get(Room, data.room_id)
    if not room:
        raise NotFound("Room not found.")
    if data.guests > room.max_guests:
        raise InvalidRequest(f"This room sleeps at most {room.max_guests} guests.")

    try:
        units = select(Room.units).where(Room.id == room.id).scalar_subquery()
        for night in nights_between(data.check_in, data.check_out):
            result = db.execute(
                update(RoomNight)
                .where(
                    RoomNight.room_id == room.id,
                    RoomNight.night == night,
                    RoomNight.booked < units,
                )
                .values(booked=RoomNight.booked + 1)
            )
            if result.rowcount == 0:
                db.rollback()  # undo the nights we already took
                raise SoldOut(f"Sorry, this room is sold out on {night.isoformat()}.")

        booking = Booking(
            reference=new_reference(),
            idempotency_key=idempotency_key,
            room_id=room.id,
            guest_name=data.guest_name.strip(),
            guest_email=data.guest_email.strip().lower(),
            guests=data.guests,
            check_in=data.check_in,
            check_out=data.check_out,
            nights=nights,
            total_price=stay_total(room.base_price, data.check_in, data.check_out),
            status="CONFIRMED",
        )
        db.add(booking)
        db.commit()
    except IntegrityError:
        # Two identical requests with the same key raced; the loser lands here.
        db.rollback()
        if idempotency_key:
            existing = _load(db, Booking.idempotency_key == idempotency_key)
            if existing:
                return to_out(existing), False
        raise

    return to_out(_load(db, Booking.id == booking.id)), True


def get_booking(db: Session, reference: str, email: str) -> BookingOut:
    b = _load(db, Booking.reference == reference.upper())
    # Same error for "no such booking" and "wrong email" so references can't be probed.
    if not b or b.guest_email != email.strip().lower():
        raise NotFound("No booking found for that reference and email.")
    return to_out(b)


def cancel_booking(db: Session, reference: str, email: str, today: date | None = None) -> BookingOut:
    today = today or date.today()
    b = _load(db, Booking.reference == reference.upper())
    if not b or b.guest_email != email.strip().lower():
        raise NotFound("No booking found for that reference and email.")
    if b.status == "CANCELLED":
        raise Conflict("This booking is already cancelled.")
    if b.check_in < today:
        raise Conflict("Past stays cannot be cancelled.")

    # Flip the status first with a conditional UPDATE so two simultaneous
    # cancels can't both release the rooms.
    flipped = db.execute(
        update(Booking)
        .where(Booking.id == b.id, Booking.status == "CONFIRMED")
        .values(status="CANCELLED")
    )
    if flipped.rowcount == 0:
        db.rollback()
        raise Conflict("This booking is already cancelled.")
    for night in nights_between(b.check_in, b.check_out):
        db.execute(
            update(RoomNight)
            .where(RoomNight.room_id == b.room_id, RoomNight.night == night, RoomNight.booked > 0)
            .values(booked=RoomNight.booked - 1)
        )
    db.commit()
    return to_out(_load(db, Booking.id == b.id))
