import { useEffect, type MouseEvent, type ReactNode } from "react";

import { useAuth } from "../controllers/useAuth";
import { currentHash, links, navigate, useRoute, type Route } from "../controllers/useRoute";
import { useServerWake } from "../controllers/useServerWake";
import { Loading } from "./components/Feedback";
import { NavBar } from "./components/NavBar";
import { WakeBanner } from "./components/WakeBanner";
import { LoginPage } from "./pages/LoginPage";
import { MyPitchesPage } from "./pages/MyPitchesPage";
import { MyReservationsPage } from "./pages/MyReservationsPage";
import { WalletPage } from "./pages/WalletPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { PitchDetailPage } from "./pages/PitchDetailPage";
import { PitchListPage } from "./pages/PitchListPage";

function skipToContent(event: MouseEvent<HTMLAnchorElement>) {
  event.preventDefault();
  document.getElementById("main")?.focus();
}

export function App() {
  const route = useRoute();
  const waking = useServerWake();

  return (
    <>
      <a className="skip-link" href="#main" onClick={skipToContent}>
        Skip to content
      </a>
      <NavBar route={route} />
      {waking && <WakeBanner />}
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
      return (
        <SignedIn>
          <MyReservationsPage />
        </SignedIn>
      );
    case "myPitches":
      return (
        <SignedIn>
          <MyPitchesPage />
        </SignedIn>
      );
    case "wallet":
      return (
        <SignedIn>
          <WalletPage key={route.topUp ?? "wallet"} topUp={route.topUp} />
        </SignedIn>
      );
    case "login":
      return <LoginRoute next={route.next} />;
    case "notFound":
      return <NotFoundPage />;
  }
}

function SignedIn({ children }: { children: ReactNode }) {
  const auth = useAuth();
  if (auth.status === "loading") return <Loading label="Checking your session…" />;
  if (!auth.signedIn) return <LoginPage expired={auth.expired} onSignedIn={() => undefined} next={currentHash()} />;
  return <>{children}</>;
}

function LoginRoute({ next }: { next: string | null }) {
  const auth = useAuth();
  const target = next ?? links.reservations;

  useEffect(() => {
    if (auth.signedIn) navigate(target);
  }, [auth.signedIn, target]);

  if (auth.status === "loading") return <Loading label="Checking your session…" />;
  if (auth.signedIn) return <Loading label="Signed in, taking you back…" />;
  return <LoginPage expired={auth.expired} onSignedIn={() => undefined} next={target} />;
}
