# Project report: Software Design and Architecture

Copy this file (and this whole `reports/` folder) into your own project repository at
`<your-repo>/reports/README.md`, and fill it out as your project progresses. Replace each
`--- answer here ---` placeholder with your actual answer: don't rename headings or remove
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

- **FastAPI**: web framework for both services. Its routers are our MVC controllers, its dependency injection supplies the container and the signed-in user, its exception handlers map domain errors to status codes, and it generates OpenAPI docs at `/docs`.
- **Uvicorn**: runs each service as its own process (:8000 and :8001 locally, one Render web service each in production).
- **Pydantic**: view models that validate input (422) and serialise responses.
- **httpx**: Booking's HTTP client for the Payment service. `MockTransport` scripts timeouts, connection errors and 503s in tests.
- **psycopg 3 + psycopg_pool**: the plain-SQL Postgres adapters with a small connection pool.
- **PyJWT**: verifies Supabase access tokens (signature via JWKS or secret, expiry, audience).
- **Supabase** (Postgres + Auth) and **supabase-js** in the browser: managed database and e-mail/password login on the free tier.
- **Render** and **Vercel**: free hosting for the two APIs and the SPA.
- **pytest**: 190 offline tests plus 8 Postgres integration tests; **radon**: M10 metrics.
- **Vite + React 19 + TypeScript**: the browser client; **uv**: Python and dependency management.

## Structure and design principles (Modules 1-2)

### Question 3: Package structure

> How is your codebase organized into packages/modules? What was the reasoning behind that
> structure?
>
> _Recommended length: 100-200 words._

The repository holds two Python packages under `src/`, one per deployable service, plus the React client:

- `src/pitch_booking/` (Booking API), split by layer:
  - `domain/`: entities, value objects and rules, with no framework or vendor imports.
  - `application/`: use cases plus the **ports** (`PitchRepository`, `ReservationRepository`, `UnitOfWork`, `PaymentGateway`, `TokenVerifier`, `Clock`, `ReservationObserver`).
  - `infrastructure/`: adapters for those ports: in-memory and Postgres repositories, the Supabase and development token verifiers, the HTTP payment gateway and its resilience decorators, clocks, observers.
  - `api/`: the MVC delivery layer (`controllers/`, `views/`, `app.py`).
  - `bootstrap.py`: the single composition root. It reads the environment and picks the adapters.
- `src/payment_service/`: the same shape.
- `frontend/src/`: `models/` (HTTP and auth), `controllers/` (hooks) and `views/`.
- `db/migrations/`, `render.yaml`, `tests/` and `docs/`.

The reasoning is the **dependency rule**: dependencies only point inwards, so business rules are tested without HTTP, a database or Supabase, and storage or login are swapped by configuration in `bootstrap.py` only. `tests/test_architecture.py` fails if `domain/` or `application/` import an outer layer, a framework, `jwt`, `psycopg` or `supabase`, or contain SQL; if a vendor library is used outside `infrastructure/`; or if a controller imports `domain/`.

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

- **Entities:** `Pitch` (owner `UserId`, base hourly price; only the owner may change it) and `Reservation` (pitch, customer `UserId` and e-mail, start, 1–3 hours, price, payment reference, `created_at`/`expires_at`, lifecycle state). The Payment context has `Payment`.
- **Value objects:** `Slot` (regenerated per request, no identity), `OpeningHours`, prices, `UserId`.
- **Aggregates:** **Reservation** is the root that enforces *no two active reservations of a pitch overlap* and its own 15-minute hold. **Pitch** is small and referenced by id. **Payment** guarantees *one idempotency key = at most one charge*.

**Three bounded contexts:**

- **Booking:** pitches, slots, tariffs, reservations.
- **Payment:** payments, cards, idempotency.
- **Identity:** users, passwords, sessions and tokens. **Supabase Auth** owns it; we do not model users.

The boundaries are real because changes land on one side only: a holiday tariff changes Booking, refunds or 3-D Secure change Payment, social login or multi-factor auth change Identity. Concepts are also modelled differently:

