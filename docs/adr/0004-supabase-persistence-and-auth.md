# ADR 0004 – Supabase for persistence and login, behind ports

- **Status:** Accepted
- **Date:** 2026-12-13
- **Module:** extends M5 (architectural style), M6 (bounded contexts), M7 (services) and M8 (resilience)
- **Related:** ADR 0001 (hexagon + MVC), ADR 0002 (Payment split), ADR 0003 (payment resilience)

## Context

After Sprint B the system worked end to end but was a demo, not a product:

- **No persistence.** Both services kept their data in memory. Every restart lost all
  pitches, reservations and payments.
- **No identity.** A customer was whatever e-mail they typed into the booking form, and
  the pitch owner was an `owner_id` integer in the request body. Anyone could read, pay or
  cancel any reservation by guessing its id, and anyone could change any price by sending
  the right `owner_id`. "My reservations" was a list of ids in the browser's localStorage.
- **Not deployable.** Everything ran on `localhost`.

We want real accounts, data that survives restarts, and a public deployment, for no
money and without losing what made the codebase easy to test and to grade:

1. With **no configuration** the system must still run exactly as before, fully in
   memory, so the instructor can start it locally and the whole test suite runs offline.
2. **Domain and application code must not change shape** for a vendor. The hexagon
   (ADR 0001) and the Booking/Payment split (ADR 0002) stay.
3. Booking must keep its **"no double booking"** guarantee. In memory one process
   serialised everything by accident. With a shared database, two requests on two
   connections, or two instances, can race.

Options considered for storage and identity:

| Option | For | Against |
|---|---|---|
| Self-hosted Postgres + own user table, password hashing, sessions | Full control | We would build and secure login ourselves; nothing free to host it on |
| Firebase (Firestore + Auth) | Generous free tier | Document store; the overlap invariant wants SQL transactions and constraints |
| Neon/Render Postgres + Auth0/Clerk | Good products | Two vendors, two dashboards, two sets of secrets |
| **Supabase** (managed Postgres + Supabase Auth) | Real Postgres (transactions, row locks, exclusion constraints, RLS), e-mail/password auth that issues standard JWTs, one vendor, free tier | Vendor dependency; database is a network hop away |

## Decision

### Supabase, but only behind ports

We use **Supabase Postgres** for storage and **Supabase Auth** for login. All Supabase
specifics live in adapters:

| Port (`application/ports.py`) | In-memory / dev adapter | Supabase adapter (`infrastructure/`) |
|---|---|---|
| `PitchRepository`, `ReservationRepository` | `InMemory…Repository` | `PostgresPitchRepository`, `PostgresReservationRepository` (psycopg 3, plain SQL) |
| `UnitOfWork.locking_pitch(pitch_id)` | `InMemoryUnitOfWork` (one lock per pitch) | `PostgresUnitOfWork` (transaction + `SELECT … FOR UPDATE`) |
| `TokenVerifier.verify(token) -> AuthenticatedUser(user_id, email)` | `DevTokenVerifier` (`dev:<email>`) | `SupabaseTokenVerifier` (JWT signature, expiry, audience, issuer) |
| Payment: `PaymentStore` | `InMemoryPaymentStore` | `PostgresPaymentStore` |

`bootstrap.py` (booking) and `payment_service/app.py` (payment) are the only places
that read configuration and choose adapters: `DATABASE_URL` /
`PAYMENT_DATABASE_URL` select Postgres, `SUPABASE_URL` (+ optional
`SUPABASE_JWT_SECRET`) selects Supabase Auth. Unset means in-memory and dev login.
`tests/test_architecture.py` fails if `domain/` or `application/` import `jwt`,
`psycopg`, `supabase`, FastAPI, Pydantic or httpx, contain SQL, or if any module outside
`infrastructure/` imports a vendor library. In the browser, `@supabase/supabase-js` may
only be imported from `frontend/src/models/`.

### Identity is a third bounded context

Users, passwords and sessions belong to a new **Identity** context that Supabase owns.
Booking does not model users; it only knows a `UserId` (the token's `sub`, a UUID) and the
e-mail in the token. `Pitch.owner_id` and `Reservation.customer_id` are `UserId`s.
Owner and customer are **never read from the request body**: a FastAPI dependency reads
`Authorization: Bearer …`, the `TokenVerifier` turns it into an `AuthenticatedUser`, and
controllers pass that to the use cases. Rules:

- no or invalid token on a protected endpoint → `401` with `WWW-Authenticate: Bearer`;
- changing the price of someone else's pitch → `403` (domain rule `Pitch.change_price`);
- reading, paying or cancelling someone else's reservation → `404`, so ids of other
  users' reservations are not even confirmed to exist;
- `GET /pitches` and `GET /pitches/{id}/slots` stay public.

Booking is **downstream and conformist** to Supabase's user model (`sub`, `email`,
`aud = authenticated`), with `TokenVerifier` as the anti-corruption layer
(`docs/domain-model.md`).

The verifier supports both kinds of Supabase projects: tokens signed with the
project's **asymmetric signing keys** (ES256/RS256, public keys fetched once from
`<SUPABASE_URL>/auth/v1/.well-known/jwks.json` and cached) and the **legacy HS256 JWT
secret** if `SUPABASE_JWT_SECRET` is set. `alg: none` and unknown algorithms are refused.

### Development login, refused in production

