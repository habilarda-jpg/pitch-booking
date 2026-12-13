import { useBooking } from "../../controllers/useBooking";
import { usePitch } from "../../controllers/usePitches";
import { links } from "../../controllers/useRoute";
import { useSlots } from "../../controllers/useSlots";
import { BookingPanel } from "../components/BookingPanel";
import { DayPicker } from "../components/DayPicker";
import { Alert, Loading } from "../components/Feedback";
import { SlotBoard } from "../components/SlotBoard";
import { formatDate, formatLongDate, formatPrice, formatTime } from "../format";

export function PitchDetailPage({ pitchId }: { pitchId: number }) {
  const { pitch, error: pitchError } = usePitch(pitchId);
  const slots = useSlots(pitchId);
  const booking = useBooking(pitchId, slots.slots, slots.reload);

  const changeDay = (day: string) => {
    slots.changeDay(day);
    booking.clearSelection();
  };

  if (pitchError) {
    return (
      <>
        <a className="back-link" href={links.pitches}>
          ← All pitches
        </a>
        <Alert kind="error" title="We couldn't open this pitch">
          {pitchError}
        </Alert>
      </>
    );
  }

  return (
    <>
      <a className="back-link" href={links.pitches}>
        ← All pitches
      </a>

      <header className="page-header">
        <p className="eyebrow">Pitch #{pitchId}</p>
        <h1>{pitch ? pitch.name : "Loading pitch…"}</h1>
        {pitch && (
          <ul className="chips" aria-label="Prices">
            <li className="chip">Base {formatPrice(pitch.hourly_price)} / hour</li>
            <li className="chip">Evenings 18–24 ×1.3</li>
            <li className="chip">Weekends ×1.5</li>
          </ul>
        )}
      </header>

      {booking.created && (
        <Alert kind="success" title="Slot held for 15 minutes" onDismiss={booking.dismissCreated}>
          <p>
            Reservation #{booking.created.id} on {formatDate(booking.created.start)},{" "}
            {formatTime(booking.created.start)}–{formatTime(booking.created.end)} is held until{" "}
            <strong>{formatTime(booking.created.expires_at)}</strong>. <a href={links.reservations}>Pay now in My reservations</a>
          </p>
        </Alert>
      )}

      <div className="detail-layout">
        <section className="panel" aria-labelledby="slots-heading">
          <div className="panel__head">
            <h2 className="panel__title" id="slots-heading">
              Choose a time
            </h2>
            <p className="panel__sub">{formatLongDate(slots.day)}</p>
          </div>

          <DayPicker day={slots.day} today={slots.today} quickDays={slots.quickDays} onChange={changeDay} />

          <ul className="legend" aria-label="Legend">
            <li>
              <span className="legend__swatch legend__swatch--free" aria-hidden="true" /> Free
            </li>
            <li>
              <span className="legend__swatch legend__swatch--selected" aria-hidden="true" /> Your selection
            </li>
            <li>
              <span className="legend__swatch legend__swatch--off" aria-hidden="true" /> Booked or past
            </li>
          </ul>

          {slots.loading && <Loading label="Loading free hours…" />}

          {!slots.loading && slots.error && (
            <Alert kind="error" title="We couldn't load the hours">
              <p>{slots.error}</p>
              <button type="button" className="btn btn--secondary btn--small" onClick={slots.reload}>
                Try again
              </button>
            </Alert>
          )}

          {!slots.loading && !slots.error && (
            <SlotBoard
              slots={slots.slots}
              selectedStart={booking.selectedStart}
              isInSelection={booking.isInSelection}
              onSelect={booking.selectSlot}
            />
          )}
        </section>

        <BookingPanel booking={booking} />
      </div>
    </>
  );
}
