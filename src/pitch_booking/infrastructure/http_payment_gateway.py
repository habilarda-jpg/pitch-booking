import os
from decimal import Decimal

import httpx

from pitch_booking.application.ports import PaymentGateway
from pitch_booking.domain.errors import (
    InsufficientBalanceError,
    PaymentDeclinedError,
    PaymentUnavailableError,
)
from pitch_booking.domain.user import UserId

DEFAULT_PAYMENT_SERVICE_URL = "http://localhost:8001"
DEV_INTERNAL_SERVICE_TOKEN = "dev-internal-service-token"
UNAVAILABLE_MESSAGE = "Payment service is temporarily unavailable, please try again"


def payment_service_url() -> str:
    return os.environ.get("PAYMENT_SERVICE_URL", DEFAULT_PAYMENT_SERVICE_URL)


def to_kurus(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())


def to_lira(kurus: int) -> Decimal:
    return (Decimal(kurus) / 100).quantize(Decimal("0.01"))


class HttpPaymentGateway(PaymentGateway):
    ATTEMPT_TIMEOUT_SECONDS = 1.0

    def __init__(self, client: httpx.Client, internal_token: str = DEV_INTERNAL_SERVICE_TOKEN) -> None:
        self._client = client
        self._internal_token = internal_token

    @classmethod
    def for_url(
        cls, base_url: str, internal_token: str = DEV_INTERNAL_SERVICE_TOKEN
    ) -> "HttpPaymentGateway":
        return cls(httpx.Client(base_url=base_url, timeout=cls.ATTEMPT_TIMEOUT_SECONDS), internal_token)

    def pay(self, user_id: UserId, amount: Decimal, reference: str) -> str:
        return self._post("/v1/payments", reference, user_id, amount, reference)

    def refund(self, user_id: UserId, amount: Decimal, reference: str) -> str:
        return self._post("/v1/refunds", f"refund-{reference}", user_id, amount, reference)

    def _post(self, path: str, key: str, user_id: UserId, amount: Decimal, reference: str) -> str:
        try:
            response = self._client.post(
                path,
                headers={"Idempotency-Key": key, "X-Internal-Token": self._internal_token},
                json={"user_id": user_id, "amount_kurus": to_kurus(amount), "reference": reference},
            )
        except httpx.TransportError as exc:
            raise PaymentUnavailableError(UNAVAILABLE_MESSAGE) from exc
        if response.status_code >= 500 or response.status_code == httpx.codes.UNAUTHORIZED:
            raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
        if response.status_code == httpx.codes.CREATED:
            return response.json()["entry_id"]
        body = response.json() if response.content else {}
        if body.get("code") == InsufficientBalanceError.code:
            raise InsufficientBalanceError(to_lira(body["balance_kurus"]), to_lira(body["required_kurus"]))
        detail = body.get("detail") if isinstance(body.get("detail"), str) else None
        raise PaymentDeclinedError(f"Payment rejected: {detail or response.status_code}")
