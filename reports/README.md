# Project report: Software Design and Architecture

Copy this file (and this whole `reports/` folder) into your own project repository at
`<your-repo>/reports/README.md`, and fill it out as your project progresses. Replace each
answer placeholder with your actual answer: don't rename headings or remove
questions, since this file may be scraped/validated automatically.

For any question asking for a screenshot or diagram, save the image under `reports/figures/` and
reference it as:

```markdown
![description](figures/<image>.png)
```

## Overall project checklist

This checklist is *exhaustive*: nobody is expected to check every box. See the module-tagged
checklist on the [Projects page](../pages/projects.md) for the full list; this is a condensed
version for quick reference while filling out the report.

* [x] Repository scaffolded, SOLID refactor documented, patterns applied (M1-M4, Sprint A)
* [x] Architectural style chosen and justified (M5)
* [x] Domain model and service decomposition documented (M6, M7)
* [x] Resilience patterns applied to at least one call (M8)
* [x] Architecture Decision Records written (M9)
* [x] Quality attribute evaluated and a refactor made in response (M10)
* [x] Report filled out and submitted (Sprint B)

## Group information

### Question 1: Group members

> List the group number and the student/member ID for each team member.

Single-member group (no separate group number was assigned to us).

| Member | Student ID |
|---|---|
| Habil Arda Koyunlu | 240508005 |

### Question 2: Third-party frameworks

> Did you use any open-source frameworks or libraries not covered in the course? Which ones, and
> how did they help?
>
> _Recommended length: 0-200 words._

- **FastAPI**: web framework for both services. Its routers became our MVC controllers, its dependency injection hands the composition-root container to each controller, its exception handlers map domain errors to status codes in one place, and it generates the OpenAPI docs at `/docs`.
- **Uvicorn**: ASGI server. It runs each service as its own process (Booking on :8000, Payment on :8001), which is what makes them independently deployable.
- **Pydantic**: the view models. It validates input (for example 16-digit card, `amount_kurus > 0`, giving 422) and serialises responses.
- **httpx**: the HTTP client Booking uses to call the Payment service. Its `MockTransport` let us script timeouts, connection errors and 503s in tests without a network.
- **pytest**: 98 fast tests with a fake clock, fake gateways and FastAPI's `TestClient`.
- **radon**: cyclomatic complexity and maintainability index before and after the M10 refactor.
- **Vite + React 19 + TypeScript**: the browser client. Vite is the dev server and bundler, and TypeScript types mirror the API view models.
- **uv**: Python version, virtual environment and dependency management.

## Structure and design principles (Modules 1-2)

### Question 3: Package structure

> How is your codebase organized into packages/modules? What was the reasoning behind that
> structure?
>
> _Recommended length: 100-200 words._

The repository holds two Python packages under `src/`, one per deployable service, plus the React client:

- `src/pitch_booking/` (Booking API), split by layer:
  - `domain/`: entities, value objects and rules, with no framework imports.
  - `application/`: use cases plus the **ports** (`PitchRepository`, `ReservationRepository`, `PaymentGateway`, `Clock`, `ReservationObserver`).
  - `infrastructure/`: adapters for those ports (in-memory repositories, the HTTP payment gateway and its resilience decorators, clocks, e-mail/audit observers).
  - `api/`: the MVC delivery layer (`controllers/` with one module per resource, `views/` with JSON view models, and `app.py`).
  - `bootstrap.py`: the single composition root.
- `src/payment_service/`: the same shape (`domain/`, `application/`, `infrastructure/`, `controllers/`, `views/`).
- `frontend/src/`: `models/`, `controllers/` (hooks) and `views/`.
- `tests/` and `docs/` (ADRs, refactors, API contract, domain model).

The reasoning is the **dependency rule**: dependencies only point inwards, so business rules can be tested without HTTP or storage, and an adapter (storage, payment provider) can be swapped by editing `bootstrap.py` only. Each package has one reason to change. `tests/test_architecture.py` parses the imports and fails if `domain/` imports an outer layer, or if a controller imports `domain/` or `infrastructure/` directly.

