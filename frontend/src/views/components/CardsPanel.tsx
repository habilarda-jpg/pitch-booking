import { expiryYears, type useCards } from "../../controllers/useCards";
import { Alert, EmptyState, Loading, Spinner } from "./Feedback";

type Cards = ReturnType<typeof useCards>;

const MONTHS = Array.from({ length: 12 }, (_, i) => i + 1);

export function CardsPanel({ cards }: { cards: Cards }) {
  const { form } = cards;

  return (
    <section className="panel" aria-labelledby="cards-heading">
      <h2 className="panel__title" id="cards-heading">
        Saved cards
      </h2>

      {cards.loading && <Loading label="Loading your cards…" />}
      {!cards.loading && cards.error && <Alert kind="error">{cards.error}</Alert>}
      {!cards.loading && !cards.error && cards.cards.length === 0 && (
        <EmptyState title="No cards yet">
          <p className="muted">Save a card below to top up your balance.</p>
        </EmptyState>
      )}

      {cards.cards.length > 0 && (
        <ul className="card-list">
          {cards.cards.map((card) => (
            <li key={card.card_id} className="saved-card">
              <span className="saved-card__brand">{card.brand}</span>
              <span className="saved-card__number mono" aria-label={`Card ending in ${card.last4}`}>
                {card.masked}
              </span>
              <span className="saved-card__expiry">
                <span className="visually-hidden">Expires </span>
                {String(card.expiry_month).padStart(2, "0")}/{card.expiry_year % 100}
              </span>
              <button
                type="button"
                className="btn btn--danger-ghost btn--small"
                onClick={() => cards.remove(card)}
                disabled={cards.removing !== null}
              >
                {cards.removing === card.card_id ? <Spinner /> : "Remove"}
                <span className="visually-hidden"> card ending in {card.last4}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <h3 className="subhead">Add a card</h3>
      <form className="stack" onSubmit={cards.add} autoComplete="on">
        <div className="field">
          <label htmlFor="new-card-number">Card number</label>
          <input
            id="new-card-number"
            inputMode="numeric"
            autoComplete="cc-number"
            required
            placeholder="4242 4242 4242 4242"
            value={form.cardNumber}
            onChange={(e) => form.setCardNumber(e.target.value)}
            aria-describedby="new-card-hint"
          />
          <p className="hint" id="new-card-hint">
            Simulated bank. <span className="mono">4242 4242 4242 4242</span> tops up,{" "}
            <span className="mono">4000 0000 0000 0002</span> is declined.{" "}
            <button type="button" className="link-btn" onClick={form.fillTestCard}>
              Use test card
            </button>{" "}
            ·{" "}
            <button type="button" className="link-btn" onClick={form.fillDeclinedCard}>
              Use declined card
            </button>
          </p>
        </div>
        <div className="field">
          <label htmlFor="new-card-holder">Name on card</label>
          <input
            id="new-card-holder"
            type="text"
            autoComplete="cc-name"
            required
            maxLength={60}
            value={form.holderName}
            onChange={(e) => form.setHolderName(e.target.value)}
          />
        </div>
        <fieldset className="expiry">
          <legend>Expiry date</legend>
          <div className="expiry__fields">
            <label className="visually-hidden" htmlFor="new-card-month">
              Month
            </label>
            <select
              id="new-card-month"
              autoComplete="cc-exp-month"
              value={form.expiryMonth}
              onChange={(e) => form.setExpiryMonth(Number(e.target.value))}
            >
              {MONTHS.map((m) => (
                <option key={m} value={m}>
                  {String(m).padStart(2, "0")}
                </option>
              ))}
            </select>
            <span aria-hidden="true">/</span>
            <label className="visually-hidden" htmlFor="new-card-year">
              Year
            </label>
            <select
              id="new-card-year"
              autoComplete="cc-exp-year"
              value={form.expiryYear}
              onChange={(e) => form.setExpiryYear(Number(e.target.value))}
            >
              {expiryYears().map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>
        </fieldset>

        {cards.message && (
          <Alert kind={cards.message.kind} onDismiss={cards.dismissMessage}>
            {cards.message.text}
          </Alert>
        )}

        <button type="submit" className="btn btn--secondary btn--block" disabled={cards.saving}>
          {cards.saving ? (
            <>
              <Spinner /> Saving card…
            </>
          ) : (
            "Save card"
          )}
        </button>
      </form>
    </section>
  );
}
