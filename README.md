# Pitch Booking – Halı Saha Rezervasyon Sistemi

Course project for **Software Design and Architecture**: Sprint A (Modules 1–5) and
Sprint B (Modules 6–10). The final report is [`reports/README.md`](reports/README.md).

## Design brief

**Problem.** Booking a halı saha (5–7-a-side football pitch) is usually done by phone or
WhatsApp. Players can't see which hours are free or what a given hour costs, owners keep
schedules on paper, and the same hour is easily promised to two teams. We want a simple
online system where players see real availability and prices, and owners keep control of
their pitches and prices.

**Main use cases**

| Actor | Use case |
|---|---|
| Customer | Browse pitches |
| Customer | See the free hourly slots of a pitch for a date, with the price of each slot |
| Customer | Reserve one or more consecutive hours (reservation starts as *Pending*) |
| Customer | Pay for a reservation through the separate Payment service (*Pending → Confirmed*) |
| Customer | An unpaid reservation is held for 15 minutes, then expires and frees the slot (*Pending → Expired*) |
| Customer | Cancel a reservation (*Pending/Confirmed → Cancelled*, the slot is freed) |
| Pitch owner | Register a pitch and change its hourly price (only the owner may) |

**Key quality attributes**

| Attribute | How it is addressed |
|---|---|
| **Consistency: no double booking** | Every reservation is checked against active reservations for overlap on the server (`Reservation.overlaps`, `ReservationService.create_reservation`). Cancelled reservations release their slot. The UI never decides availability. |
| **Correct lifecycle** | The State pattern only allows valid transitions. A cancelled reservation can never be paid, and the card is not charged unless the transition is allowed. |
| **Modifiability** | Hexagonal layers and ports. New tariffs (Strategy), payment providers (Adapter), storage (Repository) or notification channels (Observer) are added as new classes. |
| **Testability** | The domain and use cases have no framework or I/O dependencies, so pytest runs fast without a server or database. |
| **Availability of booking during a payment outage** | Payment is a separate service behind a timeout, a retry with a 3 s budget and a circuit breaker. Browsing and booking never call it; paying returns a clear 503 within 3 s and the reservation stays pending (ADR 0003, refactor 002). |
| **Usability and accessibility** | Clear slot grid, prices on every slot, status badges, friendly error messages taken from the API, confirmation before cancelling, keyboard focus styles, labelled inputs, WCAG AA contrast. |

Pricing: weekday 09–18 = base price · weekday 18–24 = base × 1.3 (peak) · weekend = base × 1.5.
Opening hours are 09:00–24:00, and a reservation is 1–3 whole hours long.

