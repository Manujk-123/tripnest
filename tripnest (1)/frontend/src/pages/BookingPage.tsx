import { useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { ErrorBox, Spinner } from "../components/Ui";
import { formatDate, formatINR, plural } from "../format";
import { useAsync, useDocumentTitle } from "../hooks";
import type { Booking } from "../types";

function EmailPrompt({ reference }: { reference: string }) {
  const [email, setEmail] = useState("");
  const navigate = useNavigate();
  return (
    <form
      className="panel narrow"
      onSubmit={(e) => {
        e.preventDefault();
        navigate(`/booking/${reference}?${new URLSearchParams({ email })}`, { replace: true });
      }}
    >
      <h1>Booking {reference}</h1>
      <label className="field">
        <span>Email used for the booking</span>
        <input required type="email" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <button className="btn btn-primary btn-block" type="submit">
        Find booking
      </button>
    </form>
  );
}

export default function BookingPage() {
  const { reference = "" } = useParams();
  const [params] = useSearchParams();
  const email = params.get("email") ?? "";
  const location = useLocation();
  const justBooked = Boolean((location.state as { justBooked?: boolean } | null)?.justBooked);

  const [updated, setUpdated] = useState<Booking | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [cancelError, setCancelError] = useState<string | null>(null);

  const found = useAsync(() => (email ? api.booking(reference, email) : Promise.reject(new Error("no-email"))), `${reference}|${email}`);
  useDocumentTitle(`Booking ${reference} | TripNest`);

  if (!email) return <EmailPrompt reference={reference} />;
  if (found.loading) return <Spinner />;
  if (found.error) {
    return (
      <div className="panel narrow">
        <ErrorBox message={found.error} />
        <p>
          <Link to="/my-bookings">Try another reference</Link>
        </p>
      </div>
    );
  }
  const b = updated ?? found.data!;
  const cancelled = b.status === "CANCELLED";

  async function cancel() {
    setBusy(true);
    setCancelError(null);
    try {
      setUpdated(await api.cancel(b.reference, email));
      setConfirming(false);
    } catch (e) {
      setCancelError(e instanceof Error ? e.message : "Could not cancel.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      {justBooked && !cancelled && (
        <div className="alert alert-ok" role="status">
          <strong>You’re booked!</strong> Keep the reference below. You’ll need it with your email to manage this booking.
        </div>
      )}
      <article className="card ticket">
        <div className="ticket-head">
          <div>
            <p className="muted small">Booking reference</p>
            <p className="reference">{b.reference}</p>
          </div>
          <span className={`badge ${cancelled ? "badge-off" : "badge-ok"}`}>{cancelled ? "Cancelled" : "Confirmed"}</span>
        </div>
        <h1 className="ticket-title">
          <Link to={`/hotels/${b.hotel_id}`}>{b.hotel_name}</Link>
        </h1>
        <p className="muted">{b.city}</p>
        <dl className="summary">
          <dt>Room</dt>
          <dd>{b.room_name}</dd>
          <dt>Check-in</dt>
          <dd>{formatDate(b.check_in)}</dd>
          <dt>Check-out</dt>
          <dd>{formatDate(b.check_out)}</dd>
          <dt>Stay</dt>
          <dd>
            {plural(b.nights, "night")}, {plural(b.guests, "guest")}
          </dd>
          <dt>Guest</dt>
          <dd>
            {b.guest_name}
            <br />
            <span className="muted small">{b.guest_email}</span>
          </dd>
          <dt>Total</dt>
          <dd className="price">{formatINR(b.total_price)}</dd>
        </dl>

        {!cancelled && (
          <div className="ticket-actions">
            {!confirming ? (
              <button className="btn btn-ghost btn-danger" onClick={() => setConfirming(true)}>
                Cancel booking
              </button>
            ) : (
              <div className="confirm-box" role="group" aria-label="Confirm cancellation">
                <p>Cancel this booking? The room goes back on sale.</p>
                <div className="row">
                  <button className="btn btn-danger-solid" onClick={cancel} disabled={busy}>
                    {busy ? "Cancelling…" : "Yes, cancel"}
                  </button>
                  <button className="btn btn-ghost" onClick={() => setConfirming(false)} disabled={busy}>
                    Keep it
                  </button>
                </div>
              </div>
            )}
            {cancelError && <ErrorBox message={cancelError} />}
          </div>
        )}
      </article>
      <p>
        <Link to="/">Plan another trip</Link>
      </p>
    </div>
  );
}
