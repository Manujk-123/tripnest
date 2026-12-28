from datetime import date, datetime

from pydantic import BaseModel, Field

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RoomOut(BaseModel):
    id: int
    name: str
    max_guests: int
    base_price: int
    avg_price_per_night: int
    total_price: int
    rooms_left: int
    available: bool


class HotelSummary(BaseModel):
    id: int
    name: str
    city: str
    state: str
    stars: int
    rating: float
    description: str
    amenities: list[str]
    tags: list[str]
    hue: int
    from_price: int  # average per night of the cheapest available room
    total_price: int
    cheapest_room: str
    rooms_left: int  # units left of the cheapest available room


class HotelDetail(BaseModel):
    id: int
    name: str
    city: str
    state: str
    stars: int
    rating: float
    description: str
    amenities: list[str]
    tags: list[str]
    hue: int
    check_in: date
    check_out: date
    nights: int
    rooms: list[RoomOut]


class CityOut(BaseModel):
    city: str
    state: str
    hotels: int
    from_price: int
    hue: int


class CitySuggestion(BaseModel):
    city: str
    state: str


class BookingIn(BaseModel):
    room_id: int
    check_in: date
    check_out: date
    guests: int = Field(ge=1, le=10)
    guest_name: str = Field(min_length=2, max_length=80)
    guest_email: str = Field(pattern=EMAIL_PATTERN, max_length=120)


class BookingOut(BaseModel):
    reference: str
    status: str
    hotel_id: int
    hotel_name: str
    city: str
    room_name: str
    guest_name: str
    guest_email: str
    guests: int
    check_in: date
    check_out: date
    nights: int
    total_price: int
    created_at: datetime


class CancelIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=120)


class PlanIn(BaseModel):
    query: str = Field(min_length=3, max_length=300)


class Intent(BaseModel):
    """What the planner understood from the sentence."""

    city: str | None = None
    check_in: date
    check_out: date
    nights: int
    guests: int = 2
    max_per_night: int | None = None
    max_total: int | None = None
    min_stars: int | None = None
    amenities: list[str] = []
    tags: list[str] = []


class PlanResult(BaseModel):
    hotel: HotelSummary
    score: float
    reasons: list[str]


class PlanOut(BaseModel):
    source: str  # "llm" or "rules"
    intent: Intent
    relaxed: bool  # True when nothing fit the budget so we dropped it
    message: str
    results: list[PlanResult]