### Question 4: SOLID in practice

> Describe one place where you deliberately applied a SOLID principle (or refactored toward one).
> Include a short before/after comparison.
>
> _Recommended length: 150-300 words._

We refactored a deliberately naive "God" `ReservationService` (commit *"Naive ReservationService (pre-refactor baseline)"*) toward the **Single Responsibility Principle**, and improved **DIP** and **OCP** along the way (`docs/refactors/001-split-reservation-service.md`).

**Before:** one class stored pitches and reservations in its own dicts, checked overlap, computed prices with `if/elif`, "called the bank", changed status with raw strings and built e-mails. That is six reasons to change, and none of it could be tested in isolation:

```python
if t.weekday() >= 5:    price += pitch.hourly_price * Decimal("1.5")
elif 18 <= t.hour < 24: price += pitch.hourly_price * Decimal("1.3")
...
if not card_number.startswith("4") or len(card_number) != 16: raise ValueError("Payment declined")
reservation.status = "CONFIRMED"
self.sent_emails.append(...)
```

**After:** the service only orchestrates, and its collaborators are injected abstractions:

```python
class ReservationService:
    def __init__(self, pitches: PitchRepository, reservations: ReservationRepository,
                 factory: ReservationFactory, payment_gateway: PaymentGateway,
                 publisher: EventPublisher, clock: Clock): ...

    def pay(self, reservation_id, card_number):
        reservation = self._load(reservation_id)
        reservation.ensure_can_confirm()
        payment_id = self._payment_gateway.charge(
            reservation.price, card_number, f"reservation-{reservation.id}")
        reservation.confirm(payment_id)
        ...
```

Each responsibility moved to its own class: Repository (storage), `ReservationFactory` (validation and pricing), Strategy (tariffs), Adapter (payment), State (lifecycle) and Observer (e-mail/audit). **DIP:** the use case depends on ports defined in `application/ports.py`, and the concrete classes are wired in `bootstrap.py`. **OCP:** a new tariff or notification channel is a new class. The payoff came in Sprint B. Replacing the in-process bank with a remote Payment service (M7) touched only an adapter and the composition root, and `ReservationService.pay` did not change. The refactor also fixed a bug: the naive code could charge the card and then fail the status check.

## Design patterns (Modules 3-4)

### Question 5: Creational or structural patterns

> Which creational or structural patterns did you use, and what problem did each one solve in
> your system? If you considered one and decided against it, say why.
>
> _Recommended length: 150-300 words._

- **Factory** (creational): `ReservationFactory` is the only place a `Reservation` is built. It validates the e-mail, a whole-hour start, 1–3 hours and opening hours, prices the booking and stamps `created_at`. `SlotFactory` generates a day's hourly slots with prices. This stops half-valid reservations from being built in controllers or services.
- **Adapter** (structural): `HttpPaymentGateway` adapts the Payment service's API (kuruş integers, `Idempotency-Key`, `402 DECLINED`) to our `PaymentGateway.charge(amount: Decimal, card, reference)` port. It is also the **Anti-Corruption Layer** between the two bounded contexts. In Sprint A the same port was implemented by `FakeBankPaymentAdapter` around a fake vendor SDK, so the swap proved the seam works.
- **Repository** (structural/architectural): `PitchRepository` and `ReservationRepository` interfaces with in-memory implementations. Use cases never see dicts or SQL.
- **Decorator** (structural, M10): `RetryingPaymentGateway` and `CircuitBreakerPaymentGateway` implement `PaymentGateway` and wrap another one. They are composed as `CircuitBreaker(Retrying(Http))`, so each resilience policy is one small, separately tested class.

**Considered and rejected:**

- **Singleton** for the repositories and container: it would hide global state and make every test share data. Instead the composition root creates instances, and each test gets a fresh container.
- **Builder** for `Reservation`: it has only five inputs, and the factory already guarantees validity.
- **Abstract Factory** for families of pricing objects: there is only one family. A list of strategies is enough.

### Question 6: Behavioral patterns

