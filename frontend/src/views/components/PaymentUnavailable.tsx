import { formatTime } from "../format";
import { Spinner } from "./Feedback";

interface PaymentUnavailableProps {
  message: string;
  expiresAt: string;
  retrying: boolean;
  onRetry: () => void;
}

export function PaymentUnavailable({ message, expiresAt, retrying, onRetry }: PaymentUnavailableProps) {
  return (
    <div className="outage" role="alert">
      <div className="outage__body">
        <p className="outage__title">Payments are temporarily unavailable</p>
        <p>{message}.</p>
        <p>
          Nothing was charged and your slot is still held until <strong>{formatTime(expiresAt)}</strong>.
        </p>
      </div>
      <button type="button" className="btn btn--dark" onClick={onRetry} disabled={retrying}>
        {retrying ? (
          <>
            <Spinner /> Trying again…
          </>
        ) : (
          "Try payment again"
        )}
      </button>
    </div>
  );
}
