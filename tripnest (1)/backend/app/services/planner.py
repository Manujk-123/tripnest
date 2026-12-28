"""AI trip planner.

Design rule: the language model (if configured) ONLY turns a sentence into a
structured `Intent`. It never picks hotels, prices or availability. Those always
come from our database, so the planner cannot invent a hotel that doesn't exist
or a room that is sold out.

Two parsers produce an Intent:
  * `parse_llm`   - calls the Anthropic Messages API when ANTHROPIC_API_KEY is set
  * `parse_rules` - regex/keyword rules, always available, used as the fallback
Anything wrong with the LLM (no key, timeout, bad JSON, invalid values) falls
back to the rules parser, so the feature never breaks the page.
"""

import json
import re
from datetime import date, timedelta

import httpx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Hotel
from ..schemas import Intent, PlanOut, PlanResult
from .cities import ALIASES, catalog_names, ensure_city
from .search import Filters, search_hotels

AMENITIES = {"wifi", "pool", "breakfast", "parking", "gym", "spa"}
TAGS = {"beach", "hills", "heritage", "romantic", "family", "business", "luxury", "budget"}

AMENITY_WORDS = {
    "pool": "pool", "swimming": "pool", "wifi": "wifi", "wi-fi": "wifi", "breakfast": "breakfast",
    "spa": "spa", "gym": "gym", "parking": "parking",
}
TAG_WORDS = {
    "beach": "beach", "sea": "beach", "seaside": "beach", "mountain": "hills", "mountains": "hills",
    "hill": "hills", "hills": "hills", "snow": "hills", "heritage": "heritage", "palace": "heritage",
    "fort": "heritage", "historic": "heritage", "romantic": "romantic", "honeymoon": "romantic",
    "anniversary": "romantic", "family": "family", "kids": "family", "children": "family",
    "business": "business", "conference": "business", "luxury": "luxury", "luxurious": "luxury",
    "cheap": "budget", "affordable": "budget",
}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


# ---------- rules parser ----------

def _upcoming_friday(today: date, strictly_after: bool = True) -> date:
    ahead = (4 - today.weekday()) % 7
    if ahead == 0 and strictly_after:
        ahead = 7
    return today + timedelta(days=ahead)


def _parse_date(t: str, today: date) -> date | None:
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", t)
    if m:
        try:
            d = date(today.year, MONTHS[m[2]], int(m[1]))
        except ValueError:
            return None
        return d if d >= today else d.replace(year=today.year + 1)
    if "tomorrow" in t:
        return today + timedelta(days=1)
    if "next weekend" in t:
        return _upcoming_friday(today) + timedelta(days=7)
    if "weekend" in t:
        return _upcoming_friday(today)
    if "next month" in t:
        first = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        return _upcoming_friday(first - timedelta(days=1))  # first Friday of next month
    return None


def _num(s: str) -> int | None:
    s = s.lower()
    return int(s) if s.isdigit() else NUMBER_WORDS.get(s)


def _pick_city(t: str, cities: list[str]) -> str | None:
    """Find a city in the sentence. With several ("from Delhi to Agra") prefer the one after
    in/to/at/near, otherwise the last one mentioned."""
    found: list[tuple[int, str, bool]] = []
    names = {c.lower(): c for c in cities} | {a: real for a, real in ALIASES.items()}
    for key, real in names.items():
        for m in re.finditer(rf"\b{re.escape(key)}\b", t):
            after_word = bool(re.search(r"\b(?:in|to|at|near|visit|around)\s+$", t[:m.start()]))
            found.append((m.start(), real, after_word))
    if not found:
        return None
    found.sort()
    preferred = [f for f in found if f[2]]
    return (preferred or found)[-1][1]