> Which behavioral patterns did you use, and what problem did each one solve?
>
> _Recommended length: 150-300 words._

- **Strategy (pricing):** `NormalPricing`, `PeakHourPricing` (weekday 18–24, ×1.3) and `WeekendPricing` (×1.5) implement `PricingStrategy`. `PriceCalculator` asks the strategies in priority order which one applies to each hour. Problem solved: the tariff `if/elif` chain disappeared, and a new tariff (holiday, student, early bird) is a new class. A test adds an `EarlyBirdPricing` without touching the calculator.
- **State (reservation lifecycle):** `PendingState`, `ConfirmedState`, `CancelledState` and, since Sprint B, `ExpiredState` decide which transitions are allowed and whether the reservation blocks its slot (`blocks_slot`). An invalid transition raises `InvalidStateTransitionError`, which becomes HTTP 409. Problem solved: status-string checks were scattered and could be bypassed. Now, for example, a cancelled or expired hold can never be paid, and `ensure_can_confirm()` runs **before** the card is charged. The pending-hold expiry was added as one new state class plus a `PENDING → EXPIRED` transition. Expired and cancelled reservations no longer count in overlap checks.
- **Observer (notifications):** `ReservationService` publishes `ReservationCreated`, `ReservationConfirmed` and `ReservationCancelled` through an `EventPublisher`. `EmailNotifier` and `AuditLog` subscribe in `bootstrap.py`. Problem solved: the use case no longer knows how or whom to notify, and a new channel (SMS, push) is a new subscriber.

The circuit breaker from M8/M10 is also a small state machine (CLOSED, OPEN, HALF_OPEN), but we kept it as an enum inside the decorator rather than full State classes, because it has only three states and little per-state behaviour.

## Architectural style (Module 5)

### Question 7: Architectural style

> Which architectural style did you choose (layered, event-driven, microservices, or another)?
> What quality attributes drove that choice, and what did you give up to get them?
>
> _Recommended length: 200-300 words._

We use **MVC for the delivery layer and a hexagonal (ports and adapters) model inside it**, deployed as **two services** (see Q9). ADR 0001 records the choice and its dated amendment.

- **Model:** `domain/` plus `application/`. Entities, rules and use cases sit behind ports, and the adapters live in `infrastructure/`.
- **Controller:** `api/controllers/pitch_controller.py` and `reservation_controller.py` only translate HTTP to use-case calls. An architecture test forbids them from importing `domain/` or `infrastructure/`.
- **View:** `api/views/` (Pydantic view models that define the JSON) and the React client. The client is itself MVC: `models/` hold the only `fetch` calls, `controllers/` are hooks that hold UI state, and `views/` are presentation only.

**Qualities that drove it:**

- **Consistency** (never double-book): overlap, expiry and state rules live in one tested model. The UI cannot decide availability.
- **Modifiability:** tariffs, storage, payment provider and notification channels are new classes at a port.
- **Testability:** 98 pytest tests run in seconds with no server, database or network.
- **Understandability:** one controller per resource, and one place per JSON shape.

Plain MVC alone was rejected because it does not say where use-case logic goes, and controllers tend to grow fat and talk to the database. Plain layering was rejected because it makes the database the centre of the design.

**What we gave up:**

- More indirection (interfaces, factories, a composition root, three decorators) than a CRUD app needs.
- View models and TypeScript types are kept in sync by hand.
- Development needs three processes.
- Data lives in memory and is lost on restart.
- Booking and payment no longer share a transaction (handled in Q12).

## Domain-driven design (Module 6)

### Question 8: Domain model

> Describe your domain model. Did you identify more than one bounded context? If yes, what is the
> boundary between them?
>
> _Recommended length: 150-300 words._

**Domain model** (`docs/domain-model.md`):

