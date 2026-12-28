import threading
from collections import Counter

from sqlalchemy import func, select

from app.models import City, Hotel, Room, RoomNight
from app.services import cities as svc
from app.services.planner import TAGS, parse_rules
from datetime import date

from .conftest import MON, TUE_OUT, run_threads


# ---- the catalog itself ----
def test_catalog_is_clean():
    names = svc.catalog_names()
    assert len(names) >= 95 and len(names) == len(set(names))
    for c in svc.CATALOG:
        assert c.state and c.tags and set(c.tags) <= TAGS, c
        assert 0.7 <= c.price_level <= 1.4, c
    keys = [c.name.lower() for c in svc.CATALOG] + list(svc.ALIASES)
    assert len(keys) == len(set(keys)), "a name or alias is used twice"
    assert all(real in names for real in svc.ALIASES.values())


def test_resolve_names_and_aliases(db):
    assert svc.resolve_city(db, "  BANGALORE ") == "Bengaluru"
    assert svc.resolve_city(db, "vizag") == "Visakhapatnam"
    assert svc.resolve_city(db, "mount  abu") == "Mount Abu"
    assert svc.resolve_city(db, "Testville") == "Testville"   # exists only in the database
    assert svc.resolve_city(db, "Atlantis") is None


# ---- type-ahead ----
def test_suggest_ranks_prefix_before_contains(db):
    names = [s.city for s in svc.suggest(db, "ja")]
    assert names[:3] == ["Jaipur", "Jaisalmer", "Jammu"] and "Kasol" not in names
    assert svc.suggest(db, "bangal")[0].city == "Bengaluru"      # found through its other name
    assert svc.suggest(db, "ABU")[0].city == "Mount Abu"          # word inside a name
    assert svc.suggest(db, "ud")[0].city == "Udaipur"              # official names beat alternative names (Ooty = udhagamandalam)
    assert svc.suggest(db, "zzzz") == [] and svc.suggest(db, "") == []
    assert len(svc.suggest(db, "a")) == 8                          # capped


def test_suggest_tolerates_typos(db):
    assert svc.suggest(db, "jaipr")[0].city == "Jaipur"
    assert svc.suggest(db, "udaypur")[0].city == "Udaipur"
    assert svc.suggest(db, "banglore")[0].city == "Bengaluru"
    assert svc.suggest(db, "zzzzzz") == []                         # nothing close: no guesses
    assert svc.suggest(db, "xq") == []                             # too short to guess


def test_suggest_includes_database_only_cities(db):
    assert svc.suggest(db, "testv")[0].city == "Testville"


# ---- creating a city on demand ----
def count(db, city):
    return db.scalar(select(func.count(Hotel.id)).where(Hotel.city == city))


def test_ensure_city_creates_hotels_rooms_and_inventory(db):
    assert count(db, "Agra") == 0
    assert svc.ensure_city(db, "agra") == "Agra"
    assert count(db, "Agra") == 5
    rooms = db.scalars(select(Room).join(Hotel).where(Hotel.city == "Agra")).all()
    assert len(rooms) == 15
    nights = db.scalar(select(func.count(RoomNight.night)).where(RoomNight.room_id.in_([r.id for r in rooms])))
    assert nights >= 15 * 365
    assert db.scalar(select(func.count(City.id)).where(City.name == "Agra")) == 1
    for h in db.scalars(select(Hotel).where(Hotel.city == "Agra")):
        assert h.state == "Uttar Pradesh" and 2 <= h.stars <= 5 and 3.5 <= h.rating <= 4.9
        assert all(r.base_price > 0 and r.units >= 1 for r in h.rooms)
        assert "heritage" in h.tag_list


def test_ensure_city_is_idempotent_and_ignores_unknown_names(db):
    svc.ensure_city(db, "Agra")
    svc.ensure_city(db, "AGRA")
    svc.ensure_city(db, "Atlantis")
    assert count(db, "Agra") == 5 and count(db, "Atlantis") == 0
    assert svc.ensure_city(db, "Atlantis") is None
    assert db.scalar(select(func.count(City.id))) == 1


def test_alias_creates_the_official_city(db):
    assert svc.ensure_city(db, "Trivandrum") == "Thiruvananthapuram"
    assert count(db, "Thiruvananthapuram") == 5 and count(db, "Trivandrum") == 0


