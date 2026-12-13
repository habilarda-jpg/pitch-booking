import { usePitches } from "../../controllers/usePitches";
import { Alert, EmptyState, Loading } from "../components/Feedback";
import { PitchCard } from "../components/PitchCard";
import { TariffBoard } from "../components/TariffBoard";

export function PitchListPage() {
  const { pitches, loading, error, reload } = usePitches();

  return (
    <>
      <section className="hero" aria-labelledby="hero-title">
        <div className="hero__copy">
          <p className="eyebrow">Halı saha · Istanbul</p>
          <h1 id="hero-title" className="hero__title">
            Book the hour.
            <br />
            Play the match.
          </h1>
          <p className="hero__lead">
            See which hours are really free, what each one costs, and hold your slot while you pay. No phone
            calls, no double bookings.
          </p>
        </div>
        <TariffBoard />
      </section>

      <div className="section-head">
        <h2 className="section-title">Pitches</h2>
        {!loading && !error && <p className="muted">{pitches.length} available</p>}
      </div>

      {loading && <Loading label="Loading pitches…" />}

      {error && (
        <Alert kind="error" title="We couldn't load the pitches">
          <p>{error}</p>
          <button type="button" className="btn btn--secondary btn--small" onClick={() => void reload()}>
            Try again
          </button>
        </Alert>
      )}

      {!loading && !error && pitches.length === 0 && <EmptyState title="No pitches have been added yet." />}

      {!loading && !error && pitches.length > 0 && (
        <ul className="pitch-grid">
          {pitches.map((pitch) => (
            <li key={pitch.id}>
              <PitchCard pitch={pitch} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