- **Entities:** `Pitch` (owner, base hourly price; only the owner may change it) and `Reservation` (pitch, customer e-mail, start, 1–3 hours, price, payment reference, `created_at`/`expires_at`, lifecycle state). In the Payment context there is `Payment`.
- **Value objects:** `Slot` (pitch plus hour, price, availability; regenerated per request, no identity), `OpeningHours`, prices.
- **Aggregates:** **Reservation** is the aggregate root that enforces the core invariant, *no two active reservations of a pitch overlap*. It also keeps its own state machine and 15-minute pending hold. **Pitch** is a small separate aggregate, and reservations reference it by id. **Payment** guarantees *one idempotency key = at most one charge*.

**Two bounded contexts:**

- **Booking:** pitches, slots, tariffs, reservations.
- **Payment:** payments, cards, transactions, idempotency.

The boundary is real because changes land on one side only. A holiday tariff or new opening hours change only Booking. Refunds, 3-D Secure or fraud limits change only Payment. The same concept is also modelled differently on each side:

| Concept | Booking | Payment |
|---|---|---|
| Money | `Decimal` lira (`1560.00`) | integer **kuruş** (`156000`) |
| "Reference" | a reservation with a lifecycle | an opaque string; the `Idempotency-Key` is a de-duplication key |
| Success | `CONFIRMED` | `APPROVED` |

**Context map:** Payment is the **upstream supplier** with a versioned contract. Booking is the **downstream customer** and protects its model with an **Anti-Corruption Layer**: the `PaymentGateway` port plus `HttpPaymentGateway`, which translates units, keys and errors. A ubiquitous-language glossary (halı saha, slot, peak hour, pending hold, hold deadline, kuruş…) is in the same document.

## Microservices (Module 7)

### Question 9: Service decomposition

> Is your system one service or several? If several, how did you decide the boundaries? If one,
> explain why splitting it further would not have helped.
>
> _Recommended length: 150-300 words._

**Several: two independently deployable services**, each with its own process, port and data store:

| Service | Package | Port | Owns |
|---|---|---|---|
| Booking API | `src/pitch_booking/` | :8000 | pitches, slots, pricing, reservations, notifications |
| Payment Service | `src/payment_service/` | :8001 | card charging, idempotency, payment records |

They share no code and no database, talk over HTTP/JSON, and are started with separate `uvicorn` commands.

**How we chose the boundary:** we cut along the **bounded contexts** from M6 rather than along technical layers. Payment changes for different reasons (bank, 3-D Secure, refunds) and on a different schedule. It holds the most sensitive data (card numbers), and it is the part most likely to fail or be slow. Isolating it gives:

- **independent deployment** while the v1 contract holds;
- **independent failure**: browsing and booking keep working when Payment is down;
- **PCI-style isolation**: Payment stores only a fingerprint and the last four digits.

**Rejected alternatives:**

- **Booking | Notification:** notifications are already decoupled by the Observer and would need a message broker to be worth it.
- **Pitch catalogue | Reservations:** both are in one context and share the "no overlap" invariant. Splitting them would put a network hop inside one consistency boundary.

The split itself proved the hexagon. The only Booking change was a new adapter, `HttpPaymentGateway`, behind the existing `PaymentGateway` port, plus wiring in `bootstrap.py`. Domain and application code were untouched in commit *"M7: extract payment service"*. The costs are network failures (Q11), two processes and no shared transaction (Q12). The decision is recorded in ADR 0002 (Q13).

### Question 10: API design

> How do your services (or your service and its clients) communicate? Describe the API contract
> for at least one endpoint.
>
> _Recommended length: 100-200 words._

All communication is **synchronous REST over HTTP/JSON**:

- The React SPA calls the Booking API (`GET /pitches`, `GET /pitches/{id}/slots?day=`, `POST /reservations`, `POST /reservations/{id}/pay|cancel`). Errors come back as `{"detail": ...}` with 400/402/403/404/409/503.
- Booking calls the Payment service. Its contract is versioned with a `/v1` prefix, uses integer kuruş, and is documented in `docs/api/payment-service.md`.

```http
POST /v1/payments
Idempotency-Key: reservation-7
Content-Type: application/json

{"amount_kurus": 156000, "card_number": "4242424242424242", "reference": "reservation-7"}
```