def parse_rules(text: str, today: date, cities: list[str]) -> Intent:
    t = " " + text.lower().strip() + " "

    city = _pick_city(t, cities)

    nights = None
    num_word = r"(\d+|" + "|".join(NUMBER_WORDS) + r")"
    m = re.search(num_word + r"[\s-]*nights?\b", t)
    if m:
        nights = _num(m[1])
    else:
        m = re.search(num_word + r"[\s-]*days?\b", t)
        if m and _num(m[1]):
            nights = max(_num(m[1]) - 1, 1)  # "3 days" means 2 nights
    if nights is None:
        nights = 2
    nights = max(1, min(nights, settings.max_nights))

    guests = 2
    m = re.search(num_word + r"\s*(?:people|persons|person|guests|adults|pax|of us)\b", t) or \
        re.search(r"(?:family|group|party) of " + num_word, t)
    if m and _num(m[1]):
        guests = _num(m[1])
    elif "solo" in t or "alone" in t or "myself" in t:
        guests = 1
    elif "couple" in t:
        guests = 2
    guests = max(1, min(guests, 10))

    max_total = max_per_night = None
    m = re.search(
        r"(?:under|below|within|upto|up to|less than|max(?:imum)?|budget(?: of| is)?|around)\s*"
        r"(?:rs\.?|inr|₹)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh)?(\s*(?:per night|a night|/\s*night|nightly|each night))?",
        t)
    if m:
        value = float(m[1].replace(",", ""))
        if m[2] in ("k", "thousand"):
            value *= 1000
        elif m[2] == "lakh":
            value *= 100000
        value = int(value)
        if m[3]:
            max_per_night = value
        else:
            max_total = value  # "3 nights under 15000" means the whole trip

    min_stars = None
    m = re.search(num_word + r"[\s-]*star", t)
    if m and _num(m[1]) and 1 <= _num(m[1]) <= 5:
        min_stars = _num(m[1])
    elif "luxury" in t or "luxurious" in t:
        min_stars = 4

    words = set(re.findall(r"[a-z\-]+", t))
    amenities = sorted({AMENITY_WORDS[w] for w in words if w in AMENITY_WORDS})
    tags = sorted({TAG_WORDS[w] for w in words if w in TAG_WORDS})
    if "family" in t and guests == 2 and not re.search(r"(?:family) of", t):
        guests = 4  # "family trip" with no number: assume four

    check_in = _parse_date(t, today) or _upcoming_friday(today)
    check_out = check_in + timedelta(days=nights)
    if max_total and not max_per_night:
        max_per_night = max_total // nights
    return Intent(
        city=city, check_in=check_in, check_out=check_out, nights=nights, guests=guests,
        max_per_night=max_per_night, max_total=max_total, min_stars=min_stars,
        amenities=amenities, tags=tags,
    )


# ---------- LLM parser ----------

SYSTEM_PROMPT = """You turn a traveller's request into search filters for a hotel booking site.
Reply with ONE JSON object and nothing else. Keys:
  city: one of {cities} or null
  check_in: YYYY-MM-DD (today is {today}; never earlier than today)
  nights: integer 1-30 (default 2)
  guests: integer 1-10 (default 2)
  max_per_night: integer INR or null
  max_total: integer INR or null (only if the user gave a budget for the whole trip)
  min_stars: integer 1-5 or null
  amenities: subset of {amenities}
  tags: subset of {tags}
Do not invent hotels. Do not add commentary."""


def _call_llm(text: str, today: date, cities: list[str]) -> str:
    """One HTTP call to the Anthropic Messages API. Returns the model's text."""
    system = SYSTEM_PROMPT.format(
        cities=cities, today=today.isoformat(), amenities=sorted(AMENITIES), tags=sorted(TAGS))
    resp = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": settings.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={"model": settings.ai_model, "max_tokens": 400, "system": system,
              "messages": [{"role": "user", "content": text}]},
        timeout=settings.ai_timeout_seconds,
    )
    resp.raise_for_status()
    return "".join(b.get("text", "") for b in resp.json()["content"] if b.get("type") == "text")


