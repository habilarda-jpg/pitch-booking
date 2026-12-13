import { useReservations } from "../../controllers/useReservations";
import { links } from "../../controllers/useRoute";
import { Alert, EmptyState, Loading } from "../components/Feedback";
import { ReservationTicket } from "../components/ReservationTicket";

export function MyReservationsPage() {
  const state = useReservations();

  return (
    <>
      <header className="page-header">
        <p className="eyebrow">Saved on this device</p>
        <h1>My reservations</h1>
        <p className="muted">Pay a held slot within 15 minutes to confirm it, or cancel if your plans change.</p>
      </header>

      {state.loading && <Loading label="Loading your reservations…" />}

      {!state.loading && state.error && (
        <Alert kind="error" title="Some reservations couldn't be loaded">
          <p>{state.error}</p>
          <button type="button" className="btn btn--secondary btn--small" onClick={() => void state.reload()}>
            Try again
          </button>
        </Alert>
      )}

      {!state.loading && state.removedCount > 0 && (
        <Alert kind="info" onDismiss={state.dismissRemoved}>
          {state.removedCount} saved reservation{state.removedCount > 1 ? "s were" : " was"} not found on the server
          and removed from this list. The demo backend keeps data in memory, so a restart clears it.
        </Alert>
      )}

      {!state.loading && !state.error && state.reservations.length === 0 && (
        <EmptyState title="No reservations yet">
          <p className="muted">Find a free hour and book your next match.</p>
          <a className="btn btn--primary" href={links.pitches}>
            Browse pitches
          </a>
        </EmptyState>
      )}

      {!state.loading && state.reservations.length > 0 && (
        <div className="ticket-list">
          {state.reservations.map((reservation) => (
            <ReservationTicket
              key={reservation.id}
              reservation={reservation}
              pitchName={state.pitchName(reservation.pitch_id)}
              onChange={state.replace}
            />
          ))}
        </div>
      )}
    </>
  );
}
