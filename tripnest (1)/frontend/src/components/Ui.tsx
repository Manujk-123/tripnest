import type { ReactNode } from "react";

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="center-note" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      {label}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="alert alert-error" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button className="btn btn-small btn-ghost" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children && <p>{children}</p>}
    </div>
  );
}

export function Stars({ n }: { n: number }) {
  return (
    <span className="stars" aria-label={`${n} star hotel`}>
      {"★".repeat(n)}
      <span className="stars-off">{"★".repeat(5 - n)}</span>
    </span>
  );
}

export function Cover({ hue, name, city, tall }: { hue: number; name: string; city: string; tall?: boolean }) {
  return (
    <div
      className={`cover${tall ? " cover-tall" : ""}`}
      style={{ ["--hue" as string]: hue }}
      role="img"
      aria-label={`${name}, ${city}`}
    >
      <span className="cover-letter" aria-hidden="true">
        {name.charAt(0)}
      </span>
      <span className="cover-city">{city}</span>
    </div>
  );
}
