import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api";
import StayForm from "../components/StayForm";
import { Cover, ErrorBox, Spinner, Stars } from "../components/Ui";
import { addDays, formatDate, formatINR, place, plural, titleCase, today } from "../format";
import { useAsync, useDocumentTitle } from "../hooks";
import type { Room, Stay } from "../types";
import { newKey, saveRecent } from "../util";

export default function HotelPage() {
  const { id = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();

  const checkIn = params.get("check_in") || addDays(today(), 1);
  const checkOut = params.get("check_out") || addDays(checkIn, 1);
  const guests = Number(params.get("guests") || 2);
  const stay: Stay = { check_in: checkIn, check_out: checkOut, guests };

  const hotel = useAsync(() => api.hotel(id, stay), `${id}|${checkIn}|${checkOut}|${guests}`);
  useDocumentTitle(hotel.data ? `${hotel.data.name} | TripNest` : "Hotel | TripNest");

  const [roomId, setRoomId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [partySize, setPartySize] = useState(guests);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [key, setKey] = useState(newKey);
  const formRef = useRef<HTMLElement>(null);

  const room: Room | undefined = hotel.data?.rooms.find((r) => r.id === roomId);

  // If a refresh shows the chosen room is gone (or dates changed), drop the selection.
  useEffect(() => {
    if (roomId !== null && hotel.data && !hotel.data.rooms.find((r) => r.id === roomId && r.available)) {
      setRoomId(null);
    }
  }, [hotel.data, roomId]);

  function choose(r: Room) {
    setRoomId(r.id);
    setPartySize(Math.min(guests, r.max_guests));
    setError(null);
    setKey(newKey()); // a new room is a new booking attempt
    setTimeout(() => formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!room || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const b = await api.book(
        {
          room_id: room.id,
          check_in: checkIn,
          check_out: checkOut,
          guests: partySize,
          guest_name: name.trim(),
          guest_email: email.trim(),
        },
        key,
      );
      saveRecent({ reference: b.reference, email: b.guest_email, hotel_name: b.hotel_name, check_in: b.check_in });
      navigate(`/booking/${b.reference}?${new URLSearchParams({ email: b.guest_email })}`, {
        state: { justBooked: true },
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Booking failed.");
      if (err instanceof ApiError && err.status === 409) hotel.reload(); // someone else got it: refresh counts
    } finally {
      setSubmitting(false);
    }
  }

  if (hotel.loading && !hotel.data) return <Spinner />;
  if (hotel.error && !hotel.data) return <ErrorBox message={hotel.error} onRetry={hotel.reload} />;
  const h = hotel.data!;

  return (
    <>
      <Cover hue={h.hue} name={h.name} city={h.city} tall />
      <div className="page-head">
        <h1>{h.name}</h1>
        <p className="muted">
          {place(h.city, h.state)} · <Stars n={h.stars} /> · <span className="rating">{h.rating.toFixed(1)}</span>
        </p>
        <p>{h.description}</p>
        <ul className="chips" aria-label="Amenities and style">
          {[...h.amenities, ...h.tags].map((c) => (
            <li key={c}>{titleCase(c)}</li>
          ))}
        </ul>
      </div>

      <section className="panel" aria-labelledby="dates-h">
        <h2 id="dates-h">Your stay</h2>
        <StayForm
          key={`${checkIn}|${checkOut}|${guests}`}
          initial={stay}
          submitLabel="Update"
          onSubmit={(s) => setParams({ check_in: s.check_in, check_out: s.check_out, guests: String(s.guests) }, { replace: true })}
        />
      </section>

      <div className="hotel-layout">
        <section aria-labelledby="rooms-h" aria-live="polite">
          <h2 id="rooms-h">
            Rooms for {plural(h.nights, "night")} <span className="muted small">({formatDate(h.check_in)} → {formatDate(h.check_out)})</span>
          </h2>
          <div className="stack">
            {h.rooms.map((r) => {
              const tooSmall = r.rooms_left > 0 && r.max_guests < guests;
              return (
                <article key={r.id} className={`card room${r.id === roomId ? " selected" : ""}${r.available ? "" : " unavailable"}`}>
                  <div>
                    <h3>{r.name}</h3>
                    <p className="muted small">Sleeps {r.max_guests}</p>
                    {r.available && r.rooms_left <= 3 && <span className="badge badge-warn">Only {r.rooms_left} left</span>}
                    {!r.available && <span className="badge badge-off">{tooSmall ? `Sleeps ${r.max_guests}, you need ${guests}` : "Sold out"}</span>}
                  </div>
                  <div className="room-right">
                    <div className="price">
                      {formatINR(r.avg_price_per_night)}
                      <span className="muted small"> / night</span>
                    </div>
                    <div className="muted small">{formatINR(r.total_price)} total</div>
                    <button
                      className={`btn btn-small ${r.id === roomId ? "btn-ghost" : "btn-primary"}`}
                      disabled={!r.available}
                      onClick={() => choose(r)}
                      aria-pressed={r.id === roomId}
                    >
                      {r.id === roomId ? "Selected" : "Select"}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        </section>

        <aside className="book-panel" ref={formRef} aria-labelledby="book-h">
          <div className="card">
            <h2 id="book-h">Book your stay</h2>
            {!room ? (
              <p className="muted">Choose a room to continue.</p>
            ) : (
              <form onSubmit={submit} noValidate={false}>
                <dl className="summary">
                  <dt>Room</dt>
                  <dd>{room.name}</dd>
                  <dt>Dates</dt>
                  <dd>
                    {formatDate(h.check_in)} → {formatDate(h.check_out)}
                  </dd>
                  <dt>Total</dt>
                  <dd className="price">{formatINR(room.total_price)}</dd>
                </dl>
                <label className="field">
                  <span>Full name</span>
                  <input required minLength={2} maxLength={80} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
                </label>
                <label className="field">
                  <span>Email</span>
                  <input required type="email" inputMode="email" autoComplete="email" maxLength={120} value={email} onChange={(e) => setEmail(e.target.value)} />
                </label>
                <label className="field">
                  <span>Guests</span>
                  <select value={partySize} onChange={(e) => setPartySize(Number(e.target.value))}>
                    {Array.from({ length: room.max_guests }, (_, i) => i + 1).map((n) => (
                      <option key={n} value={n}>
                        {plural(n, "guest")}
                      </option>
                    ))}
                  </select>
                </label>
                {error && (
                  <div className="alert alert-error" role="alert">
                    {error}
                  </div>
                )}
                <button className="btn btn-accent btn-block" type="submit" disabled={submitting}>
                  {submitting ? "Booking…" : `Confirm booking · ${formatINR(room.total_price)}`}
                </button>
                <p className="muted small">No payment is taken in this demo. Keep your reference and email to manage the booking.</p>
              </form>
            )}
          </div>
        </aside>
      </div>
    </>
  );
}