Tech: Python 3.12, [uv](https://docs.astral.sh/uv/), FastAPI, Uvicorn, Pydantic, httpx,
pytest, radon · Vite, React 19, TypeScript, plain CSS. There is no real database yet; each
service keeps its data in memory, which is lost when it restarts.

## How to run

> **Windows note:** on this machine Application Control blocks the `uvicorn.exe` and
> `pytest.exe` launchers that uv puts in `.venv\Scripts`. Always start them as Python
> modules (`python -m …`), as shown below.

You need **uv** (Python 3.12 is installed automatically) and **Node.js 20.19+ or 22.12+**.

### Payment service, booking API and frontend (three terminals)

**Terminal 1: payment service** (from the project root):

```powershell
uv sync
uv run python -m uvicorn payment_service.app:app --port 8001
```

**Terminal 2: booking API** (from the project root):

```powershell
uv run python -m uvicorn pitch_booking.api.app:app --port 8000 --reload
```

The booking API runs on <http://localhost:8000> (docs at <http://localhost:8000/docs>)
and calls the payment service at `PAYMENT_SERVICE_URL` (default `http://localhost:8001`).
Two demo pitches are seeded on startup. Browsing and booking work even if the payment
service is not running; only paying needs it.

**Terminal 3: frontend** (from the project root):

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The frontend calls the API at `http://localhost:8000` by
default. To use another address, copy `frontend/.env.example` to `frontend/.env.local`
and change `VITE_API_URL`. The backend allows CORS from `http://localhost:5173` only.

Production build of the frontend: `npm run build` (output goes to `frontend/dist/`).

Test cards: `4242 4242 4242 4242` is approved and `4000 0000 0000 0002` is declined.
Any 16-digit card ending in `0002` is declined. The payment service contract, test cards
and fault-injection switches (`PAYMENT_FAILURE_RATE`, `PAYMENT_LATENCY_MS`) are in
[`docs/api/payment-service.md`](docs/api/payment-service.md).

### API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/pitches` | List pitches |
| POST | `/pitches` | Owner registers a pitch |
| PATCH | `/pitches/{id}/price` | Owner changes the hourly price |
| GET | `/pitches/{id}/slots?day=2026-11-02` | Hourly slots, prices and availability |
| POST | `/reservations` | Create a reservation (status `PENDING`) |
| GET | `/reservations/{id}` | Reservation details |
| POST | `/reservations/{id}/pay` | Pay through the payment service, which sets status `CONFIRMED` |
| POST | `/reservations/{id}/cancel` | Cancel (status `CANCELLED`, slot becomes free again) |

Errors return `{"detail": "..."}` with 400 (invalid input), 402 (payment declined),
403 (not the owner), 404 (not found), 409 (slot taken / invalid state transition / hold
expired) or 503 (payment service temporarily unavailable; the reservation stays `PENDING`).
The frontend shows the `detail` text to the user.

## How to test

```powershell
uv run python -m pytest
```

| Test file | Covers |
|---|---|
| `tests/test_pricing.py` | Normal / peak / weekend strategies, multi-hour totals, adding a new strategy (OCP) |
| `tests/test_reservation_state.py` | All valid and invalid state transitions |
| `tests/test_slot_availability.py` | Daily slots, booked or cancelled slots, overlap, opening-hours validation |
| `tests/test_reservation_service.py` | Use cases, payment through the gateway port, observers, owner-only price change |
| `tests/test_hold_expiry.py` | 15-minute hold: expiry boundary, expired hold frees the slot, cannot pay or cancel an expired hold (409), confirmed never expires |
| `tests/test_api.py` | End-to-end HTTP flow, error → status-code mapping, CORS for the Vite origin |
| `tests/test_payment_service.py` | Payment API contract: 201 / 402 / 409 / 422 / 404, idempotent replay, health, card data not stored, fault injection |
| `tests/test_http_payment_gateway.py` | Booking → Payment over real HTTP semantics (TestClient and `MockTransport`): kuruş, idempotency key, decline mapping, env URL |
| `tests/test_payment_resilience.py` | Timeout/5xx/connection mapping, retry with backoff, no retry on 402, 3 s budget, breaker open / half-open / close, 503 with reservation still pending, decorator composition |
| `tests/test_architecture.py` | Dependency rule: domain and application import no outer layer; controllers import no domain or infrastructure |

Tests use fakes instead of real time and network: `FixedClock` for hold expiry,
`FakeTime` for backoff and breaker cooldown, `FakePaymentGateway` (`tests/fakes.py`) and
`httpx.MockTransport` for the payment call.

Complexity (M10): `uv run python -m radon cc -s src/pitch_booking/infrastructure/` and
`uv run python -m radon mi -s src/pitch_booking/infrastructure/`.

Frontend type-check and build: `cd frontend && npm run build`.

## Project structure

```
src/pitch_booking/
├── domain/            entities and business rules, no framework imports
│   ├── pitch.py           Pitch entity (owner-only price change)
│   ├── reservation.py     Reservation entity + State pattern
│   ├── pricing.py         Strategy pattern + PriceCalculator
│   ├── slot.py            Slot value object, OpeningHours
│   ├── factories.py       SlotFactory, ReservationFactory
│   ├── events.py          ReservationCreated / Confirmed / Cancelled
│   └── errors.py          Domain exceptions
├── application/       use cases + ports (interfaces)
│   ├── ports.py           Repository, PaymentGateway, ReservationObserver interfaces
│   ├── reservation_service.py
│   ├── availability_service.py
│   ├── pitch_service.py
│   └── event_publisher.py Observer subject
├── infrastructure/    adapters that implement the ports
│   ├── in_memory_repositories.py
│   ├── http_payment_gateway.py  Adapter / ACL: Payment service HTTP API → PaymentGateway
│   ├── retrying_payment_gateway.py         Decorator: retry + 3 s time budget
│   ├── circuit_breaker_payment_gateway.py  Decorator: circuit breaker
│   ├── clock.py           SystemClock, FixedClock (Clock port)
│   └── notifications.py   EmailNotifier, AuditLog observers
├── api/               delivery layer (MVC)
│   ├── controllers/       pitch_controller.py, reservation_controller.py (HTTP ↔ use cases)
│   ├── views/             pitch_views.py, reservation_views.py (JSON view models)
│   └── app.py             FastAPI app, error → status mapping, CORS
└── bootstrap.py       composition root, wires everything together
src/payment_service/   separate Payment service (FastAPI, port 8001)
├── domain/            Payment, ChargeRequest, FakeBank, errors
├── application/       PaymentProcessor (idempotency), PaymentStore port
├── infrastructure/    in-memory store, fault injection
├── controllers/       payment_controller.py, health_controller.py
├── views/             payment view models
└── app.py
frontend/              separate React client, MVC (talks to the API over HTTP only)
├── index.html
└── src/
    ├── models/            types.ts, http.ts, pitchModel.ts, reservationModel.ts (all HTTP calls),
    │                      savedReservations.ts (localStorage), time.ts
    ├── controllers/       hooks: usePitches, useSlots, useBooking, useReservations,
    │                      useReservationActions, useHoldTimer, useRoute, useSavedReservationCount
    ├── views/             App.tsx, pages/ (PitchList, PitchDetail, MyReservations, NotFound),
    │                      components/ (SlotBoard, BookingPanel, ReservationTicket, HoldTimer,
    │                      PaymentUnavailable, StatusBadge, …), format.ts; presentation only
    └── styles/            theme.css (all colour/type variables), app.css
tests/                 pytest suites (see the table above), fakes.py
docs/
├── domain-model.md                        M6: aggregates, bounded contexts, context map, glossary
├── api/payment-service.md                 M7: Payment service contract (v1)
├── adr/0001-architectural-style.md        M5: hexagonal model + MVC delivery (amended)
├── adr/0002-extract-payment-service.md    M7/M9: split along the Payment context
├── adr/0003-payment-resilience.md         M8: timeout, retry, circuit breaker
├── refactors/001-split-reservation-service.md   M2: SOLID refactor
├── refactors/002-resilience-decorators.md       M10: scenario, evaluation, refactor
└── refactors/radon/002-before.txt, 002-after.txt
reports/
├── README.md                              Sprint B final report (course template)
└── figures/                               c4-context.drawio, c4-container.drawio (+ PNG exports)
```

## Sprint A checklist

| # | Module | Requirement | Where it lives |
|---|---|---|---|
| 1 | M1 | Layered package structure, plus `tests/` and `docs/` | `src/pitch_booking/{domain,application,infrastructure,api}/`, `tests/`, `docs/` |
| 2 | M2 | SOLID refactor (SRP, plus DIP and OCP) with before and after | `docs/refactors/001-split-reservation-service.md`. Naive version is in the git history; refactored version is `src/pitch_booking/application/reservation_service.py` |
| 3a | M3 | **Factory** (creational) | `src/pitch_booking/domain/factories.py` (`SlotFactory`, `ReservationFactory`) |
| 3b | M3 | **Adapter** (structural) | Sprint A: `FakeBankPaymentAdapter` adapted an in-process fake bank SDK to the `PaymentGateway` port. Since M7: `src/pitch_booking/infrastructure/http_payment_gateway.py` adapts the Payment service's HTTP API to the same port |
| 3c | M3 | **Repository** behind an interface | `src/pitch_booking/application/ports.py` (interfaces), `src/pitch_booking/infrastructure/in_memory_repositories.py` (implementations) |
| 4a | M4 | **Strategy**: pricing | `src/pitch_booking/domain/pricing.py` |
| 4b | M4 | **State**: reservation lifecycle | `src/pitch_booking/domain/reservation.py` |
| 4c | M4 | **Observer**: notifications | `src/pitch_booking/application/event_publisher.py`, `src/pitch_booking/infrastructure/notifications.py` |
| 5 | M5 | Architectural style ADR (hexagonal monolith; MVC compared; services deferred to M6–M7) | `docs/adr/0001-architectural-style.md` |
| 6 | M5 | **Frontend as a separate presentation client** (React view over the REST API) | `frontend/` (since Sprint B all API calls are in `frontend/src/models/`); CORS in `src/pitch_booking/api/app.py`; rationale in the ADR section *Presentation: a separate frontend client* |
| 7 | — | Frontend screens: pitch list, slots and booking, my reservations (pay/cancel) | since Sprint B: `frontend/src/views/pages/PitchListPage.tsx`, `PitchDetailPage.tsx`, `MyReservationsPage.tsx` |
| — | — | Tests: pricing, state transitions, slot availability | `tests/test_pricing.py`, `tests/test_reservation_state.py`, `tests/test_slot_availability.py` |

## Sprint B checklist

| # | Module | Requirement | Where it lives | Commit |
|---|---|---|---|---|
| 1 | M5 | **MVC made explicit**: backend controllers + views, React MVC client, hexagonal model inside | `src/pitch_booking/api/controllers/`, `api/views/`, `frontend/src/{models,controllers,views}/`; ADR 0001 *Amendment*; `tests/test_architecture.py` | *M6: domain model and bounded contexts*, *Frontend: MVC structure and redesigned UI* |
| 2 | M6 | Domain model (entities, value objects, aggregates), **two bounded contexts**, evidence the boundary is real, context map (Customer/Supplier + ACL), glossary | `docs/domain-model.md` | *M6: domain model and bounded contexts* |
| 3 | M6 | Domain change: pending hold expires after 15 min (`ExpiredState`, `Clock` port) | `src/pitch_booking/domain/reservation.py`, `application/hold_expiry.py`, `infrastructure/clock.py`, `tests/test_hold_expiry.py` | *Pending reservations expire after 15 minutes* |
| 4 | M7 | **Two independently deployable services** with their own stores | `src/pitch_booking/` (:8000), `src/payment_service/` (:8001) | *M7: extract payment service* |
| 5 | M7 | **Real HTTP call** between them | `src/pitch_booking/infrastructure/http_payment_gateway.py` → `POST /v1/payments` | *M7: extract payment service* |
| 6 | M7 | **Documented API contract** (versioned, idempotency) | `docs/api/payment-service.md` | *M7: extract payment service* |
| 7 | M7/M9 | ADR for the split | `docs/adr/0002-extract-payment-service.md` | *M7: extract payment service* |
| 8 | M8 | **Timeout, retry, circuit breaker** on the inter-service call; failure mode, caller behaviour and trade-off written down; 503 with the reservation kept `PENDING` | first version in commit *M8*; final `infrastructure/{http,retrying,circuit_breaker}_payment_gateway.py`; `docs/adr/0003-payment-resilience.md`; `tests/test_payment_resilience.py` | *M8: timeout, retry and circuit breaker on payment call* |
| 9 | M9 | **C4 Context and Container** diagrams | `reports/figures/c4-context.drawio`, `c4-container.drawio` | *Sprint B: C4 diagrams and final report* |
| 10 | M9 | ≥1 real ADR (context, decision, consequences) | `docs/adr/0002-…`, `0003-…`, amended `0001-…` | as above |
| 11 | M10 | **Quality attribute scenario** (source / stimulus / environment / artifact / response / measure), **sensitivity and trade-off point** | `docs/refactors/002-resilience-decorators.md` §1–2 | *M10: quality scenario, evaluation and radon baseline* |
| 12 | M10 | **Refactor** driven by the evaluation (Decorators + 3 s time budget) with **radon before and after** | `docs/refactors/002-resilience-decorators.md` §3–4, `docs/refactors/radon/002-before.txt`, `002-after.txt` | baseline → *M10: split resilience into decorators with a time budget* |
| 13 | Sprint B | Redesigned, accessible UI incl. EXPIRED badge, hold countdown and 503 retry | `frontend/` | *Frontend: MVC structure and redesigned UI* |
| 14 | Sprint B | **Final report** with all 19 questions answered | `reports/README.md` | *Sprint B: C4 diagrams and final report* |

## Design patterns at a glance

- **Factory:** `ReservationFactory` is the only place a `Reservation` is built. It validates
  the e-mail, whole-hour start, 1–3 hours and opening hours, and prices the booking.
  `SlotFactory` generates a day's hourly slots with prices.
- **Adapter:** the Payment service has its own API (`POST /v1/payments`, kuruş,
  `Idempotency-Key`, `402 DECLINED`). `HttpPaymentGateway` converts it to our
  `PaymentGateway.charge(amount, card, reference) -> payment_id` and turns a decline into
  `PaymentDeclinedError`. (In Sprint A the same port was implemented by
  `FakeBankPaymentAdapter` around an in-process fake SDK.)
- **Repository:** use cases depend on `PitchRepository` / `ReservationRepository`. The
  in-memory implementations can later be replaced by a SQL implementation.
- **Strategy:** `NormalPricing`, `PeakHourPricing` and `WeekendPricing` implement
  `PricingStrategy`. `PriceCalculator` picks the first strategy that applies to each hour,
  in priority order (weekend > peak > normal).
- **State:** `PendingState`, `ConfirmedState`, `CancelledState` and `ExpiredState` decide
  which transitions are allowed. An invalid transition raises `InvalidStateTransitionError`
  (HTTP 409). Cancelled and expired reservations no longer block their slot.
- **Pending hold expiry:** an unpaid `PENDING` reservation holds its slots for 15 minutes
  (`PENDING_HOLD` in `domain/reservation.py`). Expiry is evaluated lazily whenever a
  reservation is read or checked for overlap (`application/hold_expiry.py`), using the
  `Clock` port (`SystemClock` in production, `FixedClock` in tests). Paying an expired hold
  returns 409 "This reservation hold has expired".
- **Decorator:** `RetryingPaymentGateway` (retry with exponential backoff inside a 3 s
  budget) and `CircuitBreakerPaymentGateway` (opens after 3 failed calls, 30 s cooldown,
  half-open trial) implement `PaymentGateway` and wrap another gateway. `bootstrap.py`
  composes `CircuitBreaker(Retrying(HttpPaymentGateway))`.
- **MVC:** controllers translate HTTP to use cases, views shape JSON, the hexagon is the
  model; the React client uses the same split (see ADR 0001, *Amendment*).
- **Observer:** `ReservationService` publishes `ReservationCreated`, `ReservationConfirmed`
  and `ReservationCancelled` events. `EmailNotifier` and `AuditLog` subscribe to them in
  `bootstrap.py`.

## Frontend design notes

The client was redesigned in Sprint B with a "matchday" look instead of a generic
dashboard: warm paper background, deep pitch-ink surfaces, one floodlight-lime accent,
Barlow Condensed for display type and tabular numerals for every time and price.

- **MVC:** `models/` hold the API types and the only `fetch` calls; `controllers/` are
  custom hooks that load data, call the models and keep UI state; `views/` render props
  and call controller functions, with no `fetch` and no business rules.
- **Pitch list:** an editorial hero with a tariff board (×1.0 / ×1.3 / ×1.5) and pitch cards
  with a drawn pitch.
- **Pitch detail:** a 7-day strip plus a date input, slots grouped into *Day* and *Evening*
  with the price on each slot (free = green outline, selected = lime, booked/past = struck
  through and disabled), and a sticky booking panel with a 1/2/3-hour segmented control.
- **My reservations:** ticket-style cards with a date stub, status badges (Pending payment,
  Confirmed, Cancelled, Expired), a live hold countdown and progress bar with the
  deadline, the pay form, and a two-step cancel.
- **Payment outage (503):** a dedicated panel says nothing was charged and the slot is
  still held until the deadline, with a "Try payment again" button.
- **Accessibility:** labelled inputs, native radio inputs for duration, `aria-pressed` on
  slots and days, a progress bar with `aria-valuetext`, a skip link, visible focus rings
  (blue on light, lime on dark), 44 px touch targets, `prefers-reduced-motion`, and text
  contrast of at least 4.5:1 for all text/background pairs in `theme.css`.
- **Responsive:** two columns on desktop, one column under 960 px; on phones the top bar
  stacks, the day strip scrolls and the ticket stub becomes a header row.

## Code conventions

The source code (Python, TypeScript and CSS) contains no comments or docstrings by
design. Explanations live in this README, in `docs/` and in `reports/`.
