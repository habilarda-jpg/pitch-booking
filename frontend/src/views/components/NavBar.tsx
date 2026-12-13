import { useAuth } from "../../controllers/useAuth";
import { useWallet } from "../../controllers/useWallet";
import { formatPrice } from "../format";
import { currentHash, links, type Route } from "../../controllers/useRoute";
import { Logo } from "./Logo";

export function NavBar({ route }: { route: Route }) {
  const auth = useAuth();
  const wallet = useWallet();
  const current = (active: boolean) => (active ? "page" : undefined);

  return (
    <header className="topbar">
      <div className="topbar__inner">
        <a className="brand" href={links.pitches}>
          <Logo />
          <span className="brand__name">
            Pitch<span className="brand__accent">Booking</span>
          </span>
        </a>
        <nav aria-label="Main" className="topbar__nav">
          <ul className="nav">
            <li>
              <a
                className="nav__link"
                href={links.pitches}
                aria-current={current(route.name === "pitches" || route.name === "pitch")}
              >
                Pitches
              </a>
            </li>
            <li>
              <a className="nav__link" href={links.reservations} aria-current={current(route.name === "reservations")}>
                My reservations
              </a>
            </li>
            <li>
              <a className="nav__link" href={links.myPitches} aria-current={current(route.name === "myPitches")}>
                My pitches
              </a>
            </li>
            <li>
              <a className="nav__link" href={links.wallet()} aria-current={current(route.name === "wallet")}>
                Wallet
                {auth.signedIn && wallet.balance !== null && (
                  <span className="nav__balance">
                    <span className="visually-hidden">, balance </span>
                    {formatPrice(wallet.balance)}
                  </span>
                )}
              </a>
            </li>
          </ul>
          <div className="account" aria-label="Account">
            {auth.signedIn && (
              <>
                <span className="account__email" title={auth.email ?? undefined}>
                  <span className="visually-hidden">Signed in as </span>
                  {auth.email}
                </span>
                <button type="button" className="account__button" onClick={auth.signOut}>
                  Sign out
                </button>
              </>
            )}
            {auth.status === "signedOut" && route.name !== "login" && (
              <a className="account__button account__button--primary" href={links.login(currentHash())}>
                Sign in
              </a>
            )}
          </div>
        </nav>
      </div>
    </header>
  );
}
