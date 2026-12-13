# ADR 0001 – Architectural style: Hexagonal (Ports & Adapters) modular monolith

- **Status:** Accepted
- **Date:** 2026-11-01
- **Module:** M5 – Architectural styles

## Context

We are building a football pitch (halı saha) reservation system. Customers browse pitches,
see free hourly slots, book, pay and cancel. Pitch owners manage pitches and prices.

Forces:

- **Small team, one semester.** The system must be simple to build, run and grade
  (`uv run …`, no extra infrastructure).
- **Infrastructure is not decided yet.** There is no real database (in-memory for now) and
  no real payment provider (mock "FakeBank"). Both will be replaced later.
- **Rich business rules.** Pricing tariffs, the reservation lifecycle and slot overlap need
  to be tested without HTTP or storage.
- **Later sprints (M6–M7)** will look at distributing the system, so module boundaries
  should already be clear.

## Decision

We use a **hexagonal (ports & adapters) architecture, deployed as a single monolith**.
The code is organised in four layers under `src/pitch_booking/`:

```
          api/  (driving adapter: FastAPI)
            │
            ▼
    application/  use cases + ports (interfaces)
            │                 ▲
            ▼                 │ implements
        domain/          infrastructure/  (driven adapters:
   entities, rules,       in-memory repos, FakeBank adapter,
   patterns, no I/O       e-mail / audit observers)
```

Dependency rule: **dependencies only point inwards.**

- `domain/` imports nothing from the other layers or from any framework.
- `application/` imports only `domain/`. It **defines** the ports `PitchRepository`,
  `ReservationRepository`, `PaymentGateway` and `ReservationObserver`.
- `infrastructure/` implements those ports.
- `api/` translates HTTP to use-case calls and maps `DomainError`s to status codes.
- `bootstrap.py` is the single **composition root** that wires concrete adapters to the
  ports.

## Presentation: a separate frontend client

The user interface is a **separate presentation client** in `frontend/`, built with
Vite, React and TypeScript. It is **not** part of the hexagon. It is just another
*driving actor*, like Swagger UI, `curl` or the pytest `TestClient`:

```
 Browser (React SPA, :5173) ──HTTP/JSON──▶ api/ (FastAPI, :8000) ──▶ application/ ──▶ domain/
```

- The frontend talks to the backend **only over HTTP/JSON**, through the public REST
  endpoints. All calls live in `frontend/src/api/`. It never imports Python code and never
  re-implements business rules. Prices, availability, overlap checks and state transitions
  are always decided by the server. The UI only shows the results and the server's error
  messages.
- The single backend change needed was **CORS** for the Vite dev server origin
  (`http://localhost:5173`) in `api/app.py`. No domain or application code changed.
- "My reservations" is kept in the browser (`localStorage` holds the IDs, which are then
  loaded with `GET /reservations/{id}`). There are no user accounts in Sprint A, so this
  avoids inventing a customer-listing endpoint the backend design doesn't have yet.
- Consequences: the frontend and backend can be developed, run and deployed
  independently. A mobile app could reuse the same API unchanged. The cost is two
  processes in development and an explicit API contract (`frontend/src/api/types.ts`
  mirrors `api/schemas.py`) that must be kept in sync by hand.

## Alternatives considered

| Alternative | Why not (for now) |
|---|---|
| **Plain MVC**: Model = `domain/`, Controller = `api/` (FastAPI routes), View = the React client | The roles map cleanly onto our system, and in effect we *do* follow MVC at the delivery edge: React renders, the routes take input. But plain MVC says nothing about **where the use-case logic goes, or which way dependencies point**. In practice controllers grow fat: they orchestrate repositories, call the payment SDK and send e-mails directly, which recreates the naive "God service" we refactored away. MVC also lets the model depend on the ORM or database. Hexagonal keeps MVC's separation of presentation, and adds an explicit **application layer** (use cases) plus **ports** so the domain does not depend on persistence, payment or notification technology. So MVC describes only the outer UI/HTTP edge of our design; hexagonal governs the inside. |
| **Classic layered (N-tier)**: API → Service → DAO → DB | Simple, but the service layer usually depends directly on the DAO/DB, so the database becomes the centre of the design. Swapping persistence or payment is harder, and domain logic tends to leak into services. Hexagonal keeps the same simplicity but inverts those dependencies. |
| **Microservices**, e.g. Booking, Payment, Notification services | Brings network calls, distributed transactions (pay + confirm), deployment and monitoring overhead. That is not justified for one team, one database and no real load yet. |
| **Event-driven architecture with a message broker** | Notifications are already decoupled through an in-process Observer. A broker (RabbitMQ/Kafka) would add infrastructure with no current benefit. |
| **Transaction-script / "just FastAPI routes"** | Fastest to write, but this is essentially the naive version we refactored away from (see `docs/refactors/001-split-reservation-service.md`). Untestable business rules. |

