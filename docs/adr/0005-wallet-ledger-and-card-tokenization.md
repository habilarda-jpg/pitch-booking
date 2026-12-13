# ADR 0005 – Wallet ledger and card tokenization in the Payment service

- **Status:** Accepted
- **Date:** 2026-12-13
- **Module:** extends M6 (Payment context), M7 (service API), M8 (consistency and resilience)
- **Related:** ADR 0002 (Payment service), ADR 0003 (resilience), ADR 0004 (Supabase, Identity)

## Context

Until now a customer typed a full card number into every reservation, the booking API
forwarded it to `POST /v1/payments`, and the Payment service charged it through the
mock bank. That had three problems:

- **Card numbers travelled through Booking** on every payment, although Booking has no
  business seeing them (ADR 0002 split Payment out precisely to isolate card data).
- **No saved payment method.** Every payment needed the full number again.
- **No refunds.** Cancelling a confirmed reservation freed the slot but kept the money.

The new requirement: a signed-in user **saves cards**, **tops up a wallet balance** from a
saved card, and **pays reservations from the wallet**. A payment with too little balance
must be refused with a clear *insufficient balance* message, and cancelling a paid
reservation must refund it. It is still a mock: only the documented test cards, no real
payment provider.

Forces:

1. A balance is money. It must never go negative, never be debited twice for the same
   reservation, and it must be possible to explain every balance from its history.
2. Two payments for the same user can arrive at the same time (two tabs, a retry racing
   the first attempt, two Booking instances).
3. Booking should not learn about cards or balances. It only needs "paid" or "not
   enough money", and the amounts for the error message.
4. Everything has to keep working in both modes: in memory with dev login, and on
   Supabase.

## Decision

### Cards are tokenized; the number never stays

`POST /v1/cards` takes `{card_number, holder_name, expiry_month, expiry_year}`. The
mock bank (`FakeBank.tokenize`) validates the number (16 digits, the existing rule) and
the expiry date and returns an **opaque token**. The Payment service stores only
`card_id`, `token`, `brand`, `last4`, expiry and `user_id` (`payment.cards`). The full
number is **never stored, logged or returned**:

- it is not a field of the `Card` entity;
- the payment service replaces FastAPI's validation-error handler so a rejected card
  number is not echoed back in the `422` body;
- an architecture test fails if an adapter in `payment_service/infrastructure/`
  mentions `card_number` or uses logging or `print`.

A real provider keeps a token vault (token → card) on its side. Our mock bank has no
storage, so it writes the test outcome into the token itself (`tok_ok_…` /
`tok_dec_…` plus 24 random hex digits). That is enough to decline `…0002` cards on
top-up, it survives restarts, and it still contains no part of the card number.
Holder names are only checked, not stored.

### The wallet is an append-only ledger

Each user has one **`Wallet`** aggregate. Its balance is the **sum of immutable ledger
entries** in integer kuruş:

| Entry | Sign | Created by |
|---|---|---|
| `TOP_UP` | + | `POST /v1/wallet/top-ups`, after the mock bank approved the charge on the saved card |
| `PAYMENT` | − | `POST /v1/payments` (Booking pays a reservation) |
| `REFUND` | + | `POST /v1/refunds` (Booking cancels a paid reservation) |

Entries are never updated or deleted: a correction is a new entry. In Postgres a trigger
rejects `UPDATE` and `DELETE` on `payment.wallet_entries`. The `Wallet` aggregate holds
the rules: top-ups between 10 TL and 20,000 TL and at most 100,000 TL held
(`MIN_TOP_UP_KURUS`, `MAX_TOP_UP_KURUS`, `MAX_BALANCE_KURUS`, all in
`domain/wallet.py`); a payment larger than the balance raises
`InsufficientBalanceError(balance, required)`; a refund can never exceed what was paid
under the same reference minus what was already refunded.

In Postgres, `payment.wallets.balance_kurus` caches the sum of the entries. It is updated
in the **same transaction** as each insert, and it carries a `CHECK (balance_kurus >= 0)`.
The integration tests check that the cached balance equals the sum of the entries.

### Atomic debit

Every write (top-up, payment, refund) runs through `WalletService._write` in this order:

1. `WalletLedger.locked_wallet(user_id)` opens one critical section per user. In memory
   this is a per-user lock. In Postgres it is a transaction that creates the wallet row if
   needed and then takes `SELECT … FOR UPDATE` on it.
2. Under that lock: look up the `Idempotency-Key` (replay or conflict), apply the domain
   rule to the locked balance, insert the entry, and update the cached balance.
3. Commit.

