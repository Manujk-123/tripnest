from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import Base, SessionLocal, engine
from .routers import api
from .services.errors import BookingError
from .services.seed import ensure_inventory, seed_hotels


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        fresh = seed_hotels_if_empty(db)
        ensure_inventory(db, settings.inventory_days, demo_occupancy=fresh)
    yield


def seed_hotels_if_empty(db) -> bool:
    from sqlalchemy import func, select

    from .models import Hotel

    if db.scalar(select(func.count(Hotel.id))):
        return False
    seed_hotels(db)
    return True


app = FastAPI(title="TripNest", version="1.0.0", lifespan=lifespan)
app.include_router(api.router)


@app.exception_handler(BookingError)
async def booking_error_handler(_: Request, exc: BookingError):
    return JSONResponse(status_code=exc.status, content={"detail": exc.message})


# Serve the built React app (frontend/dist) when it exists.
_dist = Path(settings.frontend_dir)
if (_dist / "index.html").exists():
    if (_dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (_dist / path).resolve()
        if path and file.is_file() and _dist.resolve() in file.parents:
            return FileResponse(file)
        return FileResponse(_dist / "index.html")  # client-side routes
