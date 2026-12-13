import { links } from "../../controllers/useRoute";
import type { Pitch } from "../../models/types";
import { formatPrice } from "../format";

export function PitchCard({ pitch }: { pitch: Pitch }) {
  return (
    <article className="pitch-card">
      <div className="pitch-card__field" aria-hidden="true">
        <span className="pitch-card__halfway" />
        <span className="pitch-card__circle" />
        <span className="pitch-card__box pitch-card__box--left" />
        <span className="pitch-card__box pitch-card__box--right" />
        <span className="pitch-card__number">{String(pitch.id).padStart(2, "0")}</span>
      </div>
      <div className="pitch-card__body">
        <h3 className="pitch-card__name">{pitch.name}</h3>
        <p className="pitch-card__price">
          <span className="pitch-card__amount">{formatPrice(pitch.hourly_price)}</span>
          <span className="pitch-card__unit"> / hour, weekday base</span>
        </p>
        <a className="btn btn--primary btn--block" href={links.pitch(pitch.id)}>
          See free hours <span aria-hidden="true">→</span>
          <span className="visually-hidden"> at {pitch.name}</span>
        </a>
      </div>
    </article>
  );
}
