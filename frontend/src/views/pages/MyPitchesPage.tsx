import { useMyPitches, usePriceEditor } from "../../controllers/useMyPitches";
import { links } from "../../controllers/useRoute";
import type { Pitch } from "../../models/types";
import { formatPrice } from "../format";
import { Alert, EmptyState, Loading, Spinner } from "../components/Feedback";

export function MyPitchesPage() {
  const state = useMyPitches();

  return (
    <>
      <header className="page-header">
        <p className="eyebrow">Pitch owner</p>
        <h1>My pitches</h1>
        <p className="muted">Register a pitch and set its weekday base price. Evenings and weekends are priced from it.</p>
      </header>

      <div className="owner-layout">
        <section className="panel" aria-labelledby="owned-heading">
          <div className="panel__head">
            <h2 className="panel__title" id="owned-heading">
              Your pitches
            </h2>
            {!state.loading && !state.error && <p className="panel__sub">{state.pitches.length} registered</p>}
          </div>

          {state.loading && <Loading label="Loading your pitches…" />}

          {!state.loading && state.error && (
            <Alert kind="error" title="We couldn't load your pitches">
              <p>{state.error}</p>
              <button type="button" className="btn btn--secondary btn--small" onClick={() => void state.reload()}>
                Try again
              </button>
            </Alert>
          )}

          {!state.loading && !state.error && state.pitches.length === 0 && (
            <EmptyState title="No pitches yet">
              <p className="muted">Register your first pitch with the form.</p>
            </EmptyState>
          )}

          {!state.loading && state.pitches.length > 0 && (
            <ul className="owned-list">
              {state.pitches.map((pitch) => (
                <li key={pitch.id}>
                  <OwnedPitch pitch={pitch} onSaved={state.replace} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <aside className="panel" aria-labelledby="register-heading">
          <h2 className="panel__title" id="register-heading">
            Register a pitch
          </h2>
          <form className="stack" onSubmit={state.register}>
            <div className="field">
              <label htmlFor="pitch-name">Pitch name</label>
              <input
                id="pitch-name"
                type="text"
                required
                maxLength={80}
                placeholder="Moda Halı Saha"
                value={state.name}
                onChange={(e) => state.setName(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="pitch-price">Weekday base price (TL per hour)</label>
              <input
                id="pitch-price"
                type="number"
                inputMode="decimal"
                required
                min="1"
                step="0.01"
                placeholder="1000"
                value={state.price}
                onChange={(e) => state.setPrice(e.target.value)}
              />
            </div>
            {state.message && (
              <Alert kind={state.message.kind} onDismiss={state.dismissMessage}>
                {state.message.text}
              </Alert>
            )}
            <button type="submit" className="btn btn--primary btn--block" disabled={state.submitting}>
              {state.submitting ? (
                <>
                  <Spinner /> Registering…
                </>
              ) : (
                "Register pitch"
              )}
            </button>
          </form>
        </aside>
      </div>
    </>
  );
}

function OwnedPitch({ pitch, onSaved }: { pitch: Pitch; onSaved: (pitch: Pitch) => void }) {
  const editor = usePriceEditor(pitch, onSaved);
  const inputId = `price-${pitch.id}`;

  return (
    <article className="owned" aria-labelledby={`owned-${pitch.id}`}>
      <div className="owned__head">
        <h3 className="owned__name" id={`owned-${pitch.id}`}>
          {pitch.name}
        </h3>
        <p className="owned__price">
          {formatPrice(pitch.hourly_price)} <span className="muted">/ hour, weekday base</span>
        </p>
      </div>
      <form className="owned__form" onSubmit={editor.save}>
        <div className="field">
          <label htmlFor={inputId}>New base price (TL)</label>
          <input
            id={inputId}
            type="number"
            inputMode="decimal"
            required
            min="1"
            step="0.01"
            value={editor.price}
            onChange={(e) => editor.setPrice(e.target.value)}
          />
        </div>
        <button type="submit" className="btn btn--secondary" disabled={editor.saving || editor.unchanged}>
          {editor.saving ? (
            <>
              <Spinner /> Saving…
            </>
          ) : (
            "Update price"
          )}
        </button>
        <a className="btn btn--ghost" href={links.pitch(pitch.id)}>
          See free hours <span className="visually-hidden">at {pitch.name}</span>
        </a>
      </form>
      {editor.message && (
        <Alert kind={editor.message.kind} onDismiss={editor.dismissMessage}>
          {editor.message.text}
        </Alert>
      )}
    </article>
  );
}
