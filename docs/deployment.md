# Deployment guide

Target setup:

| Part | Where | Plan |
|---|---|---|
| React SPA (`frontend/`) | **Vercel** | Hobby (free) |
| Booking API (`pitch_booking`) | **Render** web service `pitch-booking-api` | Free |
| Payment service (`payment_service`) | **Render** web service `pitch-payment-service` | Free |
| Postgres (schemas `booking` and `payment`) and login | **Supabase** | Free |

Without any of this the system still runs locally, fully in memory, with the
development login (see the README). Nothing below is needed to run the tests.

Do the steps in this order: **1 Supabase → 2 local `.env` files → 3 local run against
Supabase (optional) → 4 Render → 5 Vercel → 6 CORS and auth URLs → 7 end-to-end check**.
Never paste a real key into a file that git tracks: `.env` and `frontend/.env.local` are
ignored, only the `.env.example` files are committed.

## 1. Supabase: database, migrations and keys

### 1.1 Create the project

1. Sign in at <https://supabase.com> and choose **New project**.
2. Name it (e.g. `pitch-booking`), let Supabase **generate a database password** and
   save it in your password manager. You need it for the connection string.
3. Region: **Central EU (Frankfurt)** (same as the Render services). Plan: **Free**.
4. Wait until the project is ready (about two minutes).

### 1.2 Run the migrations

1. Open **SQL Editor → New query**.
2. Paste the whole content of [`db/migrations/0001_booking_schema.sql`](../db/migrations/0001_booking_schema.sql)
   and click **Run**. Expected result: *Success. No rows returned*.
3. New query, paste [`db/migrations/0002_payment_schema.sql`](../db/migrations/0002_payment_schema.sql),
   **Run**.
4. New query, paste [`db/migrations/0003_payment_wallet.sql`](../db/migrations/0003_payment_wallet.sql),
   **Run**. It replaces the old card-charge table `payment.payments` with the wallet:
   `payment.cards`, `payment.wallets` and `payment.wallet_entries` (ADR 0005). It drops
   `payment.payments`, so any rows there are deleted.
5. Check in **Table Editor**: the schema drop-down now has `booking` (tables `pitches`,
   `reservations`) and `payment` (tables `cards`, `wallets`, `wallet_entries`), each
   marked *RLS enabled*. Supabase's
   advisor may say *"RLS enabled, no policies"*: that is intended. Only the services'
   server-side connection may read these tables; the browser's anon key may not.

The files are idempotent (`create … if not exists`), so running them twice is harmless.
They create the `btree_gist` extension (in the `extensions` schema) for the
no-overlap constraint. The migrations contain no seed data: register pitches from the
*My pitches* page after signing in. The live project has four demo pitches (section 10).

### 1.3 Where to find each value

| Value | Where in the Supabase dashboard | Goes into |
|---|---|---|
| Project URL `https://<ref>.supabase.co` | **Project Settings → Data API** (also in the **Connect** dialog) | `SUPABASE_URL` (API), `VITE_SUPABASE_URL` (Vercel, `frontend/.env.local`) |
| Browser key: **publishable key** (`sb_publishable_…`) or the legacy **anon public** key | **Project Settings → API Keys** | `VITE_SUPABASE_ANON_KEY`. Never use the *secret* / *service_role* key anywhere in this project |
| JWT verification | **Project Settings → JWT Keys**. If the current key is an *ECC (P-256)* or *RSA* signing key (default for new projects), you need nothing: the API fetches the public keys from `SUPABASE_URL`. Only if the project still signs with the **legacy JWT secret**, copy that secret | `SUPABASE_JWT_SECRET` (API only; leave empty otherwise) |
| Database connection string | **Connect** (top bar) → **Connection string** → type *URI* → method **Session pooler**. It looks like `postgresql://postgres.<ref>:[YOUR-PASSWORD]@aws-0-eu-central-1.pooler.supabase.com:5432/postgres`. Replace `[YOUR-PASSWORD]` (URL-encode special characters, e.g. `@` → `%40`) and append `?sslmode=require` | `DATABASE_URL` (API) and `PAYMENT_DATABASE_URL` (payment service) |