| Status | Body |
|---|---|
| `201` | `{"payment_id": "PAY-1000", "status": "APPROVED", "amount_kurus": 156000, "reference": "reservation-7"}` |
| `402` | `{"detail": "Insufficient funds", "code": "DECLINED"}` |
| `409` | same key, different body: `{"code": "IDEMPOTENCY_CONFLICT", ...}` |
| `422` | invalid input or missing key |
| `503` | `{"code": "UNAVAILABLE", ...}` |

The same key with the same body returns the **original** 201 (header `Idempotent-Replayed: true`) and never charges twice. Only approved charges bind a key, so a declined card can be retried with another card. `GET /v1/payments/{id}` and `GET /health` complete the API.

## Distributed systems and resilience (Module 8)

### Question 11: Resilience patterns

> Where did you apply a retry, timeout, or circuit breaker? What failure was it protecting
> against?
>
> _Recommended length: 100-200 words._

All three patterns sit on the **Booking → Payment** call (`POST /v1/payments`), in `src/pitch_booking/infrastructure/` (ADR 0003):

| Pattern | Settings | Protects against | What the caller sees |
|---|---|---|---|
| **Timeout** | 1 s per attempt (2 s in the first M8 version) | A slow or hung Payment service blocking a worker | That attempt counts as failed |
| **Retry with exponential backoff** | Up to 3 attempts, 0.2 s then 0.4 s, inside a **3 s total budget**; only on timeouts, connection errors and 5xx, never on 402/4xx | A transient crash or blip | Usually a slightly slower success |
| **Circuit breaker** | Opens after 3 consecutive failed calls, 30 s cooldown, then half-open with one trial call | A prolonged outage | An immediate 503, no traffic to a dead service |

Retrying a charge is safe only because every attempt sends the same `Idempotency-Key: reservation-{id}`. When Payment is unavailable, `PaymentUnavailableError` becomes **HTTP 503 "Payment service is temporarily unavailable, please try again"**. The reservation **stays PENDING** with its hold timer running, and the UI offers "Try payment again". Browsing and booking never call Payment.

Deliberate trade-offs:

- Retries add latency when the service is really down.
- The breaker may reject calls for up to 30 s after Payment has already recovered.

### Question 12: Consistency trade-offs

> Did any part of your system have to choose between consistency and availability? How did you
> resolve it?
>
> _Recommended length: 0-200 words. Skip if not applicable._

Yes: confirming a reservation now spans two services with no shared transaction. During a partition between Booking and Payment we choose **consistency over availability for payment**. A reservation is confirmed only after an **approved** charge has been seen. Otherwise the customer gets a 503 and the reservation stays `PENDING`, and we never confirm optimistically. Availability is kept where consistency is not at risk: browsing, slots and creating holds work without Payment.

The ambiguous case is *the charge succeeded but the response was lost* (a timeout after Payment processed the request). It is resolved by the **idempotency key**: the retry, by the decorator or by the user, sends the same `reservation-{id}` key and receives the original approved payment, not a second charge, so the reservation is confirmed exactly once. The 15-minute hold bounds how long a slot stays blocked by an unpaid reservation. A charge whose hold expired before the retry (an orphan) would need a refund flow in the Payment context. We documented that as future work rather than building it.

## Architecture documentation (Module 9)

### Question 13: Architecture Decision Records

> Include at least one Architecture Decision Record (context, decision, consequences) for a real
> trade-off your group made.

Full text: `docs/adr/0002-extract-payment-service.md`. Also written: ADR 0001 (architectural style, with its MVC amendment) and ADR 0003 (payment resilience).

**ADR 0002: Extract payment into a separate service**

- **Status:** Accepted (2026-12-13), module M7.
- **Context:** Sprint A was one hexagonal monolith, and payment was a fake bank SDK called in-process via `FakeBankPaymentAdapter`. M6 identified two bounded contexts, Booking and Payment, with independent change reasons and different models of money and "reference". Inside the monolith:
  - card numbers passed through the same process as all booking code;
  - any payment change meant redeploying everything;
  - a payment fault could not be isolated.

  Candidate cuts were Booking/Payment, Booking/Notification and Catalogue/Reservations.
