# TripNest

A full-stack hotel booking platform. Search hotels in any of about 100 Indian cities, describe a trip in one sentence and let the **AI planner** turn it into filters, then book a room. Booking is built so that **two people can never get the last room**.

![Desktop](assets/desktop-home.png)

Works on phones and desktops (checked at 320, 390, 414, 768, 1024 and 1280 px wide).

![Mobile](assets/mobile.png)

## What it does

- **Any city, created on demand**: type a city with suggestions as you type (typos and old names like "Bangalore" work). The first search for a city creates its hotels and a year of room inventory in under 0.1 s.
- **Search and filter**: by city, dates, guests, stars, price per night, amenities. Sort by price or rating. Weekend nights cost 20% more.
- **Live availability**: every room type has a number of units; a stay shows "Only 2 left" or "Sold out" from real inventory.
- **Booking**: pick a room, enter name and email, get a reference like `TN-K7M2QX`. Look it up later with reference + email, or cancel (the room goes back on sale).
- **AI trip planner**: type *"3 nights in Goa under ₹20,000 for 2 with a pool, beach"*. The planner shows what it understood (city, dates, budget, guests, amenities) and ranks real hotels with reasons.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, React Router, plain CSS (mobile-first) |
| Backend | Python, FastAPI, Pydantic v2, SQLAlchemy 2.0 |
| Database | SQLite by default (set `DATABASE_URL` for PostgreSQL) |
| AI | Anthropic Messages API (optional) with a built-in rules parser as fallback |
| Tests | pytest (66), Vitest (9), a Playwright browser run at several screen sizes |
| DevOps | Multi-stage Dockerfile, docker-compose, GitHub Actions CI |

## Run it

**Easiest (one server, port 7000):**

```bash
# 1. Build the frontend once
cd frontend
npm install
npm run build
cd ..

# 2. Start the backend (it serves the built frontend too)
cd backend
python3 -m venv ../.venv
source ../.venv/bin/activate
pip install -r requirements-dev.txt
python -m uvicorn app.main:app --port 7000
```

Open http://localhost:7000. The first start creates the database, adds 40 demo hotels in 8 cities and a year of room inventory (takes a few seconds). Every other city is created when someone first searches for it.

**Development with hot reload (two terminals):**

```bash
# terminal 1
cd backend && source ../.venv/bin/activate && python -m uvicorn app.main:app --port 7000 --reload
# terminal 2
cd frontend && npm run dev      # http://localhost:5173, /api is proxied to port 7000
```

**Docker:** `docker compose up --build` then open http://localhost:8000.

**Try it on your phone:** run the server with `--host 0.0.0.0`, then open `http://<your-computer-ip>:7000` on a phone on the same Wi-Fi.

**Tests:**

```bash
cd backend && pytest -q             # 66 tests
cd frontend && npm test             # 9 tests
cd frontend && npm run typecheck
```

### Optional: real AI reading of sentences

Without a key the planner uses its rules parser (no setup, no cost). To let a language model read the sentence instead:

```bash
export ANTHROPIC_API_KEY=your-key
```

If the key is missing, the call fails, or the reply isn't valid, the planner silently falls back to the rules. The page shows whether a request was "Read by AI" or "Read by smart rules".

## How the important parts work

### 1. No double booking

Each room type has `units` physical rooms. For every room type and night there is one row in `room_nights` with a `booked` counter. To book a stay we run, for each night, a single statement:

```sql
UPDATE room_nights SET booked = booked + 1
WHERE room_id = :r AND night = :n AND booked < (SELECT units FROM rooms WHERE id = :r)
```

The check and the increment happen together inside the database, so two requests racing for the last room cannot both win: the second `UPDATE` matches zero rows. If any night fails, the whole transaction rolls back, so a stay is booked completely or not at all. The common bug is "read free rooms, then insert a booking", where both requests read the same count before either writes.

Proof: a test fires 20 threads at a room with 3 units (exactly 3 succeed), and a live run sent 30 simultaneous HTTP requests for 2 remaining rooms (2 got `201`, 28 got `409`).

### 2. Safe retries (idempotency)

