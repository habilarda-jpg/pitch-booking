# Payment Service API contract (v1)

The Payment service is a separate FastAPI application (`src/payment_service/`) that owns
the **Payment bounded context**: charging cards, idempotency, and its own payment store.
The Booking API is its only client; it calls it through `HttpPaymentGateway`.

| | |
|---|---|
| Base URL (dev) | `http://localhost:8001` (Booking reads it from `PAYMENT_SERVICE_URL`) |
| Start | `uv run python -m uvicorn payment_service.app:app --port 8001` |
| Format | JSON over HTTP, UTF-8 |
| Versioning | URI version prefix `/v1`. Additive changes (new optional fields) stay in v1; a breaking change gets `/v2` and v1 is kept until Booking has migrated. |
| Money | Integer **kuruş** (`amount_kurus`, 1 TL = 100 kuruş). No floats, no currency rounding. |
| Errors | `{"detail": "<human-readable text>", "code": "<MACHINE_CODE>"}` (422 uses FastAPI's validation format) |
| Interactive docs | `http://localhost:8001/docs` |

## `POST /v1/payments`: charge a card

**Headers**

| Header | Required | Meaning |
|---|---|---|
| `Idempotency-Key` | yes, 1–100 chars | Client-chosen key for this logical charge. Booking sends `reservation-{id}`. |
| `Content-Type` | yes | `application/json` |

**Request body**

```json
{
  "amount_kurus": 156000,
  "card_number": "4242424242424242",
  "reference": "reservation-7"
}
```

| Field | Type | Rules |
|---|---|---|
| `amount_kurus` | integer | > 0 |
| `card_number` | string | 16 digits (spaces are ignored) |
| `reference` | string | 1–100 chars; opaque to Payment (Booking puts the reservation reference here) |

**Responses**

| Status | When | Body |
|---|---|---|
| `201 Created` | Charge approved, or a replay of an approved charge (then header `Idempotent-Replayed: true`) | `{"payment_id": "PAY-1000", "status": "APPROVED", "amount_kurus": 156000, "reference": "reservation-7"}` |
| `402 Payment Required` | The bank declined the card | `{"detail": "Insufficient funds", "code": "DECLINED"}` |
| `409 Conflict` | Same `Idempotency-Key` already used with a **different** body | `{"detail": "This Idempotency-Key was already used with a different request", "code": "IDEMPOTENCY_CONFLICT"}` |
| `422 Unprocessable Entity` | Invalid input or missing `Idempotency-Key` | FastAPI validation error `{"detail": [...]}` |
| `503 Service Unavailable` | Temporary failure (fault injection in demos) | `{"detail": "Payment service is temporarily unavailable ...", "code": "UNAVAILABLE"}` |

**Idempotency rules**

1. Same key + same body (amount, card, reference) → the **original** `201` response is
   returned again and the card is **not** charged a second time.
2. Same key + different body → `409`, nothing is charged.
3. Only **approved** charges bind a key. A declined attempt is not stored, so the customer
   can retry the same reservation with another card under the same key.
4. The comparison uses a SHA-256 fingerprint of the body; the full card number is never
   stored (only the last four digits).

Because of these rules the **client may safely retry** a `POST` after a timeout or a
`5xx`: if the first attempt was actually processed, the retry just returns its result.

## `GET /v1/payments/{payment_id}`

`200` with the same body as the `201` above, or `404 {"detail": "...", "code": "NOT_FOUND"}`.

## `GET /health`

`200 {"status": "ok"}`. Never affected by fault injection.

## Test cards

| Card | Result |
|---|---|
| `4242 4242 4242 4242` | approved |
| `4000 0000 0000 0002` (any 16 digits ending in `0002`) | declined, `402` |
| anything not 16 digits | `422` |

## Fault injection (demos and tests only)

Read from the environment when the service starts. Both are **off by default**.

| Variable | Range | Effect on `/v1/*` |
|---|---|---|
| `PAYMENT_FAILURE_RATE` | 0–1 | That fraction of requests returns `503` before anything is charged |
| `PAYMENT_LATENCY_MS` | ≥ 0 | Every request waits this long before it is processed |

PowerShell example: `$env:PAYMENT_LATENCY_MS = "5000"; uv run python -m uvicorn payment_service.app:app --port 8001`.

## How Booking maps the responses (`HttpPaymentGateway`, Anti-Corruption Layer)

| Payment response | Booking error / result | Booking HTTP status |
|---|---|---|
| `201` | `payment_id` stored as the reservation's `payment_reference`, status `CONFIRMED` | 200 |
| `402` | `PaymentDeclinedError("Payment declined: <detail>")` | 402 |
| `422` | `PaymentDeclinedError("Payment declined: invalid card number")` | 402 |
