import { useState } from "react";
import { useNavigate } from "react-router-dom";

const EXAMPLES = [
  "Weekend in Jaipur for 2, heritage hotel under ₹8k a night",
  "3 nights in Goa for a family of 4 with a pool",
  "Romantic stay in Udaipur next month, 5 star",
];

export default function PlanBox({ initial = "", compact = false }: { initial?: string; compact?: boolean }) {
  const [text, setText] = useState(initial);
  const navigate = useNavigate();

  function go(q: string) {
    const query = q.trim();
    if (query.length >= 3) navigate(`/plan?${new URLSearchParams({ q: query })}`);
  }

  return (
    <div className="plan-box">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          go(text);
        }}
      >
        <label className="field">
          <span>Describe your trip in your own words</span>
          <div className="plan-row">
            <input
              type="text"
              value={text}
              maxLength={300}
              placeholder="e.g. 3 nights in Goa under ₹15,000 with a pool"
              onChange={(e) => setText(e.target.value)}
            />
            <button className="btn btn-accent" type="submit" disabled={text.trim().length < 3}>
              Plan my trip
            </button>
          </div>
        </label>
      </form>
      {!compact && (
        <div className="examples">
          <span className="muted small">Try:</span>
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              className="example"
              onClick={() => {
                setText(ex);
                go(ex);
              }}
            >
              {ex}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
