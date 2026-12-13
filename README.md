# Pitch Booking – Halı Saha Rezervasyon Sistemi

**Live:** <https://pitch-booking-eta.vercel.app> · **API docs:**
<https://pitch-booking-api-q3vu.onrender.com/docs>

> The two APIs run on Render's free plan and sleep after 15 minutes without traffic, so
> the first request after a pause can take about a minute.

Course project for **Software Design and Architecture**: Sprint A (Modules 1–5) and
Sprint B (Modules 6–10), extended with real accounts and storage on **Supabase**
(Postgres + Supabase Auth) and a public deployment (SPA on **Vercel**, both APIs on
**Render**). The final report is [`reports/README.md`](reports/README.md).

Without any configuration everything still runs locally **in memory** with a
**development login**, and all tests run offline. Supabase is switched on only by
environment variables (see *Configuration*).

## Design brief

**Problem.** Booking a halı saha (5–7-a-side football pitch) is usually done by phone or
WhatsApp. Players can't see which hours are free or what a given hour costs, owners keep
schedules on paper, and the same hour is easily promised to two teams. We want a simple
online system where players see real availability and prices, and owners keep control of
their pitches and prices.

**Main use cases**

| Actor | Use case |
|---|---|
| Customer / owner | Create an account, sign in and out |
| Customer | Browse pitches |
| Customer | See the free hourly slots of a pitch for a date, with the price of each slot |
| Customer | Reserve one or more consecutive hours (reservation starts as *Pending*) |
| Customer | Save cards and top up a wallet balance from a saved card (Payment service) |
| Customer | Pay a reservation from the wallet (*Pending → Confirmed*); too little balance → clear *insufficient balance* message, top up, retry |
| Customer | An unpaid reservation is held for 15 minutes, then expires and frees the slot (*Pending → Expired*) |
| Customer | Cancel a reservation (*Pending/Confirmed → Cancelled*, the slot is freed; a paid one is refunded to the wallet) |
| Customer | See *my reservations* on any device (only their own) |
| Pitch owner | Register a pitch and change its hourly price (only the owner may), see *my pitches* |

**Key quality attributes**

| Attribute | How it is addressed |
|---|---|
| **Consistency: no double booking** | Every reservation is checked against active reservations for overlap on the server (`Reservation.overlaps`, `ReservationService.create_reservation`). The check and the insert run in one transaction that locks the pitch (`UnitOfWork`: `SELECT … FOR UPDATE` in Postgres, a per-pitch lock in memory), backed by a Postgres exclusion constraint. Cancelled and expired reservations release their slot. The UI never decides availability. |
| **Security: users only act on their own data** | Supabase Auth issues JWTs; the API verifies signature, expiry and audience (`TokenVerifier`). Owner and customer come from the token, never from the request body. Other users' reservations are 404, other owners' prices 403. Tables have Row Level Security with no public policies. |
| **Correct lifecycle** | The State pattern only allows valid transitions. A cancelled reservation can never be paid, and the wallet is not debited unless the transition is allowed. |
| **Modifiability** | Hexagonal layers and ports. New tariffs (Strategy), payment providers (Adapter), storage (Repository) or notification channels (Observer) are added as new classes. |
| **Testability** | The domain and use cases have no framework, vendor or I/O dependencies (enforced by `tests/test_architecture.py`), so pytest runs fast without a server, database or network. Postgres integration tests run only when `TEST_DATABASE_URL` is set. |
| **Availability of booking during a payment outage** | Payment is a separate service behind a timeout, a retry with a 3 s budget and a circuit breaker. Browsing and booking never call it; paying returns a clear 503 within 3 s and the reservation stays pending (ADR 0003, refactor 002). |
| **Usability and accessibility** | Clear slot grid, prices on every slot, status badges, friendly error messages taken from the API, confirmation before cancelling, keyboard focus styles, labelled inputs, WCAG AA contrast. |

Pricing: weekday 09–18 = base price · weekday 18–24 = base × 1.3 (peak) · weekend = base × 1.5.
Opening hours are 09:00–24:00, and a reservation is 1–3 whole hours long.

