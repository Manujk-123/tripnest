export interface HotelSummary {
  id: number;
  name: string;
  city: string;
  state: string;
  stars: number;
  rating: number;
  description: string;
  amenities: string[];
  tags: string[];
  hue: number;
  from_price: number;
  total_price: number;
  cheapest_room: string;
  rooms_left: number;
}

export interface Room {
  id: number;
  name: string;
  max_guests: number;
  base_price: number;
  avg_price_per_night: number;
  total_price: number;
  rooms_left: number;
  available: boolean;
}

export interface HotelDetail {
  id: number;
  name: string;
  city: string;
  state: string;
  stars: number;
  rating: number;
  description: string;
  amenities: string[];
  tags: string[];
  hue: number;
  check_in: string;
  check_out: string;
  nights: number;
  rooms: Room[];
}

export interface City {
  city: string;
  state: string;
  hotels: number;
  from_price: number;
  hue: number;
}

export interface CitySuggestion {
  city: string;
  state: string;
}

export interface Booking {
  reference: string;
  status: "CONFIRMED" | "CANCELLED";
  hotel_id: number;
  hotel_name: string;
  city: string;
  room_name: string;
  guest_name: string;
  guest_email: string;
  guests: number;
  check_in: string;
  check_out: string;
  nights: number;
  total_price: number;
  created_at: string;
}

export interface BookingInput {
  room_id: number;
  check_in: string;
  check_out: string;
  guests: number;
  guest_name: string;
  guest_email: string;
}

export interface Intent {
  city: string | null;
  check_in: string;
  check_out: string;
  nights: number;
  guests: number;
  max_per_night: number | null;
  max_total: number | null;
  min_stars: number | null;
  amenities: string[];
  tags: string[];
}

export interface PlanResult {
  hotel: HotelSummary;
  score: number;
  reasons: string[];
}

export interface Plan {
  source: "llm" | "rules";
  intent: Intent;
  relaxed: boolean;
  message: string;
  results: PlanResult[];
}

export interface Stay {
  check_in: string;
  check_out: string;
  guests: number;
}
