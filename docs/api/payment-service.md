# Payment Service API contract (v1)

The Payment service is a separate FastAPI application (`src/payment_service/`) that owns
the **Payment bounded context**: saved cards (tokenized), the wallet ledger (top-ups,
payments, refunds) and idempotency. It has two kinds of clients:

- the **browser (SPA)**, which manages cards, reads the wallet and tops it up with the
  user's Supabase access token (or `dev:<email>` locally);
- the **Booking API**, which pays reservations from the wallet and refunds them, through
  `HttpPaymentGateway` with a service token.

Design rationale: ADR 0005 (`docs/adr/0005-wallet-ledger-and-card-tokenization.md`).

| | |
|---|---|
| Base URL (dev) | `http://localhost:8001`. Booking reads it from `PAYMENT_SERVICE_URL`, the SPA from `VITE_PAYMENT_URL` |
| Start | `uv run python -m uvicorn payment_service.app:app --port 8001` |
| Format | JSON over HTTP, UTF-8 |
| Versioning | URI prefix `/v1`. Additive changes stay in v1. **Exception:** `POST /v1/payments` changed from "charge a card" to "debit the wallet" without a new version, because Booking is its only client and both are deployed together (ADR 0005). Future breaking changes get `/v2`. |
| Money | Integer **kuruş** (`amount_kurus`, 1 TL = 100 kuruş). No floats. |
| Errors | `{"detail": "<human-readable text>", "code": "<MACHINE_CODE>"}`. 422 validation errors use FastAPI's format **without** the rejected input values, so a card number is never echoed back. |
| CORS | Origins from `ALLOWED_ORIGINS` (default `http://localhost:5173`, `http://127.0.0.1:5173`); headers `Authorization`, `Content-Type`, `Idempotency-Key` |
| Interactive docs | `http://localhost:8001/docs` |

## Authentication

| Endpoints | Caller | Header | Failure |
|---|---|---|---|
| `/v1/cards…`, `/v1/wallet…` | signed-in user | `Authorization: Bearer <Supabase access token>`; `Bearer dev:<email>` when `SUPABASE_URL` is unset | `401`, `WWW-Authenticate: Bearer` |
| `/v1/payments…`, `/v1/refunds` | Booking API only | `X-Internal-Token: <INTERNAL_SERVICE_TOKEN>` (constant-time comparison) | `401`, `WWW-Authenticate: X-Internal-Token` |
| `/health` | anyone | none | – |

User tokens are verified by the Payment service itself (signature via JWKS or
`SUPABASE_JWT_SECRET`, expiry, audience, issuer), independently of Booking. The internal
token falls back to `dev-internal-service-token` when unset. With `APP_ENV=production`
the service refuses to start without `PAYMENT_DATABASE_URL`, `SUPABASE_URL` and a real
`INTERNAL_SERVICE_TOKEN`.

## Cards

### `POST /v1/cards`: save a card (tokenize)

```json
{"card_number": "4242 4242 4242 4242", "holder_name": "Ali Yılmaz", "expiry_month": 12, "expiry_year": 2030}
```

| Field | Rules |
|---|---|
| `card_number` | 16 digits, spaces ignored. Never stored, logged or returned |
| `holder_name` | 1–60 characters. Checked, not stored |
| `expiry_month`, `expiry_year` | 1–12, 2000–2100; the card must not be expired |

| Status | Body |
|---|---|
| `201` | `{"card_id": "card_3f2a…", "brand": "VISA", "last4": "4242", "masked": "•••• 4242", "expiry_month": 12, "expiry_year": 2030}` |
| `422` | invalid number/fields (validation format), or `{"detail": "This card has expired", "code": "INVALID_CARD"}` |

The service stores `card_id`, an opaque bank `token`, `brand` (VISA, MASTERCARD, TROY or
CARD), `last4`, expiry and `user_id`. A declined test card can be saved; it is declined
when it is charged (top-up).

### `GET /v1/cards`

`200` with the caller's cards (same shape as above), oldest first.

### `DELETE /v1/cards/{card_id}`

`204`, or `404 {"code": "CARD_NOT_FOUND"}` if the card does not exist **or belongs to
someone else**. Ledger entries that mention the card are kept.

## Wallet

### `GET /v1/wallet`

```json
{
  "balance_kurus": 44000,
  "entries": [
    {"entry_id": "TXN-1001", "type": "PAYMENT", "amount_kurus": 156000, "signed_amount_kurus": -156000,
     "reference": "reservation-7", "created_at": "2026-12-13T18:02:11Z"},
    {"entry_id": "TXN-1000", "type": "TOP_UP", "amount_kurus": 200000, "signed_amount_kurus": 200000,
     "reference": "top-up-4242", "created_at": "2026-12-13T18:01:40Z"}
  ]
}
```

`balance_kurus` is the sum of **all** the user's `signed_amount_kurus`; `entries` are the
20 most recent, newest first. A user without any entry has balance `0`.

### `POST /v1/wallet/top-ups`: charge a saved card into the wallet

Headers: `Authorization`, `Idempotency-Key` (1–100 chars, one per top-up attempt; the SPA
sends `top-up-<uuid>`). Body: `{"card_id": "card_3f2a…", "amount_kurus": 50000}`.