Use the **session pooler**, not the *direct connection* host `db.<ref>.supabase.co`: the
direct host is IPv6-only on the free plan, and Render's outbound network is IPv4. The
transaction pooler (port 6543) would also work because prepared statements are switched
off in our pools, but the session pooler suits long-running servers better.

### 1.4 Auth settings

1. **Authentication → Sign In / Providers → Email**: keep *Email* enabled.
   *Confirm email* is on by default, so a new user must click a link before signing in.
   Supabase's built-in mail sender only sends a few e-mails per hour; for a classroom
   demo you can switch *Confirm email* off.
2. **Authentication → URL Configuration**: set **Site URL** to your Vercel URL once you
   have it (step 6) and add these **Redirect URLs**: `http://localhost:5173/**` and
   `https://<your-app>.vercel.app/**`. The confirmation link sends users back there.

### 1.5 Optional: one database role per service

The simple setup lets both services connect as the project's `postgres` user, and the
schema boundary is enforced by the code (an architecture test checks that each service's
SQL only names its own schema). To enforce it in the database as well, create one login
role per service in the SQL editor and use it in that service's connection string
(user `booking_service.<ref>` instead of `postgres.<ref>`):

```sql
create role booking_service login password 'choose-a-strong-password';
grant usage on schema booking to booking_service;
grant select, insert, update, delete on all tables in schema booking to booking_service;
grant usage, select on all sequences in schema booking to booking_service;
create policy booking_service_all on booking.pitches for all to booking_service using (true) with check (true);
create policy booking_service_all on booking.reservations for all to booking_service using (true) with check (true);
```

Repeat with `payment_service` for schema `payment` and the tables `payment.cards`,
`payment.wallets` and `payment.wallet_entries`. These
policies apply to the service role only, so the browser's anon key still has no access.
This hardening is not covered by the automated tests.

## 2. Local `.env` files

Backend (project root):

```powershell
Copy-Item .env.example .env
```

| Variable | Value | When unset |
|---|---|---|
| `APP_ENV` | `development` locally | development |
| `DATABASE_URL` | session pooler string (1.3) | in-memory booking repositories + two demo pitches |
| `PAYMENT_DATABASE_URL` | same string | in-memory payment store |
| `SUPABASE_URL` | project URL | development login (`dev:<email>` tokens) |
| `SUPABASE_JWT_SECRET` | legacy JWT secret, only if your project uses it | tokens verified with the project's public keys (JWKS) |
| `ALLOWED_ORIGINS` | comma-separated, e.g. `http://localhost:5173` (read by **both** services) | `http://localhost:5173` and `http://127.0.0.1:5173` |
| `PAYMENT_SERVICE_URL` | `http://localhost:8001` | `http://localhost:8001` |
| `INTERNAL_SERVICE_TOKEN` | a long random string, the same for both services. Generate one with `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"` | `dev-internal-service-token` (both services agree on it) |

`SUPABASE_URL` and `SUPABASE_JWT_SECRET` are read by **both** services: the browser calls
the payment service directly for cards and the wallet, and it verifies the same tokens.

Frontend (`frontend/.env.local`, start from `frontend/.env.example`):

| Variable | Value | When unset |
|---|---|---|
| `VITE_API_URL` | `http://localhost:8000` | `http://localhost:8000` |
| `VITE_SUPABASE_URL` | project URL | development login screen (no password) |
| `VITE_SUPABASE_ANON_KEY` | publishable / anon key | development login screen |
| `VITE_PAYMENT_URL` | payment service URL. **Required when deployed**: the Wallet screens (cards, balance, top-up) call it | `http://localhost:8001` |

Both Supabase variables must be set on **both** sides, or on neither. A frontend with
Supabase login and an API in dev-login mode (or the other way round) rejects every
request with 401.

