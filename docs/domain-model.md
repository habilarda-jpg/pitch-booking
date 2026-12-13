# Domain model and bounded contexts (M6)

This document describes the domain of the halı saha booking system: its entities, value
objects and aggregates, the two bounded contexts we found, the evidence that the boundary
between them is real, and how the two contexts are mapped to each other.

## 1. Building blocks

### Entities

| Entity | Identity | Lives in | Notes |
|---|---|---|---|
| `Pitch` | `id` | Booking | Name, owner, base hourly price. Only the owner may change the price (`Pitch.change_price`). |
| `Reservation` | `id` | Booking | Pitch, customer e-mail, start, hours, price, payment reference, lifecycle state. |
| `Payment` | `payment_id` | Payment | Amount in kuruş, card (masked), reference, status, idempotency key. |

### Value objects

| Value object | Lives in | Why it is a value object |
|---|---|---|
| `Slot` | Booking | A one-hour window `(pitch_id, start)` with a price and an `available` flag. Two slots with the same pitch and start are the same slot; it has no identity or lifecycle of its own and is regenerated for every request (`SlotFactory`). |
| `OpeningHours` | Booking | `09:00–24:00`, immutable, compared by value. |
| `ReservationStatus` / `ReservationState` | Booking | `PENDING`, `CONFIRMED`, `CANCELLED`, `EXPIRED` (State pattern). |
| Price (`Decimal` TL) | Booking | Always quantised to 0.01 TL by `PriceCalculator`. |
| Amount (`int` kuruş) | Payment | 1 TL = 100 kuruş; integers avoid rounding in the payment ledger. |
| Card number | Payment | Validated (16 digits) and masked; never stored in Booking. |

### Aggregates

- **Reservation aggregate** (root: `Reservation`). The reservation is the consistency
  boundary for a booking: it owns its state machine (`PendingState → ConfirmedState →
  CancelledState`, and `ExpiredState` for unpaid holds) and the rule *"an active
  reservation blocks its hours"* (`Reservation.overlaps`). The use case
  `ReservationService.create_reservation` asks every active reservation of the pitch
  whether it overlaps before saving the new one, so **no two active reservations of the same
  pitch can overlap**. Invariants enforced inside the aggregate: whole-hour start, 1–3
  hours, inside opening hours (via `ReservationFactory`), only valid state transitions,
  never confirmed without a payment reference.
- **Pitch aggregate** (root: `Pitch`). Small on purpose: name, owner and base price, with
  the invariant *"only the owner changes the price and the price is positive"*. Reservations
  refer to a pitch **by id**, not by object reference, so the two aggregates are saved
  independently.
- **Payment aggregate** (root: `Payment`, in the Payment context). Invariant: *"one
  idempotency key = at most one charge"*.

`Slot` is not an aggregate: it is derived on the fly from a `Pitch`, the date, the pricing
strategies and the active reservations (`AvailabilityService.slots_for_day`).

## 2. Bounded contexts

```
┌───────────────────────── Booking context ─────────────────────────┐        ┌──────────── Payment context ────────────┐
│ Pitch, Slot, OpeningHours, PricingStrategy (normal/peak/weekend), │        │ Payment, Card, Amount (kuruş),          │
│ Reservation + State, ReservationFactory, overlap rule,            │  ACL   │ idempotency key, approve/decline,       │
│ pending hold expiry, notifications (e-mail, audit)                │◀──────▶│ transaction ledger                      │
│ money: Decimal TL · "reference" = reservation                     │        │ money: int kuruş · "reference" = text   │
└───────────────────────────────────────────────────────────────────┘        └─────────────────────────────────────────┘
```

### Booking context

Pitches, opening hours, hourly slots, tariffs and reservations: *who plays where and when,
and for how much*. Its language is the language of the pitch owner and the players.

### Payment context

Charging a card for an amount: payments, transactions, cards, approvals and declines,
idempotency. It knows nothing about pitches, hours or tariffs; to Payment a reservation is
just a text reference on a charge.

### Evidence that the boundary is real

Each context has changes that touch **only** that context:

| Change | Booking | Payment |
|---|---|---|
| A holiday tariff (e.g. ×2 on 29 Ekim) | new `PricingStrategy` class | unchanged: it still receives an amount |
| New opening hours (08:00–02:00 in summer) | `OpeningHours`, `SlotFactory` | unchanged |
| Longer reservations or a pending-hold timeout | `ReservationFactory`, `ReservationState` | unchanged |
| Refunds | unchanged until the business asks for "refund on cancel" | new operation on `Payment` |
| 3-D Secure / a new bank / a new card rule | unchanged | new flow inside Payment |
| Fraud limits per card | unchanged | new rule inside Payment |

The same concept is also **modelled differently** on each side, which is the classic sign
of two contexts:

- **Money:** Booking uses `Decimal` Turkish lira with two decimals (`1560.00`) because
  tariffs multiply prices (×1.3, ×1.5). Payment uses an integer number of **kuruş**
  (`156000`), the way banks and card schemes represent amounts, so the ledger never rounds.
- **"Reference":** in Booking a reference is a *reservation*, an object with a lifecycle.
  In Payment the `reference` is only an opaque description string (`reservation-7`) and the
  `Idempotency-Key` is a de-duplication key; Payment never looks inside either.
- **Status:** Booking's `CONFIRMED` means "the hour is yours". Payment's `APPROVED` means
  "the bank accepted the charge". Booking turns one into the other.

## 3. Context map

```
  Payment context  ──(upstream, Supplier)──▶  Booking context (downstream, Customer)
                                                  │
                                                  └─ Anti-Corruption Layer:
                                                     PaymentGateway port + gateway adapter
```

- **Customer/Supplier.** Payment is the **upstream supplier**: it publishes a versioned
  contract (`POST /v1/payments`, see `docs/api/payment-service.md`) and does not depend on
  Booking. Booking is the **downstream customer**: it needs payments to confirm
  reservations, and it adapts to Payment's contract, not the other way round.
- **Anti-Corruption Layer.** Booking never uses Payment's model directly. The application
  layer only knows the port `PaymentGateway.charge(amount: Decimal, card_number, reference)
  -> str`. The gateway adapter in `infrastructure/` is the ACL: it converts TL to kuruş,
  builds the idempotency key, calls Payment and translates Payment's answers (status codes,
  `code: "DECLINED"`) into Booking's own errors (`PaymentDeclinedError`). In Sprint A this
  adapter wrapped the in-process FakeBank SDK; from M7 on it is `HttpPaymentGateway`, and
  the Booking domain did not change.

## 4. Ubiquitous language

| Term | Meaning |
|---|---|
| **Halı saha** | An artificial-turf 5–7-a-side football pitch rented by the hour. |
| **Pitch** | One rentable field, with an owner and a base hourly price. |
| **Pitch owner** | The person who registers a pitch and sets its price. Only they may change it. |
| **Customer / player** | Whoever books; identified by e-mail (no accounts yet). |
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
| **Payment** (Payment context) | One charge of an amount in kuruş on a card, approved or declined. |
| **Kuruş** | 1/100 of a Turkish lira; Payment's unit of money. |
| **Idempotency key** | A key sent with a charge so a repeated request returns the first result instead of charging twice. |
| **Decline** | The bank refused the card (HTTP 402); the reservation stays pending. |
