from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models import Booking, RoomNight
from app.schemas import BookingIn
from app.services import booking as svc
from app.services.errors import Conflict, InvalidRequest, NotFound, SoldOut
from app.services.pricing import night_price, stay_total

from .conftest import FRI, MON, TUE_OUT, room_id, run_threads


def make(db, hotel="Alpha Inn", room="Standard", ci=MON, co=TUE_OUT, guests=2,
         email="a@example.com", name="Asha Rao"):
    return BookingIn(room_id=room_id(db, hotel, room), check_in=ci, check_out=co,
                     guests=guests, guest_name=name, guest_email=email)


def booked(db, rid, night):
    return db.scalar(select(RoomNight.booked).where(RoomNight.room_id == rid, RoomNight.night == night))


# ---- pricing ----
def test_weekend_nights_cost_20_percent_more():
    assert night_price(1000, MON) == 1000
    assert night_price(1000, FRI) == 1200
    assert stay_total(1000, FRI, FRI + timedelta(days=3)) == 1200 + 1200 + 1000  # Fri, Sat, Sun


# ---- happy path ----
def test_booking_succeeds_and_prices_correctly(db):
    out, created = svc.create_booking(db, make(db))
    assert created and out.status == "CONFIRMED"
    assert out.reference.startswith("TN-") and out.nights == 2 and out.total_price == 4000
    assert out.hotel_name == "Alpha Inn"
    assert booked(db, room_id(db, "Alpha Inn", "Standard"), MON) == 1


def test_email_is_normalised_and_lookup_needs_matching_email(db):
    out, _ = svc.create_booking(db, make(db, email="Asha@Example.COM"))
    assert svc.get_booking(db, out.reference.lower(), " asha@example.com ").reference == out.reference
    with pytest.raises(NotFound):
        svc.get_booking(db, out.reference, "someone-else@example.com")
    with pytest.raises(NotFound):
        svc.get_booking(db, "TN-NOPE00", "asha@example.com")


# ---- sold out / atomicity ----
def test_last_room_cannot_be_booked_twice(db):
    svc.create_booking(db, make(db))  # Alpha Standard has 1 unit
    with pytest.raises(SoldOut):
        svc.create_booking(db, make(db, email="b@example.com"))


def test_multi_night_stay_is_all_or_nothing(db):
    rid = room_id(db, "Alpha Inn", "Standard")
    # Take only the SECOND night of a 3-night window.
    svc.create_booking(db, make(db, ci=MON + timedelta(days=1), co=MON + timedelta(days=2)))
    with pytest.raises(SoldOut):
        svc.create_booking(db, make(db, ci=MON, co=MON + timedelta(days=3), email="b@example.com"))
    # The first night must NOT have been left booked by the failed attempt.
    assert booked(db, rid, MON) == 0
    assert booked(db, rid, MON + timedelta(days=2)) == 0
    assert db.scalar(select(func.count(Booking.id))) == 1


# ---- validation ----
def test_rejects_past_dates_bad_ranges_and_too_many_guests(db):
    from datetime import date
    with pytest.raises(InvalidRequest):
        svc.create_booking(db, make(db, ci=date.today() - timedelta(days=1), co=date.today() + timedelta(days=1)))
    with pytest.raises(InvalidRequest):
        svc.create_booking(db, make(db, ci=MON, co=MON))
    with pytest.raises(InvalidRequest):
        svc.create_booking(db, make(db, guests=3))  # Standard sleeps 2
    with pytest.raises(InvalidRequest):
        svc.create_booking(db, make(db, ci=MON, co=MON + timedelta(days=31)))


def test_dates_outside_inventory_are_unavailable(db):
    far = MON + timedelta(days=200)
    with pytest.raises(SoldOut):
        svc.create_booking(db, make(db, ci=far, co=far + timedelta(days=1)))


# ---- cancel ----
def test_cancel_releases_the_room(db):
    out, _ = svc.create_booking(db, make(db))
    rid = room_id(db, "Alpha Inn", "Standard")
    cancelled = svc.cancel_booking(db, out.reference, "a@example.com")
    assert cancelled.status == "CANCELLED"
    assert booked(db, rid, MON) == 0
    svc.create_booking(db, make(db, email="b@example.com"))  # can be booked again


def test_cancel_rules(db):
    out, _ = svc.create_booking(db, make(db))
    with pytest.raises(NotFound):
        svc.cancel_booking(db, out.reference, "wrong@example.com")
    svc.cancel_booking(db, out.reference, "a@example.com")
    with pytest.raises(Conflict):
        svc.cancel_booking(db, out.reference, "a@example.com")
    assert booked(db, room_id(db, "Alpha Inn", "Standard"), MON) == 0  # not released twice


# ---- idempotency ----
def test_same_idempotency_key_returns_same_booking(db):
    first, c1 = svc.create_booking(db, make(db, room="Deluxe"), idempotency_key="key-1")
    second, c2 = svc.create_booking(db, make(db, room="Deluxe"), idempotency_key="key-1")
    assert c1 and not c2 and first.reference == second.reference
    assert booked(db, room_id(db, "Alpha Inn", "Deluxe"), MON) == 1  # charged once


# ---- concurrency ----
def test_concurrent_requests_never_overbook(session_factory):
    """20 people click 'Book' at the same instant for a room type with 3 units."""
    with session_factory() as db:
        rid = room_id(db, "Alpha Inn", "Deluxe")  # units=3

    def attempt(i):
        with session_factory() as s:
            data = BookingIn(room_id=rid, check_in=MON, check_out=TUE_OUT, guests=2,
                             guest_name=f"Guest {i}", guest_email=f"g{i}@example.com")
            return svc.create_booking(s, data)

    results = run_threads(20, attempt)
    ok = [r for r in results if isinstance(r, tuple)]
    sold_out = [r for r in results if isinstance(r, SoldOut)]
    other = [r for r in results if not isinstance(r, (tuple, SoldOut))]
    assert not other, other
    assert len(ok) == 3 and len(sold_out) == 17
    with session_factory() as s:
        assert booked(s, rid, MON) == 3 and booked(s, rid, MON + timedelta(days=1)) == 3
        assert s.scalar(select(func.count(Booking.id))) == 3


def test_concurrent_retries_with_same_key_make_one_booking(session_factory):
    with session_factory() as db:
        rid = room_id(db, "Gamma Lodge", "Standard")

    def attempt(i):
        with session_factory() as s:
            data = BookingIn(room_id=rid, check_in=MON, check_out=TUE_OUT, guests=2,
                             guest_name="Retry Rani", guest_email="r@example.com")
            return svc.create_booking(s, data, idempotency_key="same-click")

    results = run_threads(8, attempt)
    assert all(isinstance(r, tuple) for r in results), results
    assert len({r[0].reference for r in results}) == 1
    with session_factory() as s:
        assert s.scalar(select(func.count(Booking.id))) == 1
        assert booked(s, rid, MON) == 1
