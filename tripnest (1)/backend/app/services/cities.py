"""The city catalog and on-demand city creation.

The catalog is a fixed list of about 100 real Indian city names (name, state, a few
style tags, a price level). It does NOT hold hotels. A city gets its invented hotels
and a year of room inventory the first time someone searches for it (`ensure_city`).

Because only catalog names can be created, the database can never grow past
(catalog size x 5 hotels), no matter what people type.
"""

import difflib
import random
import re
import zlib
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..models import City, Hotel
from ..schemas import CitySuggestion
from .seed import CITIES as HANDWRITTEN, build_hotel, card_hue, ensure_inventory, generate_names


@dataclass(frozen=True)
class CityInfo:
    name: str
    state: str
    tags: tuple[str, ...]
    price_level: float
    aliases: tuple[str, ...] = ()


# name | state | style tags | price level | other names people type
_RAW = """
Goa|Goa|beach|1.10|
Mumbai|Maharashtra|business|1.30|bombay
Delhi|Delhi|business,heritage|1.25|new delhi
Bengaluru|Karnataka|business|1.15|bangalore
Chennai|Tamil Nadu|business|1.10|madras
Kolkata|West Bengal|heritage,business|1.05|calcutta
Hyderabad|Telangana|business|1.10|
Pune|Maharashtra|business|1.05|
Ahmedabad|Gujarat|business,heritage|1.00|
Gurugram|Haryana|business|1.20|gurgaon
Noida|Uttar Pradesh|business|1.05|
Jaipur|Rajasthan|heritage|1.00|
Udaipur|Rajasthan|heritage,romantic|1.10|
Jodhpur|Rajasthan|heritage|1.00|
Jaisalmer|Rajasthan|heritage|0.95|
Pushkar|Rajasthan|heritage|0.90|
Bikaner|Rajasthan|heritage|0.90|
Ajmer|Rajasthan|heritage|0.90|
Mount Abu|Rajasthan|hills|0.95|
Sawai Madhopur|Rajasthan|family|0.95|ranthambore
Kochi|Kerala|beach,family|0.95|cochin
Munnar|Kerala|hills|0.95|
Alleppey|Kerala|family,romantic|0.95|alappuzha
Thiruvananthapuram|Kerala|beach|0.95|trivandrum
Kovalam|Kerala|beach|1.00|
Varkala|Kerala|beach|0.95|
Thekkady|Kerala|hills,family|0.90|
Kozhikode|Kerala|beach|0.90|calicut
Manali|Himachal Pradesh|hills|0.95|
Shimla|Himachal Pradesh|hills|0.95|
Dharamshala|Himachal Pradesh|hills|0.90|
Kasol|Himachal Pradesh|hills|0.85|
Dalhousie|Himachal Pradesh|hills|0.90|
Kullu|Himachal Pradesh|hills|0.90|
Darjeeling|West Bengal|hills|0.90|darjiling
Gangtok|Sikkim|hills|1.00|
Shillong|Meghalaya|hills|0.90|
Tawang|Arunachal Pradesh|hills|0.90|
Mussoorie|Uttarakhand|hills|0.95|
Nainital|Uttarakhand|hills|0.95|
Rishikesh|Uttarakhand|hills|0.90|
Haridwar|Uttarakhand|heritage|0.85|
Dehradun|Uttarakhand|hills,business|0.95|
Jim Corbett|Uttarakhand|family|0.95|corbett
Auli|Uttarakhand|hills|0.95|
Almora|Uttarakhand|hills|0.85|
Ooty|Tamil Nadu|hills|0.95|udhagamandalam
Kodaikanal|Tamil Nadu|hills|0.90|
Coorg|Karnataka|hills|0.95|kodagu
Leh|Ladakh|hills|1.05|ladakh
Srinagar|Jammu and Kashmir|hills,romantic|1.00|
Gulmarg|Jammu and Kashmir|hills|1.05|
Pahalgam|Jammu and Kashmir|hills|0.95|
Jammu|Jammu and Kashmir|heritage|0.85|
Katra|Jammu and Kashmir|heritage|0.85|
Lonavala|Maharashtra|hills,family|1.00|
Mahabaleshwar|Maharashtra|hills|1.00|
Alibaug|Maharashtra|beach|1.05|
Nagpur|Maharashtra|business|0.95|
Aurangabad|Maharashtra|heritage|0.90|
Nashik|Maharashtra|heritage|0.90|
Shirdi|Maharashtra|heritage|0.85|
Varanasi|Uttar Pradesh|heritage|0.90|benares,banaras
Agra|Uttar Pradesh|heritage|0.95|
Lucknow|Uttar Pradesh|heritage,business|0.95|
Mathura|Uttar Pradesh|heritage|0.85|
Ayodhya|Uttar Pradesh|heritage|0.85|
Prayagraj|Uttar Pradesh|heritage|0.85|allahabad
Amritsar|Punjab|heritage|0.95|
Chandigarh|Chandigarh|business|1.00|
Puri|Odisha|beach,heritage|0.85|
Bhubaneswar|Odisha|business,heritage|0.90|
Pondicherry|Puducherry|beach,heritage,romantic|1.00|puducherry
Madurai|Tamil Nadu|heritage|0.85|
Mahabalipuram|Tamil Nadu|beach,heritage|0.95|
Coimbatore|Tamil Nadu|business|0.95|
Kanyakumari|Tamil Nadu|beach|0.85|
Rameswaram|Tamil Nadu|beach,heritage|0.80|
Mysuru|Karnataka|heritage|0.95|mysore
Hampi|Karnataka|heritage|0.85|
Gokarna|Karnataka|beach|0.90|
Mangaluru|Karnataka|beach|0.95|mangalore
Tirupati|Andhra Pradesh|heritage|0.90|
Visakhapatnam|Andhra Pradesh|beach,business|0.95|vizag,vishakhapatnam
Vijayawada|Andhra Pradesh|business|0.90|
Khajuraho|Madhya Pradesh|heritage|0.90|
Bhopal|Madhya Pradesh|business,heritage|0.90|
Indore|Madhya Pradesh|business|0.90|
Ujjain|Madhya Pradesh|heritage|0.85|
Orchha|Madhya Pradesh|heritage|0.85|
Pachmarhi|Madhya Pradesh|hills|0.85|
Surat|Gujarat|business|0.95|
Vadodara|Gujarat|business,heritage|0.95|baroda
Dwarka|Gujarat|heritage|0.85|
Diu|Dadra and Nagar Haveli and Daman and Diu|beach|0.90|
Port Blair|Andaman and Nicobar Islands|beach|1.20|andaman
Guwahati|Assam|business|0.90|
Kaziranga|Assam|family|0.90|
Patna|Bihar|business|0.85|
Bodh Gaya|Bihar|heritage|0.85|
Ranchi|Jharkhand|business|0.85|
Raipur|Chhattisgarh|business|0.85|
Digha|West Bengal|beach|0.85|
Siliguri|West Bengal|business|0.85|
"""