| Status | When | Body |
|---|---|---|
| `201` | approved, or a replay (`Idempotent-Replayed: true`) | ledger entry (`type: TOP_UP`, `reference: top-up-<last4>`) plus `balance_kurus` |
| `402` | the bank declined the card | `{"detail": "Insufficient funds", "code": "DECLINED"}` |
| `404` | unknown card or someone else's card | `{"code": "CARD_NOT_FOUND"}` |
| `409` | same key, different card or amount | `{"code": "IDEMPOTENCY_CONFLICT"}` |
| `422` | amount outside **1,000–2,000,000 kuruş** (10–20,000 TL), or the balance would exceed 10,000,000 kuruş | `{"code": "INVALID_AMOUNT"}` |

The limits are constants in `src/payment_service/domain/wallet.py`.

## Booking → Payment (internal)

### `POST /v1/payments`: pay from the wallet

Headers: `X-Internal-Token`, `Idempotency-Key: reservation-{id}`. Body:

```json
{"user_id": "8f14e45f-ceea-467a-9575-6f1c0e1a2b3c", "amount_kurus": 156000, "reference": "reservation-7"}
```

| Status | When | Body |
|---|---|---|
| `201` | debited, or a replay (`Idempotent-Replayed: true`) | `{"entry_id": "TXN-1001", "type": "PAYMENT", "amount_kurus": 156000, "signed_amount_kurus": -156000, "reference": "reservation-7", "created_at": "…", "balance_kurus": 44000}` |
| `402` | balance too low; nothing is debited and the key stays free | `{"detail": "Insufficient balance: …", "code": "INSUFFICIENT_BALANCE", "balance_kurus": 100000, "required_kurus": 156000}` |
| `409` | same key, different amount or reference | `{"code": "IDEMPOTENCY_CONFLICT"}` |
| `401` | missing or wrong `X-Internal-Token` | |
| `503` | temporary failure (fault injection) | `{"code": "UNAVAILABLE"}` |

**Atomicity.** The check "balance ≥ amount" and the insert of the `PAYMENT` entry happen
under one lock on the user's wallet (a per-user lock in memory; one transaction with
`SELECT … FOR UPDATE` on `payment.wallets` in Postgres, plus `CHECK (balance_kurus >= 0)`).
Concurrent payments are serialised, and the balance can never go negative.

### `POST /v1/refunds`: return a payment to the wallet

Headers: `X-Internal-Token`, `Idempotency-Key: refund-reservation-{id}`. Body as for
payments, with the **same `reference`** as the payment.

| Status | When | Body |
|---|---|---|
| `201` | refunded, or a replay | ledger entry (`type: REFUND`) plus `balance_kurus` |
| `409` | nothing (left) to refund for this reference, or key conflict | `{"code": "NOTHING_TO_REFUND"}` / `{"code": "IDEMPOTENCY_CONFLICT"}` |
| `401`, `503` | as above | |

### `GET /v1/payments/{entry_id}`

Internal. `200` with the ledger entry, or `404 {"code": "NOT_FOUND"}`.

## Idempotency rules (all writes)

1. Keys are scoped to the user (`unique (user_id, idempotency_key)`).
2. Same key and same request → the **original** `201` and the original entry; nothing is
   charged or debited again.
3. Same key and a different request → `409 IDEMPOTENCY_CONFLICT`.
4. Only successful writes bind a key. A declined top-up or an insufficient-balance
   payment can be retried under the same key after fixing the cause.

So a client may safely retry after a timeout or a `5xx`.

## `GET /health`

`200 {"status": "ok"}`. Never affected by fault injection.

## Test cards

| Card | Save | Top-up |
|---|---|---|
| `4242 4242 4242 4242` | 201 | approved |
| `4000 0000 0000 0002` (any 16 digits ending in `0002`) | 201 | `402 DECLINED` |
| not 16 digits, or expired | 422 | – |

## Fault injection (demos and tests only)

Read from the environment at start-up; off by default. Applies to the **internal**
endpoints (`/v1/payments…`, `/v1/refunds`), so the M8 demo still works; cards, wallet
and health are not affected.

| Variable | Range | Effect |
|---|---|---|
| `PAYMENT_FAILURE_RATE` | 0–1 | that fraction of internal requests returns `503` before anything is written |
| `PAYMENT_LATENCY_MS` | ≥ 0 | every internal request waits this long first |

## How Booking maps the responses (`HttpPaymentGateway`, Anti-Corruption Layer)

| Payment response | Booking result | Booking HTTP status |
|---|---|---|
| `201` (payment) | `entry_id` stored as `payment_reference`, status `CONFIRMED` | 200 |
| `402 INSUFFICIENT_BALANCE` | `InsufficientBalanceError(balance, required)` in TL; never retried | 402 `{"code": "INSUFFICIENT_BALANCE", "detail", "balance", "required"}`, reservation stays `PENDING` |
| other `4xx` | `PaymentDeclinedError("Payment rejected: …")` | 402 |
| `5xx`, timeout, connection error, `401` (wrong service token) | `PaymentUnavailableError`, retried within the 3 s budget, counted by the breaker | 503, reservation unchanged |
| `201` (refund) | reservation becomes `CANCELLED` | 200 |
