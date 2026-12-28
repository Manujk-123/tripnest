/** Random id for the Idempotency-Key header. crypto.randomUUID only exists on https/localhost,
 *  so on a phone opening http://192.168.x.x we fall back to getRandomValues. */
export function newKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export interface RecentBooking {
  reference: string;
  email: string;
  hotel_name: string;
  check_in: string;
}

const KEY = "tripnest.recent";

/** Bookings made on this device, so "My bookings" is one tap. Storage can be blocked, so never throw. */
export function loadRecent(): RecentBooking[] {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(v) ? v.slice(0, 5) : [];
  } catch {
    return [];
  }
}

export function saveRecent(b: RecentBooking): void {
  try {
    const rest = loadRecent().filter((r) => r.reference !== b.reference);
    localStorage.setItem(KEY, JSON.stringify([b, ...rest].slice(0, 5)));
  } catch {
    /* storage unavailable: ignore */
  }
}