def _parse() -> tuple[CityInfo, ...]:
    out = []
    for line in _RAW.strip().splitlines():
        name, state, tags, level, aliases = line.split("|")
        out.append(CityInfo(name, state, tuple(t for t in tags.split(",") if t), float(level),
                            tuple(a for a in aliases.split(",") if a)))
    return tuple(out)


CATALOG: tuple[CityInfo, ...] = _parse()
_BY_KEY: dict[str, CityInfo] = {}
for _c in CATALOG:
    _BY_KEY[_c.name.lower()] = _c
    for _a in _c.aliases:
        _BY_KEY[_a] = _c

ALIASES: dict[str, str] = {a: c.name for c in CATALOG for a in c.aliases}


def catalog_names() -> list[str]:
    return [c.name for c in CATALOG]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def find_catalog(text: str) -> CityInfo | None:
    return _BY_KEY.get(_norm(text))


def resolve_city(db: Session, text: str) -> str | None:
    """Official city name for what the user typed, or None if we don't know it.
    Catalog names and aliases first, then any city that already has hotels."""
    info = find_catalog(text)
    if info:
        return info.name
    return db.scalar(select(Hotel.city).where(func.lower(Hotel.city) == _norm(text)).limit(1))


def ensure_city(db: Session, text: str) -> str | None:
    """Return the official city name, creating its hotels first if it is a catalog
    city that nobody has searched for yet. Safe to call from many requests at once."""
    info = find_catalog(text)
    if info is None:
        return resolve_city(db, text)
    if db.scalar(select(Hotel.id).where(Hotel.city == info.name).limit(1)):
        return info.name

    try:
        # The UNIQUE name on `cities` is the lock: only one request can insert this row.
        # A second request waits for the first to commit, then gets IntegrityError.
        db.add(City(name=info.name, state=info.state))
        db.flush()
        rng = random.Random(zlib.crc32(info.name.encode()))
        hand = HANDWRITTEN.get(info.name)
        if hand:
            state, hue, level, tags, names = hand
        else:
            state, hue, level, tags = info.state, card_hue(info.name), info.price_level, list(info.tags)
            names = generate_names(info.name, tags, rng)
        for name in names:
            db.add(build_hotel(rng, name, info.name, state, hue, level, list(tags)))
        db.flush()
        ensure_inventory(db, settings.inventory_days, demo_occupancy=True, city=info.name, commit=False)
        db.commit()
    except IntegrityError:
        db.rollback()  # another request created it first; its hotels are committed
    return info.name


def suggest(db: Session, q: str, limit: int = 8) -> list[CitySuggestion]:
    """Type-ahead: names (and alternative names) that start with, then contain, the text."""
    key = _norm(q)
    states = {c.name: c.state for c in CATALOG}
    names = dict.fromkeys(catalog_names())
    for city, state in db.execute(select(Hotel.city, Hotel.state).distinct()).all():
        names.setdefault(city, None)
        states.setdefault(city, state)
    if not key:
        return []
    ranked: list[tuple[int, str]] = []
    for name in names:
        info = _BY_KEY.get(name.lower())
        n, aliases = name.lower(), (info.aliases if info else ())
        if n.startswith(key):
            best = 0                                   # official name starts with it
        elif any(a.startswith(key) for a in aliases):
            best = 1                                   # an alternative name starts with it
        elif any(w.startswith(key) for w in n.split()):
            best = 2                                   # a word inside the name ("Mount Abu")
        elif key in n or any(key in a for a in aliases):
            best = 3
        else:
            continue
        ranked.append((best, name))
    if not ranked and len(key) >= 3:
        # Nothing starts with or contains it: tolerate a typo ("jaipr", "udaypur").
        labels = {n.lower(): n for n in names} | {a: real for a, real in ALIASES.items()}
        for label in difflib.get_close_matches(key, list(labels), n=limit, cutoff=0.72):
            if labels[label] not in [n for _, n in ranked]:
                ranked.append((4, labels[label]))
    ranked.sort(key=lambda t: (t[0], t[1]))
    return [CitySuggestion(city=n, state=states[n]) for _, n in ranked[:limit]]