- **Decision:**
  - Split along the Booking/Payment boundary into two FastAPI services: Booking on :8000 and Payment on :8001, each with its **own** in-memory store and no shared code.
  - Booking calls `POST /v1/payments` over HTTP/JSON with `Idempotency-Key: reservation-{id}`.
  - On the Booking side a new adapter, `HttpPaymentGateway`, implements the **existing** `PaymentGateway` port and acts as the Anti-Corruption Layer (TL → kuruş, 402 → `PaymentDeclinedError`).
  - **No domain or application code changes.** The fake bank moves into the Payment service.
  - Booking/Notification and Catalogue/Reservations splits were rejected (see Q9).
- **Consequences:**
  - *Gained:*
    - independent deployment and change of Payment;
    - independent failure and scaling: Booking keeps browsing and booking when Payment is down;
    - PCI-style isolation, since Payment stores only a fingerprint and the last four digits;
    - confirmation that the ports were the right seams.
  - *Given up:*
    - network failures now exist (needs timeout, retry and breaker, see ADR 0003);
    - two processes and a versioned contract to keep stable;
    - **no shared transaction** between "charge" and "confirm", resolved with idempotency keys and by keeping reservations `PENDING` until a charge is seen;
    - one extra network hop on "pay".

### Question 14: Architecture diagram

> Include a C4-style (or equivalent) diagram of your overall system architecture and explain the
> steps in it.
>
> _Recommended length: 200-400 words + diagram._

![C4 Level 1 – System context](figures/c4-context.png)

![C4 Level 2 – Containers](figures/c4-container.png)

Sources: `reports/figures/c4-context.drawio` and `c4-container.drawio`.

**Context:** the *Customer* books and pays through the **Pitch Booking System**. The *Pitch owner* registers pitches and sets prices. The system depends on the **Payment Service**, a separate system that owns card data, and on a (mock) **e-mail system**.

**Containers:**

- the **React SPA** (Vite, :5173);
- the **Booking API** (FastAPI, :8000), with MVC controllers and views around a hexagonal model and an in-memory store;
- the **Payment Service** (FastAPI, :8001), with its own payment store.

**Walk-through of a booking and payment:**

1. The customer opens the SPA. Its controller hook `usePitches` calls `GET /pitches` on the Booking API, and `pitch_controller` returns `PitchView` JSON.
2. They pick a day. `useSlots` calls `GET /pitches/{id}/slots?day=…`. `AvailabilityService` first lazily expires overdue holds, then `SlotFactory` builds the 15 hourly slots and prices each one with the pricing **Strategy** chain. Slots overlapping an active reservation are marked unavailable.
3. They select an hour and press *Reserve*. `POST /reservations` goes through `reservation_controller` to `ReservationService.create_reservation`: `ReservationFactory` validates and prices the booking, the overlap check runs against the active reservations, and the reservation is saved as `PENDING` with `expires_at = now + 15 min`. The **Observer** sends the "received" e-mail. The SPA shows a live hold countdown.
4. They enter a card and press *Pay*. `POST /reservations/{id}/pay` runs `ensure_can_confirm()` (the **State** pattern rejects expired or cancelled reservations), then calls the `PaymentGateway` port. The decorated chain `CircuitBreaker → Retry → Http` sends `POST /v1/payments` to the Payment Service with `Idempotency-Key: reservation-{id}`, an amount in kuruş, a 1 s timeout and a 3 s overall budget.
5. The Payment Service checks idempotency, asks the FakeBank, stores the payment and returns `201 {payment_id}`, or `402` on a decline.
6. Booking calls `confirm(payment_id)` (`CONFIRMED`), saves the reservation and publishes `ReservationConfirmed` (e-mail). The SPA updates the ticket.
7. If Payment is down or hanging, the chain gives up within 3 s, or immediately when the breaker is open, and the SPA gets a 503. The reservation stays `PENDING` and the UI offers *Try payment again*.