Tech: Python 3.12, [uv](https://docs.astral.sh/uv/), FastAPI, Uvicorn, Pydantic, httpx,
psycopg 3 (+ pool), PyJWT, pytest, radon · Vite, React 19, TypeScript, supabase-js, plain
CSS · Supabase (Postgres, Auth), Render, Vercel. Without `DATABASE_URL` /
`PAYMENT_DATABASE_URL` each service keeps its data in memory, which is lost when it
restarts.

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
and change `VITE_API_URL`. The backend allows CORS from `http://localhost:5173` unless
`ALLOWED_ORIGINS` says otherwise.

**Signing in (development login).** With no Supabase configuration the sign-in page asks
only for an e-mail address and signs you in as that user (the browser sends the token
`dev:<email>`). Two demo pitches are seeded and belong to `kadikoy.owner@example.com`
and `besiktas.owner@example.com`: sign in as one of them to change that pitch's price
under *My pitches*, or as anyone else to see the 403. The development login is refused
when `APP_ENV=production`.

Production build of the frontend: `npm run build` (output goes to `frontend/dist/`).

### Run against Supabase

Create the Supabase project and run `db/migrations/*.sql` as described in
[`docs/deployment.md`](docs/deployment.md) §1, copy `.env.example` to `.env` and
`frontend/.env.example` to `frontend/.env.local`, fill in the values, then start the
services with the env file:

```powershell
uv run --env-file .env python -m uvicorn payment_service.app:app --port 8001
uv run --env-file .env python -m uvicorn pitch_booking.api.app:app --port 8000 --reload
cd frontend; npm run dev
```

The sign-in page now uses Supabase Auth (e-mail + password, sign-up with confirmation).
Deploying to Render and Vercel is described step by step in `docs/deployment.md`.

### Configuration

All backend configuration is read in one place per service: `Settings` in
`src/pitch_booking/bootstrap.py` and `PaymentSettings` in `src/payment_service/bootstrap.py`.

| Variable | Service | Effect when unset |
|---|---|---|
| `DATABASE_URL` | booking API | in-memory repositories, two demo pitches seeded |
| `PAYMENT_DATABASE_URL` | payment | in-memory payment store |
| `SUPABASE_URL` | booking API | development login (`dev:<email>` tokens) |
| `SUPABASE_JWT_SECRET` | booking API | tokens are verified with the project's public signing keys (JWKS from `SUPABASE_URL`) |
| `ALLOWED_ORIGINS` (comma-separated) | booking API | `http://localhost:5173`, `http://127.0.0.1:5173` |
| `PAYMENT_SERVICE_URL` | booking API | `http://localhost:8001` |
| `APP_ENV` | both | `development`. With `production` the services refuse to start without a database URL (and, for the API, without `SUPABASE_URL`) |
| `PAYMENT_FAILURE_RATE`, `PAYMENT_LATENCY_MS` | payment | no injected faults |
| `VITE_API_URL` | frontend | `http://localhost:8000` |
| `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | frontend | development login screen |
| `INTERNAL_SERVICE_TOKEN` | both | `dev-internal-service-token`. Shared secret for Booking → Payment (`X-Internal-Token`); must be the same on both services and is required with `APP_ENV=production` |
| `SUPABASE_URL`, `SUPABASE_JWT_SECRET`, `ALLOWED_ORIGINS` | payment | as for the booking API: the browser calls the payment service directly, so it verifies user tokens and needs CORS too |
| `VITE_PAYMENT_URL` | frontend | `http://localhost:8001`. **Required when deployed**: the Wallet screens (cards, balance, top-up) call the payment service here |

Real values live in `.env` and `frontend/.env.local`, which git ignores. Only the
`.env.example` files are committed.

### Wallet, test cards and the insufficient-balance flow

Paying works from a **wallet balance** (ADR 0005). Save a card under **Wallet**, top up,
then press **Pay from balance** on a reservation.

| Test card | Save | Top-up |
|---|---|---|
| `4242 4242 4242 4242` | saved as `•••• 4242` | approved |
| `4000 0000 0000 0002` (any 16 digits ending in `0002`) | saved as `•••• 0002` | declined, *Insufficient funds* (402) |

Top-ups are 10–20,000 TL each. Only a bank token and the last four digits are stored.

**Try the insufficient-balance flow** (dev login, no `.env`):

1. Sign in as `ali@example.com`, open **Wallet**, save `4242 4242 4242 4242` and top up 500 TL.
2. Book a Saturday evening slot on *Kadıköy Arena* for 3 hours (3 × 1,800 TL = 5,400 TL).
3. In **My reservations** press **Pay … from balance** → *Not enough balance: your
   balance is ₺500, this booking costs ₺5,400*. The reservation stays pending.
4. Press **Top up ₺4,900** (prefilled), confirm, then **Pay now** → *Confirmed*.
5. Cancel it → the full amount comes back as a *Refund* in the wallet's transactions.

The payment service contract and the fault-injection switches (`PAYMENT_FAILURE_RATE`,
`PAYMENT_LATENCY_MS`) are in [`docs/api/payment-service.md`](docs/api/payment-service.md).

### API endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | public | Liveness check (used by Render and to wake the service) |
| GET | `/pitches` | public | List pitches |
| GET | `/pitches/{id}/slots?day=2026-11-02` | public | Hourly slots, prices and availability |
| POST | `/pitches` | bearer | Register a pitch; the caller becomes its owner. Body `{name, hourly_price}` |
| PATCH | `/pitches/{id}/price` | bearer, owner | Change the hourly price. Body `{hourly_price}` |
| POST | `/reservations` | bearer | Create a reservation (status `PENDING`) for the caller. Body `{pitch_id, start, hours}` |
| GET | `/reservations/{id}` | bearer, own | Reservation details |
| POST | `/reservations/{id}/pay` | bearer, own | No body. Debits the caller's wallet through the payment service, status `CONFIRMED`; 402 `INSUFFICIENT_BALANCE` if the balance is too low |
| POST | `/reservations/{id}/cancel` | bearer, own | Cancel (status `CANCELLED`, slot becomes free again); a `CONFIRMED` one is refunded first |
| GET | `/me/reservations` | bearer | The caller's reservations |
| GET | `/me/pitches` | bearer | The caller's pitches |

Payment service, called **directly by the browser** with the same token (full contract in
`docs/api/payment-service.md`):

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/cards` | Save a card `{card_number, holder_name, expiry_month, expiry_year}`; returns only brand, last 4, `•••• 4242` |
| GET | `/v1/cards` | The caller's saved cards (masked) |
| DELETE | `/v1/cards/{card_id}` | Remove one of the caller's cards |
| GET | `/v1/wallet` | `{balance_kurus, entries}` (20 most recent ledger entries) |
| POST | `/v1/wallet/top-ups` | `Idempotency-Key` + `{card_id, amount_kurus}`; 402 `DECLINED` for the declined test card |

`POST /v1/payments` and `POST /v1/refunds` are internal (Booking only, `X-Internal-Token`).

*bearer* = `Authorization: Bearer <token>`: a Supabase access token, or `dev:<email>` in
development mode. The user id and e-mail come only from the verified token; `owner_id`
and `customer_email` are not accepted in request bodies any more.

Errors return `{"detail": "..."}` with 400 (invalid input), 401 (missing, invalid or
expired token), 402 (`{"code": "INSUFFICIENT_BALANCE", "balance", "required"}` or payment
rejected), 403 (not the pitch owner), 404 (not found, or a
reservation of another user), 409 (slot taken / invalid state transition / hold expired)
or 503 (payment service temporarily unavailable; a reservation being paid stays `PENDING`,
one being cancelled stays `CONFIRMED`).
The frontend shows the `detail` text to the user and sends the user back to sign-in on 401.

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
| `tests/test_api.py` | End-to-end HTTP flow with dev tokens, error → status-code mapping, 401 on every protected endpoint, 404 for other users' reservations, 403 for other owners' prices, `/me/*`, user taken from the token not the body, CORS from settings |
| `tests/test_auth.py` | `DevTokenVerifier`; `SupabaseTokenVerifier` with locally signed HS256 and ES256 JWTs (expired, wrong audience/issuer/signature, `alg: none`, no e-mail); settings parsing; production refuses dev login and in-memory storage |
| `tests/test_storage.py` | Overlap check and insert run inside the pitch transaction; 12 concurrent bookings → exactly one; adapter selection from `DATABASE_URL` / `PAYMENT_DATABASE_URL`; seeding only in memory |
| `tests/test_postgres.py` | **Skipped unless `TEST_DATABASE_URL` is set.** Postgres repositories and payment store round trips, lazy expiry written back, concurrent double booking across two pools, exclusion constraint, RLS on with no policies |
| `tests/test_deployment_config.py` | `render.yaml` (free plan, health checks, `APP_ENV=production`, secrets `sync: false`), `vercel.json`, empty secrets in `.env.example`, `/health` |
| `tests/test_payment_service.py` | Cards: masking, no card number stored or echoed (also in 422), ownership 404, auth 401. Wallet: top-up OK / declined / idempotent / limits, payment debit, `INSUFFICIENT_BALANCE` 402 with both amounts, idempotent debit, 10 concurrent debits never go negative, refunds once, ledger sum = balance, internal token required, fault injection, CORS |
| `tests/test_payment_config.py` | Payment settings, production guard (database, Supabase, service token), dev user ids equal Booking's, Supabase tokens verified by the payment service itself |
| `tests/test_payment_postgres.py` | **Skipped unless `TEST_DATABASE_URL` is set.** Cards without card numbers, ledger round trip and cached balance = entry sum, concurrent debits across two pools, immutable entries, `CHECK` against negative balance |
| `tests/test_http_payment_gateway.py` | Booking → Payment over real HTTP semantics against the real payment app: wallet debit in kuruş, idempotency key, service token, insufficient balance in TL, refund, pay + cancel end to end, env URL |
| `tests/test_payment_resilience.py` | Timeout/5xx/connection mapping, retry with backoff, no retry on 402 (incl. insufficient balance), refunds through the same chain, 3 s budget, breaker open / half-open / close, 503 with reservation still pending, decorator composition |
| `tests/test_architecture.py` | Dependency rule: domain and application import no outer layer, no framework and no vendor library (`jwt`, `psycopg`, `supabase`) and contain no SQL; vendor libraries only in `infrastructure/`; each service's SQL names only its own schema; controllers import no domain or infrastructure; `@supabase/` only in `frontend/src/models/` |

Tests use fakes instead of real time and network: `FixedClock` for hold expiry,
`FakeTime` for backoff and breaker cooldown, `FakePaymentGateway` (`tests/fakes.py`) and
`httpx.MockTransport` for the payment call, dev tokens instead of Supabase, and locally
signed JWTs for the Supabase verifier. `tests/conftest.py` removes the deployment
variables (`DATABASE_URL`, `SUPABASE_URL`, …) from the environment, so a configured shell
cannot make the normal test run touch a real service.

Postgres integration tests (they **truncate** the tables, so use a throwaway database):

```powershell
$env:TEST_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/postgres"
uv run python -m pytest -m postgres
```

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
│   ├── user.py            UserId (the only thing Booking knows about a user)
│   ├── factories.py       SlotFactory, ReservationFactory
│   ├── events.py          ReservationCreated / Confirmed / Cancelled
│   └── errors.py          Domain exceptions
├── application/       use cases + ports (interfaces)
│   ├── ports.py           Repository, UnitOfWork, PaymentGateway, Clock, ReservationObserver,
│   │                      TokenVerifier + AuthenticatedUser
│   ├── reservation_service.py
│   ├── availability_service.py
│   ├── pitch_service.py
│   └── event_publisher.py Observer subject
├── infrastructure/    adapters that implement the ports
│   ├── in_memory_repositories.py, in_memory_unit_of_work.py   default, no configuration
│   ├── postgres_database.py      psycopg connection pool + per-request transaction
│   ├── postgres_repositories.py  Postgres repositories + PostgresUnitOfWork (FOR UPDATE)
│   ├── supabase_token_verifier.py  ACL: Supabase JWT → AuthenticatedUser (JWKS or secret)
│   ├── dev_token_verifier.py       dev:<email> tokens, development only
│   ├── http_payment_gateway.py  Adapter / ACL: Payment service HTTP API → PaymentGateway
│   ├── retrying_payment_gateway.py         Decorator: retry + 3 s time budget
│   ├── circuit_breaker_payment_gateway.py  Decorator: circuit breaker
│   ├── clock.py           SystemClock, FixedClock (Clock port)
│   └── notifications.py   EmailNotifier, AuditLog observers
├── api/               delivery layer (MVC)
│   ├── controllers/       pitch, reservation, me, health controllers (HTTP ↔ use cases);
│   │                      dependencies.py: container + CurrentUser (Bearer token → user)
│   ├── views/             pitch_views.py, reservation_views.py, health_views.py (JSON view models)
│   └── app.py             FastAPI app, error → status mapping, CORS from settings
└── bootstrap.py       composition root: Settings from env, picks adapters, wires everything
src/payment_service/   separate Payment service (FastAPI, port 8001)
├── domain/            Card, Wallet + LedgerEntry (limits, balance rules), FakeBank (tokenize, charge), errors
├── application/       CardService, WalletService (per-user lock, idempotency), ports
├── infrastructure/    in-memory and Postgres card/ledger stores, Supabase + dev token verifiers,
│                      clock, fault injection
├── controllers/       card, wallet, payment (internal), health; dependencies (user token, service token)
├── views/             payment view models
├── bootstrap.py       PaymentSettings from env, production guard, wiring
└── app.py             FastAPI app, error mapping, CORS, validation errors without input values
frontend/              separate React client, MVC (talks to the API over HTTP only)
├── index.html, vercel.json, .env.example
└── src/
    ├── models/            types.ts, config.ts (VITE_ env), http.ts (bearer token, 401),
    │                      pitchModel.ts, reservationModel.ts, auth.ts (AuthProvider + store),
    │                      supabaseAuth.ts, devAuth.ts, serverStatus.ts (wake-up), time.ts,
    │                      walletModel.ts + walletStore.ts (payment service), money.ts
    ├── controllers/       hooks: useAuth, useLoginForm, usePitches, useSlots, useBooking,
    │                      useReservations, useReservationActions, useMyPitches, useHoldTimer,
    │                      useRoute, useServerWake, useWallet, useCards, useTopUp
    ├── views/             App.tsx, pages/ (PitchList, PitchDetail, MyReservations, MyPitches,
    │                      Wallet, Login, NotFound), components/ (NavBar with account menu and
    │                      balance, WakeBanner, TopUpForm, CardsPanel, TransactionList,
    │                      SlotBoard, BookingPanel, ReservationTicket, HoldTimer,
    │                      PaymentUnavailable, StatusBadge, …), format.ts; presentation only
    └── styles/            theme.css (all colour/type variables), app.css
db/migrations/         0001_booking_schema.sql, 0002_payment_schema.sql, 0003_payment_wallet.sql
                       (paste into Supabase in order)
render.yaml            Render Blueprint: two free web services
.env.example           backend variables (copy to .env, never commit .env)
tests/                 pytest suites (see the table above), fakes.py, payment_support.py
docs/
├── domain-model.md                        M6: aggregates, bounded contexts, context map, glossary
├── api/payment-service.md                 M7: Payment service contract (v1)
├── adr/0001-architectural-style.md        M5: hexagonal model + MVC delivery (amended)
├── adr/0002-extract-payment-service.md    M7/M9: split along the Payment context
├── adr/0003-payment-resilience.md         M8: timeout, retry, circuit breaker
├── adr/0004-supabase-persistence-and-auth.md  Supabase behind ports, Identity, RLS, hosting
├── adr/0005-wallet-ledger-and-card-tokenization.md  cards, wallet ledger, atomic debit, service token
├── deployment.md                          Supabase, Render, Vercel step by step + live checklist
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

## Supabase and deployment checklist

| # | Requirement | Where it lives | Commit |
|---|---|---|---|
| 1 | **Identity context** (Supabase Auth), `UserId` in the domain, context map entry | `docs/domain-model.md` §2–3, `domain/user.py` | *Identity context: auth port, dev and Supabase token verifiers* |
| 2 | **Auth port** `TokenVerifier` + Supabase and dev adapters; 401 / 403 / 404 rules; `/me/*` | `application/ports.py`, `infrastructure/{supabase,dev}_token_verifier.py`, `api/controllers/`, `tests/test_auth.py`, `tests/test_api.py` | same |
| 3 | **Postgres adapters** behind the existing ports, schema per service | `infrastructure/postgres_*.py`, `payment_service/infrastructure/postgres_store.py` | *Postgres repositories behind the existing ports* |
| 4 | **Migrations** with **RLS** and no public policies | `db/migrations/` | same |
| 5 | **Concurrency-safe overlap check** (`UnitOfWork`, `FOR UPDATE`, exclusion constraint) | `application/reservation_service.py`, `infrastructure/postgres_repositories.py`, `tests/test_storage.py`, `tests/test_postgres.py` | same |
| 6 | **Offline fallback**: in-memory + dev login without configuration; production guard | `bootstrap.py`, `payment_service/bootstrap.py`, `tests/conftest.py` | all |
| 7 | Frontend login, server-side reservations, *My pitches*, Vercel config | `frontend/src/`, `frontend/vercel.json` | *Frontend: login with Supabase Auth, …* |
| 8 | Render Blueprint, `/health`, cold-start banner | `render.yaml`, `docs/deployment.md` §4 | *Deploy: Render blueprint …* |
| 9 | ADR, deployment guide, diagrams, report | `docs/adr/0004-…`, `docs/deployment.md`, `reports/` | *Docs: ADR 0004, …* |

## Wallet checklist

| # | Requirement | Where it lives | Commit |
|---|---|---|---|
| 1 | **Saved cards (tokenization)**: only token, brand, last 4, expiry; never the number | `payment_service/domain/{card,bank}.py`, `card_controller.py`, `tests/test_payment_service.py`, architecture test | *Payment: saved cards and wallet ledger* |
| 2 | **Wallet ledger**: immutable `TOP_UP` / `PAYMENT` / `REFUND` entries, balance = sum | `payment_service/domain/wallet.py`, `db/migrations/0003_payment_wallet.sql` | same |
| 3 | **Atomic, idempotent debit** (per-user lock / `FOR UPDATE` + `CHECK`) | `application/wallet_service.py`, `infrastructure/{in_memory,postgres}_store.py`, concurrency tests | same |
| 4 | **Payment-side auth**: own `TokenVerifier`, `X-Internal-Token` for Booking, CORS | `payment_service/bootstrap.py`, `controllers/dependencies.py`, `render.yaml` | same |
| 5 | **Insufficient balance** → 402 with both amounts, reservation stays `PENDING` | `pitch_booking/domain/errors.py`, `http_payment_gateway.py`, `api/app.py`, `tests/test_api.py` | *Booking: pay from wallet, refund on cancel, …* |
| 6 | **Refund on cancel** through the resilient gateway; 503 keeps `CONFIRMED` | `application/reservation_service.py`, decorators, `tests/test_reservation_service.py` | same |
| 7 | Wallet page, *Pay from balance*, inline top-up of the missing amount, nav balance | `frontend/src/` | *Frontend: cards, wallet and top-up* |
| 8 | ADR, contract, domain model, diagrams, report | `docs/adr/0005-…`, `docs/api/payment-service.md`, `reports/` | *Docs: wallet design, ADR 0005, …* |

## Design patterns at a glance

- **Factory:** `ReservationFactory` is the only place a `Reservation` is built. It validates
  the e-mail, whole-hour start, 1–3 hours and opening hours, and prices the booking.
  `SlotFactory` generates a day's hourly slots with prices.
- **Adapter:** the Payment service has its own API (`POST /v1/payments`, kuruş,
  `Idempotency-Key`, `X-Internal-Token`, `402 INSUFFICIENT_BALANCE`). `HttpPaymentGateway`
  converts it to our `PaymentGateway.pay/refund(user_id, amount, reference) -> entry_id`
  and turns a short balance into `InsufficientBalanceError` (TL amounts). (In Sprint A the same port was implemented by
  `FakeBankPaymentAdapter` around an in-process fake SDK.)
- **Ledger (Payment):** the wallet balance is never stored as a mutable number only; it is
  the sum of immutable `LedgerEntry`s, written under one lock per wallet (ADR 0005).
- **Repository:** use cases depend on `PitchRepository` / `ReservationRepository`. The
  in-memory implementations are the default; `PostgresPitchRepository` and
  `PostgresReservationRepository` implement the same ports with plain SQL when
  `DATABASE_URL` is set.
- **Unit of Work:** `UnitOfWork.locking_pitch(pitch_id)` runs the create-reservation use
  case in one transaction holding the pitch lock, without the use case knowing about SQL.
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
- **Sign-in / sign-up:** a two-column page in the same matchday style; with Supabase it
  has e-mail + password and an *e-mail confirmation sent* state, in development mode a
  single e-mail field with the demo owner addresses. The nav bar shows the signed-in
  e-mail and *Sign out*, or *Sign in*. Protected pages show the sign-in form in place and
  continue after signing in; a 401 from the API sends the user back to it.
- **My pitches:** register a pitch (name, base price) and change the price of each owned
  pitch.
- **Waking-up banner:** if any request takes longer than 2.5 s (a Render free service is
  starting), a status banner explains the wait. Both `/health` endpoints are pinged when
  the app loads.
- **My reservations:** loaded from `GET /me/reservations` (no more localStorage list), ticket-style cards with a date stub, status badges (Pending payment,
  Confirmed, Cancelled, Expired), a live hold countdown and progress bar with the
  deadline, a one-click *Pay from balance* button showing the current balance, and a
  two-step cancel (paid reservations are refunded). On *insufficient balance* a warning
  states both amounts and offers *Top up ₺X* with the missing amount; the top-up form
  opens inside the ticket and is followed by *Pay now*.
- **Wallet:** the balance on a dark scoreboard panel, a top-up form (saved card, amount,
  quick amounts), recent transactions (+ top-ups and refunds, − payments), and saved cards
  (masked, brand, expiry, remove) with an add-card form that uses `cc-number`,
  `cc-name` and expiry autocomplete. The nav bar shows the balance next to *Wallet*.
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