## 3. Run locally against Supabase (optional)

`uv run --env-file .env` loads the file without any extra dependency:

```powershell
uv run --env-file .env python -m uvicorn payment_service.app:app --port 8001
uv run --env-file .env python -m uvicorn pitch_booking.api.app:app --port 8000 --reload
cd frontend; npm run dev
```

Open <http://localhost:5173>, choose **Create an account**, confirm the e-mail if
required, sign in, register a pitch under *My pitches*, save a card and top up under
*Wallet*, then book and pay from the balance. In the Supabase **Table Editor** you can
watch the rows appear in `booking.pitches`, `booking.reservations`, `payment.cards`,
`payment.wallets` and `payment.wallet_entries`.

## 4. Render: the two FastAPI services

The repository root contains a Render Blueprint, [`render.yaml`](../render.yaml). It
declares both services on the **free plan** with Render's native Python runtime (no
Docker):

| Service | Start command | Health check |
|---|---|---|
| `pitch-booking-api` | `uv run --no-sync python -m uvicorn pitch_booking.api.app:app --host 0.0.0.0 --port $PORT` | `GET /health` |
| `pitch-payment-service` | `uv run --no-sync python -m uvicorn payment_service.app:app --host 0.0.0.0 --port $PORT` | `GET /health` |

Both are built with `pip install uv && uv sync --frozen --no-dev`, so Render installs
exactly the versions in `uv.lock` and no test tools. `--no-sync` on start stops `uv run`
from re-installing anything when a sleeping service wakes up. Python is pinned with the
`PYTHON_VERSION` variable (3.12.8) and `.python-version`.

The blueprint also sets, for both services:

- `APP_ENV=production`. In this mode the booking API **refuses to start** without
  `DATABASE_URL`, `SUPABASE_URL` and `INTERNAL_SERVICE_TOKEN`, and the payment service
  refuses to start without `PAYMENT_DATABASE_URL`, `SUPABASE_URL` and
  `INTERNAL_SERVICE_TOKEN`. In-memory storage and the development login are only allowed
  locally, because Render wipes a free service's memory and disk every time it sleeps or
  restarts.
- `TZ=Europe/Istanbul`, so that the server's clock (used for the 15-minute hold and
  `expires_at`) is in the same time zone as the pitch hours shown in the browser.
- `region: frankfurt`. Pick the Supabase region **Central EU (Frankfurt)** too, so every
  database round trip stays inside one data centre.

### 4.1 Step by step

1. Push the branch (`feat/supabase-auth`) to GitHub. Finish the Supabase part first
   (section 1) so you have the connection string and keys at hand.
2. In the Render dashboard choose **New → Blueprint**, connect your GitHub account if
   asked, pick the `pitch-booking` repository and the branch `feat/supabase-auth`.
   Render reads `render.yaml` and shows the two services.
3. Render now asks for every variable marked `sync: false`. Fill them in:

   | Service | Variable | Value |
   |---|---|---|
   | `pitch-booking-api` | `DATABASE_URL` | Supabase **session pooler** connection string with `?sslmode=require` (section 1.3) |
   | `pitch-booking-api` | `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
   | `pitch-booking-api` | `SUPABASE_JWT_SECRET` | Only if your project still uses the **legacy JWT secret**; leave empty when it uses JWT signing keys (the API then verifies tokens with the public keys from `SUPABASE_URL`) |
   | `pitch-booking-api` | `ALLOWED_ORIGINS` | Your Vercel URL, e.g. `https://pitch-booking.vercel.app`. If you don't have it yet, enter `http://localhost:5173` and change it later |
   | `pitch-booking-api` | `PAYMENT_SERVICE_URL` | `https://pitch-payment-service.onrender.com` (check the exact URL after the first deploy) |
   | `pitch-booking-api` | `INTERNAL_SERVICE_TOKEN` | A long random secret (see section 2). **The same value** as on the payment service |
   | `pitch-payment-service` | `PAYMENT_DATABASE_URL` | The same Supabase session pooler string. The service only touches the `payment` schema |
   | `pitch-payment-service` | `SUPABASE_URL` | Same as the API: the payment service verifies the browser's tokens itself |
   | `pitch-payment-service` | `SUPABASE_JWT_SECRET` | Same as the API (legacy secret only, otherwise empty) |
   | `pitch-payment-service` | `ALLOWED_ORIGINS` | Same as the API (the Vercel URL): the browser calls `/v1/cards` and `/v1/wallet` directly |
   | `pitch-payment-service` | `INTERNAL_SERVICE_TOKEN` | **The same value** as on the API. If they differ, every *Pay* returns 503 |