| Concept | Booking | Payment |
|---|---|---|
| Money | `Decimal` lira (`1560.00`) | integer **kuruş** (`156000`) |
| "Reference" | a reservation with a lifecycle | an opaque string; the `Idempotency-Key` de-duplicates |
| Success | `CONFIRMED` | `APPROVED` |

To Booking a user is only a `UserId` plus e-mail; to Identity it is an account with a password and sessions.

**Context map:** Payment is the **upstream supplier** with a versioned contract, and Booking protects itself with an **Anti-Corruption Layer** (`PaymentGateway` + `HttpPaymentGateway`). Identity is upstream too, and Booking is **conformist** to Supabase's user model (`sub`, `email`, `aud`), contained in one ACL: the `TokenVerifier` port, whose adapter verifies the JWT and returns `AuthenticatedUser(user_id, email)`. A glossary is in the same document.

## Microservices (Module 7)

### Question 9: Service decomposition

> Is your system one service or several? If several, how did you decide the boundaries? If one,
> explain why splitting it further would not have helped.
>
> _Recommended length: 150-300 words._

**Several: two independently deployable services**, each with its own process and its own data:

| Service | Package | Runs on | Owns |
|---|---|---|---|
| Booking API | `src/pitch_booking/` | :8000 locally, Render | pitches, slots, pricing, reservations; schema `booking` |
| Payment Service | `src/payment_service/` | :8001 locally, Render | card charging, idempotency; schema `payment` |

They share no code and no tables and talk over HTTP/JSON. On Supabase they use one free Postgres server, but each owns a **schema**, and neither service's SQL names the other's (an architecture test checks it).

**How we chose the boundary:** along the **bounded contexts** from M6, not along technical layers. Payment changes for different reasons (bank, 3-D Secure, refunds), holds the most sensitive data and fails independently. Isolating it gives:

- **independent deployment** while the v1 contract holds;
- **independent failure**: browsing and booking keep working when Payment is down;
- **PCI-style isolation**: Payment stores only a fingerprint and the last four digits.

**Rejected alternatives:**

- **Booking | Notification:** already decoupled by the Observer; it would need a message broker.
- **Pitch catalogue | Reservations:** they share the "no overlap" invariant; a network hop would cut through one consistency boundary.
- **Our own Identity service:** Identity is a real third context, but Supabase Auth runs it. We only verify its tokens.

The split proved the hexagon: Payment became a new adapter behind the existing `PaymentGateway` port, and later Postgres and Supabase Auth were also only adapters plus wiring. The costs are network failures (Q11), more processes to run and no shared transaction (Q12). ADR 0002 records the decision (Q13).

### Question 10: API design

> How do your services (or your service and its clients) communicate? Describe the API contract
> for at least one endpoint.
>
> _Recommended length: 100-200 words._

All communication is **synchronous REST over HTTP/JSON**:

- **SPA → Booking API.** `GET /pitches` and `GET /pitches/{id}/slots?day=` are public. Every other endpoint needs `Authorization: Bearer <Supabase access token>`: `POST /pitches`, `PATCH /pitches/{id}/price`, `POST /reservations`, `GET /reservations/{id}`, `POST /reservations/{id}/pay|cancel`, `GET /me/reservations`, `GET /me/pitches`. The user comes only from the verified token, never from the body. Errors are `{"detail": ...}`: **401** no or invalid token, **403** not the pitch owner, **404** unknown or another user's reservation, plus 400/402/409/503.
- **SPA → Supabase Auth:** sign-up and sign-in through supabase-js.
- **Booking → Payment:** versioned `/v1`, integer kuruş (`docs/api/payment-service.md`):

```http
POST /v1/payments
Idempotency-Key: reservation-7

{"amount_kurus": 156000, "card_number": "4242424242424242", "reference": "reservation-7"}
```

