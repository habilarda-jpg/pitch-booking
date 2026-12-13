# Domain model and bounded contexts (M6)

This document describes the domain of the halı saha booking system: its entities, value
objects and aggregates, the bounded contexts we found, the evidence that the boundaries
between them are real, and how the contexts are mapped to each other. Sprint B found two
contexts (Booking and Payment). Adding login (ADR 0004) made a third one explicit:
**Identity**, owned by Supabase Auth (section 2 and 3).

## 1. Building blocks

### Entities

| Entity | Identity | Lives in | Notes |
|---|---|---|---|
| `Pitch` | `id` | Booking | Name, owner (`UserId`), base hourly price. Only the owner may change the price (`Pitch.change_price`, `Pitch.is_owned_by`). |
| `Reservation` | `id` | Booking | Pitch, customer (`UserId` + e-mail from the token), start, hours, price, payment reference, `created_at`, `expires_at`, lifecycle state. Only its customer may see, pay or cancel it (`Reservation.belongs_to`). |
| `Card` | `card_id` | Payment | A saved card of one user: opaque bank token, brand, last four digits, expiry. **No card number** (tokenized, ADR 0005). |
| `Wallet` | `user_id` | Payment | One per user. Its balance is the sum of its ledger entries. |
| `LedgerEntry` | `entry_id` | Payment | Immutable: `TOP_UP` (+), `PAYMENT` (−) or `REFUND` (+), amount in kuruş, reference, idempotency key, time. |
| User | `sub` (UUID) | Identity (Supabase Auth) | E-mail, password hash, sessions. **Not modelled in our code**: Booking only holds its id. |

### Value objects

| Value object | Lives in | Why it is a value object |
|---|---|---|
| `Slot` | Booking | A one-hour window `(pitch_id, start)` with a price and an `available` flag. Two slots with the same pitch and start are the same slot; it has no identity or lifecycle of its own and is regenerated for every request (`SlotFactory`). |
| `OpeningHours` | Booking | `09:00–24:00`, immutable, compared by value. |
| `ReservationStatus` / `ReservationState` | Booking | `PENDING`, `CONFIRMED`, `CANCELLED`, `EXPIRED` (State pattern). |
| Price (`Decimal` TL) | Booking | Always quantised to 0.01 TL by `PriceCalculator`. |
| Amount (`int` kuruş) | Payment | 1 TL = 100 kuruş; integers avoid rounding in the payment ledger. |
| Card number | Payment | Validated (16 digits) once, turned into a bank token and dropped; never stored, logged or returned, and never seen by Booking. |
| Masked card (`•••• 4242`) | Payment | What the user sees of a saved card. |
| `UserId` | Booking | Opaque string (a Supabase user UUID). Booking compares it for equality and stores it; it never looks inside. Defined in `domain/user.py`. |
| `AuthenticatedUser(user_id, email)` | Booking (application layer) | What the `TokenVerifier` port returns for a verified token; the only way a user enters a use case. |

### Aggregates

- **Reservation aggregate** (root: `Reservation`). The reservation is the consistency
  boundary for a booking: it owns its state machine (`PendingState → ConfirmedState →
  CancelledState`, and `ExpiredState` for unpaid holds) and the rule *"an active
  reservation blocks its hours"* (`Reservation.overlaps`). The use case
  `ReservationService.create_reservation` asks every active reservation of the pitch
  whether it overlaps before saving the new one, so **no two active reservations of the same
  pitch can overlap**. With a shared database this check and the insert run in one
  transaction that locks the pitch row (`UnitOfWork.locking_pitch`), and a database
  exclusion constraint backs it up (ADR 0004). Invariants enforced inside the aggregate: whole-hour start, 1–3
  hours, inside opening hours (via `ReservationFactory`), only valid state transitions,
  never confirmed without a payment reference.
- **Pitch aggregate** (root: `Pitch`). Small on purpose: name, owner and base price, with
  the invariant *"only the owner changes the price and the price is positive"*. Reservations
  refer to a pitch **by id**, not by object reference, so the two aggregates are saved
  independently.
- **Wallet aggregate** (root: `Wallet`, in the Payment context, with its `LedgerEntry`s).
  Invariants: *the balance equals the sum of the entries and is never negative*; *a payment
  larger than the balance is refused* (`InsufficientBalanceError`); *top-ups stay within
  10–20,000 TL*; *a refund never exceeds what was paid under that reference*; *one
  idempotency key = at most one entry*. Every write runs under one lock per wallet, so
  concurrent debits cannot both pass the balance check (ADR 0005).
- **Card** (Payment context) is a small separate aggregate owned by one user and
  referenced by `card_id` from top-up entries.

`Slot` is not an aggregate: it is derived on the fly from a `Pitch`, the date, the pricing
strategies and the active reservations (`AvailabilityService.slots_for_day`).

## 2. Bounded contexts

