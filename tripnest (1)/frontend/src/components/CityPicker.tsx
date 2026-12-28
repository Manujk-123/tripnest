import { useEffect, useId, useRef, useState } from "react";
import { api } from "../api";
import type { CitySuggestion } from "../types";

interface Props {
  value: string;
  onChange: (v: string) => void;
}

/** Destination box with type-ahead. Typing any Indian city works; empty means "all destinations". */
export default function CityPicker({ value, onChange }: Props) {
  const listId = useId();
  const [items, setItems] = useState<CitySuggestion[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const closeTimer = useRef<number>();

  useEffect(() => {
    if (!open) return;
    let stale = false;
    const id = window.setTimeout(() => {
      const load = value.trim()
        ? api.suggestCities(value.trim())
        : api.cities(8).then((cs) => cs.map((c) => ({ city: c.city, state: c.state })));
      load.then(
        (r) => {
          if (!stale) {
            setItems(r);
            setActive(-1);
          }
        },
        () => !stale && setItems([]),
      );
    }, 150);
    return () => {
      stale = true;
      window.clearTimeout(id);
    };
  }, [value, open]);

  function pick(city: string) {
    onChange(city);
    setOpen(false);
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (!open || items.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => (a + 1) % items.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (a <= 0 ? items.length - 1 : a - 1));
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault(); // choose the highlighted city instead of submitting the form
      pick(items[active].city);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  }

  const showList = open && items.length > 0;

  return (
    <div className="field city-picker">
      <label htmlFor={`${listId}-input`}>
        <span>Where to?</span>
      </label>
      <div className="city-input">
        <input
          id={`${listId}-input`}
          type="text"
          role="combobox"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
          autoComplete="off"
          autoCapitalize="words"
          maxLength={40}
          placeholder="Any city in India"
          value={value}
          onChange={(e) => {
            onChange(e.target.value);
            setOpen(true);
          }}
          onFocus={() => {
            window.clearTimeout(closeTimer.current);
            setOpen(true);
          }}
          onBlur={() => {
            // small delay so a tap on a suggestion registers before the list disappears
            closeTimer.current = window.setTimeout(() => setOpen(false), 150);
          }}
          onKeyDown={onKeyDown}
        />
        {value && (
          <button type="button" className="clear-btn" aria-label="Clear destination" onClick={() => pick("")}>
            ×
          </button>
        )}
      </div>
      {showList && (
        <ul id={listId} className="suggest" role="listbox" aria-label="City suggestions">
          {items.map((c, i) => (
            <li
              key={c.city}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : ""}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(c.city)}
            >
              <strong>{c.city}</strong>
              <span className="muted small">{c.state}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
