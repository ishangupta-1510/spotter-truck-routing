import { useState } from "react";
import type { PlaceInput as PlaceValue, PlanRequest } from "../api/types";
import { nextHourLocalInput } from "../lib/format";
import { PlaceInput } from "./PlaceInput";

interface Props {
  loading: boolean;
  onSubmit: (req: PlanRequest) => void;
}

const INTERVALS = [10, 25, 50] as const;

export function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<PlaceValue>("Chicago, Illinois");
  const [destination, setDestination] = useState<PlaceValue>("Denver, Colorado");
  const [departure, setDeparture] = useState(nextHourLocalInput);
  const [load, setLoad] = useState("35000");
  const [interval, setIntervalMi] = useState<(typeof INTERVALS)[number]>(25);
  const [applyHos, setApplyHos] = useState(true);

  const loadNumber = Number(load);
  const loadValid = load.trim() !== "" && Number.isFinite(loadNumber) && loadNumber >= 0 && loadNumber <= 80000;
  const placesValid =
    (typeof origin !== "string" || origin.trim().length > 1) &&
    (typeof destination !== "string" || destination.trim().length > 1);
  const canSubmit = !loading && loadValid && placesValid && departure !== "";

  return (
    <form
      className="trip-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (!canSubmit) return;
        onSubmit({
          origin,
          destination,
          departure: new Date(departure).toISOString(),
          load_lb: loadNumber,
          interval_mi: interval,
          apply_hos: applyHos,
        });
      }}
    >
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} placeholder="City or address" />
      <PlaceInput
        label="Destination"
        value={destination}
        onChange={setDestination}
        placeholder="City or address"
      />
      <div className="field-row">
        <div className="field">
          <label htmlFor="departure">Departure</label>
          <input
            id="departure"
            type="datetime-local"
            value={departure}
            onChange={(e) => setDeparture(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load (lb)</label>
          <input
            id="load"
            type="number"
            inputMode="numeric"
            min={0}
            max={80000}
            step={500}
            value={load}
            aria-invalid={!loadValid}
            onChange={(e) => setLoad(e.target.value)}
          />
        </div>
      </div>
      <div className="field-row field-row--center">
        <fieldset className="segmented">
          <legend>Weather every</legend>
          {INTERVALS.map((n) => (
            <label key={n} className={interval === n ? "checked" : undefined}>
              <input
                type="radio"
                name="interval"
                value={n}
                checked={interval === n}
                onChange={() => setIntervalMi(n)}
              />
              {n} mi
            </label>
          ))}
        </fieldset>
        <label className="checkbox" title="30 min break after 8 h driving, 10 h off after 11 h">
          <input type="checkbox" checked={applyHos} onChange={(e) => setApplyHos(e.target.checked)} />
          HOS rest stops
        </label>
      </div>
      {!loadValid && <p className="field-error">Load must be between 0 and 80,000 lb.</p>}
      <button type="submit" className="primary" disabled={!canSubmit}>
        {loading ? "Planning routes..." : "Plan routes"}
      </button>
    </form>
  );
}
