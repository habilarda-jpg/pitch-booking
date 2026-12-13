import os
from decimal import Decimal

import httpx

from pitch_booking.application.ports import PaymentGateway
from pitch_booking.domain.errors import PaymentDeclinedError, PaymentUnavailableError

DEFAULT_PAYMENT_SERVICE_URL = "http://localhost:8001"
UNAVAILABLE_MESSAGE = "Payment service is temporarily unavailable, please try again"


def payment_service_url() -> str:
    return os.environ.get("PAYMENT_SERVICE_URL", DEFAULT_PAYMENT_SERVICE_URL)


class HttpPaymentGateway(PaymentGateway):
    ATTEMPT_TIMEOUT_SECONDS = 1.0

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    @classmethod
    def for_url(cls, base_url: str) -> "HttpPaymentGateway":
        return cls(httpx.Client(base_url=base_url, timeout=cls.ATTEMPT_TIMEOUT_SECONDS))

    def charge(self, amount: Decimal, card_number: str, reference: str) -> str:
        try:
            response = self._client.post(
                "/v1/payments",
                headers={"Idempotency-Key": reference},
                json={
                    "amount_kurus": int((amount * 100).to_integral_value()),
                    "card_number": card_number.replace(" ", ""),
                    "reference": reference,
                },
            )
        except httpx.TransportError as exc:
            raise PaymentUnavailableError(UNAVAILABLE_MESSAGE) from exc
        if response.status_code >= 500:
            raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
        if response.status_code == httpx.codes.CREATED:
            return response.json()["payment_id"]
        if response.status_code == httpx.codes.PAYMENT_REQUIRED:
            raise PaymentDeclinedError(f"Payment declined: {response.json()['detail']}")
        if response.status_code == httpx.codes.UNPROCESSABLE_ENTITY:
            raise PaymentDeclinedError("Payment declined: invalid card number")
        raise PaymentDeclinedError(f"Payment rejected ({response.status_code})")
