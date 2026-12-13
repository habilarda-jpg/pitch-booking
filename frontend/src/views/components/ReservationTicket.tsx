import { useReservationActions } from "../../controllers/useReservationActions";
import { links } from "../../controllers/useRoute";
import { useWallet } from "../../controllers/useWallet";
import type { Reservation } from "../../models/types";
import { dateParts, formatPrice, formatTime, plural } from "../format";
import { Alert, Spinner } from "./Feedback";
import { HoldTimer } from "./HoldTimer";
import { PaymentUnavailable } from "./PaymentUnavailable";
import { StatusBadge } from "./StatusBadge";
import { TopUpPanel } from "./TopUpForm";

interface ReservationTicketProps {
  reservation: Reservation;
  pitchName: string;
  onChange: (reservation: Reservation) => void;
}

export function ReservationTicket({ reservation, pitchName, onChange }: ReservationTicketProps) {
  const actions = useReservationActions(reservation, onChange);
  const wallet = useWallet();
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
            onRetry={actions.pay}
          />
        )}

        {actions.canPay && actions.toppedUp && (
          <Alert kind="success" title="Balance topped up">
            Press <strong>Pay {formatPrice(reservation.price)} now</strong> to confirm the reservation.
          </Alert>
        )}

        {actions.canPay && actions.shortfall && !actions.toppedUp && (
          <div className="shortfall" role="alert">
            <p className="shortfall__title">Not enough balance</p>
            <p>
              Your balance is <strong>{formatPrice(actions.shortfall.balance)}</strong>, this booking costs{" "}
              <strong>{formatPrice(actions.shortfall.required)}</strong>. Nothing was charged and the slot is still held
              until <strong>{formatTime(reservation.expires_at)}</strong>.
            </p>
            {!actions.toppingUp && (
              <button type="button" className="btn btn--dark" onClick={actions.openTopUp}>
                Top up {formatPrice(actions.missingAmount ?? 0)}
              </button>
            )}
            {actions.toppingUp && (
              <div className="shortfall__topup">
                <TopUpPanel
                  initialAmount={actions.missingAmount}
                  idPrefix={`res-${id}-topup`}
                  onTopUp={actions.afterTopUp}
                />
                <button type="button" className="btn btn--ghost btn--small" onClick={actions.closeTopUp}>
                  Not now
                </button>
              </div>
            )}
          </div>
        )}

        {actions.canPay && !actions.paymentUnavailable && (
          <div className="pay-row">
            <p className="hint">
              {wallet.balance !== null ? (
                <>
                  Your balance: <strong>{formatPrice(wallet.balance)}</strong>
                </>
              ) : (
                "Paid from your wallet balance."
              )}{" "}
              · <a href={links.wallet()}>Wallet</a>
            </p>
            <button type="button" className="btn btn--primary" onClick={actions.pay} disabled={actions.busy !== null}>
              {actions.busy === "pay" ? (
                <>
                  <Spinner /> Paying…
                </>
              ) : actions.toppedUp ? (
                `Pay ${formatPrice(reservation.price)} now`
              ) : (
                `Pay ${formatPrice(reservation.price)} from balance`
              )}
            </button>
          </div>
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