```
                       ┌──────────── Identity context (Supabase Auth) ────────────┐
                       │ User, e-mail, password, session, refresh, JWT access     │
                       │ token (sub, email, aud, exp), signing keys (JWKS)        │
                       └─────────────────────────────┬────────────────────────────┘
                                                     │ ACL: TokenVerifier (conformist)
                                                     ▼
┌───────────────────────── Booking context ─────────────────────────┐        ┌──────────── Payment context ────────────┐
│ Pitch, Slot, OpeningHours, PricingStrategy (normal/peak/weekend), │        │ Card (token), Wallet, LedgerEntry,      │
│ Reservation + State, ReservationFactory, overlap rule,            │  ACL   │ idempotency key, approve/decline,       │
│ pending hold expiry, notifications (e-mail, audit)                │◀──────▶│ transaction ledger                      │
│ money: Decimal TL · "reference" = reservation · user = UserId     │        │ money: int kuruş · "reference" = text   │
└───────────────────────────────────────────────────────────────────┘        └─────────────────────────────────────────┘
```

### Booking context

Pitches, opening hours, hourly slots, tariffs and reservations: *who plays where and when,
and for how much*. Its language is the language of the pitch owner and the players.

### Payment context

Money: saved cards (tokenized), the user's wallet and its ledger (top-ups from a card,
payments, refunds), approvals and declines, balance rules and idempotency. It knows
nothing about pitches, hours or tariffs; to Payment a reservation is just a text
reference on a ledger entry. It knows users only by the `UserId` in a verified token
(from the browser) or passed by Booking (service to service).

### Identity context

Who someone is: user accounts, e-mail addresses, passwords, sign-up confirmation,
sessions and their refresh, and the signed access tokens that prove a session. We do not
build this context; **Supabase Auth owns it**. Its language is accounts and tokens, not
pitches or payments, and it changes for its own reasons (password rules, e-mail
confirmation, social login, multi-factor authentication) without any change to Booking.

To Booking, a user is only:

