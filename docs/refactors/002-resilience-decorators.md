# Refactor 002 – Split payment resilience into decorators with a time budget

| | |
|---|---|
| **Module** | M10 – Quality evaluation and refactoring |
| **Quality attribute** | Availability / responsiveness of "Pay" under a Payment outage (plus modifiability and testability of the resilience code) |
| **Before** | commit *"M8: timeout, retry and circuit breaker on payment call"*: `HttpPaymentGateway` does HTTP, timeout, retry and circuit breaking in one class |
| **After** | commit *"M10: split resilience into decorators with a time budget"* |
| **radon** | `docs/refactors/radon/002-before.txt`, `docs/refactors/radon/002-after.txt` |

## 1. Quality attribute scenario

| Part | Value |
|---|---|
| **Source** | A customer |
| **Stimulus** | Presses "Pay" while the Payment service is down (connection refused) or hanging (accepts the connection but never answers) |
| **Environment** | Normal operation; Booking API healthy; Payment service unreachable |
| **Artifact** | Booking API, pay use case (`POST /reservations/{id}/pay` → `ReservationService.pay` → payment gateway) |
| **Response** | A clear error ("Payment service is temporarily unavailable, please try again"); the reservation stays `PENDING`; browsing and booking are unaffected; the card is never charged twice |
| **Response measure** | Error returned within **≤ 3 s**; **0** double charges; **0** failed requests on the other endpoints |

## 2. Evaluation of the M8 design against the scenario

| Measure | M8 result | Verdict |
|---|---|---|
| 0 double charges | Every attempt uses `Idempotency-Key: reservation-{id}` (`test_every_attempt_sends_the_same_idempotency_key`, `test_retrying_the_same_charge_never_charges_twice`) | ✅ met |
| 0 failures on other endpoints | Only `pay` calls Payment (`test_payment_outage_returns_503_and_keeps_reservation_pending`) | ✅ met |
| Reservation stays `PENDING` | `PaymentUnavailableError` is raised before `confirm` | ✅ met |
| Error within ≤ 3 s, **hanging** service | 3 attempts × 2 s timeout + 0.2 s + 0.4 s backoff = **6.6 s** (`test_worst_case_latency_when_every_attempt_times_out`) | ❌ **missed** |
| Error within ≤ 3 s, service **down** (connection refused) | ≈ 0.6 s (backoff only); immediate once the breaker is open | ✅ met |
| Error within ≤ 3 s, breaker **open** | immediate | ✅ met |

### Sensitivity point

The worst-case response time of "Pay" is

```
worst case = attempts × per-attempt timeout + Σ backoff
           = 3 × 2.0 s + (0.2 s + 0.4 s) = 6.6 s   >   3 s budget
```

It is **very sensitive to the per-attempt timeout and to the attempt count**, which are
two independent constants in the code. Nothing relates them to the end-to-end response
measure: changing either one silently changes the customer's worst-case wait. Until the
breaker opens (3 failed calls), the **first three customers** during a "hanging" outage
each wait 6.6 s.

### Trade-off point

The **retry count** is a trade-off point between two quality attributes:

- more attempts → more transient errors absorbed → higher **availability** of successful
  payments;
- more attempts → longer wait on a real outage → worse **responsiveness** (and more load
  on a struggling service).

Likewise a shorter timeout improves responsiveness but risks cutting off a slow but
successful charge (which the idempotency key then has to recover).

### Design (structural) findings

- **SRP violation.** One class has four reasons to change: the HTTP contract, the timeout,
  the retry policy and the breaker policy. radon rates `HttpPaymentGateway.charge` at
  cyclomatic complexity **C (13)**, maintainability index **41.73**.
- **Testability.** To test the breaker you must script HTTP responses through retries; to
  test retries you must think about the breaker. Policies cannot be tested in isolation.
- **No composition.** Policies cannot be reordered, removed or reused (for example for a
  future Notification service call).

### Decision from the evaluation

1. Split the policies into **Decorators** around the `PaymentGateway` port, so each has one
   responsibility and can be tested alone.
2. Replace "N attempts × fixed timeout" with an **overall time budget of 3 s** that
   retries must fit into, and reduce the per-attempt timeout to 1 s, so the response
   measure is enforced by the code instead of by arithmetic.
