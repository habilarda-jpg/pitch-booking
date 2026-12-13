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

export type LedgerEntryType = "TOP_UP" | "PAYMENT" | "REFUND";

export interface SavedCard {
  card_id: string;
  brand: string;
  last4: string;
  masked: string;
  expiry_month: number;
  expiry_year: number;
}

export interface NewCard {
  card_number: string;
  holder_name: string;
  expiry_month: number;
  expiry_year: number;
}

export interface LedgerEntry {
  entry_id: string;
  type: LedgerEntryType;
  amount_kurus: number;
  signed_amount_kurus: number;
  reference: string;
  created_at: string;
}

export interface Receipt extends LedgerEntry {
  balance_kurus: number;
}

export interface Wallet {
  balance_kurus: number;
  entries: LedgerEntry[];
}

export interface NewPitch {
  name: string;
  hourly_price: string;
}
