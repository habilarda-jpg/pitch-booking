import { DECLINED_CARD, TEST_CARD, useReservationActions } from "../../controllers/useReservationActions";
import type { Reservation } from "../../models/types";
import { dateParts, formatPrice, formatTime, plural } from "../format";
import { Alert, Spinner } from "./Feedback";
import { HoldTimer } from "./HoldTimer";
import { PaymentUnavailable } from "./PaymentUnavailable";
import { StatusBadge } from "./StatusBadge";

interface ReservationTicketProps {
  reservation: Reservation;
  pitchName: string;
  onChange: (reservation: Reservation) => void;
}

export function ReservationTicket({ reservation, pitchName, onChange }: ReservationTicketProps) {
  const actions = useReservationActions(reservation, onChange);
  const id = reservation.id;
  const date = dateParts(reservation.start);
  const status = reservation.status.toLowerCase();

  return (
    <article className={`ticket ticket--${status}`} aria-labelledby={`res-${id}-title`}>
      <div className="ticket__stub" aria-hidden="true">
        <span className="ticket__weekday">{date.weekday}</span>
        <span className="ticket__day">{date.day}</span>
        <span className="ticket__month">{date.month}</span>
      </div>

      <div className="ticket__main">
        <header className="ticket__header">
          <div>
            <h2 className="ticket__title" id={`res-${id}-title`}>
              {pitchName}
            </h2>
            <p className="ticket__meta">
              {date.weekday} {date.day} {date.month} · {formatTime(reservation.start)}–{formatTime(reservation.end)} ·{" "}
              {plural(reservation.hours, "hour")} · #{id}
            </p>
          </div>
          <div className="ticket__price-block">
            <StatusBadge status={reservation.status} />
            <span className="ticket__price">{formatPrice(reservation.price)}</span>
          </div>
        </header>

        {actions.canPay && <HoldTimer expiresAt={reservation.expires_at} onExpired={() => void actions.refresh()} />}

        {reservation.status === "EXPIRED" && (
          <p className="ticket__note">
            This hold expired at {formatTime(reservation.expires_at)} before it was paid, so the hour was released.
            Nothing was charged.
          </p>
        )}

        {reservation.payment_reference && (
          <p className="ticket__note">
            Paid · reference <span className="mono">{reservation.payment_reference}</span>
          </p>
        )}

        {actions.message && (
          <Alert kind={actions.message.kind} onDismiss={actions.dismissMessage}>
            {actions.message.text}
          </Alert>
        )}

        {actions.canPay && actions.paymentUnavailable && (
          <PaymentUnavailable
            message={actions.paymentUnavailable}
            expiresAt={reservation.expires_at}
            retrying={actions.busy === "pay"}
            onRetry={actions.retryPayment}
          />
        )}

        {actions.canPay && !actions.paymentUnavailable && (
          <form className="pay-form" onSubmit={actions.pay}>
            <div className="field pay-form__field">
              <label htmlFor={`card-${id}`}>Card number</label>
              <input
                id={`card-${id}`}
                inputMode="numeric"
                autoComplete="cc-number"
                placeholder={TEST_CARD}
                required
                value={actions.cardNumber}
                onChange={(e) => actions.setCardNumber(e.target.value)}
                aria-describedby={`card-${id}-hint`}
              />
              <p className="hint" id={`card-${id}-hint`}>
                Simulated payment. <span className="mono">{TEST_CARD}</span> is approved,{" "}
                <span className="mono">{DECLINED_CARD}</span> is declined.{" "}
                <button type="button" className="link-btn" onClick={actions.fillTestCard}>
                  Use test card
                </button>
              </p>
            </div>
            <button type="submit" className="btn btn--primary" disabled={actions.busy !== null}>
              {actions.busy === "pay" ? (
                <>
                  <Spinner /> Paying…
                </>
              ) : (
                `Pay ${formatPrice(reservation.price)}`
              )}
            </button>
          </form>
        )}

        {actions.canCancel && !actions.confirmingCancel && (
          <div className="ticket__actions">
            <button type="button" className="btn btn--danger-ghost btn--small" onClick={actions.askCancel} disabled={actions.busy !== null}>
              Cancel reservation
            </button>
          </div>
        )}

        {actions.canCancel && actions.confirmingCancel && (
          <div className="confirm" role="group" aria-labelledby={`confirm-${id}`}>
            <p id={`confirm-${id}`}>
              <strong>Cancel this reservation?</strong> The hour goes back to other players.
            </p>
            <div className="confirm__buttons">
              <button type="button" className="btn btn--danger btn--small" onClick={actions.cancel} disabled={actions.busy !== null}>
                {actions.busy === "cancel" ? (
                  <>
                    <Spinner /> Cancelling…
                  </>
                ) : (
                  "Yes, cancel it"
                )}
              </button>
              <button
                type="button"
                className="btn btn--secondary btn--small"
                onClick={actions.keepReservation}
                disabled={actions.busy !== null}
                autoFocus
              >
                Keep it
              </button>
            </div>
          </div>
        )}
      </div>
    </article>
  );
}
