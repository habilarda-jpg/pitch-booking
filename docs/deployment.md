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

## Render: the two FastAPI services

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
  `DATABASE_URL` and `SUPABASE_URL`, and the payment service refuses to start without
  `PAYMENT_DATABASE_URL`. In-memory storage and the development login are only allowed
  locally, because Render wipes a free service's memory and disk every time it sleeps or
  restarts.
- `TZ=Europe/Istanbul`, so that the server's clock (used for the 15-minute hold and
  `expires_at`) is in the same time zone as the pitch hours shown in the browser.
- `region: frankfurt`. Pick the Supabase region **Central EU (Frankfurt)** too, so every
  database round trip stays inside one data centre.

### Step by step

1. Push the branch (`feat/supabase-auth`) to GitHub. Finish the Supabase part first
   (next section) so you have the connection string and keys at hand.
2. In the Render dashboard choose **New → Blueprint**, connect your GitHub account if
   asked, pick the `pitch-booking` repository and the branch `feat/supabase-auth`.
   Render reads `render.yaml` and shows the two services.
3. Render now asks for every variable marked `sync: false`. Fill them in:

   | Service | Variable | Value |
   |---|---|---|
   | `pitch-booking-api` | `DATABASE_URL` | Supabase **session pooler** connection string with `?sslmode=require` (see *Supabase → connection string*) |
   | `pitch-booking-api` | `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
   | `pitch-booking-api` | `SUPABASE_JWT_SECRET` | Only if your project still uses the **legacy JWT secret**; leave empty when it uses JWT signing keys (the API then verifies tokens with the public keys from `SUPABASE_URL`) |
   | `pitch-booking-api` | `ALLOWED_ORIGINS` | Your Vercel URL, e.g. `https://pitch-booking.vercel.app`. If you don't have it yet, enter `http://localhost:5173` and change it later |
   | `pitch-booking-api` | `PAYMENT_SERVICE_URL` | `https://pitch-payment-service.onrender.com` (check the exact URL after the first deploy) |
   | `pitch-payment-service` | `PAYMENT_DATABASE_URL` | The same Supabase session pooler string. The service only touches the `payment` schema |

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
   `VITE_PAYMENT_URL` (see *Vercel*), and put the final Vercel URL into the API's
   `ALLOWED_ORIGINS`.

If a deploy fails with *"APP_ENV=production requires …"*, a secret is missing: the
log line names it. Add it under **Environment** and redeploy.

### What the free plan means for this system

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
