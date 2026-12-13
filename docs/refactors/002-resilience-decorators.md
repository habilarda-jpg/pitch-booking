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
| Error within ≤ 3 s, service **down** (connection refused) | ≈ 0.6 s where the OS refuses immediately (backoff only). On Windows a refused connect itself takes ≈ 1 s, so with a 2 s timeout this is ≈ 3.6 s | ⚠️ depends on the OS |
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

## 3. Refactor: Decorators plus a time budget

### Before (one class, four responsibilities)

```python
class HttpPaymentGateway(PaymentGateway):
    TIMEOUT_SECONDS = 2.0
    MAX_ATTEMPTS = 3
    BACKOFF_SECONDS = (0.2, 0.4)
    FAILURE_THRESHOLD = 3
    COOLDOWN_SECONDS = 30.0

    def charge(self, amount, card_number, reference):
        with self._lock:
            if self.state is BreakerState.OPEN:
                if self._monotonic() - self._opened_at < self.COOLDOWN_SECONDS:
                    raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
                self.state = BreakerState.HALF_OPEN
            elif self.state is BreakerState.HALF_OPEN:
                raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
        for attempt in range(self.MAX_ATTEMPTS):
            if attempt:
                self._sleep(self.BACKOFF_SECONDS[attempt - 1])
            try:
                response = self._client.post("/v1/payments", ...)
            except (httpx.TimeoutException, httpx.TransportError):
                continue
            if response.status_code >= 500:
                continue
            ...reset breaker, map 201 / 402 / 422...
        ...count failure, maybe open breaker...
        raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
```

### After (one responsibility per class, composed at the composition root)

```python
class HttpPaymentGateway(PaymentGateway):
    ATTEMPT_TIMEOUT_SECONDS = 1.0
    def charge(self, amount, card_number, reference):
        ...one POST /v1/payments...
        transport error / timeout / 5xx  -> PaymentUnavailableError
        201 -> payment_id;  402 / 422 / other 4xx -> PaymentDeclinedError

class RetryingPaymentGateway(PaymentGateway):
    def charge(self, amount, card_number, reference):
        started = self._monotonic()
        for attempt in range(1, self._max_attempts + 1):
            try:
                return self._inner.charge(amount, card_number, reference)
            except PaymentUnavailableError:
                backoff = self._base_backoff * 2 ** (attempt - 1)
                if attempt == self._max_attempts or not self._fits_budget(started, backoff):
                    raise
                self._sleep(backoff)

class CircuitBreakerPaymentGateway(PaymentGateway):
    def charge(self, amount, card_number, reference):
        self._before_call()          # OPEN -> fail fast; cooldown over -> HALF_OPEN trial
        try:
            result = self._inner.charge(amount, card_number, reference)
        except PaymentUnavailableError:
            self._on_failure()       # 3 in a row, or a failed trial -> OPEN
            raise
        except Exception:
            self._on_success()       # a decline is a healthy answer
            raise
        self._on_success()
        return result
```

```python
def resilient_payment_gateway(base_url: str) -> PaymentGateway:
    return CircuitBreakerPaymentGateway(
        RetryingPaymentGateway(
            HttpPaymentGateway.for_url(base_url),
            budget_seconds=3.0,
            attempt_timeout_seconds=HttpPaymentGateway.ATTEMPT_TIMEOUT_SECONDS,
        )
    )
```

The layers now talk to each other in the **port's own vocabulary**: the HTTP adapter turns
every transient failure into `PaymentUnavailableError` and every business refusal into
`PaymentDeclinedError`; the decorators only look at those two domain errors and never at
HTTP. Domain and application code did not change.

### The Decorator pattern

`RetryingPaymentGateway` and `CircuitBreakerPaymentGateway` **implement the same
`PaymentGateway` interface they wrap** and add behaviour before/after delegating to
`inner.charge(...)`. `ReservationService` cannot tell whether it talks to a bare
`HttpPaymentGateway` or to the decorated chain. Order matters and is chosen in one place:
the breaker is **outside** the retry, so one customer request counts as one call for the
breaker (3 failed *requests* open it, not 3 failed attempts), and an open breaker
answers immediately without entering the retry loop. A new policy (bulkhead, logging,
metrics) is one more decorator, with no edits to the existing classes (OCP).

