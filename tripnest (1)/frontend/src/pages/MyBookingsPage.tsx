import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { formatDate } from "../format";
import { useDocumentTitle } from "../hooks";
import { loadRecent } from "../util";

export default function MyBookingsPage() {
  useDocumentTitle("My bookings | TripNest");
  const navigate = useNavigate();
  const [reference, setReference] = useState("");
  const [email, setEmail] = useState("");
  const recent = loadRecent();

  return (
    <div className="narrow">
      <h1>My bookings</h1>
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          navigate(`/booking/${reference.trim().toUpperCase()}?${new URLSearchParams({ email: email.trim() })}`);
        }}
      >
        <label className="field">
          <span>Booking reference</span>
          <input required placeholder="TN-ABC234" autoCapitalize="characters" value={reference} onChange={(e) => setReference(e.target.value)} />
        </label>
        <label className="field">
          <span>Email used for the booking</span>
          <input required type="email" inputMode="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <button className="btn btn-primary btn-block" type="submit">
          Find booking
        </button>
      </form>

      {recent.length > 0 && (
        <section aria-labelledby="recent-h">
          <h2 id="recent-h">Booked on this device</h2>
          <ul className="recent">
            {recent.map((r) => (
              <li key={r.reference}>
                <Link to={`/booking/${r.reference}?${new URLSearchParams({ email: r.email })}`}>
                  <strong>{r.hotel_name}</strong>
                  <span className="muted small">
                    {r.reference} · {formatDate(r.check_in)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
