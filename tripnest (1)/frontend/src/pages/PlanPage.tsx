import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import HotelCard from "../components/HotelCard";
import PlanBox from "../components/PlanBox";
import { Empty, ErrorBox, Spinner } from "../components/Ui";
import { formatDate, formatINR, plural, titleCase } from "../format";
import { useAsync, useDocumentTitle } from "../hooks";
import type { Intent } from "../types";

function IntentChips({ i }: { i: Intent }) {
  const chips = [
    i.city ?? "Any destination",
    `${formatDate(i.check_in)} → ${formatDate(i.check_out)}`,
    plural(i.nights, "night"),
    plural(i.guests, "guest"),
    ...(i.max_total ? [`Up to ${formatINR(i.max_total)} total`] : []),
    ...(i.max_per_night ? [`Up to ${formatINR(i.max_per_night)}/night`] : []),
    ...(i.min_stars ? [`${i.min_stars}★+`] : []),
    ...i.amenities.map(titleCase),
    ...i.tags.map(titleCase),
  ];
  return (
    <ul className="chips chips-lg" aria-label="What we understood">
      {chips.map((c) => (
        <li key={c}>{c}</li>
      ))}
    </ul>
  );
}

export default function PlanPage() {
  const [params] = useSearchParams();
  const q = params.get("q") ?? "";
  useDocumentTitle("Trip planner | TripNest");
  const plan = useAsync(() => (q.length >= 3 ? api.plan(q) : Promise.reject(new Error("Type a few words about your trip."))), q);

  return (
    <>
      <div className="page-head">
        <h1>Your trip plan</h1>
      </div>
      <div className="panel">
        <PlanBox key={q} initial={q} compact />
      </div>

      {plan.loading && <Spinner label="Reading your request…" />}
      {plan.error && <ErrorBox message={plan.error} onRetry={plan.reload} />}

      {plan.data && (
        <>
          <section className="panel" aria-live="polite">
            <div className="understood-head">
              <h2>What we understood</h2>
              <span className="badge">{plan.data.source === "llm" ? "Read by AI" : "Read by smart rules"}</span>
            </div>
            <IntentChips i={plan.data.intent} />
            <p className={plan.data.relaxed ? "alert alert-warn" : "muted"}>{plan.data.message}</p>
            <p className="muted small">
              Not right? Edit your sentence above. Hotels, prices and rooms always come from live availability, never
              from the AI.
            </p>
          </section>

          {plan.data.results.length === 0 ? (
            <Empty title="Nothing to show">Try another date or fewer requirements.</Empty>
          ) : (
            <div className="stack">
              {plan.data.results.map((r) => (
                <HotelCard
                  key={r.hotel.id}
                  hotel={r.hotel}
                  reasons={r.reasons}
                  nights={plan.data!.intent.nights}
                  stay={{
                    check_in: plan.data!.intent.check_in,
                    check_out: plan.data!.intent.check_out,
                    guests: plan.data!.intent.guests,
                  }}
                />
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}
