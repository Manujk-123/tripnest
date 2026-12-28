"""Search and availability.

Availability for a room type over a stay = the smallest number of free units
on any night of the stay, and every night must exist in the inventory table.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..models import Hotel, Room, RoomNight
from ..schemas import CityOut, HotelDetail, HotelSummary, RoomOut
from .errors import InvalidRequest, NotFound
from .pricing import nights_between, stay_total

SORTS = {"recommended", "price_asc", "price_desc", "rating"}


@dataclass
class Filters:
    check_in: date
    check_out: date
    guests: int = 2
    city: str | None = None
    min_stars: int | None = None
    max_price: int | None = None  # per night, average over the stay
    amenities: tuple[str, ...] = ()
    sort: str = "recommended"


def validate_stay(check_in: date, check_out: date, max_nights: int) -> int:
    if check_out <= check_in:
        raise InvalidRequest("Check-out must be after check-in.")
    n = (check_out - check_in).days
    if n > max_nights:
        raise InvalidRequest(f"Stays are limited to {max_nights} nights.")
    return n


def rooms_left(db: Session, room_ids: list[int], check_in: date, check_out: date) -> dict[int, int]:
    """room_id -> free units for the whole stay (0 if any night is sold out or missing)."""
    if not room_ids:
        return {}
    nights = (check_out - check_in).days
    rows = db.execute(
        select(
            RoomNight.room_id,
            func.min(Room.units - RoomNight.booked),
            func.count(),
        )
        .join(Room, Room.id == RoomNight.room_id)
        .where(
            RoomNight.room_id.in_(room_ids),
            RoomNight.night >= check_in,
            RoomNight.night < check_out,
        )
        .group_by(RoomNight.room_id)
    ).all()
    out = {rid: 0 for rid in room_ids}
    for rid, free, count in rows:
        out[rid] = max(int(free), 0) if count == nights else 0
    return out


def _summary(hotel: Hotel, best: Room, left: int, f: Filters) -> HotelSummary:
    total = stay_total(best.base_price, f.check_in, f.check_out)
    nights = (f.check_out - f.check_in).days
    return HotelSummary(
        id=hotel.id,
        name=hotel.name,
        city=hotel.city,
        state=hotel.state,
        stars=hotel.stars,
        rating=hotel.rating,
        description=hotel.description,
        amenities=hotel.amenity_list,
        tags=hotel.tag_list,
        hue=hotel.hue,
        from_price=round(total / nights),
        total_price=total,
        cheapest_room=best.name,
        rooms_left=left,
    )


def search_hotels(db: Session, f: Filters, max_nights: int = 30) -> list[HotelSummary]:
    validate_stay(f.check_in, f.check_out, max_nights)
    if f.sort not in SORTS:
        raise InvalidRequest(f"sort must be one of {sorted(SORTS)}")

    q = select(Hotel).options(selectinload(Hotel.rooms))
    if f.city:
        q = q.where(func.lower(Hotel.city) == f.city.lower())
    if f.min_stars:
        q = q.where(Hotel.stars >= f.min_stars)
    hotels = db.scalars(q).all()

    room_ids = [r.id for h in hotels for r in h.rooms if r.max_guests >= f.guests]
    left = rooms_left(db, room_ids, f.check_in, f.check_out)

    results: list[HotelSummary] = []
    for h in hotels:
        if any(a not in h.amenity_list for a in f.amenities):
            continue
        candidates = [r for r in h.rooms if left.get(r.id, 0) > 0]
        if not candidates:
            continue
        # cheapest by stay total (base_price order is the same, rooms are pre-sorted)
        best = candidates[0]
        s = _summary(h, best, left[best.id], f)
        if f.max_price is not None and s.from_price > f.max_price:
            continue
        results.append(s)

    if f.sort == "price_asc":
        results.sort(key=lambda s: s.from_price)
    elif f.sort == "price_desc":
        results.sort(key=lambda s: -s.from_price)
    elif f.sort == "rating":
        results.sort(key=lambda s: (-s.rating, s.from_price))
    else:  # recommended: rating first, then value for stars
        results.sort(key=lambda s: (-(s.rating * 10 + s.stars) , s.from_price))
    return results


def hotel_detail(db: Session, hotel_id: int, check_in: date, check_out: date,
                 guests: int, max_nights: int = 30) -> HotelDetail:
    nights = validate_stay(check_in, check_out, max_nights)
    h = db.scalar(select(Hotel).options(selectinload(Hotel.rooms)).where(Hotel.id == hotel_id))
    if not h:
        raise NotFound("Hotel not found.")
    left = rooms_left(db, [r.id for r in h.rooms], check_in, check_out)
    rooms = []
    for r in h.rooms:
        total = stay_total(r.base_price, check_in, check_out)
        free = left.get(r.id, 0)
        rooms.append(RoomOut(
            id=r.id, name=r.name, max_guests=r.max_guests, base_price=r.base_price,
            avg_price_per_night=round(total / nights), total_price=total,
            rooms_left=free, available=free > 0 and r.max_guests >= guests,
        ))
    return HotelDetail(
        id=h.id, name=h.name, city=h.city, state=h.state, stars=h.stars, rating=h.rating,
        description=h.description, amenities=h.amenity_list, tags=h.tag_list, hue=h.hue,
        check_in=check_in, check_out=check_out, nights=nights, rooms=rooms,
    )


def list_cities(db: Session, limit: int | None = None) -> list[CityOut]:
    rows = db.execute(
        select(Hotel.city, Hotel.state, func.count(func.distinct(Hotel.id)),
               func.min(Room.base_price), func.min(Hotel.hue))
        .join(Room, Room.hotel_id == Hotel.id)
        .group_by(Hotel.city, Hotel.state)
        .order_by(func.min(Hotel.id))  # oldest first: the original cities, then new ones as they are created
        .limit(limit)
    ).all()
    return [CityOut(city=c, state=s, hotels=n, from_price=p, hue=h) for c, s, n, p, h in rows]
