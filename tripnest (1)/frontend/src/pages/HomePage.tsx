import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import PlanBox from "../components/PlanBox";
import StayForm from "../components/StayForm";
import { ErrorBox, Spinner } from "../components/Ui";
import { addDays, formatINR, today } from "../format";
import { useAsync, useDocumentTitle } from "../hooks";

export default function HomePage() {
  useDocumentTitle("TripNest: hotels, planned for you");
  const navigate = useNavigate();
  const cities = useAsync(() => api.cities(8), "cities");
  const checkIn = addDays(today(), 1);
  const stay = { check_in: checkIn, check_out: addDays(checkIn, 2), guests: 2 };

  return (
    <>
      <section className="hero">
        <h1>Tell us the trip. We’ll find the stay.</h1>
        <p>Describe it in one sentence, or search the usual way. Every price and room shown is live availability.</p>
        <PlanBox />
      </section>

      <section className="panel" aria-labelledby="search-h">
        <h2 id="search-h">Or search hotels</h2>
        <StayForm
          initial={stay}
          withCity
          submitLabel="Search hotels"
          onSubmit={({ city, ...s }) =>
            navigate(`/search?${new URLSearchParams({ ...(city ? { city } : {}), ...s, guests: String(s.guests) })}`)
          }
        />
      </section>

      <section aria-labelledby="pop-h">
        <h2 id="pop-h">Popular destinations</h2>
        <p className="muted small">Or type any city in India in the search box above.</p>
        {cities.loading && <Spinner />}
        {cities.error && <ErrorBox message={cities.error} onRetry={cities.reload} />}
        <div className="grid grid-cities">
          {cities.data?.map((c) => (
            <Link
              key={c.city}
              className="city-tile"
              style={{ ["--hue" as string]: c.hue }}
              to={`/search?${new URLSearchParams({ city: c.city, ...stay, guests: String(stay.guests) })}`}
            >
              <strong>{c.city}</strong>
              <span>{c.state}</span>
              <span className="city-from">from {formatINR(c.from_price)}</span>
            </Link>
          ))}
        </div>
      </section>
    </>
  );
}