- a **`UserId`** (the token's `sub`, a UUID), stored as `Pitch.owner_id` and
  `Reservation.customer_id`; and
- the **e-mail** in the token, copied onto the reservation for confirmation e-mails.

Booking never stores passwords, never asks Supabase for a profile, and never takes a user
id or e-mail from a request body. Payment, too, conforms to Identity through its own
`TokenVerifier` adapter, because the browser calls it directly for cards and the wallet.

### Evidence that the boundary is real

Each context has changes that touch **only** that context:

| Change | Booking | Payment |
|---|---|---|
| A holiday tariff (e.g. ×2 on 29 Ekim) | new `PricingStrategy` class | unchanged: it still receives an amount |
| New opening hours (08:00–02:00 in summer) | `OpeningHours`, `SlotFactory` | unchanged |
| Longer reservations or a pending-hold timeout | `ReservationFactory`, `ReservationState` | unchanged |
| Refunds | one call on cancel (`PaymentGateway.refund`) | new `REFUND` entry type and refund rule in the `Wallet` |
| Wallet rules: new top-up limits, a maximum balance, a bonus on large top-ups, expiring credit | unchanged: Booking still asks "pay this amount" and gets *paid* or *insufficient balance* | constants and methods in `domain/wallet.py` only |
| Save cards / a new card brand | unchanged | `Card`, `FakeBank.tokenize` |
| 3-D Secure / a new bank / a new card rule | unchanged | new flow inside Payment |
| Fraud limits per card | unchanged | new rule inside Payment |
| Sign in with Google, multi-factor auth, password reset | unchanged (still receives a verified `UserId` + e-mail) | unchanged (Identity changes, inside Supabase) |
| Move from Supabase Auth to another OIDC provider | one new `TokenVerifier` adapter | unchanged |

The same concept is also **modelled differently** on each side, which is the classic sign
of two contexts:

- **Money:** Booking uses `Decimal` Turkish lira with two decimals (`1560.00`) because
  tariffs multiply prices (×1.3, ×1.5). Payment uses an integer number of **kuruş**
  (`156000`), the way banks and card schemes represent amounts, so the ledger never rounds.
- **"Reference":** in Booking a reference is a *reservation*, an object with a lifecycle.
  In Payment the `reference` is only an opaque description string (`reservation-7`) and the
  `Idempotency-Key` is a de-duplication key; Payment never looks inside either.
- **Status:** Booking's `CONFIRMED` means "the hour is yours". Payment's `PAYMENT` entry
  means "the wallet was debited". Booking turns one into the other.
- **Not enough money:** for Booking it is a reason to keep the hold `PENDING`
  (`InsufficientBalanceError` with TL amounts). For Payment it is a wallet rule with kuruş
  amounts and its own error code.

## 3. Context map

```
  Identity context (Supabase Auth) ──(upstream, Conformist)──▶  Booking context (downstream)
                                                                   │
                                                                   └─ ACL: TokenVerifier port +
                                                                      SupabaseTokenVerifier / DevTokenVerifier

  Payment context  ──(upstream, Supplier)──▶  Booking context (downstream, Customer)
                                                  │
                                                  └─ Anti-Corruption Layer:
                                                     PaymentGateway port + gateway adapter
```

- **Identity → Booking: Conformist, behind an ACL.** Identity is upstream and Booking is
  downstream: Booking depends on Supabase's users and tokens, never the other way round.
  We cannot negotiate Supabase's model, so Booking **conforms** to it: a user is the
  token's `sub` and `email`, and a valid token is one signed by the project's keys with
  `aud = authenticated`. The conformity is contained in one place, the
  **`TokenVerifier` port** (`application/ports.py`). `SupabaseTokenVerifier` checks the
  JWT signature (JWKS or legacy secret), expiry, audience and issuer and translates the
  claims into an `AuthenticatedUser(user_id, email)`; `DevTokenVerifier` does the same
  for local `dev:<email>` tokens. Domain and application code never see a JWT. The
  browser talks to Identity directly (sign-up, sign-in, refresh via `supabase-js` in
  `frontend/src/models/`) and only forwards the access token.
- **Storage is not a context.** Supabase also hosts the database, but Postgres is an
  infrastructure choice behind the repository ports. Each service owns its own schema
  (`booking`, `payment`), so sharing a database server does not merge the Booking and
  Payment contexts (ADR 0004).
- **Customer/Supplier.** Payment is the **upstream supplier**: it publishes a versioned
  contract (`POST /v1/payments`, see `docs/api/payment-service.md`) and does not depend on
  Booking. Booking is the **downstream customer**: it needs payments to confirm
  reservations, and it adapts to Payment's contract, not the other way round.
- **Anti-Corruption Layer.** Booking never uses Payment's model directly. The application
  layer only knows the port `PaymentGateway.pay(user_id, amount: Decimal, reference)` and
  `refund(...)` (`charge(amount, card_number, reference)` before ADR 0005). The gateway
  adapter in `infrastructure/` is the ACL: it converts TL to kuruş, builds the idempotency
  keys, adds the service token, calls Payment and translates Payment's answers
  (`code: "INSUFFICIENT_BALANCE"` with kuruş amounts) into Booking's own errors
  (`InsufficientBalanceError` with TL amounts). In Sprint A this adapter wrapped the
  in-process FakeBank SDK; from M7 on it is `HttpPaymentGateway`. Moving from card charges
  to the wallet changed the port and the adapter, but no Booking domain rule.
- **The browser is a second client of Payment.** The SPA calls Payment's card and wallet
  endpoints directly with the user's token, so card numbers never pass through Booking.
  Booking and the browser use different parts of Payment's API, with different
  authentication (service token vs. user token).

## 4. Ubiquitous language

| Term | Meaning |
|---|---|
| **Halı saha** | An artificial-turf 5–7-a-side football pitch rented by the hour. |
| **Pitch** | One rentable field, with an owner and a base hourly price. |
| **Pitch owner** | The signed-in user who registered a pitch. Only they may change its price. |
| **Customer / player** | A signed-in user who books; identified by their `UserId`, with the e-mail from their account. |
| **User / account** (Identity context) | A Supabase Auth account: e-mail + password. Booking only knows its id. |
| **Access token** | Short-lived JWT issued by Supabase Auth after sign-in; the SPA sends it as `Authorization: Bearer …`. |
| **Development login** | Local-only stand-in for Supabase Auth: the token `dev:<email>` signs you in as that e-mail. Refused when `APP_ENV=production`. |
| **Opening hours** | 09:00–24:00 every day. |
| **Slot** | One whole hour on one pitch on one date, with its price and availability. |
| **Base price** | The pitch's hourly price on weekdays 09–18. |
| **Peak hour** | Weekday hours 18:00–24:00, priced at base × 1.3. |
| **Weekend price** | Saturday and Sunday, base × 1.5 all day. |
| **Tariff** | One pricing rule (`PricingStrategy`); the first one that applies to an hour wins. |
| **Reservation** | A booking of 1–3 consecutive slots on one pitch. |
| **Pending hold** | A new, unpaid reservation (`PENDING`). It blocks its slots for 15 minutes so the customer can pay. |
| **Hold deadline** | `expires_at` = creation time + 15 minutes. |
| **Expired** | A pending hold whose deadline passed without payment. It no longer blocks the slots and cannot be paid. |
| **Confirmed** | Paid; the slots are the customer's. |
| **Cancelled** | Released by the customer; the slots are free again. |
| **Double booking** | Two active reservations overlapping on the same pitch; the system must never allow it. |
| **Wallet / balance** (Payment context) | A user's prepaid money, in kuruş; the sum of their ledger entries. |
| **Ledger entry** | One immutable movement: top-up (+), payment (−) or refund (+). |
| **Top-up** | Moving money from a saved card into the wallet; the card can be declined. |
| **Payment** (Payment context) | A wallet debit for a reservation (`reference = reservation-{id}`). |
| **Refund** | Money returned to the wallet when a paid reservation is cancelled. |
| **Insufficient balance** | The wallet holds less than the booking costs (HTTP 402); nothing is debited and the reservation stays pending. |
| **Saved card / card token** | A card the user stored. Payment keeps an opaque bank token and the last four digits, never the number. |
| **Kuruş** | 1/100 of a Turkish lira; Payment's unit of money. |
| **Idempotency key** | A key sent with a top-up, payment or refund so a repeated request returns the first result instead of moving money twice. |
| **Decline** | The bank refused the saved card during a top-up (HTTP 402); the balance is unchanged. |