## Consequences

**Positive**

- The domain and use cases are tested without FastAPI or a database: fast, isolated pytest tests.
- Swapping in-memory storage for PostgreSQL or FakeBank for a real provider (iyzico,
  Stripe…) means writing a new adapter and changing `bootstrap.py`. No use-case code
  changes.
- One process and one deploy, which is easy to run and debug.
- Ports already mark natural seams (payment, notification, availability) for a future split.

**Negative**

- More indirection (interfaces, factories, a composition root) than a tiny CRUD app
  strictly needs.
- Everything scales together. One bug can take the whole system down.
- In-memory adapters lose data on restart. This is acceptable for Sprint A only.

## Amendment (2026-12-13): MVC delivery layer, hexagonal model

- **Status:** Accepted (amended, the original decision above still holds)

**Context.** The original decision described MVC only as an "outer edge" that we follow
in effect. In Sprint B the delivery side grew (a second service, resilience, a richer
client) and the HTTP layer was one `routes.py` plus one `schemas.py` for every resource.
We want the presentation structure to be as explicit as the inside of the system, so that
every reader can find where input is handled, where output is shaped and where the
business rules live.

**Decision.** The system uses **MVC for the delivery layer and hexagonal ports & adapters
inside the model**:

```
          ┌──────────────────── Booking API (FastAPI) ────────────────────┐
 HTTP ──▶ │ Controller  api/controllers/  pitch_controller,               │
          │                                reservation_controller         │
          │ View        api/views/        request/response view models    │
          │ Model       application/ + domain/  (hexagon: use cases,      │
          │             ports, entities; adapters in infrastructure/)     │
          └───────────────────────────────────────────────────────────────┘
 React client (frontend/src/):  models/ (types + HTTP calls) · controllers/ (hooks) · views/ (pages, components)
```

| MVC role | Backend (Booking API and Payment service) | React client |
|---|---|---|
| **Model** | `domain/` + `application/` (entities, rules, use cases); reached through ports, implemented by `infrastructure/` adapters | `frontend/src/models/`: API types and the functions that call the REST API |
| **Controller** | `api/controllers/<resource>_controller.py`: one module per resource; translates HTTP to a use-case call and back, no business logic | `frontend/src/controllers/`: custom hooks (`usePitches`, `useSlots`, `useReservations`…) that load data through the models and hold UI state |
| **View** | `api/views/`: Pydantic view models that define the JSON representation | `frontend/src/views/`: pages and components, presentation only, no `fetch` |

Rules: controllers may call application services only (an architecture test,
`tests/test_architecture.py`, fails if a controller imports `domain/` or
`infrastructure/`); views only shape data; the model never imports FastAPI or Pydantic.
`app.py` maps `DomainError`s to status codes in one place, so controllers stay thin.

**Qualities that drove it.** *Understandability and modifiability* of the delivery code
(one controller per resource, one place for each JSON shape), *testability* (thin
controllers, logic stays in the hexagon), and a *consistent mental model* across the two
backends and the client.

**Path changes.** The original sections above describe the Sprint A layout:
`api/routes.py` is now `api/controllers/`, `api/schemas.py` is now `api/views/`, and
`frontend/src/api/` is now `frontend/src/models/`.

**Consequences.** More files than one `routes.py`; the view models must be kept in sync with
`frontend/src/models/types.ts` by hand. Plain MVC's weakness (fat controllers that talk to
the database) is avoided because the Model is the hexagon: controllers can only reach use
cases.

## Follow-up

**Splitting into separate services is explicitly deferred to Modules M6–M7.** Candidate
boundaries are the existing ports: a *Payment* service behind `PaymentGateway` and a
*Notification* service fed by `ReservationEvent`s, which would move from the in-process
`EventPublisher` to a message broker. That decision will get its own ADR.
