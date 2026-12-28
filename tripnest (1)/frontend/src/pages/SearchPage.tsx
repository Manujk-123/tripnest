import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import HotelCard from "../components/HotelCard";
import { Empty, ErrorBox, Spinner } from "../components/Ui";
import { Link } from "react-router-dom";
import { addDays, formatDate, nightsBetween, plural, titleCase, today } from "../format";
import { useAsync, useDocumentTitle } from "../hooks";
import type { Stay } from "../types";

const AMENITIES = ["pool", "breakfast", "parking", "gym", "spa"];

export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const [filtersOpen, setFiltersOpen] = useState(false);

  const checkIn = params.get("check_in") || addDays(today(), 1);
  const checkOut = params.get("check_out") || addDays(checkIn, 1);
  const guests = Number(params.get("guests") || 2);
  const city = params.get("city") || "";
  const sort = params.get("sort") || "recommended";
  const minStars = params.get("min_stars") || "";
  const maxPrice = params.get("max_price") || "";
  const amenities = (params.get("amenities") || "").split(",").filter(Boolean);
  const stay: Stay = { check_in: checkIn, check_out: checkOut, guests };
  const nights = nightsBetween(checkIn, checkOut);


  const apiParams = new URLSearchParams({ check_in: checkIn, check_out: checkOut, guests: String(guests), sort });
  if (city) apiParams.set("city", city);
  if (minStars) apiParams.set("min_stars", minStars);
  if (maxPrice) apiParams.set("max_price", maxPrice);
  if (amenities.length) apiParams.set("amenities", amenities.join(","));
  const result = useAsync(() => api.hotels(apiParams), apiParams.toString());
  // The server fixes spelling and alternative names ("bangalore" becomes "Bengaluru").
  const shownCity = result.data?.[0]?.city ?? city;
  useDocumentTitle(`${shownCity || "All destinations"}: hotels | TripNest`);

  function update(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  }

  function toggleAmenity(a: string) {
    const set = new Set(amenities);
    if (set.has(a)) set.delete(a);
    else set.add(a);
    update("amenities", [...set].join(","));
  }

  const activeFilters = [minStars, maxPrice, ...amenities].filter(Boolean).length;

  return (
    <>
      <div className="page-head">
        <h1>{shownCity ? `Hotels in ${shownCity}` : "All hotels"}</h1>
        <p className="muted">
          {plural(nights, "night")} · {plural(guests, "guest")} · {formatDate(checkIn)} → {formatDate(checkOut)}
        </p>
      </div>

      <div className="search-layout">
        <aside className="filters" aria-label="Filters">
          <button
            className="btn btn-ghost filters-toggle"
            aria-expanded={filtersOpen}
            aria-controls="filter-panel"
            onClick={() => setFiltersOpen((o) => !o)}
          >
            Filters{activeFilters ? ` (${activeFilters})` : ""}
          </button>
          <div id="filter-panel" className={`filter-panel${filtersOpen ? " open" : ""}`}>
            <label className="field">
              <span>Sort by</span>
              <select value={sort} onChange={(e) => update("sort", e.target.value === "recommended" ? "" : e.target.value)}>
                <option value="recommended">Recommended</option>
                <option value="price_asc">Price: low to high</option>
                <option value="price_desc">Price: high to low</option>
                <option value="rating">Guest rating</option>
              </select>
            </label>
            <label className="field">
              <span>Minimum stars</span>
              <select value={minStars} onChange={(e) => update("min_stars", e.target.value)}>
                <option value="">Any</option>
                {[2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>
                    {n}★ and up
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Max price per night</span>
              <select value={maxPrice} onChange={(e) => update("max_price", e.target.value)}>
                <option value="">Any</option>
                {[3000, 5000, 8000, 12000].map((n) => (
                  <option key={n} value={n}>
                    Up to ₹{n.toLocaleString("en-IN")}
                  </option>
                ))}
              </select>
            </label>
            <fieldset className="field">
              <legend>Must have</legend>
              {AMENITIES.map((a) => (
                <label key={a} className="check">
                  <input type="checkbox" checked={amenities.includes(a)} onChange={() => toggleAmenity(a)} />
                  {titleCase(a)}
                </label>
              ))}
            </fieldset>
            {activeFilters > 0 && (
              <button
                className="btn btn-ghost btn-small"
                onClick={() => {
                  const next = new URLSearchParams(params);
                  ["min_stars", "max_price", "amenities"].forEach((k) => next.delete(k));
                  setParams(next, { replace: true });
                }}
              >
                Clear filters
              </button>
            )}
          </div>
        </aside>

        <section aria-live="polite">
          {result.loading && <Spinner label="Checking availability…" />}
          {result.error && <ErrorBox message={result.error} onRetry={result.reload} />}
          {result.data && result.data.length === 0 && (
            <NoResults city={city} search={params.toString()} />
          )}
          {result.data && result.data.length > 0 && (
            <>
              <p className="muted small count">{plural(result.data.length, "hotel")} available</p>
              <div className="stack">
                {result.data.map((h) => (
                  <HotelCard key={h.id} hotel={h} stay={stay} nights={nights} />
                ))}
              </div>
            </>
          )}
        </section>
      </div>
    </>
  );
}

/** Empty state. If the city name isn't one we know, offer close matches. */
function NoResults({ city, search }: { city: string; search: string }) {
  const similar = useAsync(() => (city ? api.suggestCities(city) : Promise.resolve([])), city);
  const known = similar.data?.some((c) => c.city.toLowerCase() === city.trim().toLowerCase());
  if (city && similar.data && !known) {
    return (
      <Empty title={`We don't have hotels in “${city}” yet`}>
        {similar.data.length > 0 ? "Did you mean:" : "Try another city, or search all destinations."}
        <span className="did-you-mean">
          {similar.data.slice(0, 5).map((c) => {
            const next = new URLSearchParams(search);
            next.set("city", c.city);
            return (
              <Link key={c.city} className="btn btn-ghost btn-small" to={`/search?${next}`}>
                {c.city}
              </Link>
            );
          })}
        </span>
      </Empty>
    );
  }
  return <Empty title="No hotels have rooms for these dates">Try different dates, fewer guests, or remove a filter.</Empty>;
}
