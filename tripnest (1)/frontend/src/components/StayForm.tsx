import { useState } from "react";
import { addDays, nightsBetween, plural, today } from "../format";
import CityPicker from "./CityPicker";
import type { Stay } from "../types";

interface Props {
  initial: Stay & { city?: string };
  withCity?: boolean; // shows the destination box
  submitLabel: string;
  onSubmit: (v: Stay & { city: string }) => void;
}

/** Destination (optional), dates and guests. Used on the home page and the hotel page. */
export default function StayForm({ initial, withCity, submitLabel, onSubmit }: Props) {
  const [city, setCity] = useState(initial.city ?? "");
  const [checkIn, setCheckIn] = useState(initial.check_in);
  const [checkOut, setCheckOut] = useState(initial.check_out);
  const [guests, setGuests] = useState(initial.guests);

  const nights = nightsBetween(checkIn, checkOut);
  const invalid = nights < 1 || nights > 30;

  function changeCheckIn(v: string) {
    setCheckIn(v);
    if (v && nightsBetween(v, checkOut) < 1) setCheckOut(addDays(v, 1));
  }

  return (
    <form
      className="stay-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (!invalid) onSubmit({ city, check_in: checkIn, check_out: checkOut, guests });
      }}
    >
      {withCity && <CityPicker value={city} onChange={setCity} />}
      <label className="field">
        <span>Check-in</span>
        <input type="date" required min={today()} value={checkIn} onChange={(e) => changeCheckIn(e.target.value)} />
      </label>
      <label className="field">
        <span>Check-out</span>
        <input
          type="date"
          required
          min={checkIn ? addDays(checkIn, 1) : today()}
          value={checkOut}
          onChange={(e) => setCheckOut(e.target.value)}
        />
      </label>
      <label className="field">
        <span>Guests</span>
        <select value={guests} onChange={(e) => setGuests(Number(e.target.value))}>
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <option key={n} value={n}>
              {plural(n, "guest")}
            </option>
          ))}
        </select>
      </label>
      <div className="field field-action">
        <button className="btn btn-primary" type="submit" disabled={invalid}>
          {submitLabel}
        </button>
      </div>
      {invalid && (
        <p className="hint hint-error stay-hint">
          {nights < 1 ? "Check-out must be after check-in." : "Stays are limited to 30 nights."}
        </p>
      )}
    </form>
  );
}
