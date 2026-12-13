export type ReservationStatus = "PENDING" | "CONFIRMED" | "CANCELLED" | "EXPIRED";

export interface Pitch {
  id: number;
  name: string;
  hourly_price: string;
}

export interface Slot {
  start: string;
  end: string;
  price: string;
  available: boolean;
}

export interface Reservation {
  id: number;
  pitch_id: number;
  customer_email: string;
  start: string;
  end: string;
  hours: number;
  price: string;
  status: ReservationStatus;
  payment_reference: string | null;
  created_at: string;
  expires_at: string;
}

export interface NewReservation {
  pitch_id: number;
  start: string;
  hours: number;
}

export interface NewPitch {
  name: string;
  hourly_price: string;
}