Two concurrent debits therefore run one after the other: the second one sees the first
one's result and gets `402 INSUFFICIENT_BALANCE` if the money is gone. Because the update
is relative (`balance_kurus = balance_kurus + delta`) and checked by the database, even a
bug that skipped the lock could not drive a balance negative. That error is mapped back
to `InsufficientBalanceError`. Tests fire 10 concurrent 300 TL payments at a 1,000 TL
wallet (in memory) and 8 at two connection pools (Postgres, opt-in). Exactly 3 succeed,
and the balance ends at 100 TL.

**Idempotency:** a key is unique per user (`unique (user_id, idempotency_key)`). The same
key and the same request returns the original entry (`Idempotent-Replayed: true`) and
never debits twice. The same key with a different request returns `409
IDEMPOTENCY_CONFLICT`. Failed attempts (declined, insufficient) do not bind the key, so
the user can top up and retry the same reservation. Booking uses `reservation-{id}` for
payments and `refund-reservation-{id}` for refunds. The SPA generates one key per top-up
attempt and reuses it if the request has to be resent.

### Who calls what

- **The browser calls the Payment service directly** for cards, wallet and top-ups,
  using the same Supabase access token it sends to Booking. The Payment service verifies
  the token itself, with its own `TokenVerifier` adapter (Supabase or dev fallback, same
  rules as ADR 0004). It therefore needs `SUPABASE_URL` and `ALLOWED_ORIGINS` too.
  Routing card numbers through Booking would put them back in the service that must not
  see them, and would make Booking a proxy for a context it does not own.
- **Booking → Payment is service-to-service.** `POST /v1/payments` and `POST /v1/refunds`
  carry `{user_id, amount_kurus, reference}` and the header `X-Internal-Token`. The value
  must match `INTERNAL_SERVICE_TOKEN` on both sides and is compared in constant time.
  Booking passes the `user_id` it got from the verified user token. The browser never
  gets the internal token, so a user cannot call these endpoints to debit or refund
  anyone. Without configuration both sides fall back to a documented development token.
  With `APP_ENV=production` both services refuse to start unless a real token is set.
- **Booking's port changed** from `charge(amount, card_number, reference)` to
  `pay(user_id, amount, reference)` and `refund(user_id, amount, reference)`. Both
  methods go through the same decorators: 1 s timeout per attempt, retry inside a 3 s
  budget (only on transport errors, 5xx and a rejected service token, never on 402),
  and the circuit breaker. A `402 INSUFFICIENT_BALANCE` becomes the domain error
  `InsufficientBalanceError`. Booking returns it as **402** with
  `{code, detail, balance, required}`, and the reservation stays `PENDING` with its hold
  timer running.
- **Refund on cancel.** Cancelling a `CONFIRMED` reservation first calls `refund`. If
  Payment is unavailable the cancel returns **503** and the reservation stays
  `CONFIRMED`. As in ADR 0003 we prefer consistency: we do not free the slot until the
  money is back. The idempotent refund key makes the user's retry safe.

## Consequences

**Positive**

- Card numbers no longer reach Booking, and the Payment service keeps only a token and
  the last four digits.
- Every balance is explainable: it equals the sum of its entries, and the history is
  shown to the user.
- No double debit and no negative balance, under retries and concurrency, in both
  storage modes.
- Paying is one click, and the *insufficient balance* path has a precise message with
  both amounts.
- Cancelling a paid booking gives the money back automatically.
- Booking's model barely changed. The ACL (`HttpPaymentGateway`) absorbed the new
  contract, and wallet rules live only in Payment.

**Negative and trade-offs**

- **Breaking contract change.** `POST /v1/payments` changed its body and meaning (card
  charge → wallet debit) but kept `/v1`. That is acceptable because Booking is the only
  internal client and both deploy together, but it breaks the versioning rule written in
  the contract (a breaking change should get `/v2`). The contract records this.
- **Payment now has a public face.** It verifies user tokens, serves CORS, and must be
  configured with Supabase and allowed origins, on top of the internal token. That means
  more configuration and more attack surface. In return, card data never touches Booking.
- **A shared secret is weak service authentication.** It does not rotate by itself, and
  anyone who has it can debit any wallet. mTLS or signed service tokens would be stronger
  but are out of scope for a free-plan course project.
- **Per-user serialisation.** All writes of one user's wallet are serialised. That is
  fine for one person's traffic but would be a hot spot for a shared business wallet.
- **Cached balance.** `payment.wallets.balance_kurus` duplicates information from the
  ledger. Keeping it in the same transaction and checking it against the entry sum in
  tests limits the risk.
- **Orphan cases remain.** A top-up whose bank charge succeeded but whose response was
  lost is retried with the same key and recorded once. A refund attempted after a
  reservation expired is not possible because expired reservations were never paid.
- **The mock bank token encodes the test outcome.** That is a mock shortcut. A real
  provider token is opaque, and the outcome is only known when the charge is made.
- The old `payment.payments` table is dropped by migration `0003`. Card charges made
  before this change are not migrated into the ledger (there is no production data yet).
