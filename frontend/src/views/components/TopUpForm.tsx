import { useCards } from "../../controllers/useCards";
import { links } from "../../controllers/useRoute";
import { QUICK_AMOUNTS, useTopUp } from "../../controllers/useTopUp";
import { MAX_TOP_UP_LIRA, MIN_TOP_UP_LIRA, toLira } from "../../models/money";
import type { Receipt, SavedCard } from "../../models/types";
import { formatPrice } from "../format";
import { Alert, Loading, Spinner } from "./Feedback";

interface TopUpFormProps {
  cards: SavedCard[];
  initialAmount: number | null;
  idPrefix: string;
  onTopUp?: (receipt: Receipt) => void;
}

export function TopUpForm({ cards, initialAmount, idPrefix, onTopUp }: TopUpFormProps) {
  const form = useTopUp(cards, initialAmount, onTopUp);
  const amountId = `${idPrefix}-amount`;
  const cardId = `${idPrefix}-card`;

  if (cards.length === 0) {
    return (
      <p className="muted">
        Save a card first, then top up from it. <a href={links.wallet()}>Add a card in your wallet</a>
      </p>
    );
  }

  return (
    <form className="stack" onSubmit={form.submit}>
      <div className="field">
        <label htmlFor={cardId}>Pay with</label>
        <select id={cardId} value={form.cardId} onChange={(e) => form.chooseCard(e.target.value)}>
          {cards.map((card) => (
            <option key={card.card_id} value={card.card_id}>
              {card.brand} {card.masked} · {String(card.expiry_month).padStart(2, "0")}/{card.expiry_year % 100}
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <label htmlFor={amountId}>Amount (TL)</label>
        <input
          id={amountId}
          type="number"
          inputMode="decimal"
          required
          min={MIN_TOP_UP_LIRA}
          max={MAX_TOP_UP_LIRA}
          step="1"
          value={form.amount}
          onChange={(e) => form.setAmount(e.target.value)}
          aria-describedby={`${amountId}-hint`}
        />
        <p className="hint" id={`${amountId}-hint`}>
          Between {formatPrice(MIN_TOP_UP_LIRA)} and {formatPrice(MAX_TOP_UP_LIRA)}.
        </p>
        <div className="quick-amounts" role="group" aria-label="Quick amounts">
          {QUICK_AMOUNTS.map((value) => (
            <button
              key={value}
              type="button"
              className="chip-btn"
              aria-pressed={Number(form.amount) === value}
              onClick={() => form.setAmount(String(value))}
            >
              {formatPrice(value)}
            </button>
          ))}
        </div>
      </div>

      {form.error && (
        <Alert kind="error" title="Top-up failed">
          {form.error}
        </Alert>
      )}
      {form.receipt && (
        <Alert kind="success" onDismiss={form.dismissReceipt}>
          {formatPrice(toLira(form.receipt.amount_kurus))} added. New balance{" "}
          <strong>{formatPrice(toLira(form.receipt.balance_kurus))}</strong>.
        </Alert>
      )}

      <button type="submit" className="btn btn--primary btn--block" disabled={form.submitting}>
        {form.submitting ? (
          <>
            <Spinner /> Topping up…
          </>
        ) : (
          `Top up ${form.amount ? formatPrice(Number(form.amount)) : ""}`
        )}
      </button>
    </form>
  );
}

export function TopUpPanel({ initialAmount, idPrefix, onTopUp }: Omit<TopUpFormProps, "cards">) {
  const cards = useCards();
  if (cards.loading) return <Loading label="Loading your cards…" />;
  if (cards.error) return <Alert kind="error">{cards.error}</Alert>;
  return <TopUpForm cards={cards.cards} initialAmount={initialAmount} idPrefix={idPrefix} onTopUp={onTopUp} />;
}
