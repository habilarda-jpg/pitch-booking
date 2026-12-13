import os
import time
from collections.abc import Callable
from decimal import Decimal
from enum import StrEnum
from threading import Lock

import httpx

from pitch_booking.application.ports import PaymentGateway
from pitch_booking.domain.errors import PaymentDeclinedError, PaymentUnavailableError

DEFAULT_PAYMENT_SERVICE_URL = "http://localhost:8001"
UNAVAILABLE_MESSAGE = "Payment service is temporarily unavailable, please try again"


def payment_service_url() -> str:
    return os.environ.get("PAYMENT_SERVICE_URL", DEFAULT_PAYMENT_SERVICE_URL)


class BreakerState(StrEnum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class HttpPaymentGateway(PaymentGateway):
    TIMEOUT_SECONDS = 2.0
    MAX_ATTEMPTS = 3
    BACKOFF_SECONDS = (0.2, 0.4)
    FAILURE_THRESHOLD = 3
    COOLDOWN_SECONDS = 30.0

    def __init__(
        self,
        client: httpx.Client,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._sleep = sleep
        self._monotonic = monotonic
        self._lock = Lock()
        self.state = BreakerState.CLOSED
        self._consecutive_failures = 0
        self._opened_at = 0.0

    @classmethod
    def for_url(cls, base_url: str) -> "HttpPaymentGateway":
        return cls(httpx.Client(base_url=base_url, timeout=cls.TIMEOUT_SECONDS))

    def charge(self, amount: Decimal, card_number: str, reference: str) -> str:
        with self._lock:
            if self.state is BreakerState.OPEN:
                if self._monotonic() - self._opened_at < self.COOLDOWN_SECONDS:
                    raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
                self.state = BreakerState.HALF_OPEN
            elif self.state is BreakerState.HALF_OPEN:
                raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)

        for attempt in range(self.MAX_ATTEMPTS):
            if attempt:
                self._sleep(self.BACKOFF_SECONDS[attempt - 1])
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
            except (httpx.TimeoutException, httpx.TransportError):
                continue
            if response.status_code >= 500:
                continue
            with self._lock:
                self.state = BreakerState.CLOSED
                self._consecutive_failures = 0
            if response.status_code == httpx.codes.CREATED:
                return response.json()["payment_id"]
            if response.status_code == httpx.codes.PAYMENT_REQUIRED:
                raise PaymentDeclinedError(f"Payment declined: {response.json()['detail']}")
            if response.status_code == httpx.codes.UNPROCESSABLE_ENTITY:
                raise PaymentDeclinedError("Payment declined: invalid card number")
            raise PaymentDeclinedError(f"Payment rejected ({response.status_code})")

        with self._lock:
            self._consecutive_failures += 1
            if (
                self.state is BreakerState.HALF_OPEN
                or self._consecutive_failures >= self.FAILURE_THRESHOLD
            ):
                self.state = BreakerState.OPEN
                self._opened_at = self._monotonic()
        raise PaymentUnavailableError(UNAVAILABLE_MESSAGE)