`DevTokenVerifier` accepts `dev:<email>` and derives a stable UUID from the e-mail. It
exists so the instructor, the tests and local development need no external service.
It is **development only**: with `APP_ENV=production` the booking API refuses to start
unless `DATABASE_URL` and `SUPABASE_URL` are set, and the payment service refuses to
start without `PAYMENT_DATABASE_URL`.

### Schema per service, RLS on, no public policies

The Supabase database holds two schemas: **`booking`** (pitches, reservations) used only
by the booking API, and **`payment`** (payments) used only by the payment service. This
keeps ADR 0002's "each service owns its data" on a shared, free database server. Neither
service's SQL mentions the other schema (an architecture test checks it). Migrations are
plain numbered SQL files in `db/migrations/` that can be pasted into the Supabase SQL
editor.

The browser talks to Supabase **only for login**. It never reads tables. All tables have
**Row Level Security enabled with no policies**, and the `anon`/`authenticated` roles
have their privileges revoked, so the anon key in the browser cannot read or write data,
even if someone exposes the schemas through Supabase's Data API. Only the services'
server-side database connection (the table owner) can access the tables.

### No double booking with a real database

`ReservationService.create_reservation` runs inside `UnitOfWork.locking_pitch(pitch_id)`:
pitch lookup, lazy expiry of old holds, overlap check and insert happen in **one
transaction that holds a row lock on the pitch** (`SELECT … FOR UPDATE`). A second
booking for the same pitch waits for the lock and then sees the first reservation, so it
gets `409`. Bookings on different pitches do not block each other. As a backstop the
`booking.reservations` table has an **exclusion constraint** (`btree_gist`) that rejects
two `PENDING`/`CONFIRMED` rows of one pitch with overlapping time ranges; the repository
maps that error to `SlotUnavailableError` (409). The use case stays DB-agnostic: it only
knows the `UnitOfWork` port. The event (`ReservationCreated`) is published after the
transaction commits.

Hold expiry stays **lazy** (no background job): `created_at`, `expires_at` and `status`
are stored, and an overdue `PENDING` row is written back as `EXPIRED` the next time it is
read or checked for overlap.

### Hosting

- The **SPA** is a static Vite build on **Vercel** (`frontend/vercel.json`).
- The two **FastAPI services** run as **Render free web services** (`render.yaml`), not
  as Vercel serverless functions. Serverless would start a fresh process for many
  requests. That breaks our circuit breaker, whose state lives in process memory
  (ADR 0003), and it would open a new database connection pool per invocation. A
  long-lived Uvicorn process keeps both.
- Services connect to Supabase through the **session pooler** (IPv4, TLS with
  `sslmode=require`) with small pools (1–3 and 1–2 connections) and prepared statements
  disabled, which fits Render's 512 MB / 0.1 CPU free instances.

## Consequences

**Positive**

- Data survives restarts and redeploys, and users have real accounts.
- Security bugs from Sprint B are closed: other users' reservations are invisible,
  prices can only be changed by the owner from the token, and the client can no longer
  claim to be someone else.
- Double booking is prevented under real concurrency, twice: by the row lock in the use
  case's transaction and by the database constraint.
- The hexagon paid off again. Storage and identity are new adapters plus wiring. The
  domain gained only a `UserId` type and two small methods (`Pitch.is_owned_by`,
  `Reservation.belongs_to`). The application layer gained ports, not vendor code.
- With no configuration nothing changes for local runs: in-memory storage, dev login,
  and an offline test suite. Postgres integration tests exist but are skipped unless
  `TEST_DATABASE_URL` is set.

**Negative and trade-offs**

- **Vendor dependency.** Login, user data and the database are at one provider. The
  ports keep the code portable (Postgres is standard; any OIDC/JWT provider can get a new
  `TokenVerifier`), but moving the user accounts would be a migration project.
- **Network latency to the database.** Every repository call is now a round trip
  (Render Frankfurt → Supabase Frankfurt, a few ms). We keep queries simple and few, but a
  slot page now costs several queries instead of dictionary lookups.
- **Secrets management.** Database passwords and (legacy) JWT secrets must be kept out of
  git: `.env` and `frontend/.env.local` are ignored, only `.env.example` files are
  committed, and Render secrets are marked `sync: false`. The anon key in the browser is
  public by design; RLS makes it harmless.
- **One database server for two services.** Schemas separate the data, but both services
  share one Postgres instance and, in the simple setup, one database role. Dedicated
  roles per schema (documented in `docs/deployment.md`) would enforce the boundary in the
  database too.
- **Free-plan cold starts.** Render free services sleep after 15 minutes idle and take
  about a minute to wake. The SPA pings both `/health` endpoints on load and shows a
  "waking up the server…" banner.
- **Circuit-breaker state is lost on sleep or restart.** It lives in the booking API
  process, so every wake-up starts `CLOSED` with zero failures. If the booking API wakes
  up before the payment service, the first payment after a cold start can use up the 3 s
  budget and return **503** with the reservation still `PENDING`. That is the M8 policy
  working as designed (consistency over availability, ADR 0003). The customer presses
  *Try payment again* once the payment service is awake. With several booking instances
  each would still learn about an outage separately.
- **The development login is a sharp tool.** Anyone who can reach a dev-mode API can be
  anyone. The production switch makes that mistake fail loudly at startup instead of
  silently in production.
