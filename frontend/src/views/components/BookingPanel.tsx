import { useAuth } from "../../controllers/useAuth";
import { MAX_HOURS, type useBooking } from "../../controllers/useBooking";
import { currentHash, links } from "../../controllers/useRoute";
import { formatDate, formatPrice, formatTime, plural } from "../format";
import { Alert, Spinner } from "./Feedback";

type Booking = ReturnType<typeof useBooking>;

export function BookingPanel({ booking }: { booking: Booking }) {
  const { selectedSlot, hours, maxHours, endTime } = booking;
  const auth = useAuth();

  return (
    <aside className="panel booking" aria-labelledby="booking-heading">
      <h2 className="panel__title" id="booking-heading">
        Your booking
      </h2>

      {!selectedSlot && (
        <div className="booking__empty">
          <p>Pick a free hour on the left to start.</p>
          <p className="muted">You can book 1 to {MAX_HOURS} hours in a row. We hold the slot for 15 minutes while you pay.</p>
        </div>
      )}

      {selectedSlot && (
        <form onSubmit={booking.submit} className="stack">
          <div className="ticket-summary">
            <p className="ticket-summary__date">{formatDate(selectedSlot.start)}</p>
            <p className="ticket-summary__time">
              {formatTime(selectedSlot.start)}
              <span aria-hidden="true"> – </span>
              <span className="visually-hidden"> to </span>
              {endTime ? formatTime(endTime) : ""}
            </p>
          </div>

          <fieldset className="segmented">
            <legend>Duration</legend>
            <div className="segmented__options">
              {Array.from({ length: MAX_HOURS }, (_, i) => i + 1).map((h) => (
                <label key={h} className="segmented__option">
                  <input
                    type="radio"
                    name="hours"
                    value={h}
                    checked={hours === h}
                    disabled={h > maxHours}
                    onChange={() => booking.setHours(h)}
                  />
                  <span>{plural(h, "hour")}</span>
                </label>
              ))}
            </div>
            {maxHours < MAX_HOURS && (
              <p className="hint">Longer bookings aren't possible here because a following hour is taken.</p>
            )}
          </fieldset>

          {auth.signedIn && (
            <p className="booking__who">
              Booking as <strong>{auth.email}</strong>. The confirmation goes to this address.
            </p>
          )}

          <div className="total">
            <span>Total</span>
            <strong>{formatPrice(booking.total)}</strong>
          </div>

          {booking.error && (
            <Alert kind="error" title="Booking failed">
              {booking.error}
            </Alert>
          )}

          {auth.signedIn ? (
            <button type="submit" className="btn btn--primary btn--block btn--large" disabled={booking.submitting}>
              {booking.submitting ? (
                <>
                  <Spinner /> Holding your slot…
                </>
              ) : (
                "Reserve and hold for 15 min"
              )}
            </button>
          ) : (
            <a className="btn btn--primary btn--block btn--large" href={links.login(currentHash())}>
              Sign in to reserve
            </a>
          )}
          <button type="button" className="btn btn--ghost btn--block" onClick={booking.clearSelection} disabled={booking.submitting}>
            Clear selection
          </button>
        </form>
      )}
    </aside>
  );
}