## Quality evaluation and refactoring (Module 10)

### Question 15: Quality attribute scenario

> State one quality attribute scenario you evaluated your design against (for example: "the
> system should handle a 10x traffic spike without manual intervention"). What did the evaluation
> find?
>
> _Recommended length: 150-300 words._

Full write-up: `docs/refactors/002-resilience-decorators.md`.

| Part | Value |
|---|---|
| **Source** | a customer |
| **Stimulus** | presses "Pay" while the Payment service is down or hanging |
| **Environment** | normal operation; Booking healthy, Payment unreachable |
| **Artifact** | Booking API pay use case |
| **Response** | a clear error; the reservation stays `PENDING`; browsing and booking are unaffected; no double charge |
| **Response measure** | error within **≤ 3 s**; **0** double charges; **0** failed requests on other endpoints |

**What the evaluation of the M8 design found:**

- **Met:** no double charge (the same idempotency key is sent on every attempt), reservation stays `PENDING`, and other endpoints are unaffected (tested). An open breaker fails instantly. A refused connection fails in about 0.6 s where the OS refuses immediately, but on Windows each refused connect takes about 1 s, which pushes even that case past 3 s with a 2 s timeout.
- **Missed for a hanging service.** This is the **sensitivity point**: worst-case latency = attempts × timeout + backoff = 3 × 2 s + 0.2 s + 0.4 s = **6.6 s**, more than the 3 s budget. A characterization test with a fake clock measured exactly 6.6 s. The response time depends on two independent constants that nothing ties to the end-to-end measure, and the first three customers in a hanging outage each wait 6.6 s before the breaker opens.
- **Trade-off point:** the **retry count**. More attempts rescue more transient errors (availability of successful payments) but lengthen the wait during a real outage (responsiveness) and add load to a struggling service. A shorter timeout has the same tension.
- **Structural finding:** one class mixed HTTP, timeout, retry and breaker. radon rated `HttpPaymentGateway.charge` at **C (13)** with a file MI of **41.73**, and the policies could not be tested separately.

### Question 16: Refactor driven by the evaluation

> Describe a refactor you made as a direct result of that evaluation.
>
> _Recommended length: 100-200 words._

Commit *"M10: split resilience into decorators with a time budget"*:

- `HttpPaymentGateway` now does only HTTP: one attempt with a 1 s timeout. It maps transport errors and 5xx to `PaymentUnavailableError` and 402/4xx to `PaymentDeclinedError`.
- `RetryingPaymentGateway` and `CircuitBreakerPaymentGateway` are **Decorators** that implement the same `PaymentGateway` port and only look at those two domain errors.
- They are composed in `bootstrap.py` as `CircuitBreaker(Retrying(Http))`. The breaker sits outside, so an open breaker skips the retry loop.
- The retry decorator enforces a **3 s budget**: it retries only if `elapsed + backoff + attempt_timeout ≤ 3 s`. A hanging service now fails after 1 + 0.2 + 1 = **2.2 s**, proven by a fake-clock test. Measured live on Windows: 2.08 s when hanging, 2.0–2.1 s when stopped, and 0.01 s once the breaker is open.

**radon before → after:**

| Measure | Before | After |
|---|---|---|
| Worst method | **C (13)** | **B (6)** (`HttpPaymentGateway.charge`) |
| Gateway file MI | **41.73** | **54.37** |
| Average block CC (new files) | – | A (2.44) |

The number moved for each unit. To be honest about the totals: summed complexity rose (about 16 → 28) and SLOC grew (83 → 133), because a budget check and explicit breaker transitions were added. Complexity was split into separately testable parts, not removed. The scenario is now met.

## Overall discussion

### Question 17: Struggles

> What were the biggest struggles in the project, and how did you address them?
>
> _Recommended length: 200-400 words._

- **Deciding the service boundary.** It was tempting to split many things: notifications, the pitch catalogue, even pricing. We went back to the M6 evidence and asked, for each candidate, *what changes independently, and what invariant would a network hop cut through?* Pricing and reservations share the "no overlap, correct price" consistency boundary, and notifications were already decoupled in-process. Only Payment had independent change reasons, sensitive data and independent failure modes, so we split once, along that context, and wrote the reasoning down in ADR 0002.
- **Idempotency versus retries.** Adding retries looked trivial until we asked what happens if the first charge succeeded and only the response was lost: a naive retry would charge twice. We designed the contract first. `Idempotency-Key: reservation-{id}`, same key plus same body returns the original, a different body gets 409, and only approved charges bind a key, so a declined card can be retried with another card. Only then did we add retries. Tests check that every attempt sends the same key and that a replay creates no second payment.
- **Keeping the frontend contract in sync.** The React types mirror the Pydantic view models by hand. Adding `created_at`/`expires_at` and the `EXPIRED` status touched the backend view, the TypeScript types, the status badge and the sort order. We kept every HTTP call in `frontend/src/models/` so a contract change has one place to land, kept the client presentation-only (the server decides availability and expiry), and ran `npm run build` (type-check) after every API change.
- **Windows launcher restriction.** Application Control on the development machine blocks the `.exe` launchers that uv puts in `.venv\Scripts` (`uvicorn.exe`, `pytest.exe`). We worked around it by always running tools as modules (`uv run python -m uvicorn …`, `python -m pytest`, `python -m radon`) and documented this in the README so the run instructions work everywhere.
- **Testing time-based behaviour.** Hold expiry, backoff, breaker cooldown and the 3 s budget all depend on time. Real sleeps would make tests slow and flaky, so we injected a `Clock` port (`FixedClock`) and `sleep`/`monotonic` functions (`FakeTime`). The whole suite runs in seconds.

### Question 18: Contributions and AI tool usage

> State each team member's individual contributions. Additionally, state if/how you used
> generative AI tools (ChatGPT, Copilot, etc.) in the project.
>
> _Recommended length: 50-300 words._

**Habil Arda Koyunlu (single member):** did all parts. That covers the topic and design brief, the architecture and pattern choices, the domain model and bounded contexts, the Booking API and the Payment service, the resilience design and M10 evaluation, the tests, the React client, the ADRs, the C4 diagrams and this report.

**Generative AI usage:** we used Claude (Claude Code) in two ways:

1. To **design the web UI** (visual direction, layout, styling).
2. To **assist with implementing code and drafting documentation** (ADRs, refactor write-ups and this report), always under my direction.

I chose the topic, the architecture (hexagonal model with an MVC delivery layer, and the Booking/Payment split), the patterns and the resilience policies, and I made the design decisions and trade-offs. I reviewed the generated code and text, ran the test suite and the manual end-to-end flows, and corrected the output where needed.

TODO(Arda): adjust the wording of this answer before submitting.

### Question 19: Extras

> Did you implement anything not covered by the questions above? What, and why?
>
> _Recommended length: 0-200 words._

- **Pending-hold expiry (domain change).** Previously an unpaid `PENDING` reservation blocked its slot forever. Now a reservation has `created_at` and `expires_at = created_at + 15 min`. A new `ExpiredState` (status `EXPIRED`) does not block the slot and cannot be paid or cancelled. Expiry is evaluated lazily whenever a reservation is read or checked for overlap (no background job), using an injected `Clock` port. Paying an expired hold returns 409 "This reservation hold has expired". The UI shows the deadline, a countdown and an `EXPIRED` badge.
- **Fault injection** in the Payment service (`PAYMENT_FAILURE_RATE`, `PAYMENT_LATENCY_MS`) to demonstrate M8 live.

**Planned vs. actual architecture.** The design brief planned a hexagonal monolith with in-memory storage, a mock payment adapter and services "deferred to M6–M7". Most of that held:

- The ports became the seams, so the Payment split was an adapter swap.
- Patterns stayed where they were planned.

What changed:

- **Two services** instead of one, cut along the Payment bounded context.
- MVC made explicit on both backends and in the React client.
- Resilience became a first-class concern.
- Storage is still in-memory, as planned.
