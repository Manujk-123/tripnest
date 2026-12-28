import { Link } from "react-router-dom";
import { formatINR, place, plural, titleCase } from "../format";
import type { HotelSummary, Stay } from "../types";
import { Cover, Stars } from "./Ui";

export function stayQuery(stay: Stay): string {
  return new URLSearchParams({
    check_in: stay.check_in,
    check_out: stay.check_out,
    guests: String(stay.guests),
  }).toString();
}

interface Props {
  hotel: HotelSummary;
  stay: Stay;
  nights: number;
  reasons?: string[];
}

export default function HotelCard({ hotel, stay, nights, reasons }: Props) {
  return (
    <article className="card hotel-card">
      <Link to={`/hotels/${hotel.id}?${stayQuery(stay)}`} className="hotel-card-media" tabIndex={-1} aria-hidden="true">
        <Cover hue={hotel.hue} name={hotel.name} city={hotel.city} />
      </Link>
      <div className="hotel-card-body">
        <div className="hotel-card-head">
          <div>
            <h3>
              <Link to={`/hotels/${hotel.id}?${stayQuery(stay)}`}>{hotel.name}</Link>
            </h3>
            <p className="muted small">
              {place(hotel.city, hotel.state)} · <Stars n={hotel.stars} />
            </p>
          </div>
          <span className="rating" title="Guest rating">
            {hotel.rating.toFixed(1)}
          </span>
        </div>

        <ul className="chips" aria-label="Highlights">
          {hotel.amenities.slice(0, 4).map((a) => (
            <li key={a}>{titleCase(a)}</li>
          ))}
        </ul>

        {reasons && reasons.length > 0 && (
          <ul className="reasons" aria-label="Why this matches">
            {reasons.map((r) => (
              <li key={r} className={r.startsWith("No ") ? "reason-miss" : ""}>
                {r}
              </li>
            ))}
          </ul>
        )}

        <div className="hotel-card-foot">
          <div>
            <div className="price">
              {formatINR(hotel.from_price)}
              <span className="muted small"> / night</span>
            </div>
            <div className="muted small">
              {formatINR(hotel.total_price)} for {plural(nights, "night")}
            </div>
          </div>
          <div className="foot-right">
            {hotel.rooms_left <= 3 && <span className="badge badge-warn">Only {hotel.rooms_left} left</span>}
            <Link className="btn btn-primary btn-small" to={`/hotels/${hotel.id}?${stayQuery(stay)}`}>
              View rooms
            </Link>
          </div>
        </div>
      </div>
    </article>
  );
}
