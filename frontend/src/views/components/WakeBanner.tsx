import { Spinner } from "./Feedback";

export function WakeBanner() {
  return (
    <div className="wake" role="status">
      <div className="container wake__inner">
        <Spinner />
        <p>
          <strong>Waking up the server…</strong> The free hosting plan puts the servers to sleep after 15 minutes
          without visitors, so the first request can take up to a minute.
        </p>
      </div>
    </div>
  );
}