4. Click **Apply**. The first build takes a few minutes. When both services are *Live*,
   open each service and copy its `onrender.com` URL from the top of the page. Render
   adds a suffix if the name is taken, for example
   `https://pitch-payment-service-x1y2.onrender.com`.
5. If the payment URL differs from what you entered, open `pitch-booking-api` →
   **Environment**, set `PAYMENT_SERVICE_URL` to the real payment URL and **Save, rebuild
   and deploy**.
6. Check both health endpoints in a browser: `https://<api>.onrender.com/health` and
   `https://<payment>.onrender.com/health` must answer `{"status":"ok"}`. The API's
   interactive docs are at `https://<api>.onrender.com/docs`.
7. Copy the API URL into Vercel's `VITE_API_URL` and the payment URL into
   `VITE_PAYMENT_URL` (section 5), and put the final Vercel URL into `ALLOWED_ORIGINS` of
   **both** services (section 6).

If a deploy fails with *"APP_ENV=production requires …"*, a secret is missing: the
log line names it. Add it under **Environment** and redeploy.

### 4.2 What the free plan means for this system

- **Sleeping.** A free web service sleeps after 15 minutes without traffic and takes
  about a minute to wake up. The SPA pings both `/health` endpoints when it loads, so
  both services start waking at the same time, and it shows a *"Waking up the server…"*
  banner whenever a request takes longer than 2.5 seconds.
- **Circuit breaker resets.** The breaker state lives in the booking API's memory, so it
  starts `CLOSED` after every sleep or restart. If the booking API wakes up faster than
  the payment service, the first *Pay* can run out of its 3-second budget and return
  **503 "Payment service is temporarily unavailable"** while the reservation stays
  `PENDING`. Pressing *Try payment again* a little later works. This is the M8 policy
  behaving as designed (ADR 0003, ADR 0004).
- **Small machines.** 512 MB RAM and 0.1 CPU per service. The connection pools are kept
  small (booking 1–3 connections, payment 1–2) and Uvicorn runs one worker.
- **Free hours.** Render gives a monthly allowance of free instance hours per workspace.
  Two services that sleep when idle stay well within it for a course demo.

## 5. Vercel: the React SPA

1. Sign in at <https://vercel.com> and choose **Add New… → Project**, then import the
   `pitch-booking` GitHub repository.
2. **Root Directory**: click *Edit* and choose **`frontend`**. Vercel then finds
   `frontend/vercel.json` (framework Vite, `npm ci`, `npm run build`, output `dist`).
3. **Environment Variables** (for *Production* and *Preview*):

   | Name | Value |
   |---|---|
   | `VITE_API_URL` | `https://<api>.onrender.com` (no trailing slash) |
   | `VITE_PAYMENT_URL` | `https://<payment>.onrender.com` |
   | `VITE_SUPABASE_URL` | `https://<ref>.supabase.co` |
   | `VITE_SUPABASE_ANON_KEY` | the publishable / anon key |

4. Click **Deploy**. When it is done, note the production URL, e.g.
   `https://pitch-booking.vercel.app`.
5. The code lives on the branch `feat/supabase-auth`. Vercel builds its *production*
   site from the repository's default branch, so either set **Settings → Git →
   Production Branch** to `feat/supabase-auth` and redeploy, or use the branch's preview
   URL. Preview URLs may be behind *Vercel Authentication* (Settings → Deployment
   Protection); production URLs are public.

