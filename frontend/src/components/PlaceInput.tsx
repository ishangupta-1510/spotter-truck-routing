import { useEffect, useId, useRef, useState } from "react";
import { geocode } from "../api/client";
import type { Place, PlaceInput as PlaceValue } from "../api/types";
import { useDebounced } from "../hooks/useDebounced";

interface Props {
  label: string;
  value: PlaceValue;
  onChange: (value: PlaceValue) => void;
  placeholder?: string;
}

/** Text box with debounced place suggestions. Typing clears a picked place back to free text. */
export function PlaceInput({ label, value, onChange, placeholder }: Props) {
  const id = useId();
  const text = typeof value === "string" ? value : value.label;
  const picked = typeof value !== "string";
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [loading, setLoading] = useState(false);
  const query = useDebounced(picked ? "" : text.trim(), 300);
  const blurTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (query.length < 3) {
      setResults([]);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    geocode(query, controller.signal)
      .then((r) => {
        setResults(r.results);
        setActive(-1);
      })
      .catch((err: Error) => {
        if (err.name !== "AbortError") setResults([]);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [query]);

  const choose = (place: Place) => {
    onChange(place);
    setOpen(false);
    setResults([]);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || results.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i <= 0 ? results.length - 1 : i - 1));
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();
      const place = results[active];
      if (place) choose(place);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  const showList = open && !picked && results.length > 0;

  return (
    <div className="field place-input">
      <label htmlFor={id}>{label}</label>
      <div className="place-input__box">
        <input
          id={id}
          value={text}
          placeholder={placeholder}
          autoComplete="off"
          role="combobox"
          aria-expanded={showList}
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          onChange={(e) => {
            onChange(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => {
            blurTimer.current = window.setTimeout(() => setOpen(false), 150);
          }}
          onKeyDown={onKeyDown}
        />
        {picked && <span className="place-input__pin" title="Location picked">&#10003;</span>}
        {loading && !picked && <span className="place-input__spinner" aria-hidden />}
      </div>
      {showList && (
        <ul id={`${id}-list`} role="listbox" className="place-input__list">
          {results.map((place, i) => (
            <li
              key={`${place.label}-${place.lat}-${place.lon}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : undefined}
              onMouseDown={(e) => {
                e.preventDefault();
                window.clearTimeout(blurTimer.current);
                choose(place);
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