### Time budget

The retry decorator now enforces the scenario's response measure itself: before every
retry it checks `elapsed + backoff + attempt_timeout ≤ 3 s`, and gives up otherwise. The
per-attempt timeout is reduced from 2 s to 1 s.

| Outage type | Before (M8) | After |
|---|---|---|
| Hanging service (every attempt times out) | 2 + 0.2 + 2 + 0.4 + 2 = **6.6 s**, 3 attempts | 1 + 0.2 + 1 = **2.2 s**, 2 attempts (a 3rd would end at 3.6 s, so it is skipped) |
| Service down (connection refused) | ≈ 0.6 s (immediate refusal) to ≈ 3.6 s (Windows) | ≈ 0.6 s, 3 attempts (immediate refusal); **2.0–2.1 s measured on Windows** (each refused connect hits the 1 s timeout, so 2 attempts fit the budget) |
| Breaker open | immediate | immediate |

**Measured live after the refactor** (Windows, three real processes, `curl` against the
Booking API):

| Situation | HTTP | Time |
|---|---|---|
| Payment service stopped, calls 1–3 | 503, reservation stays `PENDING` | 2.14 s, 2.03 s, 2.06 s |
| Payment service stopped, call 4 (breaker open) | 503 | 0.01 s |
| Payment service hanging (`PAYMENT_LATENCY_MS=5000`) | 503, reservation stays `PENDING` | 2.08 s |
| `GET /pitches`, `GET …/slots`, `POST /reservations` during the outage | 200 / 200 / 201 | normal |

In the hanging run, the Payment service finished processing the first attempt after
5 s and stored one approved charge (`PAY-1000`), although Booking had already answered
503: this is the "charge succeeded, response lost" case. The second attempt carried the
same `Idempotency-Key` and created no second payment (`PAY-1001` does not exist), and a
later retry with that key returns `PAY-1000` with `Idempotent-Replayed: true`, so 0 double
charges.

`test_worst_case_latency_with_a_hanging_service_stays_within_three_seconds` proves the
≤ 3 s bound with a fake clock (no real waiting). The scenario is now **met** for every
outage type. (httpx applies the 1 s timeout per phase, connect or read; the hanging case
is bounded by the read timeout. A slow connect *and* a slow read in the same attempt
could still stretch one attempt, which the budget check then absorbs by skipping the
next retry.)

## 4. radon before and after

Full output: `docs/refactors/radon/002-before.txt` and `docs/refactors/radon/002-after.txt`.

| Metric | Before (`http_payment_gateway.py`) | After (`http_payment_gateway.py`) | After (`retrying_…`) | After (`circuit_breaker_…`) |
|---|---|---|---|---|
| Highest cyclomatic complexity (CC) of one method | **C (13)** `HttpPaymentGateway.charge` | **B (6)** `HttpPaymentGateway.charge` | A (5) `charge` | A (4) `_before_call` |
| Average CC of the blocks | A (3.83) | A (2.6) | – | – |
| Maintainability index (MI) | **41.73** | **54.37** | 52.11 | 46.70 |
| SLOC | 83 | 38 | 37 | 58 |

**Did the number move?** Yes, in the direction we wanted *per unit*: the worst method fell
from rank **C (13) to B (6)**, no method is above 6 any more, and the maintainability index
of the gateway file rose from **41.73 to 54.37**. The average block complexity across the
three new files is **A (2.44)**.

Being honest about the totals: the **sum** of method complexities went *up* (about 16 →
28) and the code grew from 83 to 133 SLOC. The refactor added real behaviour (the time
budget check) and more structure (three classes, explicit breaker transitions in their
own methods). Complexity was not removed; it was **split into pieces that can each be read
and tested alone**: the retry and breaker tests no longer go through HTTP at all
(`ScriptedGateway` in `tests/test_payment_resilience.py`).

## 5. Consequences

- The ≤ 3 s response measure is enforced by code and covered by a test, not just by the
  arithmetic of two constants.
- Fewer retries in the hanging case (2 instead of 3): slightly fewer transient errors are
  rescued. That is the trade-off point from section 2, now chosen explicitly via
  `budget_seconds`.
- Three small classes instead of one; the composition order lives in `bootstrap.py` and
  must be kept right (breaker outside retry).