| Status | Body |
|---|---|
| `201` | `{"payment_id": "PAY-1000", "status": "APPROVED", ...}` |
| `402` | `{"detail": "Insufficient funds", "code": "DECLINED"}` |
| `409` | same key, different body (`IDEMPOTENCY_CONFLICT`) |
| `422` / `503` | invalid input / `UNAVAILABLE` |

The same key with the same body returns the **original** 201 and never charges twice.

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

Yes, in two places.

**Booking ↔ Payment.** Confirming a reservation spans two services with no shared transaction. During a partition we choose **consistency over availability for payment**: a reservation is confirmed only after an **approved** charge has been seen; otherwise the customer gets a 503 and the reservation stays `PENDING`. Browsing, slots and new holds stay available. A lost response after a successful charge is resolved by the **idempotency key**: the retry receives the original payment, not a second charge. A charge whose hold expired before the retry would need a refund flow (future work).

**Booking with a shared database.** In memory, one process serialised bookings by accident. With Postgres, two requests can both pass the overlap check. `create_reservation` therefore runs inside `UnitOfWork.locking_pitch`: one transaction that locks the pitch row (`SELECT … FOR UPDATE`), expires overdue holds, checks overlap and inserts. The second request waits for the lock and then gets 409. An exclusion constraint on `booking.reservations` is the backstop. Concurrent bookings of one pitch are serialised; other pitches are not blocked.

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

**Context:** the *Customer* and the *Pitch owner* use the **Pitch Booking System** (SPA on Vercel, Booking API on Render). It depends on **Supabase Auth** (Identity), **Supabase Postgres**, the separate **Payment Service** and a mock **e-mail system**.

**Containers:** the **React SPA**; the **Booking API** (MVC around a hexagon, with token verifier, Postgres repositories and the payment chain); the **Payment API**; and in Supabase, **Auth** plus the schemas **`booking`** and **`payment`**, each used by one service only.

**Walk-through: sign in, book and pay** (numbers 1–4 are on the container diagram):

1. The SPA loads, pings both `/health` endpoints to wake sleeping Render services, and `usePitches` calls the public `GET /pitches`.
2. **Sign in.** The customer enters e-mail and password; supabase-js in `models/` gets an access token from Supabase Auth (1). From now on `http.ts` sends `Authorization: Bearer <token>` (2).
3. They pick a day: `GET /pitches/{id}/slots?day=…`. `AvailabilityService` lazily expires overdue holds, `SlotFactory` prices 15 hourly slots with the **Strategy** chain, and overlapping slots are unavailable.
4. **Reserve.** `POST /reservations {pitch_id, start, hours}`. The `CurrentUser` dependency passes the token to `SupabaseTokenVerifier`, which checks signature, expiry and audience (3) and returns user id and e-mail. In one transaction (4) the pitch row is locked, `ReservationFactory` validates and prices, the overlap check runs, and a `PENDING` row is inserted with `expires_at = now + 15 min`. The **Observer** sends the "received" e-mail.
5. **Pay.** `POST /reservations/{id}/pay` loads the reservation only if it belongs to the caller (else 404), runs `ensure_can_confirm()` (**State**), then the chain `CircuitBreaker → Retry → Http` sends `POST /v1/payments` with `Idempotency-Key: reservation-{id}`.
6. The Payment Service checks idempotency, asks the FakeBank, stores the payment in schema `payment` and returns 201, or 402 on a decline.
7. Booking saves the reservation as `CONFIRMED`; *My reservations* (`GET /me/reservations`) shows the ticket.
8. If Payment is down, the chain gives up within 3 s (at once when the breaker is open): 503, the reservation stays `PENDING`, and the UI offers *Try payment again*. A 401 at any step sends the user back to sign-in.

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

