import type { MouseEvent } from "react";

import { useRoute, type Route } from "../controllers/useRoute";
import { useSavedReservationCount } from "../controllers/useSavedReservationCount";
import { NavBar } from "./components/NavBar";
import { MyReservationsPage } from "./pages/MyReservationsPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { PitchDetailPage } from "./pages/PitchDetailPage";
import { PitchListPage } from "./pages/PitchListPage";

function skipToContent(event: MouseEvent<HTMLAnchorElement>) {
  event.preventDefault();
  document.getElementById("main")?.focus();
}

export function App() {
  const route = useRoute();
  const reservationCount = useSavedReservationCount();

  return (
    <>
      <a className="skip-link" href="#main" onClick={skipToContent}>
        Skip to content
      </a>
      <NavBar route={route} reservationCount={reservationCount} />
      <main id="main" className="container" tabIndex={-1}>
        <Page route={route} />
      </main>
      <footer className="footer">
        <div className="container footer__inner">
          <span>PitchBooking · course project</span>
          <span>Payments are simulated by a separate payment service</span>
        </div>
      </footer>
    </>
  );
}

function Page({ route }: { route: Route }) {
  switch (route.name) {
    case "pitches":
      return <PitchListPage />;
    case "pitch":
      return <PitchDetailPage key={route.pitchId} pitchId={route.pitchId} />;
    case "reservations":
      return <MyReservationsPage />;
    case "notFound":
      return <NotFoundPage />;
  }
}