def test_names_are_unique_and_the_same_every_time(session_factory, tmp_path):
    from app.db import Base, make_engine
    from sqlalchemy.orm import sessionmaker

    def make(path):
        engine = make_engine(f"sqlite:///{path}")
        Base.metadata.create_all(engine)
        s = sessionmaker(bind=engine, expire_on_commit=False)()
        svc.ensure_city(s, "Manali")
        return sorted((h.name, h.stars, h.rooms[0].base_price) for h in s.scalars(select(Hotel)))

    a, b = make(tmp_path / "a.db"), make(tmp_path / "b.db")
    assert a == b                                                # deterministic
    assert len({n for n, _, _ in a}) == 5                        # distinct names


def test_original_cities_keep_their_handwritten_hotels(db):
    svc.ensure_city(db, "Goa")
    assert "Sunset Shore Resort" in [h.name for h in db.scalars(select(Hotel).where(Hotel.city == "Goa"))]


def test_two_simultaneous_first_searches_create_the_city_once(session_factory):
    def go(i):
        with session_factory() as s:
            return svc.ensure_city(s, "Varanasi")

    results = run_threads(8, go)
    assert set(results) == {"Varanasi"}, results
    with session_factory() as s:
        assert count(s, "Varanasi") == 5
        assert s.scalar(select(func.count(City.id)).where(City.name == "Varanasi")) == 1


# ---- through the API ----
def test_api_creates_city_on_first_search_and_lists_it(client):
    q = {"check_in": MON.isoformat(), "check_out": TUE_OUT.isoformat()}
    r = client.get("/api/hotels", params={**q, "city": "agra"})
    assert r.status_code == 200 and len(r.json()) == 5
    assert {h["city"] for h in r.json()} == {"Agra"}
    names = [c["city"] for c in client.get("/api/cities").json()]
    assert names == ["Testville", "Otherton", "Agra"]           # existing cities first, new one appended
    assert [c["city"] for c in client.get("/api/cities", params={"limit": 2}).json()] == ["Testville", "Otherton"]


def test_api_unknown_city_is_empty_and_creates_nothing(client):
    q = {"check_in": MON.isoformat(), "check_out": TUE_OUT.isoformat()}
    assert client.get("/api/hotels", params={**q, "city": "Atlantis"}).json() == []
    assert [c["city"] for c in client.get("/api/cities").json()] == ["Testville", "Otherton"]


def test_api_suggest(client):
    r = client.get("/api/cities/suggest", params={"q": "uda"}).json()
    assert r[0] == {"city": "Udaipur", "state": "Rajasthan"}
    assert client.get("/api/cities/suggest", params={"q": "x" * 41}).status_code == 422


def test_can_book_in_a_city_created_on_demand(client):
    q = {"check_in": MON.isoformat(), "check_out": TUE_OUT.isoformat(), "guests": 2}
    hotel = client.get("/api/hotels", params={**q, "city": "Hampi"}).json()[0]
    detail = client.get(f"/api/hotels/{hotel['id']}", params=q).json()
    room = next(r for r in detail["rooms"] if r["available"])
    b = client.post("/api/bookings", json={
        "room_id": room["id"], "check_in": q["check_in"], "check_out": q["check_out"], "guests": 2,
        "guest_name": "Test Guest", "guest_email": "t@example.com"})
    assert b.status_code == 201 and b.json()["city"] == "Hampi"


# ---- planner with the catalog ----
TODAY = date(2026, 12, 24)
ALL = svc.catalog_names()


def city_of(text):
    return parse_rules(text, TODAY, ALL).city


def test_planner_finds_catalog_cities_and_aliases():
    assert city_of("weekend in Agra for 2") == "Agra"
    assert city_of("3 nights in bangalore") == "Bengaluru"
    assert city_of("trip to vizag") == "Visakhapatnam"
    assert city_of("somewhere cheap") is None


def test_planner_prefers_the_destination_when_two_cities_appear():
    assert city_of("from Delhi to Agra for 2 nights") == "Agra"
    assert city_of("2 nights in Goa, flying from Mumbai") == "Goa"


def test_plan_creates_the_city_it_found(client):
    out = client.post("/api/ai/plan", json={"query": "weekend in Hampi for 2"}).json()
    assert out["intent"]["city"] == "Hampi" and out["results"]
    assert {r["hotel"]["city"] for r in out["results"]} == {"Hampi"}
