import { useCards } from "../../controllers/useCards";
import { links } from "../../controllers/useRoute";
import { useWallet } from "../../controllers/useWallet";
import { CardsPanel } from "../components/CardsPanel";
import { Alert, Loading } from "../components/Feedback";
import { TopUpForm } from "../components/TopUpForm";
import { TransactionList } from "../components/TransactionList";
import { formatPrice } from "../format";

export function WalletPage({ topUp }: { topUp: number | null }) {
  const wallet = useWallet();
  const cards = useCards();

  return (
    <>
      <header className="page-header">
        <p className="eyebrow">Wallet</p>
        <h1>Balance and cards</h1>
        <p className="muted">Top up from a saved card, then pay reservations from your balance in one click.</p>
      </header>

      {topUp && (
        <Alert kind="info" title="Top up to finish your booking">
          We filled in the missing {formatPrice(topUp)}. After topping up, go back to{" "}
          <a href={links.reservations}>My reservations</a> and press <em>Pay from balance</em>.
        </Alert>
      )}

      <div className="wallet-layout">
        <div className="stack">
          <section className="balance" aria-labelledby="balance-heading">
            <h2 className="balance__label" id="balance-heading">
              Current balance
            </h2>
            {wallet.balance === null && wallet.loading && <Loading label="Loading balance…" />}
            {wallet.balance !== null && (
              <p className="balance__amount" aria-live="polite">
                {formatPrice(wallet.balance)}
              </p>
            )}
            {wallet.error && <Alert kind="error">{wallet.error}</Alert>}
          </section>

          <section className="panel" aria-labelledby="topup-heading">
            <h2 className="panel__title" id="topup-heading">
              Top up
            </h2>
            {cards.loading ? (
              <Loading label="Loading your cards…" />
            ) : (
              <TopUpForm cards={cards.cards} initialAmount={topUp} idPrefix="wallet-topup" />
            )}
          </section>

          <section className="panel" aria-labelledby="txn-heading">
            <h2 className="panel__title" id="txn-heading">
              Recent transactions
            </h2>
            <TransactionList entries={wallet.entries} />
          </section>
        </div>

        <CardsPanel cards={cards} />
      </div>
    </>
  );
}
