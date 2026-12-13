import { useHoldTimer } from "../../controllers/useHoldTimer";
import { formatCountdown, formatTime } from "../format";

interface HoldTimerProps {
  expiresAt: string;
  onExpired: () => void;
}

export function HoldTimer({ expiresAt, onExpired }: HoldTimerProps) {
  const { secondsLeft, fractionLeft, urgent } = useHoldTimer(expiresAt, true, onExpired);

  return (
    <div className={`hold ${urgent ? "hold--urgent" : ""}`}>
      <div className="hold__text">
        <span className="hold__label">Slot held for you until {formatTime(expiresAt)}</span>
        <span className="hold__countdown" aria-hidden="true">
          {formatCountdown(secondsLeft)}
        </span>
      </div>
      <div
        className="hold__bar"
        role="progressbar"
        aria-label="Time left to pay"
        aria-valuemin={0}
        aria-valuemax={15}
        aria-valuenow={Math.ceil(secondsLeft / 60)}
        aria-valuetext={`${Math.ceil(secondsLeft / 60)} minutes left, pay before ${formatTime(expiresAt)}`}
      >
        <span className="hold__fill" style={{ transform: `scaleX(${fractionLeft})` }} />
      </div>
    </div>
  );
}
