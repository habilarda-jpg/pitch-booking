# ADR 0003 – Timeout, retry and circuit breaker on the payment call

- **Status:** Accepted (implementation restructured by refactor 002: decorators, 1 s per attempt, 3 s budget)
- **Date:** 2026-12-13
- **Module:** M8 – Distributed systems and resilience

## Context

Since ADR 0002, `ReservationService.pay` calls the Payment service over HTTP
(`POST /v1/payments`). This call can now fail in ways an in-process call could not:

| Failure mode | Example |
|---|---|
| **Slow or hung service** | Payment is overloaded, a bank call hangs (`PAYMENT_LATENCY_MS=5000`) |
| **Transient crash** | One request hits a restarting instance: connection refused, or a single `503` (`PAYMENT_FAILURE_RATE=0.5`) |
| **Prolonged outage** | The Payment service is stopped for minutes |

Without protection, httpx waits for a very long time (or forever on a hung socket),
holding one Booking worker thread per customer pressing "Pay"; a single `503` becomes an
error for the customer even though trying again 200 ms later would have worked; and during
an outage every customer waits for the full failure before seeing an error.

Constraints:

- Retrying a charge is only safe if it can never charge twice. The contract gives us that:
  every attempt sends the same `Idempotency-Key: reservation-{id}`, and Payment returns the
  original result for a repeated key (`docs/api/payment-service.md`).
- A decline (`402`) or invalid input (`422`) is a **business answer**, not a failure.
  Retrying it would only annoy the bank and the customer.
- Browsing pitches, slots and creating reservations must not depend on Payment.

## Decision

We wrap the payment call with three resilience patterns. In this first version they all
live in `HttpPaymentGateway` (`infrastructure/http_payment_gateway.py`).

| Pattern | Setting | Protects against | What the caller sees when it activates |
|---|---|---|---|
| **Timeout** | 2 s per attempt (httpx client timeout) | Slow or hung service: a worker is never blocked longer than 2 s by one attempt | The attempt is treated as failed and retried; after the last attempt, `503` |
| **Retry with exponential backoff** | Up to 3 attempts, waits 0.2 s then 0.4 s; **only** on timeouts, connection errors and `5xx`; never on `402`/`4xx` | Transient crashes: a short blip is absorbed and the customer just sees a slightly slower success | Success, if a later attempt works; otherwise `503` after all attempts |
| **Circuit breaker** | Opens after 3 consecutive failed calls; 30 s cooldown; then **half-open**: one trial call, success closes it, failure re-opens it | Prolonged outage: stops sending traffic to a service that is down, and stops making every customer wait for 3 timeouts | **Immediate** `503` while open (fail fast, no network call) |

When the payment is unavailable (retries exhausted, or breaker open) the gateway raises
the domain error `PaymentUnavailableError`, which `api/app.py` maps to
**HTTP 503 "Payment service is temporarily unavailable, please try again"**. The use case
raised before `reservation.confirm(...)`, so the reservation **stays `PENDING`**; its
15-minute hold keeps running, and the customer can press "Pay" again. A `402` decline still
maps to `402`, and is counted as a *healthy* answer by the breaker (the service responded).

Only the pay use case depends on Payment, so `GET /pitches`, `GET /pitches/{id}/slots`
and `POST /reservations` keep working during a Payment outage.

### Consistency vs. availability

During a partition between Booking and Payment we choose **consistency over
availability** for payment: we never confirm a reservation whose charge we have not seen
approved. The customer gets a `503` and a retry button instead of an optimistic
"confirmed". Availability is kept for everything that does not need Payment (browsing,
booking a hold).

The ambiguous case is "the charge succeeded but the response was lost" (timeout after
Payment processed the request). Booking cannot tell this apart from a failure, so it
retries, or the customer retries later. Because every attempt uses the same idempotency
key, the retry receives the **original** approved payment instead of a second charge, and
the reservation is confirmed exactly once. If the hold expires before the customer
retries, the reservation is `EXPIRED`; reconciling such an orphan charge (refund) belongs to
the Payment context and is listed as future work.

## Consequences

**Positive**

- No unbounded waits: one attempt never blocks a worker for more than 2 s.
- Short blips are invisible to customers (absorbed by retry).
- During an outage, after 3 failed calls customers get an immediate, clear `503` instead of
  waiting; Payment is not hammered while it recovers.
- No double charge, because retries are idempotent.
- Booking's browse/book paths are isolated from Payment failures.

**Trade-offs we accept deliberately**

- **Retry adds latency on failure.** When Payment is really down, a customer waits for
  all attempts before getting the `503`: worst case 3 × 2 s timeouts + 0.2 s + 0.4 s
  backoff ≈ **6.6 s**. More retries would rescue more transient errors but make this worse.
  (Refactor 002 bounds this with a 3 s time budget.)
- **The breaker may reject calls after the service has recovered.** During the 30 s
  cooldown we fail fast even if Payment came back after 5 s; a shorter cooldown would
  probe a sick service more often.
- **Per-process breaker state.** Each Booking process has its own breaker; with several
  instances each one learns about the outage separately. Fine for one instance.
- **Complexity.** Three policies with timing behaviour need fake clocks and scripted
  transports to test (`tests/test_payment_resilience.py`).
