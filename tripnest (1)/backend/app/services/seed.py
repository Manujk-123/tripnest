"""Demo data. All hotels are invented; any resemblance to real ones is chance."""

import random
import zlib
from datetime import date, timedelta

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from ..models import City, Hotel, Room, RoomNight

# city -> (state, hue, price multiplier, city tags, hotel names)
CITIES = {
    "Goa": ("Goa", 190, 1.10, ["beach"], [
        "Sunset Shore Resort", "Palm Cove Stay", "Blue Lagoon Villas", "Coconut Grove Inn", "Tide & Tan Beach House"]),
    "Jaipur": ("Rajasthan", 20, 1.00, ["heritage"], [
        "Pink Haveli Residency", "Amber View Palace Hotel", "Marigold Courtyard", "Royal Mirage Jaipur", "Bazaar Lane Lodge"]),
    "Manali": ("Himachal Pradesh", 215, 0.95, ["hills"], [
        "Pine Ridge Cottages", "Snowline Lodge", "Beas River Retreat", "Cedar Peak Resort", "Orchard Hill Homestay"]),
    "Mumbai": ("Maharashtra", 255, 1.30, ["business"], [
        "Harbour Point Hotel", "Marine Line Suites", "Gateway Business Inn", "Skyline Tower Stay", "Bandra Breeze Hotel"]),
    "Bengaluru": ("Karnataka", 140, 1.15, ["business"], [
        "Garden City Suites", "Tech Park Residency", "Lalbagh Lane Hotel", "Indira Hub Inn", "Brigade Row Stay"]),
    "Udaipur": ("Rajasthan", 340, 1.10, ["heritage", "romantic"], [
        "Lakeview Mahal", "Pichola Pearl Hotel", "Sunrise Ghat Haveli", "Moonlit Terrace Stay", "Jharokha Heritage Inn"]),
    "Kochi": ("Kerala", 165, 0.95, ["beach", "family"], [
        "Backwater Breeze Resort", "Fort Kochi Heritage Stay", "Spice Route Hotel", "Marine Drive Residency", "Houseboat & Hearth"]),
    "Darjeeling": ("West Bengal", 100, 0.90, ["hills"], [
        "Tea Garden Lodge", "Toy Train View Hotel", "Kanchenjunga Heights", "Mall Road Manor", "Misty Slopes Inn"]),
}

STAR_PRICE = {2: (1400, 2200), 3: (2600, 4200), 4: (5200, 8200), 5: (9500, 16500)}
AMENITY_POOL = ["pool", "breakfast", "parking", "gym", "spa"]


def _description(name: str, city: str, stars: int, tags: list[str]) -> str:
    vibe = {"beach": "a short walk from the sea", "hills": "with views of the hills",
            "heritage": "in a restored heritage building", "business": "close to the business district",
            "romantic": "made for slow, quiet evenings", "family": "easy for families"}
    bits = [vibe[t] for t in tags if t in vibe][:2]
    where = " and ".join(bits) if bits else f"in the heart of {city}"
    return f"{name} is a {stars}-star stay {where}. Friendly staff, clean rooms and good local food."


def build_hotel(rng: random.Random, name: str, city: str, state: str, hue: int, mult: float,
                city_tags: list[str]) -> Hotel:
    """One invented hotel with three room types. Same random draws in the same order
    for every city, so a given seed always gives the same hotels."""
    stars = rng.choices([2, 3, 4, 5], weights=[2, 4, 3, 1.5])[0]
    lo, hi = STAR_PRICE[stars]
    base = round(rng.randint(lo, hi) * mult, -1)
    amenities = ["wifi"] + [a for a in AMENITY_POOL if rng.random() < 0.25 + 0.14 * stars - 0.2]
    tags = list(city_tags)
    if stars >= 4:
        tags.append("luxury")
    if stars <= 2:
        tags.append("budget")
    if rng.random() < 0.35 and "family" not in tags:
        tags.append("family")
    if rng.random() < 0.25 and "romantic" not in tags:
        tags.append("romantic")
    rating = round(min(4.9, max(3.5, 3.3 + stars * 0.25 + rng.uniform(-0.3, 0.3))), 1)
    hotel = Hotel(
        name=name, city=city, state=state, stars=stars, rating=rating,
        description=_description(name, city, stars, tags),
        amenities=",".join(amenities), tags=",".join(tags),
        hue=(hue + rng.randint(-12, 12)) % 360,
    )
    hotel.rooms = [
        Room(name="Standard Room", base_price=int(base), max_guests=2, units=rng.randint(4, 8)),
        Room(name="Deluxe Room", base_price=int(round(base * 1.35, -1)), max_guests=3, units=rng.randint(3, 6)),
        Room(name="Family Suite", base_price=int(round(base * 1.9, -1)), max_guests=4, units=rng.randint(1, 3)),
    ]
    return hotel