def intent_from_llm_text(raw: str, today: date, cities: list[str]) -> Intent:
    """Validate whatever the model said. Raises ValueError if it can't be trusted."""
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in reply")
    d = json.loads(raw[start:end + 1])
    city = d.get("city")
    if city is not None and city not in cities:
        key = str(city).lower()
        city = next((c for c in cities if c.lower() == key), None) or ALIASES.get(key)
    check_in = date.fromisoformat(d["check_in"])
    if check_in < today:
        raise ValueError("check_in in the past")
    nights = max(1, min(int(d.get("nights") or 2), settings.max_nights))
    guests = max(1, min(int(d.get("guests") or 2), 10))

    def pos_int(v):
        return int(v) if v not in (None, "") and int(v) > 0 else None

    max_per_night, max_total = pos_int(d.get("max_per_night")), pos_int(d.get("max_total"))
    if max_total and not max_per_night:
        max_per_night = max_total // nights
    stars = pos_int(d.get("min_stars"))
    return Intent(
        city=city, check_in=check_in, check_out=check_in + timedelta(days=nights), nights=nights,
        guests=guests, max_per_night=max_per_night, max_total=max_total,
        min_stars=stars if stars and stars <= 5 else None,
        amenities=sorted(set(d.get("amenities") or []) & AMENITIES),
        tags=sorted(set(d.get("tags") or []) & TAGS),
    )


def parse_llm(text: str, today: date, cities: list[str]) -> Intent | None:
    if not settings.anthropic_api_key:
        return None
    try:
        return intent_from_llm_text(_call_llm(text, today, cities), today, cities)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, ValidationError):
        return None  # any problem: caller falls back to the rules parser


# ---------- ranking ----------

def plan(db: Session, text: str, today: date | None = None) -> PlanOut:
    today = today or date.today()
    cities = sorted(set(db.scalars(select(Hotel.city)).all()) | set(catalog_names()))
    intent = parse_llm(text, today, cities)
    source = "llm"
    if intent is None:
        intent = parse_rules(text, today, cities)
        source = "rules"
    if intent.city:
        # A catalog city nobody has searched yet gets its hotels now.
        intent.city = ensure_city(db, intent.city) or intent.city

    def run(with_budget: bool):
        f = Filters(
            check_in=intent.check_in, check_out=intent.check_out, guests=intent.guests,
            city=intent.city, min_stars=intent.min_stars,
            max_price=intent.max_per_night if with_budget else None, sort="recommended",
        )
        return search_hotels(db, f, settings.max_nights)

    hits, relaxed = run(True), False
    if not hits and intent.max_per_night:
        hits, relaxed = run(False), True

    results = []
    for h in hits:
        score = h.rating * 10 + h.stars
        reasons = []
        for tag in intent.tags:
            if tag in h.tags:
                score += 12
                reasons.append(f"Matches “{tag}”")
        for a in intent.amenities:
            if a in h.amenities:
                score += 15
                reasons.append(f"Has {a}")
            else:
                reasons.append(f"No {a} listed")
        if intent.max_per_night and h.from_price <= intent.max_per_night:
            score += 5 * (1 - h.from_price / intent.max_per_night)
            reasons.append(f"₹{h.from_price:,}/night is within your budget")
        reasons.append(f"Rated {h.rating} ({h.stars}★)")
        results.append(PlanResult(hotel=h, score=round(score, 1), reasons=reasons[:4]))
    results.sort(key=lambda r: -r.score)
    results = results[:6]

    if not results:
        msg = "No hotels have rooms free for those dates. Try different dates or fewer filters."
    elif relaxed:
        msg = "Nothing fit that budget, so here are the closest options at higher prices."
    else:
        msg = f"Found {len(results)} good match{'es' if len(results) != 1 else ''}."
    return PlanOut(source=source, intent=intent, relaxed=relaxed, message=msg, results=results)
