# ADR 0002 – Extract payment into a separate service

- **Status:** Accepted
- **Date:** 2026-12-13
- **Module:** M7 – Microservices
- **Supersedes:** the "services deferred to M6–M7" follow-up of ADR 0001

## Context

ADR 0001 built one hexagonal monolith and named the ports as future seams. In M6
(`docs/domain-model.md`) we found two bounded contexts, **Booking** and **Payment**, with
changes that only touch one side (tariffs and opening hours vs. refunds, 3-D Secure and
fraud limits) and with concepts modelled differently on each side (`Decimal` TL vs. integer
kuruş, "reference" = reservation vs. opaque text).

Inside the monolith, payment was a fake bank SDK (`fakebank_sdk.py`) called in-process
through `FakeBankPaymentAdapter`. That meant:

- card numbers passed through, and could be logged or stored by, the same process as all
  the booking code;
- a payment change (new provider, 3-D Secure) required redeploying the whole booking system;
- a payment outage or bug could not be isolated: it ran in the same process.

The course also asks for at least two independently deployable services with a real HTTP
call between them. The question is *where* to cut.

Candidates were Booking | Payment, Booking | Notification, and Pitch catalogue | Reservations.

## Decision

We split the system **along the Booking/Payment bounded-context boundary** into two
independently runnable FastAPI services:

| Service | Package | Port | Owns |
|---|---|---|---|
| Booking API | `src/pitch_booking/` | 8000 | pitches, slots, pricing, reservations, notifications, in-memory store |
| Payment service | `src/payment_service/` | 8001 | payments, card checks (FakeBank), idempotency, its **own** in-memory store |

- Communication is synchronous **HTTP/JSON**: Booking calls `POST /v1/payments` with an
  `Idempotency-Key` (contract in `docs/api/payment-service.md`). There is no shared
  database and no shared code between the two packages.
- On the Booking side a new driven adapter, `HttpPaymentGateway`
  (`infrastructure/http_payment_gateway.py`), implements the **existing**
  `PaymentGateway` port. It is the Anti-Corruption Layer: it converts TL to kuruş, uses
  `reservation-{id}` as the idempotency key and turns `402` into `PaymentDeclinedError`.
  **No domain or application code changed** for the split; only the composition root
  (`bootstrap.py`) now wires `HttpPaymentGateway` instead of `FakeBankPaymentAdapter`.
- The fake bank moved into the Payment service (`payment_service/domain/bank.py`);
  `fakebank_sdk.py` and `payment_adapter.py` were removed from Booking. Tests use an
  in-process fake gateway, or the real Payment app through `TestClient`.
- Payment follows the same MVC delivery style as Booking: `controllers/` (HTTP),
  `views/` (view models), with `domain/`, `application/` and `infrastructure/` inside.

Booking | Notification was rejected for now: notifications are one-way, already decoupled
by the Observer pattern, and would need a message broker to be worth splitting. Splitting
the pitch catalogue from reservations was rejected because both belong to the same
bounded context and share the "no overlap" invariant; splitting them would only add a
network hop inside one consistency boundary.

## Consequences

**What we gain**

- **Independent deployment and change.** Payment can be redeployed (a new bank, refunds,
  3-D Secure) without touching or restarting Booking, as long as the v1 contract holds.
- **Independent failure and scaling.** Payment can be scaled or rate-limited on its own,
  and when it is down, browsing and booking still work (see ADR 0003).
- **PCI-style isolation of card data.** Card numbers are only processed by the Payment
  service; Booking forwards them once and never stores them, and Payment stores only a
  fingerprint and the last four digits. The sensitive surface is one small service.
- **The hexagon paid off.** The split was an adapter swap at a port, which validates
  ADR 0001.

**What we give up**

- **Network failures now exist.** A function call that could not fail became an HTTP call
  that can time out, be refused or return `5xx`. This needs timeouts, retries and a
  circuit breaker (ADR 0003).
- **Two processes** to start in development (three with the frontend) and a contract to
  keep stable and versioned.
- **No shared transaction.** "Charge the card" and "confirm the reservation" are no longer
  one atomic step. If the charge succeeds but the response is lost, Booking does not know
  the outcome. We handle this with the idempotency key (a retry returns the original
  charge instead of charging twice) and by keeping the reservation `PENDING` until a
  charge is confirmed (ADR 0003).
- Slightly higher latency on "pay" (one extra HTTP hop).