# Word lists for hotels created on demand (generic words, no real brand names).
_ADJ = {
    "beach": ["Sunset", "Palm", "Coral", "Tidewater", "Seashell", "Blue Wave"],
    "hills": ["Pine Ridge", "Snowline", "Cedar", "Misty", "Highland", "Valley View"],
    "heritage": ["Royal", "Old Fort", "Haveli", "Courtyard", "Heritage", "Darbar"],
    "business": ["Skyline", "Central", "Metro", "Summit", "Prime", "Axis"],
    "family": ["Maple", "Sunrise", "Garden", "Orchard", "Happy Hearth"],
    "romantic": ["Moonlit", "Rose Terrace", "Lakeside", "Velvet"],
}
_GENERIC = ["Lotus", "Grand", "Saffron", "Marigold", "Jade", "Banyan", "Amber", "Silver Oak"]
_NOUNS = ["Residency", "Suites", "Inn", "Retreat", "Lodge", "Stay", "Courtyard", "Resort", "House"]


def generate_names(city: str, city_tags: list[str], rng: random.Random, count: int = 5) -> list[str]:
    pool = [a for t in city_tags for a in _ADJ.get(t, [])] + _GENERIC
    names = [f"The {city} {rng.choice(_NOUNS)}"]
    guard = 0
    while len(names) < count and guard < 200:
        guard += 1
        name = f"{rng.choice(pool)} {rng.choice(_NOUNS)}"
        if name not in names:
            names.append(name)
    return names


def card_hue(city: str) -> int:
    """A stable hue per city, nudged away from yellow-green where white text is hard to read."""
    h = zlib.crc32(city.encode()) % 360
    return h + 90 if 45 <= h < 110 else h


def seed_hotels(db: Session, rng_seed: int = 11) -> None:
    if db.scalar(select(func.count(Hotel.id))):
        return
    rng = random.Random(rng_seed)
    for city, (state, hue, mult, city_tags, names) in CITIES.items():
        db.add(City(name=city, state=state))
        for name in names:
            db.add(build_hotel(rng, name, city, state, hue, mult, city_tags))
    db.commit()


def ensure_inventory(db: Session, days: int, today: date | None = None, demo_occupancy: bool = False,
                     city: str | None = None, commit: bool = True) -> int:
    """Make sure every room has a row for every night from today to today+days.
    Returns the number of rows added. Safe to call on every start-up."""
    today = today or date.today()
    last_wanted = today + timedelta(days=days)
    rng = random.Random(5)
    rooms_q = select(Room)
    seen_q = select(RoomNight.room_id, func.max(RoomNight.night)).group_by(RoomNight.room_id)
    if city:  # only this city's rooms (used when a city is created on demand)
        rooms_q = rooms_q.join(Hotel, Hotel.id == Room.hotel_id).where(Hotel.city == city)
        seen_q = seen_q.join(Room, Room.id == RoomNight.room_id).join(
            Hotel, Hotel.id == Room.hotel_id).where(Hotel.city == city)
    last_seen = dict(db.execute(seen_q).all())
    rows: list[dict] = []
    for room in db.scalars(rooms_q).all():
        start = max(last_seen.get(room.id, today - timedelta(days=1)) + timedelta(days=1), today)
        d = start
        while d <= last_wanted:
            booked = 0
            if demo_occupancy:
                # Busier weekends so the demo shows "only 2 left" and some sold-out nights.
                busy = 0.75 if d.weekday() in (4, 5) else 0.45
                booked = min(room.units, int(room.units * (rng.random() ** 1.5) * (busy + 0.4)))
            rows.append({"room_id": room.id, "night": d, "booked": booked})
            d += timedelta(days=1)
    for i in range(0, len(rows), 5000):
        db.execute(insert(RoomNight), rows[i:i + 5000])
    if commit:
        db.commit()
    return len(rows)