`VITE_…` variables are compiled into the bundle at build time. After changing one,
open **Deployments → ⋯ → Redeploy**. The anon/publishable key is meant to be public;
Row Level Security makes it useless for reading our tables.

## 6. CORS and auth URLs with the final Vercel URL

1. Render → `pitch-booking-api` → **Environment** → `ALLOWED_ORIGINS` =
   `https://pitch-booking.vercel.app` (your exact URL: scheme, no path, no trailing
   slash). Add more origins comma-separated, e.g.
   `https://pitch-booking.vercel.app,http://localhost:5173`. **Save, rebuild and
   deploy**. Do the same on `pitch-payment-service`, because the Wallet page calls it
   from the browser.
2. Supabase → **Authentication → URL Configuration**: Site URL = the Vercel URL, and the
   Vercel URL with `/**` in *Redirect URLs*.

A wrong origin shows up in the browser console as *"blocked by CORS policy: No
'Access-Control-Allow-Origin' header"*, and the SPA reports *"Cannot reach the booking
server"*.

## 7. End-to-end check on the live site

Open the Vercel URL in a private window and tick these off:

- [ ] The pitch list loads. After the services were idle, the *"Waking up the server…"*
      banner appears and disappears by itself within about a minute.
- [ ] `https://<api>.onrender.com/health` and `https://<payment>.onrender.com/health`
      both return `{"status":"ok"}`.
- [ ] **Create an account** works; with *Confirm email* on, the e-mail arrives and its
      link returns to the Vercel site.
- [ ] Sign in; the nav bar shows your e-mail and **Sign out**.
- [ ] *My pitches*: register a pitch (e.g. 1000 TL), then change its price; the new price
      shows on the pitch list.
- [ ] Book a free hour on that pitch: *Slot held for 15 minutes*, and the slot turns
      unavailable.
- [ ] *Wallet*: save `4242 4242 4242 4242` → shown as `VISA •••• 4242`; top up 500 TL →
      the balance shows ₺500 (also in the nav bar) and a *Top-up* transaction appears.
- [ ] Save `4000 0000 0000 0002` and top up from it → *Insufficient funds* (402), the
      balance is unchanged.
- [ ] Book a 1-hour weekday slot that costs less than the balance, then in
      *My reservations* press **Pay … from balance** → **Confirmed**, the balance drops.
- [ ] Book something that costs more than the balance → *Not enough balance: your balance
      is ₺X, this booking costs ₺Y*, still pending. **Top up** (prefilled with the missing
      amount) → **Pay now** → **Confirmed**.
- [ ] Cancel that paid reservation → *refunded*; the wallet shows a *Refund* transaction.
- [ ] Sign in as a second user in another browser: your reservations are not listed, and
      opening `https://<api>.onrender.com/docs` and calling
      `PATCH /pitches/{id}/price` with the second user's token on the first user's pitch
      returns **403**.
- [ ] Sign out, then open *My reservations*: the sign-in form appears.
- [ ] Supabase Table Editor shows the rows in `booking.pitches`, `booking.reservations`,
      `payment.cards`, `payment.wallets` and `payment.wallet_entries`. `payment.cards`
      holds only a token, brand, last four digits and expiry, never a card number, and
      `payment.wallets.balance_kurus` equals the sum of that user's entries.
- [ ] Optional M8 demo: suspend `pitch-payment-service` in Render (**Settings → Suspend**),
      press *Pay* → *"Payments are temporarily unavailable"* (503), reservation stays
      pending; resume the service and press *Try payment again*.
- [ ] Restart `pitch-booking-api` (**Manual Deploy → Restart**): all data is still there.

## 8. Postgres integration tests

