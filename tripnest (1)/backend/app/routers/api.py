import time
from collections import defaultdict, deque
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..schemas import (BookingIn, BookingOut, CancelIn, CityOut, CitySuggestion, HotelDetail,
                       HotelSummary, PlanIn, PlanOut)
from ..services import booking as booking_svc
from ..services import cities as city_svc
from ..services import planner, search

router = APIRouter(prefix="/api")

_hits: dict[str, deque] = defaultdict(deque)


def ai_rate_limit(request: Request) -> None:
    """Tiny in-memory limiter (per client IP, per minute). The AI endpoint can
    cost money, so it must not be open to unlimited calls. One process only;
    behind several workers you would move this to Redis."""
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    q = _hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.ai_rate_limit_per_minute:
        raise HTTPException(429, "Too many planner requests. Please wait a minute.")
    q.append(now)


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/cities", response_model=list[CityOut])
def cities(limit: int | None = Query(None, ge=1, le=200), db: Session = Depends(get_db)):
    """Cities that have hotels right now, oldest first."""
    return search.list_cities(db, limit)


@router.get("/cities/suggest", response_model=list[CitySuggestion])
def suggest_cities(q: str = Query("", max_length=40), db: Session = Depends(get_db)):
    """Type-ahead over about 100 Indian cities (and any city already in the database)."""
    return city_svc.suggest(db, q)


def _stay(check_in: date | None, check_out: date | None) -> tuple[date, date]:
    ci = check_in or date.today() + timedelta(days=1)
    return ci, check_out or ci + timedelta(days=1)


@router.get("/hotels", response_model=list[HotelSummary])
def hotels(
    city: str | None = None,
    check_in: date | None = None,
    check_out: date | None = None,
    guests: int = Query(2, ge=1, le=10),
    min_stars: int | None = Query(None, ge=1, le=5),
    max_price: int | None = Query(None, ge=1),
    amenities: str = "",
    sort: str = "recommended",
    db: Session = Depends(get_db),
):
    ci, co = _stay(check_in, check_out)
    if city:
        # A catalog city nobody has searched yet is created now; unknown names just find nothing.
        city = city_svc.ensure_city(db, city) or city
    f = search.Filters(
        check_in=ci, check_out=co, guests=guests, city=city, min_stars=min_stars,
        max_price=max_price, amenities=tuple(a for a in amenities.split(",") if a), sort=sort,
    )
    return search.search_hotels(db, f, settings.max_nights)


@router.get("/hotels/{hotel_id}", response_model=HotelDetail)
def hotel(
    hotel_id: int,
    check_in: date | None = None,
    check_out: date | None = None,
    guests: int = Query(2, ge=1, le=10),
    db: Session = Depends(get_db),
):
    ci, co = _stay(check_in, check_out)
    return search.hotel_detail(db, hotel_id, ci, co, guests, settings.max_nights)


@router.post("/bookings", response_model=BookingOut, status_code=201)
def create_booking(
    data: BookingIn,
    response: Response,
    idempotency_key: str | None = Header(None, max_length=80),
    db: Session = Depends(get_db),
):
    out, created = booking_svc.create_booking(db, data, idempotency_key)
    if not created:
        response.status_code = 200  # replay of an earlier identical request
    return out


@router.get("/bookings/{reference}", response_model=BookingOut)
def get_booking(reference: str, email: str, db: Session = Depends(get_db)):
    return booking_svc.get_booking(db, reference, email)


@router.post("/bookings/{reference}/cancel", response_model=BookingOut)
def cancel_booking(reference: str, body: CancelIn, db: Session = Depends(get_db)):
    return booking_svc.cancel_booking(db, reference, body.email)


@router.post("/ai/plan", response_model=PlanOut, dependencies=[Depends(ai_rate_limit)])
def ai_plan(body: PlanIn, db: Session = Depends(get_db)):
    return planner.plan(db, body.query)
