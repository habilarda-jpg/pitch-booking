import { toLira } from "../../models/money";
import type { LedgerEntry } from "../../models/types";
import { formatPrice } from "../format";

const LABELS: Record<LedgerEntry["type"], string> = {
  TOP_UP: "Top-up",
  PAYMENT: "Booking payment",
  REFUND: "Refund",
};

function describe(entry: LedgerEntry): string {
  const reservation = /^reservation-(\d+)$/.exec(entry.reference);
  if (reservation) return `Reservation #${reservation[1]}`;
  const card = /^top-up-(\d{4})$/.exec(entry.reference);
  if (card) return `Card •••• ${card[1]}`;
  return entry.reference;
}

function when(iso: string): string {
  return new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function TransactionList({ entries }: { entries: LedgerEntry[] }) {
  if (entries.length === 0) return <p className="muted">No transactions yet.</p>;
  return (
    <ul className="txn-list">
      {entries.map((entry) => {
        const amount = toLira(entry.signed_amount_kurus);
        return (
          <li key={entry.entry_id} className={`txn txn--${entry.type.toLowerCase()}`}>
            <div>
              <p className="txn__label">{LABELS[entry.type]}</p>
              <p className="txn__meta">
                {describe(entry)} · {when(entry.created_at)}
              </p>
            </div>
            <span className="txn__amount">
              {amount > 0 ? "+" : "−"}
              {formatPrice(Math.abs(amount))}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