- **Deciding the service boundary.** It was tempting to split notifications, the pitch catalogue or pricing. For each candidate we asked *what changes independently, and what invariant would a network hop cut through?* Only Payment had independent change reasons, sensitive data and its own failure modes, so we split once and wrote the reasoning down in ADR 0002.
- **Idempotency versus retries.** Retries looked trivial until we asked what happens if the first charge succeeded and only the response was lost. We designed the contract first (`Idempotency-Key: reservation-{id}`, same key and body returns the original, a different body gets 409, only approved charges bind a key) and only then added retries.
- **Adding Supabase without losing the offline setup.** The instructor must be able to run the project with no accounts, and the tests must not need a network. We kept every Supabase detail behind ports (`TokenVerifier`, repositories, `UnitOfWork`), chose adapters only in `bootstrap.py`, added a development login (`dev:<email>`) that refuses to start in production, removed deployment variables in `conftest.py`, and made the Postgres tests opt-in through `TEST_DATABASE_URL`.
- **Double booking with a real database.** In memory the overlap check was safe by accident. With Postgres two requests could both pass it. The fix had to stay out of the use case's vocabulary: a `UnitOfWork.locking_pitch` port implemented with `SELECT … FOR UPDATE`, plus an exclusion constraint as a backstop.
- **Free-plan hosting details.** Supabase's direct database host is IPv6-only, so Render must use the session pooler. Render's free services sleep, which resets the circuit breaker and makes the first request slow, so we added a wake-up ping and banner and documented the cold-start 503. The server clock had to use the pitches' time zone (`TZ=Europe/Istanbul`), or the hold countdown would be three hours off.
- **Windows launcher restriction and time-based tests.** Application Control blocks the `.exe` launchers in `.venv\Scripts`, so every tool runs as a module (`python -m …`). Hold expiry, backoff and breaker cooldown use injected clocks, so the suite stays fast.

### Question 18: Contributions and AI tool usage

> State each team member's individual contributions. Additionally, state if/how you used
> generative AI tools (ChatGPT, Copilot, etc.) in the project.
>
> _Recommended length: 50-300 words._

**Habil Arda Koyunlu (single member):** did all parts. That covers the topic and design brief, the architecture and pattern choices, the domain model and bounded contexts, the Booking API and the Payment service, the resilience design and M10 evaluation, the tests, the React client, the ADRs, the C4 diagrams and this report.

**Generative AI usage:** I used Claude (Claude Code) in two ways:

1. To **design the web UI** (visual direction, layout, styling).
2. To **assist with implementing code and drafting documentation** (ADRs, refactor write-ups and this report), always under my direction.

I chose the topic, the architecture (hexagonal model with an MVC delivery layer, and the Booking/Payment split), the patterns and the resilience policies, and I made the design decisions and trade-offs. I reviewed the generated code and text, ran the test suite and the manual end-to-end flows, and corrected the output where needed.

### Question 19: Extras

> Did you implement anything not covered by the questions above? What, and why?
>
> _Recommended length: 0-200 words._

- **Pending-hold expiry (domain change).** An unpaid `PENDING` reservation now expires 15 minutes after `created_at` (`ExpiredState`), evaluated lazily with an injected `Clock`. The UI shows a countdown and an `EXPIRED` badge.
- **Fault injection** in the Payment service (`PAYMENT_FAILURE_RATE`, `PAYMENT_LATENCY_MS`) to demonstrate M8 live.
- **Real accounts and storage on Supabase.** E-mail/password login with Supabase Auth, JWTs verified in the API, data in Postgres with Row Level Security and one schema per service. All of it sits behind ports, with in-memory storage and a development login as the fallback (ADR 0004).
- **Public deployment.** The SPA is on Vercel and both APIs are Render free web services, with a production guard and a cold-start banner (`docs/deployment.md`).

**Planned vs. actual architecture.** The brief planned a hexagonal monolith with in-memory storage, a mock payment adapter and services "deferred to M6–M7". What held: the ports became the seams, and the patterns stayed where they were planned. What changed:

- **two services**, cut along the Payment context;
- MVC made explicit, and resilience a first-class concern;
- storage moved to **Supabase Postgres** and identity to **Supabase Auth**, both as adapters, with in-memory kept as the default.