The frontend sends an `Idempotency-Key` header with each booking attempt. If the network drops and the user taps again, the server returns the original booking instead of making a second one. A unique database constraint covers two identical requests arriving at the same moment.

### 3. Any city, created on demand

`services/cities.py` holds a catalog of about 100 real city names (state, style tags, price level, alternative names). It holds no hotels. When a search names a catalog city that has none, `ensure_city` creates 5 invented hotels (3 room types each) and 366 nights of inventory in one transaction. The same names produce the same hotels every time (the random seed comes from the city name).

Two simultaneous first searches must not create the city twice. The `cities` table has a UNIQUE name, and the city row is inserted first in the same transaction: one request wins, the other waits, gets a unique-constraint error, rolls back and reads the winner's hotels. A test runs 8 threads at once and ends with exactly 5 hotels.

Because only catalog names can be created, the database can never grow past (catalog size x 5 hotels) however many strange names people type; an unknown name returns nothing and the page suggests close matches.

### 4. The AI only reads, it never decides

The language model turns a sentence into a small JSON object (city, dates, budget...). It never picks hotels, prices or availability, so it cannot invent a hotel or show a sold-out room. Its output is validated: unknown cities become `null`, unsupported amenities are dropped, past dates are rejected. Hotels and prices always come from the database, and ranking is a transparent score (rating + matched wishes + budget fit) with reasons shown on each card. If nothing fits the budget, the planner relaxes it and says so.

The endpoint is rate limited (20 requests per minute per IP) because an LLM endpoint can cost money.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/cities` | Cities that have hotels so far (oldest first), with the lowest price; `limit` optional |
| GET | `/api/cities/suggest?q=` | Type-ahead over about 100 cities, tolerant of typos and old names |
| GET | `/api/hotels` | A catalog city with no hotels yet is created first. `city, check_in, check_out, guests, min_stars, max_price, amenities, sort` |
| GET | `/api/hotels/{id}` | Rooms with live availability for the dates |
| POST | `/api/bookings` | Header `Idempotency-Key`; `201` created, `200` replay, `409` sold out |
| GET | `/api/bookings/{ref}?email=` | Wrong email and unknown reference give the same `404` |
| POST | `/api/bookings/{ref}/cancel` | Body `{ "email": ... }` |
| POST | `/api/ai/plan` | Body `{ "query": ... }` |

Interactive docs: http://localhost:7000/docs

## Project structure

```
backend/app/
  models.py            Hotel, Room, RoomNight (inventory), Booking
  services/booking.py  the atomic booking, cancel, idempotency
  services/search.py   availability and search
  services/cities.py   city catalog, type-ahead, on-demand creation
  services/planner.py  rules parser, LLM parser, validation, ranking
  services/seed.py     demo hotels and inventory
  routers/api.py       HTTP endpoints and the rate limiter
backend/tests/         pytest, including the concurrency tests (bookings and city creation)
frontend/src/
  pages/               Home, Search, Plan, Hotel, Booking, MyBookings
  components/          HotelCard, StayForm, PlanBox, shared UI
  api.ts               typed fetch client
  styles.css           mobile-first responsive styles
```

## Honest limitations

- **No user accounts.** Bookings are looked up with reference + email. A real product would add login (JWT or sessions).
- **No payments.** Prices are shown and totals are calculated, but nothing is charged.
- **Demo data.** Every hotel is invented and occupancy is random; only the city names are real. A search for a style only ("a beach holiday") looks at cities that already have hotels, because it names no city to create.
- **Docker and PostgreSQL are untested.** The Dockerfile was written but not built here, and everything was tested on SQLite. The booking SQL is standard and should work on PostgreSQL, but run it before claiming it.
- **The live LLM call is untested.** The request code is written to the Anthropic Messages API format and its output validation is fully tested with mocked replies, but it was not run against the real API (no key here).
- **Single-process rate limiter.** It is in memory. With several workers it would move to Redis.
- **Schema is created with `create_all`**, not migrations (Alembic would be the next step).
- **Inventory is pre-generated** for the next 365 days and topped up on every start.
