import type { Booking, BookingInput, City, CitySuggestion, HotelDetail, HotelSummary, Plan, Stay } from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** FastAPI sends `detail` as a string for our errors and as a list for validation errors. */
export function messageFromDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] };
    const field = Array.isArray(first.loc) ? String(first.loc[first.loc.length - 1]) : "";
    const msg = (first.msg ?? "").replace(/^Value error, /, "");
    return field ? `${field.replace(/_/g, " ")}: ${msg}` : msg || fallback;
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    let detail: unknown;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* body wasn't JSON */
    }
    throw new ApiError(res.status, messageFromDetail(detail, `Something went wrong (${res.status}).`));
  }
  return (await res.json()) as T;
}

const json = (body: unknown, headers: Record<string, string> = {}): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json", ...headers },
  body: JSON.stringify(body),
});

export const api = {
  cities: (limit?: number) => request<City[]>(limit ? `/api/cities?limit=${limit}` : "/api/cities"),
  suggestCities: (q: string) => request<CitySuggestion[]>(`/api/cities/suggest?${new URLSearchParams({ q })}`),
  hotels: (params: URLSearchParams) => request<HotelSummary[]>(`/api/hotels?${params}`),
  hotel: (id: string, stay: Stay) =>
    request<HotelDetail>(`/api/hotels/${id}?${new URLSearchParams({ ...stay, guests: String(stay.guests) })}`),
  book: (input: BookingInput, idempotencyKey: string) =>
    request<Booking>("/api/bookings", json(input, { "Idempotency-Key": idempotencyKey })),
  booking: (reference: string, email: string) =>
    request<Booking>(`/api/bookings/${encodeURIComponent(reference)}?${new URLSearchParams({ email })}`),
  cancel: (reference: string, email: string) =>
    request<Booking>(`/api/bookings/${encodeURIComponent(reference)}/cancel`, json({ email })),
  plan: (query: string) => request<Plan>("/api/ai/plan", json({ query })),
};
