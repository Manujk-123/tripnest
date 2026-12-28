import threading
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db, make_engine
from app.main import app
from app.models import Hotel, Room
from app.routers import api
from app.services.seed import ensure_inventory


def next_weekday(weekday: int, min_days_ahead: int = 7) -> date:
    d = date.today() + timedelta(days=min_days_ahead)
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d


# A Monday a week or more away: Mon + Tue nights, so no weekend surcharge.
MON = next_weekday(0)
TUE_OUT = MON + timedelta(days=2)
FRI = next_weekday(4)


@pytest.fixture()
def session_factory(tmp_path):
    """A real file-based SQLite DB per test, so threads get separate connections."""
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        a = Hotel(name="Alpha Inn", city="Testville", state="TS", stars=3, rating=4.0,
                  description="a", amenities="wifi,pool", tags="beach,budget", hue=200)
        a.rooms = [Room(name="Standard", base_price=2000, max_guests=2, units=1),
                   Room(name="Deluxe", base_price=3000, max_guests=3, units=3)]
        b = Hotel(name="Beta Palace", city="Testville", state="TS", stars=5, rating=4.8,
                  description="b", amenities="wifi,spa", tags="luxury,heritage", hue=20)
        b.rooms = [Room(name="Standard", base_price=9000, max_guests=2, units=2)]
        c = Hotel(name="Gamma Lodge", city="Otherton", state="OT", stars=2, rating=3.6,
                  description="c", amenities="wifi", tags="budget,hills", hue=120)
        c.rooms = [Room(name="Standard", base_price=1500, max_guests=2, units=5)]
        db.add_all([a, b, c])
        db.commit()
        ensure_inventory(db, 90)
    yield factory
    engine.dispose()


@pytest.fixture()
def db(session_factory):
    with session_factory() as s:
        yield s


@pytest.fixture()
def client(session_factory):
    def _get_db():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_db] = _get_db
    api._hits.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()


def room_id(db, hotel_name: str, room_name: str) -> int:
    from sqlalchemy import select
    return db.scalar(select(Room.id).join(Hotel).where(Hotel.name == hotel_name, Room.name == room_name))


def run_threads(n: int, fn):
    """Run fn(i) in n threads released at the same moment. Returns results in order."""
    barrier = threading.Barrier(n)
    results: list = [None] * n

    def worker(i):
        barrier.wait()
        try:
            results[i] = fn(i)
        except Exception as e:  # noqa: BLE001 - tests inspect the exception
            results[i] = e

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return results