`tests/test_postgres.py` (booking repositories, concurrent double-booking race, RLS
check on all tables) and `tests/test_payment_postgres.py` (cards without card numbers,
ledger and cached balance, concurrent wallet debits across two pools, immutable entries)
run against a real database. It is skipped unless
`TEST_DATABASE_URL` is set. **The tests truncate the `booking` and `payment` tables**,
so point them at a throwaway database (a local Postgres, or a second free Supabase
project), never at the one behind the live site:

```powershell
$env:TEST_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/postgres"
uv run python -m pytest -m postgres
Remove-Item Env:TEST_DATABASE_URL
```

The fixture applies `db/migrations/*.sql` before the tests run.

## 9. What you have to do by hand, in order

Nothing below can be done from the repository. Secrets go into the dashboards, never into git.

1. **Supabase:** create the project (1.1). In the SQL editor run, in this order,
   `0001_booking_schema.sql`, `0002_payment_schema.sql` and **`0003_payment_wallet.sql`**
   (1.2). Collect the project URL, the publishable/anon key, the session-pooler connection
   string with `?sslmode=require`, and the legacy JWT secret only if your project uses one
   (1.3). Set the auth redirect URLs (1.4).
2. **Generate `INTERNAL_SERVICE_TOKEN`** once (section 2). Put the same value into your
   local `.env` (used by both services when you run them with `--env-file .env`) and into
   both Render services in the next step.
3. **Render:** New → Blueprint → this repository, branch `feat/supabase-auth` (4.1). Fill in
   `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_JWT_SECRET`, `ALLOWED_ORIGINS`,
   `PAYMENT_SERVICE_URL` and `INTERNAL_SERVICE_TOKEN` on `pitch-booking-api`, and
   `PAYMENT_DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_JWT_SECRET`, `ALLOWED_ORIGINS` and
   **`INTERNAL_SERVICE_TOKEN` (same value)** on `pitch-payment-service`. After the first
   deploy, correct `PAYMENT_SERVICE_URL` if Render added a suffix.
4. **Vercel:** import the repository with Root Directory `frontend`, set `VITE_API_URL`,
   **`VITE_PAYMENT_URL`** (required for the Wallet page), `VITE_SUPABASE_URL` and
   `VITE_SUPABASE_ANON_KEY`, set the Production Branch to `feat/supabase-auth`, deploy (5).
5. **CORS and auth URLs:** put the final Vercel URL into `ALLOWED_ORIGINS` of **both**
   Render services and into Supabase's Site URL / Redirect URLs (6).
6. **Diagrams:** open `reports/figures/c4-context.drawio` and
   `reports/figures/c4-container.drawio` in draw.io and **re-export both PNGs** over
   `c4-context.png` and `c4-container.png` (the source changed for the wallet: frontend →
   payment service arrow, service token, new payment tables).
7. Walk through the live checklist (7).

## 10. Live demo data

The live site (<https://pitch-booking-eta.vercel.app>) starts with four pitches, all
owned by one demo owner account:

| Pitch | Hourly price |
|---|---|
| Kadıköy Arena | 1200 TL |
| Beşiktaş Halı Saha | 1000 TL |
| Üsküdar Sahil Spor Tesisi | 900 TL |
| Ataşehir Yıldız Futbol | 1100 TL |

Demo owner login: `240508005+demo-owner@st.atlas.edu.tr`. The password is not stored
in the repository; ask the project owner. Signed in as this account, *My pitches* lists
the four pitches and allows changing their prices. To book and pay, create a separate
customer account with **Create an account**.

The rows were inserted once in the Supabase SQL editor, with `owner_id` set to the demo
owner's user id from **Authentication → Users**:

```sql
insert into booking.pitches (name, owner_id, hourly_price) values
('Kadıköy Arena', '<demo-owner-user-id>', 1200.00),
('Beşiktaş Halı Saha', '<demo-owner-user-id>', 1000.00),
('Üsküdar Sahil Spor Tesisi', '<demo-owner-user-id>', 900.00),
('Ataşehir Yıldız Futbol', '<demo-owner-user-id>', 1100.00);
```
