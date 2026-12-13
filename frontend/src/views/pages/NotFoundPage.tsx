import { links } from "../../controllers/useRoute";
import { EmptyState } from "../components/Feedback";

export function NotFoundPage() {
  return (
    <EmptyState title="Page not found">
      <a className="btn btn--primary" href={links.pitches}>
        Back to pitches
      </a>
    </EmptyState>
  );
}
